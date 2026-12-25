using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using static UnityEngine.Mathf;

namespace BayLab
{
    public sealed class Harbour : MonoBehaviour
    {
        // Scene references keep the exact variants available to the Player.
        public Shader surface, water, sky, finish, visibility, presenter;

        readonly Cache cache = new();
        Stage stage;
        Preview preview;
        Camera main, mirror;
        Transform ocean;
        RenderTexture hdr, reflected, resolved, bright, medium, broad;
        Texture2D pixels;
        Material colour;
        int frame, warm = 2;
        bool rendered, stopped;
        Action capturePair;
        double waiting;
        const int Objects = 0, Sea = 4, Display = 29;

        void Awake()
        {
            try
            {
                Application.runInBackground = true;
                stage = new Stage(Environment.GetCommandLineArgs());
                if (SystemInfo.graphicsDeviceType == GraphicsDeviceType.Null)
                    throw new InvalidOperationException("Bay Lab needs a graphics device");
                if (QualitySettings.activeColorSpace != ColorSpace.Linear)
                    throw new InvalidOperationException("The project must use linear light");
                if (!(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset pipe))
                    throw new InvalidOperationException("Expected Universal Render Pipeline");
                foreach (var shader in new[] { surface, water, sky, finish, visibility, presenter })
                    if (!shader || !shader.isSupported)
                        throw new InvalidOperationException("Unsupported shader  " + (shader ? shader.name : "missing"));
                QualitySettings.vSyncCount = 0;
                Application.targetFrameRate = stage.Capture ? -1 : Stage.Fps;
                QualitySettings.anisotropicFiltering = AnisotropicFiltering.Enable;
                Debug.Log($"[Bay] {Application.unityVersion}  {SystemInfo.graphicsDeviceName}  " +
                    $"{stage.take.id} [{stage.first}, {stage.end})  {stage.width}x{stage.height}  {stage.scale}x linear");
                LightScene(pipe);
                var island = new Scenery(stage, cache, surface, transform);
                SkyAccess.Bake(island, cache, visibility);
                Cameras();
                Move(stage.first);
                if (stage.Capture)
                {
                    // An export has no backbuffer or automatic camera pass.
                    // Submit both views explicitly from the player loop.
                    mirror.enabled = false;
                    main.enabled = false;
                }
                else
                {
                    RenderPipelineManager.endCameraRendering += CompleteCamera;
                    waiting = Time.realtimeSinceStartupAsDouble;
                }
            }
            catch (Exception e) { Abort(e); }
        }

        void LightScene(UniversalRenderPipelineAsset pipe)
        {
            var take = stage.take;
            var sunDirection = Stage.World(take.sun).normalized;
            var sunEnergy = Stage.Vector(take.sunColor);
            var sunlight = Child("Sun").AddComponent<Light>();
            sunlight.type = LightType.Directional;
            sunlight.transform.rotation = Orientation(-sunDirection);
            sunlight.shadows = LightShadows.Soft;
            sunlight.shadowStrength = 1;
            sunlight.shadowBias = .38f;
            sunlight.shadowNormalBias = .27f;
            sunlight.shadowNearPlane = .22f;
            // Scene radiance is supplied directly to the GGX shader.
            sunlight.color = Color.white;
            sunlight.intensity = 1;
            RenderSettings.sun = sunlight;
            RenderSettings.ambientMode = AmbientMode.Flat;
            RenderSettings.ambientLight = Color.black;
            RenderSettings.fog = false;
            float distance = 0;
            foreach (Frame pose in take.frames)
                distance = Max(distance, (Stage.World(pose.eye) - Stage.World(pose.target)).magnitude);
            pipe.shadowDistance = Clamp(distance * 1.21f + 214, 365, 2800);

            Shader.SetGlobalVector("_SunDirection", sunDirection);
            Shader.SetGlobalVector("_SunRadiance", sunEnergy);
            Shader.SetGlobalVector("_Haze", Stage.Vector(take.haze));
            Shader.SetGlobalFloat("_Extinction", take.fog);
            Shader.SetGlobalFloat("_Evening", take.night);
            Shader.SetGlobalFloat("_WaterLevel", Stage.Sea);
            RenderSettings.skybox = cache.Keep(new Material(sky));
            Radiance.Load(stage, cache);
        }

        GameObject Child(string label, int layer = Objects)
        {
            var node = new GameObject(label) { layer = layer };
            node.transform.SetParent(transform, false);
            return node;
        }

        Camera View(string label, int order, int mask, RenderTexture rt, bool copy)
        {
            var cam = Child(label).AddComponent<Camera>();
            cam.targetTexture = rt;
            cam.nearClipPlane = .25f;
            cam.farClipPlane = 30000;
            cam.useOcclusionCulling = false;
            cam.allowHDR = true;
            cam.allowMSAA = false;
            cam.allowDynamicResolution = false;
            cam.clearFlags = CameraClearFlags.Skybox;
            cam.cullingMask = mask;
            cam.depth = order;
            cam.aspect = stage.width / (float)stage.height;
            var data = cam.GetUniversalAdditionalCameraData();
            data.renderPostProcessing = false;
            data.requiresColorTexture = copy;
            data.requiresDepthTexture = copy;
            data.renderShadows = true;
            return cam;
        }

        void Cameras()
        {
            int w = stage.width, h = stage.height;
            hdr = cache.Target("Linear frame", w * stage.scale, h * stage.scale, 24);
            // More samples along slanted masts and rails, without changing the output camera.
            int mirrorWidth = stage.scale > 1 ? w * 3 / 2 : w;
            reflected = cache.Target("Planar reflection", mirrorWidth, mirrorWidth * 9 / 16, 24, RenderTextureFormat.ARGBHalf, true);
            resolved = cache.Target("sRGB bytes", w, h, 0, RenderTextureFormat.ARGB32);
            bright = cache.Target("Bloom I", w / 2, h / 2);
            medium = cache.Target("Bloom II", w / 4, h / 4);
            broad = cache.Target("Bloom III", w / 8, h / 8);
            colour = cache.Keep(new Material(finish));
            colour.SetFloat("_Gain", stage.gain);
            colour.SetFloat("_Scale", stage.scale);
            colour.SetTexture("_Bright", bright);
            colour.SetTexture("_Medium", medium);
            colour.SetTexture("_Broad", broad);
            mirror = View("Reflected harbour", -3, 1 << Objects, reflected, false);
            main = View("Stage camera", -2, (1 << Objects) | (1 << Sea), hdr, true);
            main.tag = "MainCamera";
            var node = Child("Water", Sea);
            ocean = node.transform;
            node.AddComponent<MeshFilter>().sharedMesh = cache.Keep(Waves());
            var sea = node.AddComponent<MeshRenderer>();
            sea.shadowCastingMode = ShadowCastingMode.Off;
            sea.sharedMaterial = cache.Keep(new Material(water));
            sea.sharedMaterial.SetTexture("_Mirror", reflected);
            if (stage.Capture)
                pixels = cache.Keep(new Texture2D(w, h, TextureFormat.RGB24, false, true));
            else
                DisplayPreview();
        }

        void DisplayPreview()
        {
            preview = new Preview();
            var screen = View("Preview", 0, 1 << Display, null, false);
            screen.GetUniversalAdditionalCameraData().renderShadows = false;
            screen.clearFlags = CameraClearFlags.SolidColor;
            screen.allowHDR = false;
            screen.backgroundColor = Color.black;
            screen.transform.position = new Vector3(0, 0, -3);
            var node = Child("Presentation", Display);
            var quad = new Mesh
            {
                name = "Screen",
                vertices = new[] { new Vector3(-1, -1), new Vector3(-1, 1), new Vector3(1, 1), new Vector3(1, -1) },
                uv = new[] { Vector2.zero, Vector2.up, Vector2.one, Vector2.right },
                triangles = new[] { 0, 1, 2, 0, 2, 3 }
            };
            node.AddComponent<MeshFilter>().sharedMesh = cache.Keep(quad);
            var r = node.AddComponent<MeshRenderer>();
            r.shadowCastingMode = ShadowCastingMode.Off;
            r.sharedMaterial = cache.Keep(new Material(presenter));
            r.sharedMaterial.SetTexture("_Resolved", resolved);
        }

        static Quaternion Orientation(Vector3 forward)
        {
            if (forward.sqrMagnitude < 1e-8f) throw new InvalidDataException("Degenerate camera or sun vector");
            return Quaternion.LookRotation(forward, Abs(forward.normalized.y) > .999999f ? Vector3.forward : Vector3.up);
        }

        void Move(int index)
        {
            frame = index;
            var sample = stage.take.frames[index];
            var eye = Stage.World(sample.eye);
            SetCamera(eye, Stage.World(sample.target) - eye, sample.vfov, sample.time);
        }

        void SetCamera(Vector3 eye, Vector3 look, float fov, float seconds)
        {
            if (!(fov > 0 && fov < 178)) throw new InvalidDataException("Invalid vertical FOV");
            main.transform.SetPositionAndRotation(eye, Orientation(look));
            main.fieldOfView = fov;
            ocean.position = new Vector3(eye.x, Stage.Sea, eye.z);
            // Reflect eye and target together. The basis stays right-side-up,
            // with a slightly wider FOV to cover refraction at the edges.
            eye.y = 2 * Stage.Sea - eye.y;
            look.y = -look.y;
            mirror.transform.SetPositionAndRotation(eye, Orientation(look));
            mirror.fieldOfView = Rad2Deg * 2 * Atan(1.165f * Tan(.5f * Deg2Rad * fov));
            var projection = GL.GetGPUProjectionMatrix(mirror.projectionMatrix, true);
            Shader.SetGlobalMatrix("_MirrorView", projection * mirror.worldToCameraMatrix);
            Shader.SetGlobalFloat("_ClockSeconds", seconds);
        }

        void CompleteCamera(ScriptableRenderContext _, Camera view)
        {
            if (view == main) rendered = true;
        }

        Action Bind<T>(T reflection, T scene) where T : class
        {
            // The support check also lets Unity initialise the active SRP
            // in players where the automatic render loop never runs.
            if (!RenderPipeline.SupportsRenderRequest(mirror, reflection) ||
                !RenderPipeline.SupportsRenderRequest(main, scene))
                return null;
            Debug.Log($"[Bay] Explicit URP capture  {typeof(T).Name}  mirror then main");
            return () =>
            {
                RenderPipeline.SubmitRenderRequest(mirror, reflection);
                RenderPipeline.SubmitRenderRequest(main, scene);
            };
        }

        Action BindCapture()
        {
            // A standard request runs the complete URP setup including the
            // per-frame globals. Neither of the two base cameras has overlays.
            if (Array.IndexOf(Environment.GetCommandLineArgs(), "-single-camera") < 0)
            {
                var stack = Bind(
                    new RenderPipeline.StandardRequest { destination = reflected },
                    new RenderPipeline.StandardRequest { destination = hdr });
                if (stack != null) return stack;
            }
            return Bind(
                new UniversalRenderPipeline.SingleCameraRequest { destination = reflected },
                new UniversalRenderPipeline.SingleCameraRequest { destination = hdr })
                ?? throw new InvalidOperationException("URP render requests are unavailable");
        }

        // Both draws and the resolve enter the graphics queue in that order.
        // ReadPixels synchronises the final target before PNG encoding. Only
        // the interactive window waits for a regular camera event.
        void Update()
        {
            if (stopped) return;
            try
            {
                if (stage.Capture)
                {
                    capturePair ??= BindCapture();
                    capturePair();
                }
                else
                {
                    if (!rendered)
                    {
                        if (Time.realtimeSinceStartupAsDouble - waiting > 90)
                            throw new TimeoutException("No completed preview frame");
                        return;
                    }
                    rendered = false;
                    waiting = Time.realtimeSinceStartupAsDouble;
                }
                if (warm > 0) { warm--; return; }
                Resolve();
                if (preview != null)
                {
                    preview.Poll(main, stage.take.frames[frame].time);
                    if (preview.Free) SetCamera(preview.Eye, preview.Direction, preview.Fov, preview.Seconds);
                    else if (preview.Paused)
                    {
                        int next = Clamp(frame + preview.Step, stage.first, stage.end - 1);
                        if (preview.Step != 0) Debug.Log($"[Bay] Frame  {stage.take.id}  {next}");
                        Move(next);
                    }
                    else Move(frame + 1 < stage.end ? frame + 1 : stage.first);
                }
                else if (frame + 1 < stage.end) Move(frame + 1);
                else
                {
                    stopped = true;
                    Debug.Log($"[Bay] Complete  {stage.take.id}  {stage.end - stage.first} frame(s)");
                    Application.Quit(0);
                }
            }
            catch (Exception e) { Abort(e); }
        }

        void Resolve()
        {
            var previous = RenderTexture.active;
            bool writes = GL.sRGBWrite;
            try
            {
                GL.sRGBWrite = false;
                Graphics.Blit(hdr, bright, colour, 0);
                Graphics.Blit(bright, medium, colour, 1);
                Graphics.Blit(medium, broad, colour, 1);
                Graphics.Blit(hdr, resolved, colour, 2);
                if (!stage.Capture) return;
                RenderTexture.active = resolved;
                pixels.ReadPixels(new Rect(0, 0, stage.width, stage.height), 0, 0, false);
                if (frame == stage.first) VerifyOutput();
                byte[] png = ImageConversion.EncodeToPNG(pixels);
                if (png == null || png.Length < 50) throw new IOException("Empty frame");
                string filename = Path.Combine(stage.output, frame.ToString("D5") + ".png");
                string pending = filename + ".part";
                File.WriteAllBytes(pending, png);
                if (File.Exists(filename)) File.Replace(pending, filename, null);
                else File.Move(pending, filename);
                if (frame == stage.first || frame % Stage.Fps == 0)
                    Debug.Log($"[Bay] Saved  {filename}");
            }
            finally
            {
                RenderTexture.active = previous;
                GL.sRGBWrite = writes;
            }
        }

        // A valid PNG header alone cannot distinguish an unrendered buffer
        // from a real view. Inspect the first readback of each job.
        void VerifyOutput()
        {
            int blank = 0, broken = 0;
            const int nx = 16, ny = 9;
            for (int i = 0; i < nx; i++)
            for (int j = 0; j < ny; j++)
            {
                Color c = pixels.GetPixel((2 * i + 1) * stage.width / (nx * 2),
                                          (2 * j + 1) * stage.height / (ny * 2));
                if (c.maxColorComponent < .009f) blank++;
                if (c.r > .89f && c.g < .07f && c.b > .89f) broken++;
            }
            if (blank == nx * ny || broken > nx * ny * .91f)
                throw new InvalidOperationException($"Invalid URP output  black={blank} magenta={broken}");
        }

        void Abort(Exception error)
        {
            stopped = true;
            Debug.LogException(error);
            if (!Application.isEditor) Application.Quit(1);
            else enabled = false;
        }

        void OnDestroy()
        {
            RenderPipelineManager.endCameraRendering -= CompleteCamera;
            cache.Dispose();
        }

        // Concentric rings stay dense near the camera. The wave phase is
        // evaluated in world metres in the vertex shader, never in ring UVs.
        static Mesh Waves()
        {
            const int around = 432;
            var rings = new List<float>();
            for (float r = .33f; r < 53; r += .33f) rings.Add(r);
            for (float r = 53; r < 245; r += 1.32f) rings.Add(r);
            for (float r = 245; r < 31000; r *= 1.074f) rings.Add(r);
            var p = new Vector3[1 + around * rings.Count];
            var indices = new List<int>(around * rings.Count * 6);
            void Tri(int a, int b, int c) { indices.Add(a); indices.Add(b); indices.Add(c); }
            for (int i = 0; i < rings.Count; i++)
            for (int j = 0; j < around; j++)
            {
                float phi = 2 * PI * j / around;
                int a = 1 + i * around + j;
                int b = 1 + i * around + (j + 1) % around;
                p[a] = rings[i] * new Vector3(Cos(phi), 0, Sin(phi));
                if (i == 0) Tri(0, b, a);
                else
                {
                    Tri(a - around, b - around, a);
                    Tri(a, b - around, b);
                }
            }
            var mesh = new Mesh { name = "Bay surface", indexFormat = IndexFormat.UInt32 };
            mesh.vertices = p;
            mesh.SetTriangles(indices, 0);
            mesh.bounds = new Bounds(Vector3.zero, new Vector3(63000, 2, 63000));
            mesh.UploadMeshData(true);
            return mesh;
        }
    }
}
