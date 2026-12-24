using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;

namespace BayLab
{
    internal sealed class Cache : IDisposable
    {
        readonly List<UnityEngine.Object> live = new();

        public T Keep<T>(T obj) where T : UnityEngine.Object
        {
            if (!obj) throw new ArgumentNullException(nameof(obj));
            live.Add(obj);
            return obj;
        }

        public void Dispose()
        {
            for (int i = live.Count - 1; i >= 0; i--)
            {
                if (live[i] is RenderTexture rt) rt.Release();
                UnityEngine.Object.Destroy(live[i]);
            }
            live.Clear();
        }

        public RenderTexture Target(string label, int w, int h, int depth = 0,
            RenderTextureFormat format = RenderTextureFormat.ARGBHalf, bool mips = false)
        {
            var rt = Keep(new RenderTexture(w, h, depth, format, RenderTextureReadWrite.Linear)
            {
                name = label,
                useMipMap = mips,
                autoGenerateMips = mips,
                wrapMode = TextureWrapMode.Clamp,
                filterMode = mips ? FilterMode.Trilinear : FilterMode.Bilinear
            });
            if (!rt.Create()) throw new InvalidOperationException("Cannot create target  " + label);
            return rt;
        }
    }

    internal sealed class Scenery
    {
        readonly Stage stage;
        readonly Spill spill = new();
        readonly Cache cache;
        readonly Shader surface;
        readonly Dictionary<(string name, bool repeat), Texture2D> images = new();
        readonly Dictionary<(string, Texture2D, Vector4, Vector3, int, bool), Material> library = new();
        internal readonly List<(Mesh mesh, Material finish)> casters = new();

        // Unity's vertex stream sorts COLOR before TEXCOORD0.
        static readonly VertexAttributeDescriptor[] Layout =
        {
            new(VertexAttribute.Position),
            new(VertexAttribute.Normal),
            new(VertexAttribute.Color, VertexAttributeFormat.UNorm8, 4),
            new(VertexAttribute.TexCoord0, VertexAttributeFormat.Float32, 2)
        };

        static void Read(FileStream file, byte[] data, int count)
        {
            int offset = 0;
            while (offset < count)
            {
                int n = file.Read(data, offset, count - offset);
                if (n < 1) throw new EndOfStreamException();
                offset += n;
            }
        }

        Mesh Decode(FileStream file, Piece item, ref byte[] bytes)
        {
            int vertices = checked(item.vertices * 36);
            int indices = checked(item.indices * 4);
            if (item.offset < 0 || vertices < 108 || indices < 12 || indices % 12 != 0 ||
                item.offset > file.Length - (long)vertices - indices)
                throw new InvalidDataException($"Invalid mesh range  {item.id}  {item.label}");
            int size = Math.Max(vertices, indices);
            if (bytes.Length < size) bytes = new byte[size];
            file.Position = item.offset;
            Read(file, bytes, vertices);
            for (int i = 0; i < vertices; i += 36)
            {
                bytes[i + 11] ^= 128;
                bytes[i + 23] ^= 128;
                for (int c = i + 24; c < i + 28; c++)
                {
                    byte colour = bytes[c + 8];
                    bytes[c + 8] = bytes[c + 4];
                    bytes[c + 4] = bytes[c];
                    bytes[c] = colour;
                }
            }
            if (stage.take.night > .001f) spill.Register(item, bytes);
            var mesh = cache.Keep(new Mesh { name = item.label });
            mesh.SetVertexBufferParams(item.vertices, Layout);
            mesh.SetVertexBufferData(bytes, 0, 0, vertices);
            Read(file, bytes, indices);
            // Mirror Z once, then reverse each triangle once. The shared
            // CCW ground has a +Y cross product in stage space. Swapping B
            // and C restores +Y after reflection and makes it Unity-front.
            for (int i = 4; i < indices; i += 12)
            for (int j = i; j < i + 4; j++)
            {
                byte temp = bytes[j];
                bytes[j] = bytes[j + 4];
                bytes[j + 4] = temp;
            }
            mesh.SetIndexBufferParams(item.indices, IndexFormat.UInt32);
            mesh.SetIndexBufferData(bytes, 0, 0, indices);
            mesh.subMeshCount = 1;
            mesh.SetSubMesh(0, new SubMeshDescriptor(0, item.indices));
            mesh.RecalculateBounds();
            mesh.UploadMeshData(true);
            return mesh;
        }

        Texture2D Map(Piece item)
        {
            if (string.IsNullOrEmpty(item.map)) return Texture2D.whiteTexture;
            var key = (item.map, item.repeat);
            if (images.TryGetValue(key, out var cached)) return cached;
            var map = cache.Keep(new Texture2D(2, 2, TextureFormat.RGBA32, true, false)
            {
                name = item.map,
                filterMode = FilterMode.Trilinear,
                anisoLevel = 12,
                wrapMode = item.repeat ? TextureWrapMode.Repeat : TextureWrapMode.Clamp
            });
            if (!ImageConversion.LoadImage(map, File.ReadAllBytes(stage.Asset(item.map)), true))
                throw new InvalidDataException("Cannot decode texture  " + item.map);
            return images[key] = map;
        }

        Material Finish(Piece part)
        {
            var texture = Map(part);
            var params4 = new Vector4(part.metal, part.rough, part.opacity, part.cutoff);
            var light = Stage.Vector(part.emission);
            var key = (part.tint, texture, params4, light, part.fx, part.two);
            if (library.TryGetValue(key, out var cached)) return cached;
            if (!ColorUtility.TryParseHtmlString("#" + part.tint, out var colour))
                throw new InvalidDataException("Invalid material color  " + part.tint);
            var m = cache.Keep(new Material(surface) { name = part.label });
            m.SetTexture("_BaseMap", texture);
            m.SetVector("_BaseTint", colour.linear);
            m.SetVector("_Factors", params4);
            m.SetVector("_Flags", new Vector4(part.fx, part.two ? 1 : 0, string.IsNullOrEmpty(part.map) ? 0 : 1, 0));
            m.SetVector("_Emission", light);
            m.SetInt("_CullMode", (int)(part.two ? CullMode.Off : CullMode.Back));
            if (part.cutoff > 0) m.renderQueue = (int)RenderQueue.AlphaTest;
            if (part.opacity < .999f && part.cutoff <= 0)
            {
                m.SetOverrideTag("RenderType", "Transparent");
                m.SetInt("_Source", (int)BlendMode.SrcAlpha);
                m.SetInt("_Destination", (int)BlendMode.OneMinusSrcAlpha);
                m.SetInt("_WriteDepth", 0);
                m.renderQueue = (int)RenderQueue.Transparent;
            }
            return library[key] = m;
        }

        public Scenery(Stage input, Cache memory, Shader material, Transform parent)
        {
            stage = input;
            cache = memory;
            surface = material;
            long triangles = 0;
            byte[] buffer = Array.Empty<byte>();
            using var file = File.OpenRead(input.Asset(stage.scene.data));
            foreach (var part in stage.scene.meshes)
            {
                if (part.indices == 0 || part.vertices == 0) continue;
                var mesh = Decode(file, part, ref buffer);
                var finish = Finish(part);
                var node = new GameObject(part.label);
                node.transform.SetParent(parent, false);
                node.AddComponent<MeshFilter>().sharedMesh = mesh;
                var r = node.AddComponent<MeshRenderer>();
                r.sharedMaterial = finish;
                r.shadowCastingMode = !part.cast ? ShadowCastingMode.Off :
                    part.two ? ShadowCastingMode.TwoSided : ShadowCastingMode.On;
                r.receiveShadows = true;
                r.lightProbeUsage = LightProbeUsage.Off;
                r.reflectionProbeUsage = ReflectionProbeUsage.Off;
                if (part.cast && (part.opacity >= .999f || part.cutoff > 0)) casters.Add((mesh, finish));
                triangles += part.indices / 3;
            }
            spill.Bind(cache);
            Debug.Log($"[Bay] Stage  {stage.scene.meshes.Length} meshes, {triangles} triangles, " +
                      $"{library.Count} finishes, {images.Count} maps");
        }
    }
}
