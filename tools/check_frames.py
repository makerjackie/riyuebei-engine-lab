# SPDX-License-Identifier: MIT
"""Read-only audit of numbered 720p or 1080p PNGs. Requires NumPy and OpenCV 4 or 5.

python tools/check_frames.py frames --list jobs.json --report audit.json --align
jobs.json: [{"engine":"godot","shot":"bay","first":0,"end":120}]

Input and output intervals are [first, end). Temporal issues mark the second
frame in a pair. Status 1 means errors (also reviews with --strict), 2 bad
arguments or report I/O. The audit never modifies source PNGs.

Errors: missing/unreadable/broken files, wrong dimensions or depth, 99.8%
near black/white, 0.5% shader magenta, identical successive decoded frames.
Reviews: 3+ almost still transitions, abrupt in-shot changes, translations
over 4 px. Alignment does not estimate rotation, zoom, or depth. "unknown"
means no reliable translation and does not count as a successful match.
"""
import argparse
from collections import Counter, defaultdict, deque
from itertools import combinations
import json
import math
import os
from pathlib import Path
import re
from statistics import median
import struct
import tempfile

# Respect the capture process running on the same machine.
for _key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS",
             "BLIS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "OPENCV_FOR_THREADS_NUM"):
    os.environ[_key] = "1"

import cv2 as cv
import numpy as np

cv.setNumThreads(1)
if cv.getNumThreads() > 1:  # Some GCD builds use a processor count for 1.
    cv.setNumThreads(0)
if hasattr(cv, "ocl"):
    cv.ocl.setUseOpenCL(False)

SIZE = (1280, 720)
ENGINES = ("godot", "three", "unity", "unreal")


def intervals(jobs, flat=False):
    """Join adjacent chunks from a rerender so seams get checked exactly once."""
    if not isinstance(jobs, list) or not jobs:
        raise ValueError("expected a nonempty array of jobs")
    grouped = defaultdict(list)
    for i, j in enumerate(jobs):
        if not isinstance(j, dict):
            raise ValueError(f"job {i}: expected an object")
        engine, shot = j.get("engine"), j.get("shot")
        first, end = j.get("first"), j.get("end")
        if engine not in ENGINES or not isinstance(shot, str) or not re.fullmatch(
                r"[A-Za-z0-9][A-Za-z0-9_-]*", shot):
            raise ValueError(f"job {i}: invalid engine or shot")
        if type(first) is not int or type(end) is not int or not 0 <= first < end:
            raise ValueError(f"job {i}: expected integers 0 <= first < end")
        grouped[engine, shot].append((first, end))
    if flat and len({e for e, _ in grouped}) != 1:
        raise ValueError("--flat requires a single engine")
    for key, ranges in grouped.items():
        merged = []
        for a, b in sorted(ranges):
            if merged and a <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
            else:
                merged.append((a, b))
        grouped[key] = merged
    return grouped


def read_frame(folder, i):
    """Use Python file I/O for Unicode paths on Windows, check IHDR before decode."""
    try:
        data = (folder / f"{i:05d}.png").read_bytes()
    except FileNotFoundError:
        return None, "missing"
    except OSError:
        return None, "unreadable"
    if not (len(data) >= 45 and data.startswith(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR")
            and data.endswith(b"\0\0\0\0IEND\xaeB\x60\x82")):
        return None, "corrupt"
    w, h, depth = struct.unpack_from(">IIB", data, 16)
    if (w, h) != SIZE:
        return None, "size"
    if depth != 8:
        return None, "bit_depth"
    try:
        # BGR ignores alpha, which is not a deliverable channel in the film.
        img = cv.imdecode(np.frombuffer(data, np.uint8),
                          cv.IMREAD_COLOR | cv.IMREAD_IGNORE_ORIENTATION)
    except cv.error:
        return None, "corrupt"
    if img is None or img.shape != (h, w, 3):
        return None, "corrupt"
    return img, None


def fraction(img, lo, hi):
    return cv.countNonZero(cv.inRange(img, lo, hi)) / (img.shape[0] * img.shape[1])


def defect(small):
    # 0.2% tolerance for isolated hot pixels or noise. Genuine dusk still
    # contains bright architectural details. Magenta requires both saturated
    # red and blue, covering at least ~4,600 native pixels (shader fallback).
    if fraction(small, (0, 0, 0), (4, 4, 4)) >= .998:
        return "black"
    if fraction(small, (251, 251, 251), (255, 255, 255)) >= .998:
        return "white"
    if fraction(small, (190, 0, 190), (255, 70, 255)) >= .005:
        return "magenta"
    return None


def scan(folder, first, end):
    """One frame pair in memory. Keep only run summaries and recent deltas."""
    issues, history = [], deque(maxlen=12)
    previous = thumb = None
    still = decoded = 0

    def mark(kind, i, start=None, **metrics):
        if issues and issues[-1]["kind"] == kind and issues[-1]["end"] == i and not metrics:
            issues[-1]["end"] = i + 1
            return
        severity = "review" if kind in ("near_freeze", "jump") else "error"
        issues.append(dict(kind=kind, severity=severity, first=i if start is None else start,
                           end=i + 1, **metrics))

    for i in range(first, end):
        img, error = read_frame(folder, i)
        if img is not None:
            decoded += 1
            tiny = cv.resize(img, (SIZE[0] // 4, SIZE[1] // 4), interpolation=cv.INTER_AREA)
            error = defect(tiny)
        if error:
            mark(error, i)
            previous = thumb = None
            history.clear()
            still = 0
            continue
        if previous is not None:
            mad = cv.norm(tiny, thumb, cv.NORM_L1) / tiny.size
            # Exact decoded RGB equality, independent of PNG metadata and compression.
            if mad == 0 and cv.norm(img, previous, cv.NORM_INF) == 0:
                mark("duplicate", i)
                still = 0
            elif mad < .11 and fraction(cv.absdiff(tiny, thumb), (0, 0, 0), (3, 3, 3)) >= .999:
                # Three almost identical deltas (100 ms at 30 fps) get a review.
                still += 1
                if still >= 3:
                    mark("near_freeze", i, i - still + 1)
            else:
                still = 0
                # In-shot cut or >6x recent motion. Require a broad change to
                # exclude local lights and specular sparkle on the water.
                if mad >= 22 or (mad >= 7 and len(history) >= 4 and mad >= 6 * median(history)):
                    changed = 1 - fraction(cv.absdiff(tiny, thumb), (0, 0, 0), (20, 20, 20))
                    if changed >= .08:
                        mark("jump", i, mean_delta=round(mad, 2), changed=round(changed, 4))
            history.append(mad)
        previous, thumb = img, tiny
    return decoded, issues


def edge_map(img):
    """High-pass gradient magnitudes ignore contrast polarity and smooth skies."""
    gray = cv.cvtColor(img, cv.COLOR_BGR2GRAY)
    gray = cv.resize(gray, (SIZE[0] // 2, SIZE[1] // 2), interpolation=cv.INTER_AREA)
    gray = cv.GaussianBlur(gray, (5, 5), .85)
    magnitude = cv.magnitude(cv.Sobel(gray, cv.CV_32F, 1, 0), cv.Sobel(gray, cv.CV_32F, 0, 1))
    edges = cv.sqrt(magnitude)
    return edges - cv.GaussianBlur(edges, (0, 0), 3)


def alignment(a, b):
    """Estimate B minus A in original pixels, positive right and down.

    Require consensus across the image, so one cloud, wave, or moving boat
    cannot assert a camera error. A weak result is explicitly inconclusive.
    """
    h, w = a.shape
    votes = []
    for x, y, tw, th in [(0, 0, w, h)] + [
            (x, y, w * 3 // 5, h * 3 // 5)
            for x in (0, w * 2 // 5) for y in (0, h * 2 // 5)]:
        win = cv.createHanningWindow((tw, th), cv.CV_32F)
        left = a[y:y + th, x:x + tw] * win
        right = b[y:y + th, x:x + tw] * win
        if min(cv.norm(left), cv.norm(right)) < .12 * math.sqrt(tw * th):
            continue
        (dx, dy), score = cv.phaseCorrelate(left, right)
        if score >= .14 and math.isfinite(dx + dy):
            votes.append((dx * 2, dy * 2, score))
    best = []
    for x, y, _ in votes:
        cluster = [v for v in votes if math.hypot(v[0] - x, v[1] - y) <= 3]
        if len(cluster) > len(best):
            best = cluster
    if len(best) < 2 or len(best) * 2 <= len(votes):
        return dict(status="unknown", votes=len(best))
    dx, dy = (median(v[k] for v in best) for k in (0, 1))
    shift = math.hypot(dx, dy)
    # Two edge-map pixels absorb antialiasing and engine-specific shading.
    return dict(status="review" if shift > 4 else "ok", votes=len(best),
                dx_px=round(dx, 2), dy_px=round(dy, 2), shift_px=round(shift, 2))


def compare(root, groups):
    """Re-read only first, middle and last common samples per pair and interval."""
    for (a, shot), (b, other) in combinations(sorted(groups), 2):
        if shot != other:
            continue
        # Sweep the two sorted range lists once, even for sparse frame jobs.
        left, right = groups[a, shot], groups[b, shot]
        ia = ib = 0
        while ia < len(left) and ib < len(right):
            lo, hi = left[ia]
            start, stop = right[ib]
            ia += hi <= stop
            ib += stop <= hi
            first, end = max(lo, start), min(hi, stop)
            if first >= end:
                continue
            for i in sorted({first, (first + end) // 2, end - 1}):
                img_a, err_a = read_frame(root / a / shot, i)
                img_b, err_b = read_frame(root / b / shot, i)
                if err_a or err_b:
                    result = dict(status="unknown", reason=err_a or err_b)
                else:
                    result = alignment(edge_map(img_a), edge_map(img_b))
                yield dict(shot=shot, frame=i, reference=a, target=b, **result)


def audit(root, jobs, flat=False, align=False):
    groups = intervals(jobs, flat)
    issues, requested, decoded = [], 0, 0
    for (engine, shot), ranges in sorted(groups.items()):
        folder = (root if flat else root / engine) / shot
        for first, end in ranges:
            requested += end - first
            n, findings = scan(folder, first, end)
            decoded += n
            issues.extend(dict(engine=engine, shot=shot, **x) for x in findings)
    pairs = list(compare(root, groups)) if align else []
    counts = Counter()
    for x in issues:
        counts[x["kind"]] += x["end"] - x["first"]
    errors = sum(x["end"] - x["first"] for x in issues if x["severity"] == "error")
    matches = Counter(x["status"] for x in pairs)
    reviews = sum(counts.values()) - errors + matches["review"]
    return dict(status="error" if errors else "review" if reviews else "ok",
                requested=requested, decoded=decoded, size=SIZE, errors=errors,
                reviews=reviews, counts=counts, issues=issues, alignment_counts=matches, alignment=pairs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path, help="framesRoot/<engine>/<shot>/00000.png")
    parser.add_argument("--list", required=True, type=Path, dest="jobs", help="JSON array of jobs")
    parser.add_argument("--report", required=True, type=Path, help="output .json path")
    parser.add_argument("--flat", action="store_true", help="single engine: omit <engine>/")
    parser.add_argument("--align", action="store_true", help="estimate cross-engine offsets on shared shots")
    parser.add_argument("--height", type=int, choices=(720, 1080))
    parser.add_argument("--strict", action="store_true", help="also fail on review flags")
    args = parser.parse_args(argv)
    global SIZE
    previous = SIZE
    if args.height:
        SIZE = (args.height * 16 // 9, args.height)
    out = args.report
    try:
        if out.suffix.lower() != ".json" or (out.exists() and args.jobs.samefile(out)):
            raise ValueError("report must be a separate .json file")
        jobs = json.loads(args.jobs.read_text(encoding="utf-8-sig"))
        report = audit(args.root, jobs, args.flat, args.align)
        out.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            tmp.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            os.replace(tmp, out)
        finally:
            tmp.unlink(missing_ok=True)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    finally:
        SIZE = previous
    checks = f", alignment {dict(report['alignment_counts'])}" if args.align else ""
    print(f"{report['status']}: {report['decoded']}/{report['requested']} decoded, "
          f"{report['errors']} errors, {report['reviews']} reviews{checks} -> {out}")
    return int(bool(report["errors"] or (args.strict and report["reviews"])))


if __name__ == "__main__":
    raise SystemExit(main())
