"""Independent check of a merged Unity serialized file.

1. Writer fidelity: re-saving `ours` without changes must reproduce it byte-for-byte.
2. Object level: each object of `merged` equals ours, theirs, or (for conflicts) a
   DialogueDatabase whose every flattened leaf is explained by one side:
     merged != theirs  only where ours != base   (translation kept), or new-entry text
     merged != ours    only where theirs != base (update applied)
"""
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


def main(base, ours, theirs, merged, schema_path, translations_path):
    schema = TypeTreeNode.from_list(json.loads(Path(schema_path).read_text(encoding="utf-8")))
    new_text = {}
    for line in Path(translations_path).read_text(encoding="utf-8").splitlines()[1:]:
        db, conv, entry, field, source, korean, *_ = line.split("\t")
        new_text[(db, int(entry), field)] = korean
    so = sf_of(ours)
    if so.save() != Path(ours).read_bytes():
        print("FAIL writer does not round-trip ours"); return 1
    print("writer round-trip OK")
    sb, st, sm = sf_of(base), sf_of(theirs), sf_of(merged)
    bad = 0
    stats = {"ours": 0, "theirs": 0, "semantic": 0}
    for pid in sm.objects:
        rm = sm.objects[pid].get_raw_data()
        rb, ro, rt = (f.objects[pid].get_raw_data() for f in (sb, so, st))
        if rm == ro and (rt == rb or rt == ro):
            stats["ours"] += 1; continue
        if rm == rt and ro == rb:
            stats["theirs"] += 1; continue
        if ro == rb or rt == rb:
            print("FAIL object", pid, "wrong side chosen"); bad += 1; continue
        fb, fo, ft, fm = (flatten(f.objects[pid].read_typetree(schema, check_read=True)) for f in (sb, so, st, sm))
        name = fm[".m_Name"]
        for path in set(fm) | set(ft) | set(fo):
            vm, vt, vo, vb = fm.get(path, "<absent>"), ft.get(path, "<absent>"), fo.get(path, "<absent>"), fb.get(path, "<absent>")
            if vm != vt and vo == vb:
                # only allowed for reviewed new-entry translations
                ok = False
                if path.endswith(".value") and vt != "<absent>" and vb == "<absent>":
                    title = fm.get(path[: -len(".value")] + ".title")
                    eid = int(path.split("dialogueEntries{")[1].split("}")[0])
                    ok = new_text.get((name, eid, title)) == vm
                if not ok:
                    print("FAIL", name, path, "merged differs from theirs without a patch change", repr(vm)[:80], repr(vt)[:80]); bad += 1
            if vm != vo and vt == vb:
                print("FAIL", name, path, "merged differs from ours without an update change", repr(vm)[:80], repr(vo)[:80]); bad += 1
            if vm != vo and vm != vt and not (vb == "<absent>"):
                print("FAIL", name, path, "merged equals neither side", repr(vm)[:80]); bad += 1
        stats["semantic"] += 1
    print(json.dumps(stats), "failures", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:7]))
