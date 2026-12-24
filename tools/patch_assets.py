"""Apply reviewed display-string fixes to Beast Saga v1.16 assets, and verify them.

The data table (`translations/display-leaks-*.tsv`) holds every edit as
(asset, pathID, field, current source, Korean).  Nothing is written unless the
value currently in the asset is exactly the recorded source; mismatched rows are
skipped and listed in the report instead of guessed at.

Row kinds:
  xml:<languageEN|languageCH|languageCHT>   a FairyGUI <string> value of a
        resources.assets TextAsset, edited through the TextAsset type tree so the
        XML text stays byte-consistent apart from the value text
  text-font     m_Font PPtr (int fileID + SInt64 pathID at offset 88) of the HUD
        Text object 9418
  meta-anchor   an IL2CPP string-literal run inside global-metadata.dat.  The
        row source/korean are byte anchors of identical UTF-8 length; every
        occurrence of the anchor is rewritten, so a literal that the metadata
        blob stores several times stays consistent.  Only the bytes that differ
        between source and korean change, and the file keeps its size (the
        metadata length table is left untouched).

Data-set internal names (BookContentDataSet m_Name and friends) are never
written: items reference those objects by PPtr and by name, so renaming them
costs readability nothing and breaks lookups.  `check` enforces that twice: the
per-object rule already fails any change outside the table, and -- with
--script-source -- it additionally resolves the class and reports how many of the
BookContentDataSet objects are still byte-identical (192/192 on v1.16).

`apply` writes only the objects named by the data table; it proves that by
comparing a SHA-256 digest of every object before and after and by reloading the
written file.  `check` re-verifies the result independently: the object set and
per-object digests, XML well-formedness of every patched table, remaining Chinese,
font PPtr, placeholder signatures.  Values are spliced as UTF-8 text without XML
entity conversion: no Korean value in the current table contains a raw & or <.

Usage:
  python tools/patch_assets.py apply --base-dir <new_patched> --out-dir <out> \
      --data translations/display-leaks-v1.16-20261128.tsv [--report r.json] \
      [--script-source <dir holding globalgamemanagers.assets + globalgamemanagers>]
  python tools/patch_assets.py check --base-dir <new_patched> --out-dir <out> \
      --data translations/display-leaks-v1.16-20261128.tsv [--script-source ...]
"""
from __future__ import annotations

import argparse
import csv
import gc
import json
import os
import re
import struct
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

ASSET_RES = "resources.assets"
ASSET_SHARED = "sharedassets0.assets"
ASSET_META = "global-metadata.dat"
ASSETS = (ASSET_RES, ASSET_SHARED)
META_KIND = "meta-anchor"
PKG_KIND = "pkg:"
# Review exceptions kept out of the package fixes.  Every disputed key of the
# r2 record was resolved by following the package text in r3, so the only
# remaining exceptions are rows that cannot be made equal to it.
PACKAGE_EXCEPTIONS: dict[str, str] = {}
# The cheat panel's CH and EN rows describe the previous list entry (CH[K] is the
# Korean meant for K-1, e.g. -9 지도 이동 sits on -10), so the package rows follow
# the CHT wording. The shifted rows stay in the XML tables, which would otherwise
# read as a conflict, so each key is reported with its reason instead of blocking.
CHEAT_SHIFTED = (
    "dbfd7hw3eg2t3-n1_eg2t", "dbfd7hw3eg2t3-n1_eg2t-0", "dbfd7hw3eg2t3-n1_eg2t-1",
    "dbfd7hw3eg2t3-n1_eg2t-2", "dbfd7hw3eg2t3-n1_eg2t-3", "dbfd7hw3eg2t3-n1_eg2t-4",
    "dbfd7hw3eg2t3-n1_eg2t-5", "dbfd7hw3eg2t3-n1_eg2t-6", "dbfd7hw3eg2t3-n1_eg2t-7",
    "dbfd7hw3eg2t3-n1_eg2t-8", "dbfd7hw3eg2t3-n1_eg2t-9", "dbfd7hw3eg2t3-n1_eg2t-10",
    "dbfd7hw3eg2t3-n1_eg2t-11", "dbfd7hw3eg2t3-n1_eg2t-12", "dbfd7hw3eg2t3-n1_eg2t-13",
    "dbfd7hw3eg2t3-n1_eg2t-14", "dbfd7hw3eg2t3-n3_eg2t-prompt", "dbfd7hw3eg2t3-n4_eg2t-prompt",
    "dbfd7hw3eg2t3-n5_vbln", "dbfd7hw3eg2t4-n2_eg2t", "dbfd7hw3eg2t6-n3_eg2t",
    "dbfd7hw3mzli2-n1_mzli", "dbfd7hw3p9tj1-n3_p9tj",
    "dbfd7hw3p9tj1-n5_9una", "dbfd7hw3p9tj1-n13_lc8m", "dbfd7hw3p9tj1-n14_brbl",
)
PACKAGE_EXCEPTIONS.update({k: "CH/EN row translation sits one entry off; CHT wording applied"
                           for k in CHEAT_SHIFTED})
XML_FILES = ("languageEN", "languageCH", "languageCHT")
XML_FIELD = "xml:"
XML_ENTRY = re.compile(r'<string name="([^"]*)"([^>]*)>(.*?)</string>', re.S)
FONT_OFFSET = 88       # m_Font PPtr of the HUD Text MonoBehaviour
CJK = re.compile("[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
# Scanned separately so a bracket tag cannot swallow the tokens it wraps:
# "[color=#{t1=ffffff}]" yields the tag "[color]" *and* the token "{t1=…}".
TAG = re.compile(r"\[([A-Za-z]+)=")
TEXT_TOKEN = re.compile(r"\{t(\d+)=[^{}]*\}")
NUMBER_TOKEN = re.compile(r"\{(\d+)\}")
VAR_TOKEN = re.compile(r"\$\{([^{}]*)\}")
DATASET_CLASS = "BookContentDataSet"


class PatchError(RuntimeError):
    pass


def token_signature(value: str) -> tuple:
    """Ordered placeholder/tag keys plus newline count (inner defaults ignored).

    Keys are "tN" for {tN=…}, "N" for {N}, "${name}" for ${name} and "[tag]"
    for [tag=…], in source order.  Tokens are found on their own so tokens nested
    inside a bracket (the colour index in "[color=#{t1=ffffff}]") are still
    counted.
    """
    found = [(m.start(), "t" + m.group(1)) for m in TEXT_TOKEN.finditer(value)]
    found += [(m.start(), m.group(1)) for m in NUMBER_TOKEN.finditer(value)]
    found += [(m.start(), "${" + m.group(1) + "}") for m in VAR_TOKEN.finditer(value)]
    found += [(m.start(), "[" + m.group(1) + "]") for m in TAG.finditer(value)]
    return ([key for _, key in sorted(found)], value.count("\n"))


def row_validation(r: dict, out_value: str | None,
                   base_values: set[str] | None = None) -> str | None:
    """Failure reason for one applied row, or None when it matches the table.

    `base_values` is the set of values the base table's slots rendered for the
    row's key (None for tables checked only at the output); it must equal the
    recorded source.  The output must equal the Korean text and keep the
    source placeholder/tag keys and newline count.
    """
    if base_values is not None and base_values != {r["source"]}:
        return "source mismatch"
    if out_value != r["korean"]:
        return "value not applied"
    if token_signature(out_value) != token_signature(r["source"]):
        return "placeholder mismatch"
    return None


def added_string_count(base_pkg, out_pkg) -> int:
    """New string-table entries a rewrite appended (reused targets add none)."""
    return len(out_pkg.strings) - len(base_pkg.strings)


def unescape(text: str) -> str:
    out, i = [], 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            out.append({"n": "\n", "t": "\t", "\\": "\\"}.get(text[i + 1], "\\" + text[i + 1]))
            i += 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


def escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")


def load_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as fh:
        lines = [ln for ln in fh if not ln.startswith("#")]
    rows = []
    for row in csv.DictReader(lines, delimiter="\t"):
        r = {"kind": row["kind"], "asset": row["asset"], "path_id": int(row["path_id"]),
             "key": row["key"], "source": unescape(row["source"]),
             "korean": unescape(row["korean"])}
        if r["kind"] == META_KIND:
            if r["asset"] != ASSET_META:
                raise PatchError(f"{META_KIND} row must name {ASSET_META}: {r['asset']}")
            if len(r["source"].encode("utf-8")) != len(r["korean"].encode("utf-8")):
                raise PatchError(f"{META_KIND} row changes the anchor length: {r['key']}")
            rows.append(r)
            continue
        if r["kind"].startswith(PKG_KIND):
            if not r["kind"][len(PKG_KIND):]:
                raise PatchError(f"package row without a package name: {r['key']}")
            if r["asset"] != ASSET_RES:
                raise PatchError(f"{PKG_KIND} row must name {ASSET_RES}: {r['asset']}")
            rows.append(r)
            continue
        if r["kind"].startswith(XML_FIELD):
            if r["kind"][len(XML_FIELD):] not in XML_FILES:
                raise PatchError(f"unknown XML table in row: {r['kind']}")
        elif r["kind"] != "text-font":
            raise PatchError(f"unknown row kind: {r['kind']}")
        if r["asset"] not in ASSETS:
            raise PatchError(f"unknown asset in row: {r['asset']}")
        rows.append(r)
    return rows


def extra_files(script_source: str | None) -> list[Path]:
    """Serialized files needed to resolve MonoBehaviour class names.

    `script_source` is an os.pathsep separated list of directories; each file is
    taken from the first directory that holds it (the game build in the repo and
    the extracted game folder usually live in different places).
    """
    if not script_source:
        return []
    dirs = [Path(d) for d in script_source.split(os.pathsep) if d]
    files = []
    for name in ("globalgamemanagers.assets", "globalgamemanagers"):
        for d in dirs:
            if (d / name).exists():
                files.append(d / name)
                break
        else:
            raise PatchError(f"{name} not found in {script_source}")
    return files


def class_of(env, path_id: int, asset: str) -> str:
    for o in env.objects:
        if o.assets_file.name == asset and o.path_id == path_id:
            return o.parse_monobehaviour_head().m_Script.deref_parse_as_object().m_ClassName
    raise PatchError(f"{asset}:{path_id}: object not found for class check")


def xml_entries(text: str) -> list[dict]:
    return [{"name": m.group(1), "attrs": m.group(2), "value": m.group(3),
             "span": m.span(3)} for m in XML_ENTRY.finditer(text)]


def rewrite_xml(text: str, entries: list[dict], edits: dict[int, str]) -> str:
    out = text
    for idx in sorted(edits, key=lambda i: entries[i]["span"][0], reverse=True):
        start, end = entries[idx]["span"]
        out = out[:start] + edits[idx] + out[end:]
    return out


def text_asset_text(obj) -> str:
    tree = obj.read_typetree()
    script = tree["m_Script"]
    return script.decode("utf-8") if isinstance(script, bytes) else script


def footprint_problems(name: str, base: dict[int, str], out: dict[int, str],
                       targets: set[int]) -> tuple[list[str], dict]:
    """Compare object sets and per-object digests; returns failure lines and criteria.

    The object set is compared in both directions, so an object added to or dropped
    from the serialized file is reported even though it has no counterpart to diff.
    """
    added, removed = object_set_diff(base, out)
    problems = []
    if added or removed:
        problems.append(f"{name}: object set changed (+{len(added)} -{len(removed)}): "
                        f"added {added[:5]} removed {removed[:5]}")
    changed = sorted(pid for pid in out if pid in base and out[pid] != base[pid])
    unexpected = sorted(set(changed) - targets)
    unmoved = sorted(targets - set(changed))
    if unexpected:
        problems.append(f"{name}: {len(unexpected)} objects changed that are no target: {unexpected[:5]}")
    if unmoved:
        problems.append(f"{name}: {len(unmoved)} target objects unchanged: {unmoved[:5]}")
    if len(changed) != len(targets):
        problems.append(f"{name}: {len(changed)} objects changed, table names {len(targets)}")
    criteria = {
        "objects": {"total": len(out), "changed": len(changed), "changed_path_ids": changed},
        "object_set": {"base": len(base), "output": len(out), "added": added, "removed": removed},
    }
    return problems, criteria


def diff_spans(base: bytes, out: bytes) -> list[tuple[int, int]]:
    """Contiguous regions where two equally sized byte strings differ."""
    if len(base) != len(out):
        raise PatchError(f"byte length changed: {len(base)} -> {len(out)}")
    spans, start = [], None
    for i, (a, b) in enumerate(zip(base, out)):
        if a == b:
            if start is not None:
                spans.append((start, i - start))
                start = None
        elif start is None:
            start = i
    if start is not None:
        spans.append((start, len(base) - start))
    return spans


def anchor_offsets(source: str, korean: str) -> list[tuple[int, int]]:
    """Byte regions inside one anchor that the row actually rewrites."""
    a, b = source.encode("utf-8"), korean.encode("utf-8")
    if len(a) != len(b):
        raise PatchError(f"anchor length changed: {source!r} -> {korean!r}")
    return diff_spans(a, b)


def find_offsets(data: bytes, needle: bytes) -> list[int]:
    seen, start = [], 0
    while True:
        hit = data.find(needle, start)
        if hit < 0:
            return seen
        seen.append(hit)
        start = hit + 1


def replace_anchors(data: bytes, rows: list[dict]) -> tuple[bytes, dict, list[dict]]:
    """Rewrite every occurrence of each anchor; returns bytes, counts, skipped rows."""
    applied, skipped = {}, []
    for r in rows:
        source = r["source"].encode("utf-8")
        hits = find_offsets(data, source)
        if not hits:
            skipped.append({**r, "reason": "anchor not found"})
            continue
        data = data.replace(source, r["korean"].encode("utf-8"))
        applied[r["key"]] = len(hits)
    return data, applied, skipped


def anchor_span_problems(base: bytes, out: bytes, rows: list[dict]) -> list[str]:
    """Prove that exactly the recorded anchor middles changed and nothing else."""
    problems = []
    expected: list[tuple[int, int]] = []
    for r in rows:
        source = r["source"].encode("utf-8")
        hits = find_offsets(base, source)
        if not hits:
            problems.append(f"{r['key']}: anchor not found in the base file")
            continue
        if len(find_offsets(out, r["korean"].encode("utf-8"))) != len(hits):
            problems.append(f"{r['key']}: replacement count differs from the anchor count")
        for hit in hits:
            expected.extend((hit + off, size) for off, size in anchor_offsets(r["source"], r["korean"]))
    actual = diff_spans(base, out)
    if sorted(actual) != sorted(expected):
        problems.append(f"unexpected byte changes: {len(actual)} spans vs {len(expected)} expected")
    return problems


def process_metadata(base_path: Path, out_path: Path, rows: list[dict]) -> dict:
    """Copy global-metadata.dat with only the recorded anchor middles rewritten."""
    from merge_update import sha

    base = base_path.read_bytes()
    data, applied, skipped = replace_anchors(base, rows)
    problems = anchor_span_problems(base, data, rows)
    if problems:
        raise PatchError(f"{ASSET_META}: {'; '.join(problems)}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data)
    written = out_path.read_bytes()
    if sha(written) != sha(data) or len(written) != len(base):
        raise PatchError(f"{ASSET_META}: written file does not match the patched bytes")
    problems = anchor_span_problems(base, written, rows)
    if problems:
        raise PatchError(f"{ASSET_META}: {'; '.join(problems)}")
    return {"base_sha256": sha(base), "output_sha256": sha(data), "output_size": len(data),
            "objects": 1, "objects_changed": sum(applied.values()), "edited": [],
            "applied": {META_KIND: sum(applied.values())}, "skipped": skipped,
            "anchors": applied}


def unity_load(*paths):
    """UnityPy is imported here so the pure comparisons stay testable without it."""
    import UnityPy

    return UnityPy.load(*[str(p) for p in paths])


def object_digests(sf) -> dict[int, str]:
    from merge_update import sha  # same digest definition as the merge tools

    return {pid: sha(o.get_raw_data()) for pid, o in sf.objects.items()}


def object_set_diff(base: dict[int, str], out: dict[int, str]) -> tuple[list[int], list[int]]:
    """Objects added to / removed from the serialized file (ids only, no payload)."""
    return sorted(set(out) - set(base)), sorted(set(base) - set(out))


def xml_well_formed(text: str) -> bool:
    """True when the patched table still parses as one XML document."""
    if any("\ud800" <= c <= "\udfff" for c in text):
        # UnityPy hands back lone surrogates for bytes that are not valid UTF-8,
        # and expat cannot re-encode them; neutralise them for the structure check.
        text = text.encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    try:
        ET.fromstring(text)
    except ET.ParseError:
        return False
    return True


def apply_xml(sf, rows: list[dict], skipped: list, applied: dict, edited: set) -> None:
    by_pid: dict[int, list[dict]] = {}
    for r in rows:
        by_pid.setdefault(r["path_id"], []).append(r)
    for pid, group in sorted(by_pid.items()):
        obj = sf.objects.get(pid)
        if obj is None:
            skipped += [{**r, "reason": "object missing"} for r in group]
            continue
        if obj.type.name != "TextAsset":
            raise PatchError(f"{pid}: expected TextAsset, found {obj.type.name}")
        tree = obj.read_typetree()
        if tree["m_Name"] != group[0]["kind"][len(XML_FIELD):]:
            raise PatchError(f"{pid}: unexpected TextAsset {tree['m_Name']!r}")
        raw_script = tree["m_Script"]
        text = raw_script.decode("utf-8") if isinstance(raw_script, bytes) else raw_script
        entries = xml_entries(text)
        by_name = {}
        for i, e in enumerate(entries):
            if e["name"] in by_name:
                raise PatchError(f"{pid}: duplicate <string> name {e['name']}")
            by_name[e["name"]] = i
        edits = {}
        for r in group:
            idx = by_name.get(r["key"])
            if idx is None:
                skipped.append({**r, "reason": "entry not found"})
                continue
            current = entries[idx]["value"]
            if current != r["source"]:
                skipped.append({**r, "reason": "source mismatch", "current": current})
                continue
            if current == r["korean"]:
                continue  # already at the recorded target: no rewrite, not a skip
            if token_signature(current) != token_signature(r["korean"]):
                skipped.append({**r, "reason": "placeholder signature mismatch"})
                continue
            edits[idx] = r["korean"]
        if not edits:
            continue
        new_text = rewrite_xml(text, entries, edits)
        tree["m_Script"] = new_text.encode("utf-8", "surrogateescape") if isinstance(raw_script, bytes) else new_text
        obj.set_raw_data(obj.save_typetree(tree))
        applied[r["kind"]] = applied.get(r["kind"], 0) + len(edits)
        edited.add(pid)


def package_name(row: dict) -> str:
    return row["kind"][len(PKG_KIND):]


def text_asset_bytes(obj) -> bytes:
    """`m_Script` of a TextAsset as bytes (the typetree decodes it to str)."""
    tree = obj.read_typetree()
    script = tree["m_Script"]
    # UnityPy decodes UTF-8 with surrogateescape, so re-encoding the decoded
    # string round-trips only when the same error handler is used.
    return script if isinstance(script, bytes) else script.encode("utf-8", "surrogateescape")


def text_asset_name(obj) -> str:
    """The TextAsset name (`<package>_fui` for FairyGUI packages)."""
    return obj.read_typetree().get("m_Name") or ""


def apply_pkg(sf, rows: list[dict], skipped: list, applied: dict, edited: set) -> None:
    """Rewrite FairyGUI package string tables (the text the game actually draws)."""
    import fgui_pkg

    by_pid: dict[int, list[dict]] = {}
    for r in rows:
        by_pid.setdefault(r["path_id"], []).append(r)
    for pid, group in sorted(by_pid.items()):
        obj = sf.objects.get(pid)
        if obj is None:
            skipped += [{**r, "reason": "object missing"} for r in group]
            continue
        if obj.type.name != "TextAsset":
            raise PatchError(f"{pid}: expected TextAsset, found {obj.type.name}")
        tree = obj.read_typetree()
        names = {package_name(r) for r in group}
        if tree["m_Name"] not in names:
            raise PatchError(f"{pid}: unexpected TextAsset {tree['m_Name']!r}, rows name {sorted(names)}")
        base = text_asset_bytes(obj)
        try:
            fgui_pkg.Package(base)
        except fgui_pkg.PkgError as exc:
            raise PatchError(f"{pid}: {exc}") from exc
        valid = []
        for r in group:
            if token_signature(r["source"]) != token_signature(r["korean"]):
                skipped.append({**r, "reason": "placeholder signature mismatch"})
            else:
                valid.append(r)
        if not valid:
            continue
        data, report, group_skipped = fgui_pkg.patch(base, valid)
        skipped += [{**r, "reason": "package row skipped"} for r in group_skipped]
        if not report["changes"]:
            continue
        problems = fgui_pkg.verify(base, data, report["changes"])
        if problems:
            raise PatchError(f"{pid}: {'; '.join(problems[:4])}")
        tree["m_Script"] = data if isinstance(tree["m_Script"], bytes) else data.decode("utf-8", "surrogateescape")
        obj.set_raw_data(obj.save_typetree(tree))
        for row in report["changes"]:
            applied[row["key"]] = applied.get(row["key"], 0) + len(row["slots"])
        edited.add(pid)


def apply_shared(sf, rows: list[dict], skipped: list, applied: dict, edited: set, env) -> None:
    by_pid: dict[int, list[dict]] = {}
    for r in rows:
        by_pid.setdefault(r["path_id"], []).append(r)
    for pid, group in sorted(by_pid.items()):
        obj = sf.objects.get(pid)
        if obj is None:
            skipped += [{**r, "reason": "object missing"} for r in group]
            continue
        raw = bytearray(obj.get_raw_data())
        if env is not None:
            found = class_of(env, pid, ASSET_SHARED)
            if found != "Text":
                raise PatchError(f"{pid}: expected Text, found {found}")
        changed = False
        for r in group:
            file_id, path_id = struct.unpack_from("<iq", raw, FONT_OFFSET)
            current = f"{file_id}/{path_id}"
            if current != r["source"]:
                skipped.append({**r, "reason": "source mismatch", "current": current})
                continue
            want_file, want_path = (int(x) for x in r["korean"].split("/"))
            struct.pack_into("<iq", raw, FONT_OFFSET, want_file, want_path)
            changed = True
            applied[r["kind"]] = applied.get(r["kind"], 0) + 1
        if changed:
            obj.set_raw_data(bytes(raw))
            edited.add(pid)


def process_asset(base_dir: Path, out_dir: Path, name: str, rows: list[dict],
                  extras: list[Path]) -> dict:
    from merge_update import header_signature, load_sf, sha

    base_path = base_dir / name
    if not base_path.exists():
        raise PatchError(f"missing base asset: {base_path}")
    applied: dict[str, int] = {}
    skipped: list = []
    edited: set[int] = set()
    _, sf = load_sf(base_path)
    base_sig = header_signature(sf)
    base_digests = object_digests(sf)
    env = None
    if extras:
        env = unity_load(*extras, base_path)
    asset_rows = [r for r in rows if r["asset"] == name]
    if name == ASSET_RES:
        apply_xml(sf, [r for r in asset_rows if r["kind"].startswith(XML_FIELD)],
                  skipped, applied, edited)
        apply_pkg(sf, [r for r in asset_rows if r["kind"].startswith(PKG_KIND)],
                  skipped, applied, edited)
        if not edited and base_digests != object_digests(sf):
            raise PatchError(f"{name}: unplanned change")
    else:
        apply_shared(sf, [r for r in asset_rows if r["kind"] == "text-font"],
                     skipped, applied, edited, env)
    data = sf.save()
    if header_signature(sf) != base_sig:
        raise PatchError(f"{name}: serialized-file header changed")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / name
    out_path.write_bytes(data)
    del sf, env
    gc.collect()

    # verification: reload the written file, compare every object digest to base
    _, check = load_sf(out_path)
    if header_signature(check) != base_sig:
        raise PatchError(f"{name}: written header differs")
    if set(check.objects) != set(base_digests):
        raise PatchError(f"{name}: object set changed")
    check_digests = object_digests(check)
    for pid, digest in check_digests.items():
        if pid in edited:
            if digest == base_digests[pid]:
                raise PatchError(f"{name}: edited object {pid} did not change")
        elif digest != base_digests[pid]:
            raise PatchError(f"{name}: unplanned change in object {pid}")
    del check
    gc.collect()
    return {"base_sha256": sha(base_path.read_bytes()), "output_sha256": sha(data),
            "output_size": len(data), "objects": len(base_digests),
            "objects_changed": len(edited), "edited": sorted(edited),
            "applied": applied, "skipped": skipped}


def apply(args) -> int:
    rows = load_rows(args.data)
    extras = extra_files(args.script_source)
    report = {"data": str(args.data), "assets": {}, "skipped": []}
    meta_rows = [r for r in rows if r["kind"] == META_KIND]
    for name in ASSETS:
        info = process_asset(args.base_dir, args.out_dir, name, rows, extras if name == ASSET_SHARED or extras else [])
        report["assets"][name] = {k: v for k, v in info.items() if k != "skipped"}
        report["skipped"].extend({**s, "asset": name} for s in info["skipped"])
    if meta_rows:
        info = process_metadata(args.base_dir / ASSET_META, args.out_dir / ASSET_META, meta_rows)
        report["assets"][ASSET_META] = {k: v for k, v in info.items() if k != "skipped"}
        report["skipped"].extend({**s, "asset": ASSET_META} for s in info["skipped"])
    if args.report:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {"output_sha256": v["output_sha256"], "objects_changed": v["objects_changed"],
                          "applied": v["applied"]} for k, v in report["assets"].items()},
                     ensure_ascii=False, indent=2))
    print(f"skipped rows: {len(report['skipped'])}")
    for s in report["skipped"][:20]:
        print("  SKIP", s["kind"], s["path_id"], s["key"], s["reason"], repr(s.get("current", ""))[:60])
    return 0 if not report["skipped"] else 3


def package_values(sf) -> dict[str, dict]:
    """Every translatable package string of a resources.assets file, by element key."""
    import fgui_pkg

    out: dict[str, dict] = {}
    for pid, obj in sorted(sf.objects.items()):
        if obj.type.name != "TextAsset":
            continue
        try:
            tree = obj.read_typetree()
        except (KeyError, AttributeError):
            continue
        name = tree.get("m_Name") or ""
        if not (name.endswith("_fui") or name.endswith("fui")):
            continue
        raw = tree["m_Script"]
        data = raw if isinstance(raw, bytes) else raw.encode("utf-8", "surrogateescape")
        try:
            pkg = fgui_pkg.Package(data)
        except (fgui_pkg.PkgError, IndexError, ValueError):
            continue
        for slot in pkg.slots:
            key = fgui_pkg.key_of(pkg, slot)
            if key and key not in out:
                out[key] = {"package": name, "path_id": pid, "value": pkg.slot_value(slot),
                            "index": slot["index"]}
    return out


def xml_package_conflicts(xml_rows: list[dict], values: dict[str, dict],
                          exceptions: dict[str, str]) -> list[dict]:
    """XML rows whose element still renders other text from the package default.

    The game draws the package string table; an XML row only reaches the screen
    when `TranslationHelper` finds the key and its value equals the Korean text.
    A package default that still holds the old text therefore keeps rendering it,
    which is exactly the failure this check must catch.
    """
    conflicts = []
    for r in xml_rows:
        hit = values.get(r["key"])
        if hit is None:
            continue
        if hit["value"] == r["korean"]:
            continue
        conflicts.append({"key": r["key"], "kind": r["kind"], "package": hit["package"],
                          "path_id": hit["path_id"], "current": hit["value"],
                          "want": r["korean"], "exception": exceptions.get(r["key"])})
    return conflicts


def check(args) -> int:
    """Independent verification of an already patched output directory."""
    from merge_update import header_signature, load_sf

    rows = load_rows(args.data)
    extras = extra_files(args.script_source)
    failures: list[str] = []
    out: dict = {"criteria": {}}

    # base vs output at object level
    base_info = {}
    for name in ASSETS:
        _, base = load_sf(args.base_dir / name)
        base_info[name] = {"sig": header_signature(base), "digests": object_digests(base)}
        del base
        gc.collect()

    xml_out = {}
    parse_ok: dict[str, bool] = {}
    shared_out = {}
    out_digests: dict[str, dict[int, str]] = {}
    for name in ASSETS:
        _, sf = load_sf(args.out_dir / name)
        if header_signature(sf) != base_info[name]["sig"]:
            failures.append(f"{name}: header differs from base")
        digests = object_digests(sf)
        out_digests[name] = digests
        edited = {r["path_id"] for r in rows if r["asset"] == name}
        footprint, criteria = footprint_problems(name, base_info[name]["digests"], digests, edited)
        failures.extend(footprint)
        out["criteria"][f"{name}/objects"] = criteria["objects"]
        out["criteria"][f"{name}/object_set"] = criteria["object_set"]
        if name == ASSET_RES:
            # Only the language XML tables are parsed as documents; a package row
            # also marks its object edited but holds FairyGUI binary data.
            xml_pids = {r["path_id"] for r in rows
                        if r["asset"] == name and r["kind"].startswith(XML_FIELD)}
            for pid in sorted(xml_pids):
                text = text_asset_text(sf.objects[pid])
                table = sf.objects[pid].read_typetree()["m_Name"]
                xml_out[table] = xml_entries(text)
                parse_ok[table] = xml_well_formed(text)
        else:
            font_pid = [r["path_id"] for r in rows if r["kind"] == "text-font"]
            if font_pid:
                raw = sf.objects[font_pid[0]].get_raw_data()
                fid, pidv = struct.unpack_from("<iq", raw, FONT_OFFSET)
                shared_out["font"] = f"{fid}/{pidv}"
        del sf
        gc.collect()

    # data-set names must stay untouched: every BookContentDataSet byte-identical
    if extras:
        env = unity_load(*extras, args.base_dir / ASSET_SHARED)
        dataset = []
        for o in env.objects:
            if o.assets_file.name != ASSET_SHARED or o.type.name != "MonoBehaviour":
                continue
            try:
                cls = o.parse_monobehaviour_head().m_Script.deref_parse_as_object().m_ClassName
            except (KeyError, AttributeError):
                continue
            if cls == DATASET_CLASS:
                dataset.append(o.path_id)
        dataset.sort()
        del env
        gc.collect()
        same = sum(1 for pid in dataset if pid in out_digests.get(ASSET_SHARED, {})
                   and out_digests[ASSET_SHARED][pid] == base_info[ASSET_SHARED]["digests"][pid])
        out["criteria"]["book_content_dataset"] = {
            "objects": len(dataset),
            "path_id_range": [dataset[0], dataset[-1]] if dataset else [],
            "byte_identical": same,
        }
        if not dataset:
            failures.append("no BookContentDataSet objects found in the base asset")
        if same != len(dataset):
            failures.append(f"{len(dataset) - same} BookContentDataSet objects differ from the base")
        targets = {r["path_id"] for r in rows}
        if any(pid in targets for pid in dataset):
            failures.append("a data-set name is a patch target")

    # package string rows: every key must resolve to its Korean text, and the
    # rewritten package must differ from the base only in the planned strings
    pkg_rows = [r for r in rows if r["kind"].startswith(PKG_KIND)]
    _, out_res = load_sf(args.out_dir / ASSET_RES)
    out_packages = {}
    pkg_base_values: dict[str, set[str]] = {}
    if pkg_rows:
        import fgui_pkg
        _, base_res = load_sf(args.base_dir / ASSET_RES)
        pkg_problems, pkg_criteria = [], {"rows": len(pkg_rows), "packages": 0, "strings_added": 0}
        for pid in sorted({r["path_id"] for r in pkg_rows}):
            group = [r for r in pkg_rows if r["path_id"] == pid]
            names = {package_name(r) for r in group}
            if len(names) != 1:
                failures.append(f"pkg:{pid}: rows disagree on the package name {sorted(names)}")
                continue
            name = names.pop()
            base_raw = text_asset_bytes(base_res.objects[pid])
            out_raw = text_asset_bytes(out_res.objects[pid])
            base_pkg, out_pkg = fgui_pkg.Package(base_raw), fgui_pkg.Package(out_raw)
            names_out = {text_asset_name(base_res.objects[pid]), text_asset_name(out_res.objects[pid])}
            if names_out != {name}:
                failures.append(f"pkg:{pid}: TextAssets are {sorted(names_out)}, rows name {name!r}")
            changes = []
            for r in group:
                base_slots = fgui_pkg.find_slots(base_pkg, r["key"])
                pkg_base_values[r["key"]] = {base_pkg.slot_value(s) for s in base_slots}
                slots = fgui_pkg.find_slots(out_pkg, r["key"])
                if not slots:
                    pkg_problems.append(f"{name}/{r['key']}: key missing from the output package")
                    continue
                got = {out_pkg.slot_value(s) for s in slots}
                if got != {r["korean"]}:
                    pkg_problems.append(f"{name}/{r['key']}: renders {sorted(got)}, expected {r['korean']!r}")
                # One entry per slot: a package may reuse an identical string, so two
                # rows can share an index and every repointed slot has to be declared.
                for slot in slots:
                    changes.append({"key": r["key"], "korean": r["korean"],
                                    "index": slot["index"], "abs": slot["abs"]})
            pkg_problems.extend(fgui_pkg.verify(base_raw, out_raw, changes))
            new_strings = added_string_count(base_pkg, out_pkg)
            pkg_criteria["packages"] += 1
            pkg_criteria["strings_added"] += new_strings
            pkg_criteria.setdefault("entries", {})[name] = {"rows": len(group),
                                                            "strings_added": new_strings}
        del base_res
        gc.collect()
        out["criteria"]["package_strings"] = pkg_criteria
        failures.extend(pkg_problems)
        out_packages = {}  # filled below from the reloaded file
    if pkg_rows or any(r["kind"].startswith(XML_FIELD) for r in rows):
        out_packages = package_values(out_res)
        xml_rows = [r for r in rows if r["kind"].startswith(XML_FIELD)]
        conflicts = xml_package_conflicts(xml_rows, out_packages, PACKAGE_EXCEPTIONS)
        blocking = [c for c in conflicts if not c["exception"]]
        reviewed = [c for c in conflicts if c["exception"]]
        out["criteria"]["xml_vs_package"] = {
            "xml_rows": len(xml_rows),
            "checked": sum(1 for r in xml_rows if r["key"] in out_packages),
            "conflicts": len(blocking),
            "exception_conflicts": len(reviewed),
            "exception_keys": sorted({c["key"] for c in reviewed}),
        }
        for c in blocking:
            failures.append(f"{c['package']} still renders {c['current']!r} for {c['key']} "
                            f"(xml row wants {c['want']!r})")
        out["package_conflicts"] = conflicts
    del out_res
    gc.collect()

    # 0. every patched table still parses, and every row's tokens survive
    for table, ok in sorted(parse_ok.items()):
        out["criteria"][f"xml_parse/{table}"] = "ok" if ok else "parse error"
        if not ok:
            failures.append(f"{table}: patched XML no longer parses")

    # 1. remaining Chinese in the three translation tables
    for table, entries in sorted(xml_out.items()):
        left = [e for e in entries if CJK.search(e["value"])]
        out["criteria"][f"xml/{table}"] = {"entries": len(entries), "chinese_left": len(left)}
        if left:
            failures.append(f"{table}: {len(left)} values still contain Chinese")

    # 2. data rows really applied (source, output value, tokens and newlines)
    bad_rows = []
    for r in rows:
        if r["kind"].startswith(XML_FIELD):
            table = r["kind"][len(XML_FIELD):]
            hit = [e for e in xml_out.get(table, []) if e["name"] == r["key"]]
            reason = row_validation(r, hit[0]["value"] if hit else None)
        elif r["kind"] == "text-font":
            reason = row_validation(r, shared_out.get("font"))
        elif r["kind"].startswith(PKG_KIND):
            hit = out_packages.get(r["key"])
            reason = row_validation(r, hit["value"] if hit else None,
                                    pkg_base_values.get(r["key"], set()))
        else:
            continue  # meta-anchor rows are verified against global-metadata.dat below
        if reason:
            bad_rows.append({"kind": r["kind"], "pid": r["path_id"], "key": r["key"],
                             "reason": reason})
    out["criteria"]["placeholder_mismatches"] = sum(1 for b in bad_rows if b["reason"] == "placeholder mismatch")
    out["criteria"]["source_mismatches"] = sum(1 for b in bad_rows if b["reason"] == "source mismatch")
    out["criteria"]["rows_not_applied"] = sum(1 for b in bad_rows if b["reason"] != "placeholder mismatch")
    out["criteria"]["rows"] = {"total": len(rows),
                                "xml": sum(1 for r in rows if r["kind"].startswith(XML_FIELD)),
                                "text-font": sum(1 for r in rows if r["kind"] == "text-font"),
                                META_KIND: sum(1 for r in rows if r["kind"] == META_KIND)}
    if bad_rows:
        failures.append(f"{len(bad_rows)} data rows are not reflected in the output")
    out["row_problems"] = bad_rows

    # 3. font PPtr of the HUD Text object (only when this table carries that row:
    #    an incremental change set has nothing to say about a font it never touches)
    if "font" in shared_out:
        out["criteria"]["text_9418_font"] = shared_out["font"]
        if shared_out["font"] != "0/745":
            failures.append(f"pid 9418 font is {shared_out['font']}, expected 0/745")

    # 4. global-metadata.dat: only the recorded anchor middles
    meta_rows = [r for r in rows if r["kind"] == META_KIND]
    if meta_rows:
        base_meta = (args.base_dir / ASSET_META).read_bytes()
        out_meta = (args.out_dir / ASSET_META).read_bytes()
        out["criteria"]["global-metadata"] = {
            "size": len(out_meta), "size_unchanged": len(out_meta) == len(base_meta),
            "spans": [list(s) for s in diff_spans(base_meta, out_meta)],
            "anchors": {r["key"]: len(find_offsets(base_meta, r["source"].encode("utf-8")))
                        for r in meta_rows},
        }
        failures.extend(f"{ASSET_META}: {p}" for p in anchor_span_problems(base_meta, out_meta, meta_rows))

    out["failures"] = failures
    out["ok"] = not failures
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if not failures else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("apply", "check"):
        p = sub.add_parser(cmd)
        p.add_argument("--base-dir", type=Path, required=True)
        p.add_argument("--out-dir", type=Path, required=True)
        p.add_argument("--data", type=Path, required=True)
        p.add_argument("--script-source", type=str,
                       help="os.pathsep separated directories holding "
                            "globalgamemanagers.assets and globalgamemanagers")
        p.add_argument("--report", type=Path)
    args = ap.parse_args(argv)
    try:
        return apply(args) if args.cmd == "apply" else check(args)
    except PatchError as exc:
        print(f"PATCH FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
