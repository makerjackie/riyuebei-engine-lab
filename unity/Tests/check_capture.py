"""Verify BayLab PNG structure and optional exact pixel repeatability, stdlib only."""
import argparse
import hashlib
from pathlib import Path
import struct
import zlib


def pixels(path: Path, size=(1280, 720)):
    if path.with_suffix(".png.part").exists():
        raise ValueError("capture remains unfinished")
    payload = path.read_bytes()
    if payload[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("bad signature")
    cursor = 8
    data = bytearray()
    header = None
    while cursor + 12 <= len(payload):
        count, tag = struct.unpack_from(">I4s", payload, cursor)
        cursor += 8
        block = payload[cursor:cursor + count]
        cursor += count
        if cursor + 4 > len(payload):
            raise ValueError(f"invalid chunk length for {tag!r}")
        checksum = struct.unpack_from(">I", payload, cursor)[0]
        cursor += 4
        if zlib.crc32(block, zlib.crc32(tag)) != checksum:
            raise ValueError(f"bad checksum for {tag!r}")
        if tag == b"IHDR" and header is None and len(block) == 13:
            header = struct.unpack(">IIBBBBB", block)
            if header != (*size, 8, 2, 0, 0, 0):
                raise ValueError(f"expected {size[0]}x{size[1]} RGB8 non-interlaced, got {header!r}")
        elif header is None:
            raise ValueError("missing IHDR")
        elif tag == b"IDAT":
            data.extend(block)
        elif tag == b"IEND":
            if count or cursor != len(payload):
                raise ValueError("invalid PNG terminator")
            break
    else:
        raise ValueError("truncated PNG")
    # Hash the filtered rows rather than the compressed stream: this ignores
    # chunk boundaries, compression level, time stamps and text metadata.
    decoder = zlib.decompressobj()
    stride = 1 + 3 * size[0]
    expected = stride * size[1]
    raw = decoder.decompress(data, expected + 1)
    if not decoder.eof or decoder.unused_data or len(raw) != expected or max(raw[::stride]) > 4:
        raise ValueError("invalid scanlines")
    return hashlib.sha256(raw).digest()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--first", type=int, default=0)
    cli.add_argument("--end", type=int, required=True, help="exclusive frame index")
    cli.add_argument("--height", type=int, choices=(720, 1080), default=720)
    cli.add_argument("--compare", type=Path, help="same frames, same Unity player and GPU")
    args = cli.parse_args()
    if not 0 <= args.first < args.end:
        cli.error("expected 0 <= first < end")
    size = args.height * 16 // 9, args.height
    for i in range(args.first, args.end):
        try:
            name = f"{i:05d}.png"
            digest = pixels(args.folder / name, size)
            if args.compare and digest != pixels(args.compare / name, size):
                raise ValueError("non-identical repeated scanlines")
        except (OSError, ValueError, zlib.error) as exc:
            cli.error(f"{name}: {exc}")
    count = args.end - args.first
    print(f"OK  {count} RGB8 frames  [{args.first},{args.end})" +
          ("  identical repeated scanlines" if args.compare else ""))


if __name__ == "__main__":
    main()
