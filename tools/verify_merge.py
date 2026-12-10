"""Independent check of a merged Unity serialized file.

1. Writer fidelity: re-saving `ours` without changes must reproduce it byte-for-byte.
2. Object level: each object of `merged` equals ours, theirs, or (for conflicts) a
   DialogueDatabase whose every flattened leaf is explained by one side:
     - a leaf changed by only one side takes that side's value;
     - a leaf changed by both sides differently fails (true conflict);
     - leaves of entries new in `theirs` equal theirs, except non-empty text
       fields, which must equal the reviewed translation for
       (database, conversation id, entry id, field) with a matching source.
"""
import csv
import json
import sys
from pathlib import Path

import UnityPy
from UnityPy.helpers.TypeTreeNode import TypeTreeNode


def sf_of(p):
    (sf,) = UnityPy.load(str(p)).files.values()
    return sf


def flatten(v, path="", out=None):
    """Flatten to path -> leaf; lists of dicts with ids are keyed by id."""
    if out is None:
        out = {}
    if isinstance(v, dict):
        for k, x in v.items():
            flatten(x, f"{path}.{k}", out)
    elif isinstance(v, list):
        keyed = v and all(isinstance(x, dict) and "id" in x for x in v) and path.endswith("dialogueEntries")
        out[path + "#len"] = len(v)
        for i, x in enumerate(v):
            flatten(x, f"{path}{{{x['id']}}}" if keyed else f"{path}[{i}]", out)
    else:
        out[path] = v
    return out


TEXT_FIELDS = ("Dialogue Text", "Menu Text")


def header(sf):
    return (sf.unity_version, sf.header.version,
            [(t.class_id, t.script_type_index, bytes(getattr(t, "old_type_hash", b"") or b"").hex()) for t in sf.types],
            [(e.path, str(e.guid)) for e in sf.externals],
            [(x.local_serialized_file_index, x.local_identifier_in_file) for x in sf.script_types])


def conv_id_of(flat, path):
    """Conversation id for a flattened path inside `.conversations[i]`."""
    if not path.startswith(".conversations["):
        return None
    prefix = path[: path.index("]") + 1]
    return flat.get(prefix + ".id")


def main(base, ours, theirs, merged, schema_path, translations_path):
    schema = TypeTreeNode.from_list(json.loads(Path(schema_path).read_text(encoding="utf-8")))
    table = {}
    with open(translations_path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            key = (row["database"], int(row["conversation_id"]), int(row["entry_id"]), row["field"])
            table[key] = (row["source"], row["korean"])
    used = set()
    so = sf_of(ours)
    if so.save() != Path(ours).read_bytes():
        print("FAIL writer does not round-trip ours"); return 1
    print("writer round-trip OK")
    sb, st, sm = sf_of(base), sf_of(theirs), sf_of(merged)
    bad = 0
    if not (header(sm) == header(so) == header(st) == header(sb)):
        print("FAIL serialized-file headers differ"); bad += 1
    if not (set(sm.objects) == set(so.objects) == set(st.objects) == set(sb.objects)):
        print("FAIL object sets differ"); return 1
    stats = {"ours": 0, "theirs": 0, "semantic": 0}
    for pid in sm.objects:
        rm = sm.objects[pid].get_raw_data()
        rb, ro, rt = (f.objects[pid].get_raw_data() for f in (sb, so, st))
        if rm == ro and (rt == rb or rt == ro):
            stats["ours"] += 1; continue
        if rm == rt and ro == rb:
            stats["theirs"] += 1; continue
        if ro == rb or rt == rb or ro == rt:
            print("FAIL object", pid, "wrong side chosen"); bad += 1; continue
        fb, fo, ft, fm = (flatten(f.objects[pid].read_typetree(schema, check_read=True)) for f in (sb, so, st, sm))
        name = fm[".m_Name"]
        for path in set(fm) | set(ft) | set(fo) | set(fb):
            vm, vt, vo, vb = (d.get(path, "<absent>") for d in (fm, ft, fo, fb))
            new_leaf = vb == "<absent>" and vo == "<absent>"
            if new_leaf:
                title = fm.get(path[: -len(".value")] + ".title") if path.endswith(".value") else None
                if title in TEXT_FIELDS and vt not in ("", "<absent>"):
                    eid = int(path.split("dialogueEntries{")[1].split("}")[0])
                    key = (name, conv_id_of(fm, path), eid, title)
                    want = table.get(key)
                    if want is None or want[0] != vt or want[1] != vm:
                        print("FAIL", name, path, "new text not translated from the reviewed table", key, repr(vm)[:80]); bad += 1
                    else:
                        used.add(key)
                elif vm != vt:
                    print("FAIL", name, path, "new non-text leaf differs from theirs", repr(vm)[:80], repr(vt)[:80]); bad += 1
                continue
            if vo != vb and vt != vb and vo != vt:
                print("FAIL", name, path, "true conflict present (both sides changed differently)"); bad += 1
                continue
            want = vt if vo == vb else vo
            if vm != want:
                print("FAIL", name, path, "merged value is not the changed side", repr(vm)[:80], repr(want)[:80]); bad += 1
        stats["semantic"] += 1
    unused = sorted(set(table) - used)
    if unused and stats["semantic"]:
        print("FAIL unused translation rows", unused[:5]); bad += 1
    print(json.dumps(stats), "failures", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:7]))
