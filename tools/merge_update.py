"""Carry the Korean patch forward onto a new Steam build of a Unity serialized file.

Inputs (all whole files):
  base    previous Steam original that the previous patch was built from
  ours    previous patch output (base + Korean patch)
  theirs  new Steam original (base + game update)

Every object (pathID) is classified:
  unchanged / patch-only / both-same -> ours
  update-only                        -> theirs
  conflict (both sides changed)      -> structured 3-way merge (DialogueDatabase
                                        MonoBehaviours only); anything else aborts.

New dialogue entries that the update adds are taken from `theirs` and their text
fields are replaced from a reviewed translation table (TSV). Any new non-empty
text field without a reviewed translation aborts the build, so untranslated
Chinese never ships silently.

The output is verified by reloading it and checking every object against the
expected bytes before it is written.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import UnityPy
from UnityPy.helpers.TypeTreeNode import TypeTreeNode

TEXT_FIELDS = ("Dialogue Text", "Menu Text")


class MergeError(RuntimeError):
    pass


def load_sf(path: Path):
    env = UnityPy.load(str(path))
    files = list(env.files.values())
    if len(files) != 1:
        raise MergeError(f"{path}: expected one serialized file, got {len(files)}")
    return env, files[0]


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def header_signature(sf) -> dict:
    return {
        "unity_version": sf.unity_version,
        "format": sf.header.version,
        "types": [(t.class_id, t.script_type_index, bytes(getattr(t, "old_type_hash", b"") or b"").hex(),
                   bytes(getattr(t, "script_id", b"") or b"").hex()) for t in sf.types],
        "externals": [(e.path, str(e.guid)) for e in sf.externals],
        "scripts": [(s.local_serialized_file_index, s.local_identifier_in_file) for s in sf.script_types],
    }


class Translations:
    """Reviewed translations keyed by (database, conversation id, entry id, field)."""

    def __init__(self, path: Path | None):
        self.rows: dict[tuple[str, int, int, str], tuple[str, str]] = {}
        self.used: set[tuple[str, int, int, str]] = set()
        if path is None:
            return
        with path.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                key = (row["database"], int(row["conversation_id"]), int(row["entry_id"]), row["field"])
                if key in self.rows:
                    raise MergeError(f"duplicate translation row {key}")
                self.rows[key] = (row["source"], row["korean"])

    def apply(self, db: str, conv_id: int, entry: dict) -> None:
        for field in entry["fields"]:
            if field["title"] not in TEXT_FIELDS or not field["value"]:
                continue
            key = (db, conv_id, entry["id"], field["title"])
            if key not in self.rows:
                raise MergeError(f"new text has no reviewed translation: {key} {field['value']!r}")
            source, korean = self.rows[key]
            if source != field["value"]:
                raise MergeError(f"translation source mismatch for {key}: {source!r} != {field['value']!r}")
            field["value"] = korean
            self.used.add(key)

    def check_all_used(self) -> None:
        unused = sorted(set(self.rows) - self.used)
        if unused:
            raise MergeError(f"unused translation rows (stale table?): {unused[:5]}")


class DialogueMerger:
    def __init__(self, db_name: str, translations: Translations, log: list):
        self.db = db_name
        self.tr = translations
        self.log = log
        self.conv_id: int | None = None

    def merge(self, b, o, t, path: str):
        if o == b:
            return t
        if t == b or o == t:
            return o
        if isinstance(b, dict) and isinstance(o, dict) and isinstance(t, dict) and b.keys() == o.keys() == t.keys():
            prev = self.conv_id
            if "dialogueEntries" in t:
                self.conv_id = t["id"]
            out = {k: self.merge(b[k], o[k], t[k], f"{path}.{k}") for k in b}
            self.conv_id = prev
            return out
        if isinstance(b, list) and isinstance(o, list) and isinstance(t, list):
            keyed = all(isinstance(x, dict) and "id" in x for x in b + o + t)
            same_ids = keyed and [x["id"] for x in b] == [x["id"] for x in o] == [x["id"] for x in t]
            if len(b) == len(o) == len(t) and (not keyed or same_ids):
                return [self.merge(b[i], o[i], t[i], f"{path}[{i}]") for i in range(len(b))]
            if keyed:
                return self.merge_keyed(b, o, t, path)
        raise MergeError(f"{self.db}: unresolvable conflict at {path}")

    def merge_keyed(self, b, o, t, path):
        ib, io, it = ({x["id"]: x for x in seq} for seq in (b, o, t))
        if len(ib) != len(b) or len(io) != len(o) or len(it) != len(t):
            raise MergeError(f"{self.db}: duplicate ids at {path}")
        if [x["id"] for x in b] != [x["id"] for x in o]:
            raise MergeError(f"{self.db}: previous patch reordered/added ids at {path}")
        out = []
        for x in t:
            key = x["id"]
            if key in ib:
                out.append(self.merge(ib[key], io[key], x, f"{path}{{id={key}}}"))
            else:
                if not path.endswith(".dialogueEntries"):
                    raise MergeError(f"{self.db}: new keyed item outside dialogueEntries at {path}")
                new = json.loads(json.dumps(x))
                self.tr.apply(self.db, self.conv_id, new)
                self.log.append(f"{self.db} conv {self.conv_id} added entry {key}")
                out.append(new)
        for key in ib:
            if key not in it:
                if io[key] != ib[key]:
                    raise MergeError(f"{self.db}: update removed patched item {key} at {path}")
                self.log.append(f"{self.db} {path} removed id {key}")
        return out


def merge_file(base: Path, ours: Path, theirs: Path, out: Path, schema_path: Path,
               translations: Translations, report: dict) -> None:
    schema = TypeTreeNode.from_list(json.loads(schema_path.read_text(encoding="utf-8")))
    _, sb = load_sf(base)
    env_o, so = load_sf(ours)
    _, st = load_sf(theirs)
    hb, ho, ht = header_signature(sb), header_signature(so), header_signature(st)
    if not (hb == ho == ht):
        raise MergeError(f"{out.name}: serialized-file headers (types/externals) differ; manual review needed")
    if not (set(sb.objects) == set(so.objects) == set(st.objects)):
        raise MergeError(f"{out.name}: object sets differ")

    dialogue_script = None
    expected: dict[int, bytes] = {}
    counts = {"unchanged": 0, "patch-only": 0, "update-only": 0, "both-same": 0, "merged": 0}
    log: list[str] = []
    for pid in sorted(sb.objects):
        rb = sb.objects[pid].get_raw_data()
        ro = so.objects[pid].get_raw_data()
        rt = st.objects[pid].get_raw_data()
        if ro == rb and rt == rb:
            counts["unchanged"] += 1
            continue
        if rt == rb:
            counts["patch-only"] += 1
            continue
        if ro == rb:
            counts["update-only"] += 1
            expected[pid] = rt
            continue
        if ro == rt:
            counts["both-same"] += 1
            continue
        obj = so.objects[pid]
        if obj.type.name != "MonoBehaviour":
            raise MergeError(f"{out.name}: conflict on non-MonoBehaviour {obj.type.name} {pid}")
        db_b = sb.objects[pid].read_typetree(schema, check_read=True)
        db_o = obj.read_typetree(schema, check_read=True)
        db_t = st.objects[pid].read_typetree(schema, check_read=True)
        # The schema must round-trip all three inputs byte-for-byte.
        for d, raw, label in ((db_b, rb, "base"), (db_o, ro, "ours"), (db_t, rt, "theirs")):
            if obj.save_typetree(d, schema) != raw:
                raise MergeError(f"{out.name}: schema does not round-trip {label} object {pid}")
        merged = DialogueMerger(db_t["m_Name"], translations, log).merge(db_b, db_o, db_t, "")
        expected[pid] = obj.save_typetree(merged, schema)
        counts["merged"] += 1
        log.append(f"merged DialogueDatabase {db_t['m_Name']} (pathID {pid})")

    for pid, raw in expected.items():
        so.objects[pid].set_raw_data(raw)
    data = so.save()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_bytes(data)

    # Verify by reloading the written file.
    _, sv = load_sf(tmp)
    if header_signature(sv) != ho or set(sv.objects) != set(so.objects):
        raise MergeError(f"{out.name}: reloaded header/object set mismatch")
    _, so_fresh = load_sf(ours)
    for pid in sv.objects:
        want = expected.get(pid)
        if want is None:
            want = so_fresh.objects[pid].get_raw_data()
        if sv.objects[pid].get_raw_data() != want:
            raise MergeError(f"{out.name}: verification failed for object {pid}")
    tmp.replace(out)
    report[out.name] = {
        "base_sha256": sha(base.read_bytes()),
        "ours_sha256": sha(ours.read_bytes()),
        "theirs_sha256": sha(theirs.read_bytes()),
        "output_sha256": sha(data),
        "output_size": len(data),
        "objects": counts,
        "log": log,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-dir", type=Path, required=True)
    ap.add_argument("--ours-dir", type=Path, required=True)
    ap.add_argument("--theirs-dir", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--schema", type=Path, required=True)
    ap.add_argument("--translations", type=Path)
    ap.add_argument("--report", type=Path, required=True)
    ap.add_argument("files", nargs="+")
    args = ap.parse_args(argv)
    tr = Translations(args.translations)
    report: dict = {}
    try:
        for name in args.files:
            merge_file(args.base_dir / name, args.ours_dir / name, args.theirs_dir / name,
                       args.out_dir / name, args.schema, tr, report)
        tr.check_all_used()
    except MergeError as exc:
        print(f"MERGE FAILED: {exc}", file=sys.stderr)
        return 2
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: {"output_sha256": v["output_sha256"], "objects": v["objects"]} for k, v in report.items()},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
