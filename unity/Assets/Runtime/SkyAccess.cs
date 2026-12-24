using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace BayLab
{
    // Local directional visibility, baked from the loaded geometry once.
    // Six orthographic height fields replace a screen-space effect that
    // would disappear at the image border or in the mirror camera.
    internal static class SkyAccess
    {
        const int Size = 1536, Views = 6;
        const float Extent = 478;
        static readonly Vector3 Centre = new(0, 22, 8);

        public static void Bake(Scenery scene, Cache cache, Shader shader)
        {
            var material = cache.Keep(new Material(shader));
            var heights = cache.Keep(new RenderTexture(Size, Size, 24, RenderTextureFormat.RFloat,
                RenderTextureReadWrite.Linear)
            {
                name = "Sky access",
                dimension = TextureDimension.Tex2DArray,
                volumeDepth = Views,
                filterMode = FilterMode.Bilinear,
                wrapMode = TextureWrapMode.Clamp
            });
            if (!heights.Create()) throw new System.InvalidOperationException("Cannot create sky visibility");
            var points = new List<(Mesh shape, MaterialPropertyBlock props)>();
            var sector = new Bounds(Centre, new Vector3(Extent, 330, Extent));
            foreach (var (mesh, finish) in scene.casters)
            {
                if (!mesh.bounds.Intersects(sector)) continue;
                var props = new MaterialPropertyBlock();
                props.SetTexture("_Coverage", finish.GetTexture("_BaseMap"));
                props.SetFloat("_Threshold", finish.GetVector("_Factors").w);
                points.Add((mesh, props));
            }
            var u = new Vector4[Views];
            var v = new Vector4[Views];
            var light = new Vector4[Views];
            using var commands = new CommandBuffer { name = "Static sky access" };
            commands.SetGlobalVector("_AccessOrigin", new Vector4(Centre.x, Centre.y, Centre.z, 1 / Extent));
            for (int k = 0; k < Views; k++)
            {
                float a = 2 * PI * k / (Views - 1);
                var ray = k == 0 ? new Vector3(.027f, 1, -.05f).normalized :
                    new Vector3(Cos(a), .696f, Sin(a)).normalized;
                var right = Vector3.Cross(ray, Vector3.up).normalized;
                u[k] = right;
                v[k] = Vector3.Cross(right, ray);
                light[k] = ray;
                commands.SetRenderTarget(heights, 0, CubemapFace.Unknown, k);
                commands.ClearRenderTarget(true, true, new Color(-2048, 0, 0, 0));
                commands.SetGlobalVector("_BrushU", u[k]);
                commands.SetGlobalVector("_BrushV", v[k]);
                commands.SetGlobalVector("_BrushL", light[k]);
                foreach (var (mesh, properties) in points)
                    commands.DrawMesh(mesh, Matrix4x4.identity, material, 0, 0, properties);
            }
            Graphics.ExecuteCommandBuffer(commands);
            Shader.SetGlobalVectorArray("_AccessU", u);
            Shader.SetGlobalVectorArray("_AccessV", v);
            Shader.SetGlobalVectorArray("_AccessL", light);
            Shader.SetGlobalTexture("_AccessHeight", heights);
            Shader.SetGlobalFloat("_AccessStep", 1f / Size);
        }
    }

    // Low-frequency direct spill for short architectural fixtures. Group
    // nearby light geometry before splatting it, so tessellation density
    // and choice of camera cannot change the apparent fixture intensity.
    internal sealed class Spill
    {
        const int N = 768;
        const float Step = .625f;
        readonly Dictionary<int, Vector4> bins = new();

        public void Register(Piece part, byte[] data)
        {
            var energy = Stage.Vector(part.emission);
            float peak = Max(energy.x, Max(energy.y, energy.z));
            if (part.fx != 11 && peak < .18f) return;
            if (peak <= 0) energy = new Vector3(1, .69f, .38f);
            energy /= Max(.86f, peak * .65f);
            for (int i = 0; i < part.vertices * 36; i += 36)
            {
                float x = System.BitConverter.ToSingle(data, i);
                float y = System.BitConverter.ToSingle(data, i + 4);
                float z = System.BitConverter.ToSingle(data, i + 8);
                if (y < Stage.Sea || y > 22) continue;
                int a = RoundToInt(x / Step) + N / 2;
                int b = RoundToInt(z / Step) + N / 2;
                if (a < 0 || b < 0 || a >= N || b >= N) continue;
                int key = a + b * N;
                if (!bins.TryGetValue(key, out var prior) || y > prior.w)
                    bins[key] = new Vector4(energy.x, energy.y, energy.z, y);
            }
        }

        public void Bind(Cache cache)
        {
            var tex = cache.Keep(new Texture2D(N, N, TextureFormat.RGBAHalf, true, true)
            { name = "Fixture spill", wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear });
            var sums = new Vector4[N * N];
            var weights = new float[N * N];
            foreach (var cell in bins)
            {
                int u = cell.Key % N, v = cell.Key / N;
                for (int y = Max(0, v - 10); y <= Min(N - 1, v + 10); y++)
                for (int x = Max(0, u - 10); x <= Min(N - 1, u + 10); x++)
                {
                    float d = (x - u) * (x - u) + (y - v) * (y - v);
                    if (d >= 100) continue;
                    float weight = (1 - .01f * d) * (1 - .01f * d) / (1 + .103f * d);
                    sums[x + y * N] += cell.Value * weight;
                    weights[x + y * N] += weight;
                }
            }
            var packed = new ushort[sums.Length * 4];
            for (int i = 0; i < sums.Length; i++)
            {
                if (weights[i] <= 0) continue;
                var s = sums[i];
                float k = .060f / (1 + .165f * weights[i]);
                packed[i * 4] = FloatToHalf(s.x * k);
                packed[i * 4 + 1] = FloatToHalf(s.y * k);
                packed[i * 4 + 2] = FloatToHalf(s.z * k);
                packed[i * 4 + 3] = FloatToHalf(s.w / weights[i]);
            }
            tex.SetPixelData(packed, 0);
            tex.Apply(true, true);
            Shader.SetGlobalTexture("_FixtureSpill", tex);
            Shader.SetGlobalVector("_SpillUV", new Vector4(1 / (N * Step), .5f + .5f / N, 0, 0));
        }
    }
}
