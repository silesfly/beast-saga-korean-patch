"""List the IL2CPP string-literal table of `global-metadata.dat`.

The category labels of the 무학 list are not in the FairyGUI string tables, so
the first place to look is the metadata string-literal table: every literal the
game code compares or prints is there, one entry per (length, data offset).

Usage:
  python tools/metadata_strings.py --metadata global-metadata.dat --find 마음 \
      [--find 편법 --json out.json]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

SANITY = 0xFAB11BAF
# Unity 2021+ header: the first six fields are stable across v27..v31.
HEADER = struct.Struct("<I i I I I I")


class MetadataError(RuntimeError):
    pass


def read_header(data: bytes) -> dict:
    if len(data) < HEADER.size:
        raise MetadataError("file is shorter than the metadata header")
    sanity, version, lit_off, lit_count, data_off, data_count = HEADER.unpack_from(data, 0)
    if sanity != SANITY:
        raise MetadataError(f"bad sanity {sanity:#x}")
    if not (0 < lit_count <= len(data) and 0 < data_count <= len(data)):
        raise MetadataError(f"string literal table does not fit the file: "
                            f"{lit_off}/{lit_count} {data_off}/{data_count}")
    if lit_off + lit_count > len(data) or data_off + data_count > len(data):
        raise MetadataError("string literal table runs past the end of the file")
    return {"version": version, "offset": lit_off, "count": lit_count,
            "data_offset": data_off, "data_count": data_count}


def literals(data: bytes, header: dict) -> list[tuple[int, int, bytes]]:
    """(entry position, data position, raw bytes) for every string literal."""
    out = []
    start, size = header["offset"], header["count"]
    for i in range(size // 8):
        length, index = struct.unpack_from("<II", data, start + 8 * i)
        pos = header["data_offset"] + index
        if pos + length > len(data):
            raise MetadataError(f"literal {i} reads past the end ({pos}+{length})")
        out.append((start + 8 * i, pos, data[pos:pos + length]))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--metadata", type=Path, required=True)
    ap.add_argument("--find", action="append", default=[], help="substring to look for")
    ap.add_argument("--exact", action="store_true", help="print only exact matches")
    ap.add_argument("--json", type=Path)
    ap.add_argument("--limit", type=int, default=40, help="max hits to print per query")
    args = ap.parse_args(argv)

    data = args.metadata.read_bytes()
    header = read_header(data)
    entries = literals(data, header)
    print(json.dumps({"version": header["version"], "literals": len(entries),
                      "size": len(data)}, ensure_ascii=False))
    hits_all = {}
    for needle in args.find:
        raw = needle.encode("utf-8")
        hits = [{"entry": pos, "data": dpos, "text": chunk.decode("utf-8", "replace")}
                for pos, dpos, chunk in entries
                if (chunk == raw if args.exact else raw in chunk)]
        hits_all[needle] = hits
        print(f"== {needle!r}: {len(hits)} literal entries")
        for hit in hits[:args.limit]:
            print(f"   entry {hit['entry']} data {hit['data']} text {hit['text']!r}")
    if args.json:
        args.json.write_text(json.dumps(hits_all, ensure_ascii=False, indent=1) + "\n",
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
