"""Audit every XML display row against the FairyGUI package default it renders.

The game draws the *package* string table.  `TranslationHelper` only rewrites
that table when a `languageXX` XML value matches an element key, so an XML fix
whose package default still holds the old text never reaches the screen.

For each `xml:` row of the display-leaks TSV this script resolves the same
element key inside the packed `Xxx_fui` TextAssets and sorts the row into one of

  correct    the package default already equals the row's Korean value
  stale      the package default holds other text (Chinese, or an older
             translation) and the game therefore renders that text
  missing    no package element carries the key, so the XML is the only source
  no_value   the element exists but reads no string index (NULL/EMPTY), so the
             package cannot carry a value for it

The three stores of the same string:
  - the `languageEN/CH/CHT` XML tables in the same TextAsset, which
    `TranslationHelper` reads per element key;
  - the FairyGUI package string table (`_fui` TextAssets), which is what the
    runtime actually draws, and is only replaced when the XML lookup succeeds;
  - so an XML-only fix leaves the package default rendering until the package
    string is rewritten (`patch_assets.py` rows of kind `pkg:<package>`).

`--tsv` writes the stale rows already in the patch data-table format (one row
per element: `pkg:<package>` / resources.assets / package pathID / key /
current package value / Korean) and `--md` keeps the human summary; `--json`
keeps the machine-readable form.  Rows that cannot be patched are listed with a
reason instead of being dropped.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fgui_pkg as F
from patch_assets import load_rows


def load_packages(directory: Path) -> dict[str, dict]:
    """TextAssets dumped as `<pathID>_<m_Name>.bin` (see tools/dump_ta).

    Each entry keeps the TextAsset pathID, because a package row in the data
    table must name the object `patch_assets.py` rewrites.
    """
    out = {}
    for path in sorted(glob.glob(str(directory / "*.bin"))):
        stem = os.path.basename(path)[:-4]
        pid, _, name = stem.partition("_")
        data = Path(path).read_bytes()
        if data[:4] != b"FGUI":
            continue
        pkg = F.Package(data)
        out[name] = {"path_id": int(pid) if pid.isdigit() else None, "name": name, "pkg": pkg}
    return out


def load_packages_assets(path: Path) -> dict[str, dict]:
    """Every FairyGUI package held by one serialized `resources.assets` file."""
    from merge_update import load_sf
    from patch_assets import text_asset_bytes

    _, sf = load_sf(path)
    out = {}
    for pid, obj in sorted(sf.objects.items()):
        if obj.type.name != "TextAsset":
            continue
        try:
            name = obj.read_typetree().get("m_Name") or ""
        except (KeyError, AttributeError):
            continue
        try:
            data = text_asset_bytes(obj)
        except (KeyError, AttributeError):
            continue
        if data[:4] != b"FGUI":
            continue
        try:
            pkg = F.Package(data)
        except (F.PkgError, IndexError, ValueError):
            continue
        # The TextAsset is named `<package>_fui`; the package header keeps the
        # short name.  Rows carry the TextAsset name because that is the object
        # `patch_assets.py` looks up by pathID and name.
        out[name] = {"path_id": pid, "name": name, "package_name": pkg.name, "pkg": pkg}
    return out


def index_slots(packages):
    idx = {}
    for name, entry in packages.items():
        pkg = entry["pkg"]
        for slot in pkg.slots:
            key = F.key_of(pkg, slot)
            if key:
                idx.setdefault(key, []).append((name, entry, slot))
    return idx


def reference_counts(pkg: F.Package) -> dict[int, int]:
    """How many slots of this package read each string index."""
    counts: dict[int, int] = {}
    for slot in pkg.slots:
        if slot["index"] is not None:
            counts[slot["index"]] = counts.get(slot["index"], 0) + 1
    return counts


def audit(rows, packages, base_packages=None) -> dict:
    """Sort every row into correct / stale / missing against the package defaults.

    The package string table is what the game draws; a stale default means the
    screen keeps showing it no matter what the language XML says.
    """
    idx = index_slots(packages)
    baseline = index_slots(base_packages) if base_packages else {}
    shares: dict[tuple[str, int], int] = {}
    result = {"correct": [], "stale": [], "missing": [], "no_value": []}
    for r in rows:
        hits = idx.get(r["key"])
        if not hits:
            result["missing"].append({**r})
            continue
        name, entry, slot = hits[0]
        pkg = entry["pkg"]
        value = pkg.slot_value(slot)
        if slot["index"] is not None:
            key = (name, slot["index"])
            if key not in shares:
                shares[key] = reference_counts(pkg).get(slot["index"], 0)
            share = shares[key]
        else:
            share = 0
        entry = {**r, "package": name, "package_path_id": entry["path_id"],
                 "element": f"{slot['item']}/{slot['element']}",
                 "field": slot["field"], "value": value, "shares": share,
                 "duplicate_slots": len(hits)}
        if base_packages and r["key"] in baseline:
            _, bhit, bslot = baseline[r["key"]][0]
            entry["clean_value"] = bhit["pkg"].slot_value(bslot)
        if value == r["korean"]:
            result["correct"].append(entry)
        elif value is None:
            result["no_value"].append(entry)   # the element has no string index
        else:
            entry["chinese"] = bool(_cjk(value))
            result["stale"].append(entry)
    return result


def _cjk(text: str) -> bool:
    return any("\u3400" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff" for c in text)


def write_lists(result: dict, tsv_path: Path, md_path: Path) -> None:
    """Write the package-string rows in the data-table format, plus a summary."""
    from patch_assets import escape

    stale = result["stale"]
    uniq: dict[str, dict] = {}
    for row in stale:
        uniq.setdefault(row["key"], row)
    with tsv_path.open("w", encoding="utf-8", newline="") as fh:
        fh.write("# package-string rows: the game renders `source`, the screen must show `korean`\n")
        fh.write("# each row rewrites the FairyGUI package string table, not the language XML\n")
        fh.write("kind\tasset\tpath_id\tkey\tsource\tkorean\n")
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        for row in sorted(uniq.values(), key=lambda r: (r["package"], r["key"])):
            w.writerow([f"pkg:{row['package']}", "resources.assets", row["package_path_id"],
                        row["key"], escape(row["value"]), escape(row["korean"])])
    missing = {}
    for row in result["missing"]:
        missing.setdefault(row["key"], row)
    no_value = {}
    for row in result["no_value"]:
        no_value.setdefault(row["key"], row)
    correct = {row["key"] for row in result["correct"]}
    with md_path.open("w", encoding="utf-8") as fh:
        fh.write("# FairyGUI package default vs language XML (v1.16-20261128)\n\n")
        fh.write(f"Rows audited: {len(result['correct']) + len(result['stale']) + len(result['missing']) + len(result['no_value'])}\n\n")
        fh.write("| group | rows | unique keys |\n|---|---|---|\n")
        fh.write(f"| correct (package already Korean) | {len(result['correct'])} | {len(correct)} |\n")
        fh.write(f"| stale (package still old/Chinese) | {len(stale)} | {len(uniq)} |\n")
        fh.write(f"| missing (XML only) | {len(result['missing'])} | {len(missing)} |\n")
        fh.write(f"| present but valueless (no string index) | {len(result['no_value'])} | {len(no_value)} |\n\n")
        fh.write("## stale package defaults (the game renders `current`)\n\n")
        fh.write("| package | element | key | current | target | Chinese | shared slots |\n")
        fh.write("|---|---|---|---|---|---|---|\n")
        for row in sorted(uniq.values(), key=lambda r: (r["package"], r["element"])):
            fh.write(f"| {row['package']} | {row['element']} | {row['key']} | "
                     f"{row['value']} | {row['korean']} | {row.get('chinese')} | {row['shares']} |\n")
        fh.write("\n## XML-only keys\n\n")
        for row in sorted(missing.values(), key=lambda r: r["key"]):
            fh.write(f"- {row['key']} ({row['kind']})\n")
        fh.write("\n## present but valueless\n\n")
        for row in sorted(no_value.values(), key=lambda r: r["key"]):
            fh.write(f"- {row['key']} ({row['package']} {row['element']})\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--packages", type=Path, help="directory of <pathID>_<name>.bin dumps")
    ap.add_argument("--assets", type=Path, help="resources.assets holding the packages")
    ap.add_argument("--clean-packages", type=Path)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--tsv", type=Path)
    ap.add_argument("--md", type=Path)
    args = ap.parse_args(argv)
    rows = [r for r in load_rows(args.data) if r["kind"].startswith("xml:")]
    if args.assets:
        packages = load_packages_assets(args.assets)
    elif args.packages:
        packages = load_packages(args.packages)
    else:
        ap.error("one of --assets or --packages is required")
    clean = load_packages(args.clean_packages) if args.clean_packages else None
    result = audit(rows, packages, clean)
    summary = {k: len(v) for k, v in result.items()}
    summary["unique"] = {k: len({r["key"] for r in v}) for k, v in result.items()}
    summary["rows"] = len(rows)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if args.tsv or args.md:
        write_lists(result, args.tsv or Path("stale.tsv"), args.md or Path("stale.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
