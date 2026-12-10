"""Object-level 3-way comparison of Unity serialized files.

base   = previous Steam original (the input the old patch was built from)
ours   = previous patch output (base + translation)
theirs = new Steam original (base + game update)
"""
import hashlib, sys, collections
import UnityPy


def objects(path):
    env = UnityPy.load(path)
    (sf,) = [f for f in env.files.values()]
    out = {}
    for pid, obj in sf.objects.items():
        raw = obj.get_raw_data()
        out[pid] = (obj.type.name, hashlib.sha256(raw).hexdigest(), len(raw))
    return sf, out


def main(base, ours, theirs):
    sfs = {}
    data = {}
    for k, p in (("base", base), ("ours", ours), ("theirs", theirs)):
        sfs[k], data[k] = objects(p)
        sf = sfs[k]
        print(k, "unity", sf.unity_version, "fmt", sf.header.version, "objs", len(data[k]),
              "types", len(sf.types), "externals", len(sf.externals))
    b, o, t = data["base"], data["ours"], data["theirs"]
    cat = collections.Counter()
    rows = []
    for pid in sorted(set(b) | set(o) | set(t)):
        vb, vo, vt = b.get(pid), o.get(pid), t.get(pid)
        typ = (vb or vo or vt)[0]
        ob = vo != vb
        tb = vt != vb
        if not ob and not tb:
            kind = "same"
        elif ob and not tb:
            kind = "patch-only"
        elif tb and not ob:
            kind = "update-only"
        elif vo == vt:
            kind = "both-same"
        else:
            kind = "CONFLICT"
        cat[(kind, typ)] += 1
        if kind not in ("same",):
            rows.append((kind, typ, pid, vb and vb[2], vo and vo[2], vt and vt[2]))
    for (kind, typ), n in sorted(cat.items()):
        if kind != "same":
            print(f"{kind:12} {typ:24} {n}")
    print("same total", sum(n for (k, _), n in cat.items() if k == "same"))
    for r in rows:
        if r[0] in ("CONFLICT", "update-only"):
            print(*r)


if __name__ == "__main__":
    main(*sys.argv[1:4])
