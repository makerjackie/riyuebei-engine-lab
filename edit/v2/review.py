"""Build a local motion manifest. Do not put a private screening in the public site."""

import argparse
import json
from pathlib import Path

here = Path(__file__).parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("manifest", type=Path)
parser.add_argument("folder", type=Path)
parser.add_argument("--film", action="store_true", help="include local film, artwork and copy")
args = parser.parse_args()
data = json.loads(args.manifest.read_text("utf8"))
out = args.folder / "data.json"
if args.manifest.resolve() == out.resolve():
    parser.error("Use a separate screening folder")
paths = []
data.pop("ocean", None)
for shot in data["shots"]:
    for key in ("base", "native"):
        item = shot[key]
        item["video"] = str(Path(item["image"]).with_suffix(".mp4").as_posix())
        paths.extend((item["image"], item["video"]))
if args.film:
    data.update(json.loads((here / "press.json").read_text("utf8")), film="film.mp4")
    timeline = json.loads((here / "cut.json").read_text("utf8"))
    data["filmFrames"] = timeline["end"]
    chapters = {
        0: "四屏",
        1: "远景",
        3: "UE5 换海",
        4: "海面",
        5: "建筑",
        7: "配对",
        9: "夜景",
        10: "搭建",
        11: "试玩包",
        12: "网页首载",
        13: "工具",
        14: "片尾",
    }
    data["chapters"] = [{"frame": timeline["cuts"][i]["at"], "name": label} for i, label in chapters.items()]
    paths.extend([data["film"], *(c["src"] for c in data["covers"])])
    if (args.folder / "zh.vtt").is_file():
        data["captions"] = "zh.vtt"
    if (args.folder / "ocean.mp4").is_file():
        data["ocean"] = "ocean.mp4"
        paths.append(data["ocean"])
for name in paths:
    path = args.folder / name
    if not path.is_file() or not path.stat().st_size:
        parser.error(f"Missing {name}")
out.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
