using System;
using System.Globalization;
using System.IO;
using UnityEngine;

namespace BayLab
{
    // Wire layout is shared across engines. Keep the original field names.
#pragma warning disable CS0649
    [Serializable] internal sealed class SceneFile
    {
        public int version;
        public string data;
        public Piece[] meshes;
    }

    [Serializable] internal sealed class Piece
    {
        public int id, fx, vertices, indices;
        public long offset;
        public string label, tint, map;
        public float metal, rough, opacity, cutoff;
        public bool cast, two, repeat;
        public float[] emission;
    }

    [Serializable] internal sealed class TakeList
    {
        public int version, width, height, fps;
        public Take[] shots;
    }

    [Serializable] internal sealed class Take
    {
        public string id, sky;
        public float skyGain, night, fog;
        public float[] sun, sunColor, haze;
        public Frame[] frames;
    }

    [Serializable] internal sealed class Frame
    {
        public float[] eye, target;
        public float vfov, time;
    }
#pragma warning restore CS0649

    internal sealed class Stage
    {
        public readonly string root, output;
        public readonly SceneFile scene;
        public readonly Take take;
        public readonly int first, end, scale;
        public readonly float gain;
        public const int Fps = 30;
        public readonly int width, height;
        public const float Sea = -2.35f;
        public bool Capture => output != null;

        public string Asset(string name)
        {
            if (string.IsNullOrWhiteSpace(name) || Path.IsPathRooted(name))
                throw new InvalidDataException("Expected a relative stage path");
            string path = Path.GetFullPath(Path.Combine(root, name));
            if (!path.StartsWith(root, StringComparison.Ordinal))
                throw new InvalidDataException("Asset is outside the stage");
            return path;
        }

        static string Option(string[] args, string key, string otherwise)
        {
            int index = Array.IndexOf(args, "-" + key);
            if (index < 0) return otherwise;
            if (index + 1 == args.Length)
                throw new ArgumentException("Expected a value for -" + key);
            return args[index + 1];
        }

        public Stage(string[] args)
        {
            string source = Option(args, "stage", Path.Combine(Application.dataPath, Application.isEditor ? "../.." : "../../..", "stage"));
            root = Path.GetFullPath(source).TrimEnd(Path.DirectorySeparatorChar, Path.AltDirectorySeparatorChar)
                + Path.DirectorySeparatorChar;
            string folder = Option(args, "out", null);
            if (folder != null) output = Path.GetFullPath(folder);
            else if (Application.isBatchMode)
                throw new ArgumentException("Batch capture requires -out <directory>");

            scene = JsonUtility.FromJson<SceneFile>(File.ReadAllText(Asset("scene.json")));
            var list = JsonUtility.FromJson<TakeList>(File.ReadAllText(Asset("shots.json")));
            if (scene?.version != 1 || list?.version != 1 || list.width != 1280 ||
                list.height != 720 || list.fps != Fps || scene.meshes == null || list.shots == null ||
                list.shots.Length == 0)
                throw new InvalidDataException("Expected the v1 stage and 1280 x 720 at 30 fps");
            string id = Option(args, "shot", list.shots[0].id);
            take = Array.Find(list.shots, shot => shot.id == id);
            if (take?.frames == null || take.frames.Length == 0)
                throw new InvalidDataException("Unknown or empty shot  " + id);
            int Number(string key, int otherwise) => int.Parse(
                Option(args, key, otherwise.ToString(CultureInfo.InvariantCulture)), CultureInfo.InvariantCulture);
            // The shared shot contract stays at 720p. Only capture buffers can opt into FHD.
            height = Number("height", list.height);
            if (height != list.height && (!Capture || height != 1080))
                throw new ArgumentException("Expected -height 720 or 1080 with -out");
            width = list.width * height / list.height;
            first = Number("first", 0);
            end = Number("end", take.frames.Length);
            scale = Number("scale", Capture ? 2 : 1);
            if (first < 0 || end <= first || end > take.frames.Length || scale < 1 || scale > 3)
                throw new ArgumentOutOfRangeException(nameof(args),
                    $"Use 0 <= first < end <= {take.frames.Length}, scale 1 to 3");
            float ev = float.Parse(Option(args, "ev", "0"), CultureInfo.InvariantCulture);
            if (!(ev >= -8 && ev <= 8)) throw new ArgumentOutOfRangeException("ev");
            gain = Mathf.Pow(2, ev);
            if (Capture) Directory.CreateDirectory(output);
        }

        public static Vector3 Vector(float[] v)
        {
            if (v == null || v.Length != 3) throw new InvalidDataException("Expected a triple");
            return new Vector3(v[0], v[1], v[2]);
        }

        public static Vector3 World(float[] p)
        {
            var v = Vector(p);
            v.z = -v.z;
            return v;
        }
    }
}
