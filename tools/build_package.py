"""Build a new release package from the previous release ZIP.

Only the manifest entries of files changed by a game update are replaced; every
other entry, payload, installer script and tool is carried over unchanged. For a
re-release of the same game version (same update, patched data only changed) pass
--accept-previous-target: games already carrying the previous package's target
hash are then upgraded in place instead of being rejected as an unknown version.

A file whose new Steam original is not available (the clean copy is gone but the
previous package's target is on disk) still gets a new step when
--previous-target-dir holds that target file: the file is used as the delta source
only when its SHA-256 equals the target hash recorded in the previous manifest, so
the recorded chain is extended from the recorded state instead of a guess.

Example:
  python tools/build_package.py \
    --previous-zip Beast-Saga-Korean-Patch.zip \
    --previous-sha256 98ebfedd... \
    --merge-report merge_report.json \
    --new-clean-dir new_clean --new-patched-dir new_patched --payload-dir newpayload \
    --version v1.16-20261128 --game-version 1.16 --game-build 26994564 \
    --update-date 2026-11-28 --readme package/읽어주세요.txt --out-dir dist --xdelta /usr/bin/xdelta3 \
    [--accept-previous-target] [--previous-target-dir supplied]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

DATA = ".korean_patch_data"


class BuildError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_extract(zip_path: Path, dest: Path) -> None:
    dest.mkdir(parents=True)
    root = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            name = PurePosixPath(info.filename.replace("\\", "/"))
            if name.is_absolute() or ".." in name.parts:
                raise BuildError(f"unsafe path in previous ZIP: {info.filename}")
            target = (dest / Path(*name.parts)).resolve()
            if root not in target.parents and target != root:
                raise BuildError(f"unsafe path in previous ZIP: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def find_package_root(stage: Path) -> Path:
    hits = [p.parent.parent for p in stage.rglob(f"{DATA}/manifest.json")]
    if len(hits) != 1:
        raise BuildError(f"expected one package root, found {hits}")
    return hits[0]


def payload_index(manifest: dict) -> dict[str, list[str]]:
    """payload_path -> list of file paths whose steps reference it."""
    refs: dict[str, list[str]] = {}
    for f in manifest["files"]:
        for v in f["source_variants"]:
            for s in v["steps"]:
                if s.get("payload_path"):
                    refs.setdefault(s["payload_path"], []).append(f["path"])
    return refs


def build_entry_variants(existing: list[dict], new_step: dict, source_sha256: str, source_size: int,
                         old_target_sha256: str, old_target_size: int, label: str,
                         accept_previous_target: bool) -> list[dict]:
    """Source variants for an entry whose target changes.

    A game update replaces the files on disk, so only the new original is a valid
    input. A re-release of the same game version instead upgrades games that were
    already patched, so every previously accepted input keeps working (the new
    step is appended to the variants that end at the previous target) and the
    previous target itself becomes a new input.
    """
    new_variant = {
        "label": label,
        "source_sha256": source_sha256,
        "source_size": source_size,
        "steps": [dict(new_step)],
    }
    if not accept_previous_target:
        return [new_variant]
    variants = []
    for variant in existing:
        chained = dict(variant)
        chained["steps"] = [dict(step) for step in variant["steps"]] + [dict(new_step)]
        variants.append(chained)
    variants.append({
        "label": f"previous release installed ({label})",
        "source_sha256": old_target_sha256,
        "source_size": old_target_size,
        "steps": [dict(new_step)],
    })
    return variants


def payload_tmp_name(label: str) -> str:
    """Temporary decode output name for a label that may be a manifest path."""
    return label.replace("/", "_").replace("\\", "_") + ".bin"


def verify_payload(xdelta: Path, source: Path, payload: Path, expected_sha256: str, tmpdir: Path,
                   label: str) -> Path:
    """Decode a payload onto its source and check the result hash."""
    out = tmpdir / payload_tmp_name(label)
    subprocess.run([str(xdelta), "-d", "-s", str(source), str(payload), str(out)],
                   check=True, stdin=subprocess.DEVNULL)
    if sha256_file(out) != expected_sha256:
        raise BuildError(f"payload does not decode to the expected file: {label}")
    return out


def recorded_source_size(entry: dict, source_sha256: str) -> int:
    """Size the previous manifest recorded for one source hash.

    Used when that source file is not on disk, so the new variant still carries the
    size the installer reports instead of a guess.
    """
    variant = next((v for v in entry["source_variants"] if v["source_sha256"] == source_sha256), None)
    if variant is None:
        raise BuildError(f"the previous package records no source {source_sha256}: {entry['path']}")
    return int(variant["source_size"])


def previous_target_copy(entry: dict, clean: Path, data: Path, xdelta: Path, tmpdir: Path,
                         source_sha256: str, supplied_dir: Path | None = None) -> Path:
    """Rebuild the previous release's target file from the new original.

    The new delta is taken against the previous target, which no longer exists on
    disk after a game update, so replay the previous package's own variant chain
    from the new original and check it lands on the recorded previous target.

    When the new original cannot be replayed (a re-release whose clean file is
    gone), `supplied_dir` may hold the previous target itself: the file is only
    accepted when its SHA-256 equals `target_sha256`, i.e. it is bit-identical to
    what the previous package installed, so the new step still starts from the
    recorded state instead of a guess.
    """
    if supplied_dir is not None:
        supplied = Path(supplied_dir) / Path(entry["path"]).name
        if not supplied.is_file():
            raise BuildError(f"supplied previous target is missing: {supplied}")
        if sha256_file(supplied) != entry["target_sha256"]:
            raise BuildError("supplied file does not hash to the recorded previous target: "
                             f"{entry['path']}")
        return supplied
    variant = next((v for v in entry["source_variants"] if v["source_sha256"] == source_sha256), None)
    if variant is None:
        raise BuildError(f"the previous package accepts no variant for the new original: {entry['path']}")
    current = clean
    for index, step in enumerate(variant["steps"]):
        if step.get("op") != "xdelta":
            raise BuildError(f"cannot replay a {step.get('op')} step to reach the previous target: {entry['path']}")
        current = verify_payload(xdelta, current, data / step["payload_path"], step["expected_sha256"],
                                 tmpdir, f"previous-{entry['path'].replace('/', '_')}-{index}")
    if sha256_file(current) != entry["target_sha256"]:
        raise BuildError(f"replayed previous chain does not reach the previous target: {entry['path']}")
    return current


def unique_payload_bytes(manifest: dict) -> int:
    sizes = {}
    for f in manifest["files"]:
        for v in f["source_variants"]:
            for s in v["steps"]:
                if s.get("payload_path"):
                    sizes[s["payload_path"]] = int(s["payload_size"])
    return sum(sizes.values())


def validate_package(root: Path, manifest: dict) -> None:
    data = root / DATA
    if len(manifest["files"]) != manifest["file_count"]:
        raise BuildError("file_count mismatch")
    if sha256_file(data / manifest["decoder_file"]) != manifest["decoder_sha256"]:
        raise BuildError("decoder hash mismatch")
    mig = manifest["save_migration"]
    for name, digest in ((mig["helper"], mig["helper_sha256"]), (mig["actor_map"], mig["actor_map_sha256"]),
                         (mig["display_map"], mig["display_map_sha256"])):
        if sha256_file(data / name) != digest:
            raise BuildError(f"save migration file hash mismatch: {name}")
    seen = {}
    for f in manifest["files"]:
        if f["target_sha256"] not in f["accepted_patched_sha256"]:
            raise BuildError(f"target not accepted: {f['path']}")
        for v in f["source_variants"]:
            if not v["steps"] or v["steps"][-1]["expected_sha256"] != f["target_sha256"]:
                raise BuildError(f"variant does not end at target: {f['path']} {v['label']}")
            for s in v["steps"]:
                p = s.get("payload_path")
                if p and p not in seen:
                    fp = data / p
                    if not fp.is_file() or fp.stat().st_size != int(s["payload_size"]) or sha256_file(fp) != s["payload_sha256"]:
                        raise BuildError(f"payload missing or corrupt: {p}")
                    seen[p] = True
    on_disk = {f"payload/{p.name}" for p in (data / "payload").iterdir()}
    extra = on_disk - set(seen)
    if extra:
        raise BuildError(f"unreferenced payload files: {sorted(extra)[:5]}")
    if manifest["payload_bytes"] != unique_payload_bytes(manifest):
        raise BuildError("payload_bytes mismatch")


def base_package_record(previous: dict, previous_sha256: str) -> dict:
    """Carry the base-package identity forward from the previous manifest.

    The name/author/source describe the earlier package the chain started from
    (for example the original v0.98 temporary release), so they are read from
    the input manifest instead of being fixed here; only the immediate input
    ZIP hash changes.
    """
    base = previous.get("base_package")
    if not isinstance(base, dict) or not base.get("name"):
        raise BuildError("previous manifest has no base_package name")
    record = dict(base)
    record["zip_sha256"] = previous_sha256
    return record


def write_zip(root: Path, zip_path: Path, top: str) -> None:
    files = sorted(p for p in root.rglob("*") if p.is_file())
    tmp = zip_path.with_suffix(".zip.tmp")
    with zipfile.ZipFile(tmp, "w", allowZip64=True) as zf:
        for p in files:
            rel = p.relative_to(root).as_posix()
            info = zipfile.ZipInfo(f"{top}/{rel}", date_time=(2026, 12, 10, 0, 0, 0))
            info.external_attr = 0o644 << 16
            if p.suffix == ".vcdiff":
                info.compress_type = zipfile.ZIP_STORED
            else:
                info.compress_type = zipfile.ZIP_DEFLATED
            with p.open("rb") as src, zf.open(info, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, 1 << 20)
    with zipfile.ZipFile(tmp) as zf:
        bad = zf.testzip()
        if bad:
            raise BuildError(f"ZIP CRC check failed: {bad}")
    tmp.replace(zip_path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--previous-zip", type=Path, required=True)
    ap.add_argument("--previous-sha256", required=True)
    ap.add_argument("--merge-report", type=Path, required=True)
    ap.add_argument("--new-clean-dir", type=Path, required=True)
    ap.add_argument("--new-patched-dir", type=Path, required=True)
    ap.add_argument("--payload-dir", type=Path, required=True)
    ap.add_argument("--data-subdir", default="BeastSaga_Data")
    ap.add_argument("--version", required=True)
    ap.add_argument("--game-version", required=True)
    ap.add_argument("--game-build", required=True)
    ap.add_argument("--update-date", required=True)
    ap.add_argument("--readme", type=Path, required=True)
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--xdelta", type=Path, required=True, help="xdelta3 binary used to verify payloads")
    ap.add_argument("--accept-previous-target", action="store_true",
                    help="re-release of the same game version: also accept the target hashes of the "
                         "previous package and chain the new step after every existing source variant")
    ap.add_argument("--previous-target-dir", type=Path, default=None,
                    help="directory holding a file whose name is the entry's file name and whose "
                         "SHA-256 equals the previous manifest target; used instead of replaying the "
                         "previous chain when the new original is not available"
                         " (requires --accept-previous-target)")
    args = ap.parse_args(argv)

    if sha256_file(args.previous_zip) != args.previous_sha256:
        raise BuildError("previous ZIP hash mismatch")
    report = json.loads(args.merge_report.read_text(encoding="utf-8"))
    stage = args.out_dir / f"stage-{args.version}"
    if stage.exists():
        raise BuildError(f"stage directory already exists: {stage}")
    safe_extract(args.previous_zip, stage)
    root = find_package_root(stage)
    data = root / DATA
    manifest = json.loads((data / "manifest.json").read_text(encoding="utf-8"))
    validate_package(root, manifest)  # the previous package must be self-consistent first

    refs = payload_index(manifest)
    previous_version = manifest["package_version"]
    by_path = {f["path"]: f for f in manifest["files"]}
    label = f"Steam-{args.update_date.replace('-', '')}-clean (game {args.game_version}, build {args.game_build})"
    replaced = []
    size_delta = 0
    removed_payloads = set()
    for name, info in report.items():
        rel = f"{args.data_subdir}/{name}"
        entry = by_path.get(rel)
        if entry is None:
            raise BuildError(f"{rel} is not a patch target in the previous manifest")
        clean = args.new_clean_dir / name
        patched = args.new_patched_dir / name
        clean_ok = clean.is_file() and sha256_file(clean) == info["theirs_sha256"]
        if not clean_ok and not (args.accept_previous_target and args.previous_target_dir):
            raise BuildError(f"{name}: inputs do not match the merge report")
        if not patched.is_file() or sha256_file(patched) != info["output_sha256"]:
            raise BuildError(f"{name}: inputs do not match the merge report")
        source_size = clean.stat().st_size if clean_ok else recorded_source_size(entry, info["theirs_sha256"])
        # Payload files are named by their SHA-256; payload_map.json maps file -> payload.
        pmap = json.loads((args.payload_dir / "payload_map.json").read_text(encoding="utf-8"))
        payload = args.payload_dir / pmap[name]
        if not payload.is_file():
            raise BuildError(f"payload for {name} not found")
        psha = sha256_file(payload)
        if payload.name != f"{psha}.vcdiff":
            raise BuildError(f"payload name is not its SHA-256: {payload.name}")
        with tempfile.TemporaryDirectory(prefix="bs-decode-") as tmpdir:
            tmpdir = Path(tmpdir)
            if args.accept_previous_target:
                # The payload upgrades the previous release's target, so verify it
                # against that file, rebuilt from the new original.
                source = previous_target_copy(
                    entry, clean, data, args.xdelta, tmpdir, info["theirs_sha256"],
                    None if clean_ok else args.previous_target_dir)
                verify_payload(args.xdelta, source, payload, info["output_sha256"], tmpdir, name + "-upgrade")
            else:
                verify_payload(args.xdelta, clean, payload, info["output_sha256"], tmpdir, name)
        dependents = [f["path"] for f in manifest["files"] for v in f["source_variants"]
                      for s in v["steps"] if s.get("op") == "dependency-xdelta" and s.get("dependency") == rel]
        if dependents:
            raise BuildError(f"{rel} is a dependency of {dependents}; rebuild those entries too")
        old_target = entry["target_sha256"]
        old_size = int(entry["target_size"])
        new_step = {
            "op": "xdelta",
            "expected_sha256": info["output_sha256"],
            "expected_size": info["output_size"],
            "payload_path": f"payload/{payload.name}",
            "payload_sha256": psha,
            "payload_size": payload.stat().st_size,
        }
        variants = build_entry_variants(entry["source_variants"], new_step, info["theirs_sha256"],
                                        source_size, old_target, old_size, label,
                                        args.accept_previous_target)
        if not args.accept_previous_target:
            for v in entry["source_variants"]:
                for s in v["steps"]:
                    p = s.get("payload_path")
                    if p:
                        removed_payloads.add(p)
        entry.update({
            "target_sha256": info["output_sha256"],
            "target_size": info["output_size"],
            "source_variants": variants,
            "semantic_source_sha256": info["output_sha256"],
            "previous_target_sha256": old_target,
            "accepted_patched_sha256": [info["output_sha256"]],
        })
        shutil.copyfile(payload, data / "payload" / payload.name)
        replaced.append((rel, old_target, info["output_sha256"]))
        size_delta += info["output_size"] - old_size

    still_used = set(payload_index(manifest))
    for p in sorted(removed_payloads - still_used):
        (data / p).unlink()

    manifest["target_bytes"] = int(manifest["target_bytes"]) + size_delta
    manifest["package_name"] = "Beast Saga(영수강호) 한국어 패치"
    manifest["package_version"] = args.version
    manifest["generated_at"] = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).isoformat(timespec="seconds")
    manifest["build_date"] = dt.date.today().isoformat()
    manifest["game_version"] = args.game_version
    manifest["game_build_id"] = args.game_build
    manifest["upgrade_compatibility"] = (
        f"Files changed by the {args.update_date} game update accept only the new Steam original; "
        "all other entries keep every previously accepted source hash")
    if args.accept_previous_target:
        manifest["upgrade_compatibility"] += (
            f"; a re-release of game {args.game_version}, so files carrying the target hash of "
            f"{previous_version} are also upgraded in place")
    manifest["base_package"] = base_package_record(manifest, args.previous_sha256)
    manifest["payload_bytes"] = unique_payload_bytes(manifest)
    (data / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    cmd = root / "한국어패치_설치.cmd"
    text = cmd.read_bytes().decode("ascii")
    eol = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(eol)
    if len(lines) < 3 or not lines[2].startswith("title "):
        raise BuildError("unexpected CMD layout")
    lines[2] = f"title Beast Saga Korean Patch {args.version}"
    cmd.write_bytes(eol.join(lines).encode("ascii"))
    readme_text = args.readme.read_text(encoding="utf-8").replace("\r\n", "\n").replace("\n", "\r\n")
    (root / "읽어주세요.txt").write_bytes(readme_text.encode("utf-8"))

    validate_package(root, manifest)
    zip_name = f"Beast-Saga-Korean-Patch-{args.version}.zip"
    zip_path = args.out_dir / zip_name
    write_zip(root, zip_path, f"Beast-Saga-Korean-Patch-{args.version}")
    digest = sha256_file(zip_path)
    (args.out_dir / f"{zip_name}.sha256").write_text(f"{digest}  {zip_name}\n", encoding="ascii")
    summary = {
        "zip": str(zip_path), "zip_sha256": digest, "zip_size": zip_path.stat().st_size,
        "replaced": replaced, "removed_payloads": len(removed_payloads - still_used),
        "payload_bytes": manifest["payload_bytes"], "file_count": manifest["file_count"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BuildError as exc:
        print(f"BUILD FAILED: {exc}", file=sys.stderr)
        sys.exit(2)
