# SPDX-License-Identifier: MIT
"""Measure this project's Shipping ZIP and optional UnrealPak -ListContainer CSV.

The inner compressed chunk sizes describe the UCAS file before outer ZIP.
Only aggregate sizes are reported. No player or engine assets are exported.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
from zipfile import ZipFile


def category(filename):
    if filename.endswith("PearlLab-Windows.ucas"):
        return "primaryContainer"
    if filename.endswith("PearlLab-Win64-Shipping.exe"):
        return "shippingExe"
    if filename.lower().endswith(".dll"):
        return "libraries"
    return "other"


def group(chunk):
    name = chunk["Filename"].replace(chr(92), "/")
    if "/NNEDenoiser/" in name:
        return "nneDenoiser"
    if "/Water/Content/" in name:
        return "waterPlugin"
    if "/PearlLab/Content/Generated/" in name:
        if "/SM_" in name:
            return "geometry"
        if "/T_" in name:
            return "textures"
        return "otherGenerated"
    if chunk["ChunkType"] == "ShaderCode":
        return "shaderCode"
    return "other"


def inventory(archive, listing):
    outer = Counter()
    with ZipFile(archive) as files:
        for entry in files.infolist():
            outer[category(entry.filename)] += entry.compress_size
        container = files.getinfo("PearlLab/Content/Paks/PearlLab-Windows.ucas").file_size
    total = archive.stat().st_size
    outer["other"] += total - sum(outer.values())
    report = dict(zipBytes=total, zipBreakdown=outer, primaryContainerBytes=container)
    if listing:
        sizes = Counter(nneDenoiser=0, waterPlugin=0)
        with listing.open(encoding="utf-8-sig", newline="") as f:
            for chunk in csv.DictReader(f, skipinitialspace=True):
                sizes[group(chunk)] += int(chunk["CompressedSize"])
        gap = container - sum(sizes.values())
        if gap < 0 or gap > container * 0.05:
            raise ValueError("Check that the listing belongs to this release and its primary container")
        sizes["paddingAndUnlisted"] = gap
        report.update(containerBreakdown=sizes)
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("--listing", type=Path)
    args = cli.parse_args()
    print(json.dumps(inventory(args.archive, args.listing), indent=2))
