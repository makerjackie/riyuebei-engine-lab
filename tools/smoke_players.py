# SPDX-License-Identifier: MIT
"""Render bay/150 from the extracted player samples. Requires Python 3.10+ and Pillow.

Win64, noninteractive session, with Node.js, Chrome and three/node_modules/playwright-core:
  python tools/smoke_players.py --players artifacts/players --out artifacts/smoke

To compare later without launching anything, on any platform:
  python tools/smoke_players.py --captured artifacts/smoke --reference renders/roll --out artifacts/diff

Both image roots use <engine>/bay/00150.png. With --reference, exact decoded RGB
agreement is checked by default. --max-mae accepts an explicit mean error in 8-bit
channel units instead. Compression, metadata and alpha are ignored in this metric.
"""

import argparse
import ctypes
from functools import partial
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess as sp
import sys
from threading import Thread
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
ENGINES = ("three", "unity", "godot")
PNG = "00150.png"

# Only the harness loads playwright-core. Browser modules and data all come
# from the extracted web root. Two warmups, then the same draw as render.mjs.
WEB = r"""
const {chromium} = require('playwright-core');
const {writeFileSync} = require('node:fs');
const [origin, output] = process.argv.slice(1);
(async () => {
  const chrome = process.env.CHROME_PATH ? {executablePath: process.env.CHROME_PATH} : {channel:'chrome'};
  const browser = await chromium.launch({...chrome, headless:true, args:[
    '--enable-gpu', '--disable-software-rasterizer', '--force-color-profile=srgb',
    '--use-angle=vulkan', '--enable-features=Vulkan'
  ]});
  try {
    const page = await browser.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1});
    await page.route('**/*', r => new URL(r.request().url()).origin === origin ? r.continue() : r.abort());
    page.on('pageerror', e => console.error(e.message));
    page.on('console', m => { if(m.type()==='error') console.error(m.text()); });
    await page.goto(origin+'/?capture=1&shot=bay&samples=4&shadow=4096&exposure=1',
                    {waitUntil:'domcontentloaded', timeout:120000});
    const {info, png} = await page.evaluate(async () => {
      const lab = await window.labReady;
      if (!lab?.info?.capture || !/Vulkan/i.test(lab.info.adapter)) throw Error('Expected GPU Vulkan capture');
      for(let i=0;i<3;i++) lab.render(150);
      return {info:lab.info, png:document.querySelector('#view').toDataURL('image/png')};
    });
    if(!png.startsWith('data:image/png;base64,')) throw Error('No canvas PNG');
    writeFileSync(output, Buffer.from(png.split(',')[1],'base64'), {flag:'wx'});
    console.log('THREE_DONE '+JSON.stringify(info));
  } finally {
    await browser.close();
  }
})().catch(e => { console.error(e); process.exitCode = 1; });
"""


def require_background():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise RuntimeError("Capture requires 64-bit Windows.")
    # Refuse an interactive window station even if the shell has redirected stdout.
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.GetProcessWindowStation.restype = ctypes.c_void_p
    station = ctypes.c_void_p(user.GetProcessWindowStation())
    flags = (ctypes.c_uint32 * 3)()  # USEROBJECTFLAGS, dwFlags is the third field
    if not station.value or not user.GetUserObjectInformationW(station, 1, flags, ctypes.sizeof(flags), None):
        raise ctypes.WinError(ctypes.get_last_error())
    if flags[2] & 1:  # WSF_VISIBLE
        raise RuntimeError("Use a noninteractive Windows SSH session. Desktop capture is disabled.")


# The helper waits until it belongs to our private job. All engine and browser
# descendants inherit that job, so timeout cleanup never uses a process name.
LAUNCH = """
import subprocess as sp, sys
if sys.stdin.buffer.read(1) != b'1':
    sys.exit(2)
hidden = sp.STARTUPINFO()
hidden.dwFlags = sp.STARTF_USESHOWWINDOW
hidden.wShowWindow = sp.SW_HIDE
sys.exit(sp.call(sys.argv[1:], stdin=sp.DEVNULL, startupinfo=hidden,
                 creationflags=sp.CREATE_NO_WINDOW | sp.BELOW_NORMAL_PRIORITY_CLASS))
"""


def run(command, cwd, logfile, timeout):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job = ctypes.c_void_p(kernel.CreateJobObjectW(None, None))
    if not job.value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        with (
            logfile.open("xb") as log,
            sp.Popen(
                [sys.executable, "-B", "-c", LAUNCH, *command],
                cwd=cwd,
                stdin=sp.PIPE,
                stdout=log,
                stderr=sp.STDOUT,
                creationflags=sp.CREATE_NO_WINDOW | sp.BELOW_NORMAL_PRIORITY_CLASS,
            ) as proc,
        ):
            try:
                if not kernel.AssignProcessToJobObject(job, ctypes.c_void_p(int(proc._handle))):
                    raise ctypes.WinError(ctypes.get_last_error())
                proc.stdin.write(b"1")
                proc.stdin.close()
                code = proc.wait(timeout=timeout)
                if code:
                    raise RuntimeError(f"Process exited with code {code}. See {logfile.name}")
            except sp.TimeoutExpired:
                raise RuntimeError(f"Capture timed out after {timeout}s") from None
            finally:
                kernel.TerminateJobObject(job, 1)
                if proc.poll() is None:
                    proc.kill()
    finally:
        kernel.CloseHandle(job)


class StaticFiles(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def guess_type(self, path):
        return "text/javascript" if path.endswith(".js") else super().guess_type(path)


def capture(engine, package, dest, timeout):
    stage = package / "stage"
    log = dest / "console.log"
    if engine == "three":
        handler = partial(StaticFiles, directory=str(package))
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = Thread(target=server.serve_forever, args=(0.1,), daemon=True)
            thread.start()
            try:
                origin = f"http://127.0.0.1:{server.server_port}"
                run(
                    ["node", "--input-type=commonjs", "-e", WEB, "--", origin, dest / PNG],
                    ROOT / "three",
                    log,
                    timeout,
                )
            finally:
                server.shutdown()
                thread.join()
        marker = "THREE_DONE "
    elif engine == "unity":
        playerlog = dest / "unity.log"
        run(
            [
                package / "unity/Build/BayLab.exe",
                "-batchmode",
                "-force-d3d11",
                "-job-worker-count",
                "2",
                "-stage",
                stage,
                "-shot",
                "bay",
                "-first",
                "150",
                "-end",
                "151",
                "-scale",
                "2",
                "-ev",
                "0",
                "-out",
                dest,
                "-logFile",
                playerlog,
            ],
            package,
            log,
            timeout,
        )
        log, marker = playerlog, "[Bay] Complete"
    else:
        playerlog = dest / "godot.log"
        run(
            [
                package / "Godot.exe",
                "--path",
                package / "godot",
                "--log-file",
                playerlog,
                "--rendering-method",
                "forward_plus",
                "--rendering-driver",
                "vulkan",
                "--audio-driver",
                "Dummy",
                "--disable-vsync",
                "--fixed-fps",
                "30",
                "--quit-after",
                "281",
                "--",
                "--stage",
                stage,
                "--shot",
                "bay",
                "--first",
                "150",
                "--end",
                "151",
                "--warmup",
                "18",
                "--out",
                dest,
            ],
            package,
            log,
            timeout,
        )
        if playerlog.is_file():
            log = playerlog
        marker = "GODOT_JOB_END: bay 1 frames"
    if marker not in log.read_text(encoding="utf-8", errors="replace"):
        raise RuntimeError(f"No completion marker in {log.name}")
    if list(dest.glob("*.png")) != [dest / PNG]:
        raise ValueError("Expected exactly one frame with its original index")


def pixels(path):
    from PIL import Image

    with Image.open(path) as image:
        if image.format != "PNG" or image.size != (1280, 720) or image.mode not in ("RGB", "RGBA"):
            raise ValueError("Expected 1280x720 RGB or RGBA PNG")
        image.verify()
    with Image.open(path) as image:
        rgb = image.convert("RGB")
    sample = rgb.resize((320, 180), Image.Resampling.BOX)
    gray = sample.convert("L")
    low, high = gray.getextrema()
    if high - low < 8 or not 4 < sum(i * n for i, n in enumerate(gray.histogram())) / (320 * 180) < 251:
        raise ValueError("Flat or extreme exposure")
    colours = sample.get_flattened_data() if hasattr(sample, "get_flattened_data") else sample.getdata()
    if sum(r >= 190 and g <= 70 and b >= 190 for r, g, b in colours) >= 288:
        raise ValueError("Shader error color")
    return rgb


def compare(image, reference):
    from PIL import ImageChops

    delta = ImageChops.difference(image, reference)
    r, g, b = delta.split()
    maximum = ImageChops.lighter(ImageChops.lighter(r, g), b)
    count = image.width * image.height
    hist = delta.histogram()
    levels = [sum(hist[i::256]) for i in range(256)]
    total = sum(i * n for i, n in enumerate(levels))
    cumulative = 0
    for p95, n in enumerate(levels):
        cumulative += n
        if cumulative >= count * 3 * 0.95:
            break
    return {
        "mae": total / (count * 3),
        "p95": p95,
        "max": maximum.getextrema()[1],
        "differentPixels": count - maximum.histogram()[0],
        "identical": total == 0,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--players", type=Path, help="extraction root from player_samples.py")
    source.add_argument("--captured", type=Path, help="existing smoke frames, no launches")
    p.add_argument("--out", type=Path, required=True, help="fresh output directory")
    p.add_argument("--engine", action="append", choices=ENGINES, help="repeatable, default all three")
    p.add_argument("--reference", type=Path, help="root of original engine/shot/frame.png trees")
    p.add_argument("--max-mae", type=float, default=0.0)
    p.add_argument("--timeout", type=int, default=180, help="seconds per engine")
    args = p.parse_args()
    if not 0 <= args.max_mae <= 255 or args.timeout <= 0:
        p.error("Invalid threshold or timeout")
    if args.players:
        require_background()
    elif not args.reference:
        p.error("--captured requires --reference")
    out = args.out.resolve()
    out.mkdir(exist_ok=False, parents=True)
    report = {
        "shot": "bay",
        "frame": 150,
        "size": [1280, 720],
        "mode": "capture" if args.players else "compare only",
        "results": {},
    }
    for engine in dict.fromkeys(args.engine or ENGINES):
        row = {"status": "failed"}
        report["results"][engine] = row
        try:
            if args.players:
                folder = out / engine / "bay"
                folder.mkdir(parents=True)
                start = perf_counter()
                capture(engine, args.players.resolve() / engine, folder, args.timeout)
                row["processSeconds"] = round(perf_counter() - start, 3)
            else:
                folder = args.captured / engine / "bay"
            image = pixels(folder / PNG)
            row.update(status="ok", rgbSha256=hashlib.sha256(image.tobytes()).hexdigest())
            if args.reference:
                original = pixels(args.reference / engine / "bay" / PNG)
                row["comparison"] = compare(image, original)
                row["maxAcceptedMae"] = args.max_mae
                if row["comparison"]["mae"] > args.max_mae:
                    row["status"] = "mismatch"
        except (OSError, ValueError, RuntimeError, SyntaxError) as error:
            row.update(status="failed", error=str(error))
        print(engine, json.dumps(row), flush=True)
        (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return int(any(row["status"] != "ok" for row in report["results"].values()))


if __name__ == "__main__":
    sys.exit(main())
