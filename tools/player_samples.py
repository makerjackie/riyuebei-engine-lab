"""Measure three complete, local player ZIPs. Python 3.10+, no network or launches.

Run after tools/prepare.py, npm ci in three/ and the Windows Unity build:
  python tools/player_samples.py --out artifacts/players --godot PATH_TO_WIN64_EXE

Use a fresh destination. Each ZIP and its verified extraction are retained there.
The Godot sample includes the standard editor runtime, not an export template.
Launch checks are separate from extraction and file verification. See the README
inside each archive. UE has its own cooking and packaging step in unreal/Package.ps1.
"""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter
from zipfile import ZIP_DEFLATED, ZipFile

import prepare


ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "three": "Three.js r188 static web bundle, browser and HTTP server excluded",
    "unity": "Unity 6000.3.30f1 Win64 Mono player",
    "godot": "Godot 4.8 standard Win64 editor binary and runnable project",
}
NOTICE = """
珠海日月贝四引擎实验 · MakerJackie
https://github.com/makerjackie/riyuebei-engine-lab
项目原创程序许可见 LICENSE，场景来源和各自许可见 stage/ATTRIBUTION.md。
引擎和第三方组件保留各自的许可。本包供本地试玩和体积测量。
"""


def three_files():
    base = ROOT / "three"
    vendor = base / "node_modules/three"
    if json.loads((vendor / "package.json").read_text(encoding="utf-8"))["version"] != "0.188.0":
        raise ValueError("Expected Three.js r188. Run npm ci in three/.")
    # Mirror the browser-facing routes in three/server.mjs, without its Node CLI.
    files = {
        "index.html": base / "index.html",
        "screen.css": base / "screen.css",
        "engine/three.module.js": vendor / "build/three.module.js",
        "engine/three.core.js": vendor / "build/three.core.js",
        "engine/HDRLoader.js": vendor / "examples/jsm/loaders/HDRLoader.js",
        "engine/LICENSE": vendor / "LICENSE",
    }
    for name in (
        "app",
        "contract",
        "fixtures",
        "irradiance",
        "post",
        "preview",
        "reflections",
        "renderer",
        "sky",
        "spectrum",
        "stage",
        "surfaces",
        "visibility",
        "water",
    ):
        files[f"src/{name}.js"] = base / f"src/{name}.js"
    files["README.txt"] = (
        """Three.js r188 · WebGL 2
把解压目录作为静态站点根目录。可在这里运行
python -m http.server 8084 --bind 127.0.0.1
再用支持 WebGL 2 的浏览器打开 http://127.0.0.1:8084/。按 Ctrl+C 停止服务。
空格播放或暂停，拖动转向，WASD 飞行，R 归位。包内不含浏览器和 HTTP 服务程序。
Three.js 许可见 engine/LICENSE。
"""
        + NOTICE
    ).encode()
    return files


def unity_files():
    build = ROOT / "unity/Build"
    files = {}
    for name in ("BayLab.exe", "UnityPlayer.dll", "UnityCrashHandler64.exe"):
        files["unity/Build/" + name] = build / name
    # Keep the runtime configuration, including Mono's settings.map. Do not ship
    # the sibling Burst debug folder, PDBs, logs or compiler intermediates.
    for directory in ("BayLab_Data", "MonoBleedingEdge", "D3D12"):
        for path in (build / directory).rglob("*"):
            relative = path.relative_to(build)
            if any(p.startswith(".") or "donotship" in p.lower() for p in relative.parts):
                continue
            if path.is_file() and path.suffix.lower() not in {".pdb", ".mdb", ".log", ".tmp"}:
                files["unity/Build/" + relative.as_posix()] = path
    for name in (
        "BayLab_Data/level0",
        "BayLab_Data/Managed/Assembly-CSharp.dll",
        "MonoBleedingEdge/EmbedRuntime/mono-2.0-bdwgc.dll",
    ):
        if "unity/Build/" + name not in files:
            raise ValueError(f"Missing Unity runtime file: {name}")
    files["Play.cmd"] = (
        b'@echo off\r\n"%~dp0unity\\Build\\BayLab.exe" -force-d3d11 -stage "%~dp0stage" -shot bay\r\n'
    )
    files["README.txt"] = (
        """Unity 6000.3.30f1 · Windows x64 · Direct3D 11
运行 Play.cmd。空格播放或暂停，右键转向，WASD 移动，R 归位，Esc 退出。
Unity Player 适用 Unity 条款，见 https://unity.com/legal 。
"""
        + NOTICE
    ).encode()
    return files


def godot_files(exe):
    if exe.name.lower() != "godot_v4.8-stable_win64.exe":
        raise ValueError("Supply Godot_v4.8-stable_win64.exe, not the console launcher.")
    files = {"Godot.exe": exe}
    for name in (
        "project.godot",
        "lab.tscn",
        "main.gd",
        "job.gd",
        "bay.gd",
        "stage.gd",
        "lighting.gd",
        "sea.gdshader",
        "sky.gdshader",
        "surface.gdshader",
    ):
        files["godot/" + name] = ROOT / "godot" / name
    files["Play.cmd"] = (
        b'@echo off\r\n"%~dp0Godot.exe" --path "%~dp0godot" '
        b"--rendering-method forward_plus --rendering-driver vulkan "
        b'-- --stage "%~dp0stage" --shot bay\r\n'
    )
    files["README.txt"] = (
        """Godot 4.8-stable · Windows x64 · Vulkan
运行 Play.cmd。空格播放或暂停，右键转向，WASD 移动，Home 归位，Esc 退出。
本试玩包包含标准版编辑器二进制和可直接运行的工程。未使用专用导出模板。
Godot Engine · MIT · https://godotengine.org/license/
Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md).
Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.
https://github.com/godotengine/godot/blob/4.8-stable/AUTHORS.md
https://github.com/godotengine/godot/blob/4.8-stable/COPYRIGHT.txt
"""
        + NOTICE
    ).encode()
    return files


def measure(out, engine, files):
    zip_path = out / f"{engine}.zip"
    dest = out / engine
    expected = {}
    for name, source in files.items():
        if isinstance(source, bytes):
            expected[name] = hashlib.sha256(source).hexdigest()
        else:
            if not source.is_file() or source.is_symlink() or source.stat().st_size == 0:
                raise ValueError(f"Missing, linked or empty player file: {name}")
            expected[name] = prepare.file_sha(source)

    start = perf_counter()
    with ZipFile(zip_path, "x", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        for name, source in sorted(files.items()):
            # open(name, 'w') uses a fixed ZIP timestamp and the archive's level.
            with archive.open(name, "w") as member:
                if isinstance(source, bytes):
                    member.write(source)
                else:
                    with source.open("rb") as src:
                        for chunk in iter(lambda: src.read(1 << 20), b""):
                            member.write(chunk)
    zipped = perf_counter()
    with ZipFile(zip_path) as archive:
        archive.extractall(dest)  # Includes ZIP CRC checks, with a warm filesystem cache.
    extracted = perf_counter()
    actual = {p.relative_to(dest).as_posix(): prepare.file_sha(p) for p in dest.rglob("*") if p.is_file()}
    if actual != expected:
        raise ValueError(f"{engine} extraction differs from the original inputs")
    verified = perf_counter()
    return {
        "target": TARGETS[engine],
        "playerFiles": len(actual),
        "playerBytes": sum((dest / name).stat().st_size for name in actual),
        "zipBytes": zip_path.stat().st_size,
        "sha256": prepare.file_sha(zip_path),
        "zipSeconds": round(zipped - start, 3),
        "extractSeconds": round(extracted - zipped, 3),
        "verifySeconds": round(verified - extracted, 3),
        "verifiedFiles": len(actual),
        "smoke": "unverified",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new output directory")
    parser.add_argument("--godot", type=Path, required=True, help="standard Windows x64 executable")
    args = parser.parse_args()
    lock = json.loads((ROOT / "stage.lock.json").read_text(encoding="utf-8"))
    stage = ROOT / "stage"
    prepare.install(stage, lock, check=True)
    common = {"stage/" + name: stage / name for name in [*lock["files"], "shots.json"]}
    common["LICENSE"] = ROOT / "LICENSE"
    samples = {"three": three_files(), "unity": unity_files(), "godot": godot_files(args.godot)}
    args.out.mkdir(parents=True, exist_ok=False)
    report = {
        "compression": "ZIP DEFLATE level 6",
        "stage": lock["version"],
        "shotsSha256": prepare.file_sha(stage / "shots.json"),
        "timing": "one warm-cache extraction including CRC, then separate SHA-256 verification",
    }
    for engine, files in samples.items():
        report[engine] = measure(args.out, engine, common | files)
        print(engine, json.dumps(report[engine]), flush=True)
        (args.out / "measurement.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
