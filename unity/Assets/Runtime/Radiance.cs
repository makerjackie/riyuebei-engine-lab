using System;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;
using static UnityEngine.Mathf;

namespace BayLab
{
    // Direct RGBE decoding keeps the input in scene-linear light. The image
    // and the diffuse integral use exactly the same sky rotation as the stage.
    internal static class Radiance
    {
        static string Line(BinaryReader reader)
        {
            var text = new StringBuilder();
            for (;;)
            {
                char c = (char)reader.ReadByte();
                if (c == '\n') return text.ToString().Trim();
                if (text.Length > 4096) throw new InvalidDataException("HDR header too long");
                text.Append(c);
            }
        }

        // Keep the four channels in separate lanes for the fast RLE path.
        static void Scan(BinaryReader r, int width, byte[] row)
        {
            int a = r.ReadByte(), b = r.ReadByte(), c = r.ReadByte(), d = r.ReadByte();
            if (a == 2 && b == 2 && c < 128 && (c << 8 | d) == width && width >= 8)
            {
                for (int ch = 0; ch < 4; ch++)
                {
                    int cursor = ch * width, end = cursor + width;
                    while (cursor < end)
                    {
                        int code = r.ReadByte();
                        int count = code > 128 ? code - 128 : code;
                        if (count == 0 || count > end - cursor) throw new InvalidDataException("Invalid HDR run");
                        if (code > 128) Array.Fill(row, r.ReadByte(), cursor, count);
                        else
                        {
                            int received = 0;
                            while (received < count)
                            {
                                int n = r.Read(row, cursor + received, count - received);
                                if (n == 0) throw new EndOfStreamException();
                                received += n;
                            }
                        }
                        cursor += count;
                    }
                }
                return;
            }
            int pixel = 0, shift = 0;
            while (pixel < width)
            {
                if (a == 1 && b == 1 && c == 1)
                {
                    if (pixel == 0 || shift > 16 || (d << shift) > width - pixel)
                        throw new InvalidDataException("Invalid old-style HDR run");
                    int count = d << shift;
                    for (int j = 0; j < 4; j++)
                        Array.Fill(row, row[j * width + pixel - 1], j * width + pixel, count);
                    pixel += count;
                    shift += 8;
                }
                else
                {
                    row[pixel] = (byte)a;
                    row[pixel + width] = (byte)b;
                    row[pixel + width * 2] = (byte)c;
                    row[pixel + width * 3] = (byte)d;
                    pixel++;
                    shift = 0;
                }
                if (pixel == width) break;
                a = r.ReadByte(); b = r.ReadByte(); c = r.ReadByte(); d = r.ReadByte();
            }
        }

        sealed class Irradiance
        {
            readonly Vector3[] sums = new Vector3[9];
            float solidAngle;
            readonly Vector3 earth;

            public Irradiance(Take take)
            {
                earth = .078f * Stage.Vector(take.haze)
                      + .093f * Stage.Vector(take.sunColor) * Max(0, Stage.World(take.sun).normalized.y);
            }

            public void Add(float u, float v, Vector3 light)
            {
                float lon = (u - .5f) * PI * 2;
                float lat = (v - .5f) * PI;
                float weight = Cos(lat);
                float x = weight * Cos(lon), y = Sin(lat), z = -weight * Sin(lon);
                // The direct solar term comes from the shadowed main light.
                // Avoid integrating the disk a second time. Below the horizon
                // substitute a dark ground bounce for a photographer's tripod.
                float luminance = .2126f * light.x + .7152f * light.y + .0722f * light.z;
                light *= Min(1, 2.5f / Max(.001f, luminance));
                light = Vector3.Lerp(earth, light, SmoothStep(0, 1, (y + .062f) * 9));
                light *= weight;
                solidAngle += weight;
                sums[0] += light;
                sums[1] += light * (2 * x);
                sums[2] += light * (2 * y);
                sums[3] += light * (2 * z);
                sums[4] += light * (3.75f * x * y);
                sums[5] += light * (3.75f * y * z);
                sums[6] += light * (3.75f * z * x);
                sums[7] += light * (.3125f * (3 * y * y - 1));
                sums[8] += light * (.9375f * (x * x - z * z));
            }

            public void Bind()
            {
                var sh = new Vector4[9];
                for (int i = 0; i < sh.Length; i++) sh[i] = sums[i] / Max(.001f, solidAngle);
                Shader.SetGlobalVectorArray("_Irradiance", sh);
            }
        }

        public static void Load(Stage stage, Cache cache)
        {
            using var source = new BufferedStream(File.OpenRead(stage.Asset(stage.take.sky)), 65536);
            using var reader = new BinaryReader(source);
            string magic = Line(reader);
            if (!magic.StartsWith("#?")) throw new InvalidDataException("Expected a Radiance RGBE file");
            bool supported = false;
            string line;
            while ((line = Line(reader)).Length != 0)
                if (line.StartsWith("FORMAT=")) supported = line.EndsWith("32-bit_rle_rgbe");
            if (!supported) throw new InvalidDataException("Only Radiance RGBE is supported");
            var extent = Line(reader).Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (extent.Length != 4 || !extent[0].EndsWith("Y") || !extent[2].EndsWith("X"))
                throw new InvalidDataException("Expected Y-major HDR scanlines");
            int w = int.Parse(extent[3], CultureInfo.InvariantCulture);
            int h = int.Parse(extent[1], CultureInfo.InvariantCulture);
            if (w < 1 || h < 1 || (long)w * h > 67108864)
                throw new InvalidDataException("Invalid HDR size");
            var pixels = new ushort[w * h * 4];
            var row = new byte[w * 4];
            var half = new ushort[65536];
            var factor = new float[256];
            for (int e = 1; e < 256; e++)
            {
                factor[e] = Pow(2, e - 136);
                for (int raw = 1; raw < 256; raw++)
                    half[e * 256 + raw] = FloatToHalf(Min(65504, raw * factor[e]));
            }
            var diffuse = new Irradiance(stage.take);
            int sx = Max(1, w / 512), sy = Max(1, h / 256);
            float gain = stage.take.skyGain;
            for (int j = 0; j < h; j++)
            {
                Scan(reader, w, row);
                int y = extent[0][0] == '-' ? h - j - 1 : j;
                for (int i = 0; i < w; i++)
                {
                    int x = extent[2][0] == '+' ? i : w - i - 1;
                    int k = (y * w + x) * 4;
                    int e = row[3 * w + i], r = row[i], g = row[w + i], b = row[2 * w + i];
                    pixels[k] = half[256 * e + r];
                    pixels[k + 1] = half[256 * e + g];
                    pixels[k + 2] = half[256 * e + b];
                    pixels[k + 3] = 0x3c00;
                    if (x % sx == sx / 2 && y % sy == sy / 2)
                        diffuse.Add((x + .5f) / w, (y + .5f) / h, new Vector3(r, g, b) * (factor[e] * gain));
                }
            }

            var environment = cache.Keep(new Texture2D(w, h, TextureFormat.RGBAHalf, true, true)
            {
                name = stage.take.sky,
                wrapModeU = TextureWrapMode.Repeat,
                wrapModeV = TextureWrapMode.Clamp,
                filterMode = FilterMode.Trilinear
            });
            environment.SetPixelData(pixels, 0);
            environment.Apply(true, true);
            Shader.SetGlobalTexture("_Atmosphere", environment);
            Shader.SetGlobalFloat("_SkyGain", gain);
            Shader.SetGlobalFloat("_SkyMip", environment.mipmapCount - 1);
            diffuse.Bind();
            Debug.Log($"[Bay] Sky  {w} x {h}  {stage.take.sky}  gain {gain}");
        }
    }
}
