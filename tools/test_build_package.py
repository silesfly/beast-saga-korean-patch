"""Tests for the source-variant rules used when repackaging a release.

Only the pure manifest logic is covered here; payload decoding and ZIP writing
need the real package inputs and are exercised by the release build itself.
"""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_package  # noqa: E402

OLD_TARGET = "aa" * 32
NEW_TARGET = "bb" * 32
NEW_SOURCE = "cc" * 32
NEW_STEP = {
    "op": "xdelta",
    "expected_sha256": NEW_TARGET,
    "expected_size": 10,
    "payload_path": "payload/ee.vcdiff",
    "payload_sha256": "ee" * 32,
    "payload_size": 3,
}


def old_variants():
    return [
        {"label": "clean-original", "source_sha256": NEW_SOURCE, "source_size": 8,
         "steps": [{"op": "xdelta", "expected_sha256": OLD_TARGET, "expected_size": 9,
                    "payload_path": "payload/dd.vcdiff", "payload_sha256": "dd" * 32, "payload_size": 2}]},
        {"label": "v0.9.8-installed", "source_sha256": "ff" * 32, "source_size": 7,
         "steps": [{"op": "xdelta", "expected_sha256": OLD_TARGET, "expected_size": 9,
                    "payload_path": "payload/dd.vcdiff", "payload_sha256": "dd" * 32, "payload_size": 2}]},
    ]


class PayloadTempNameTest(unittest.TestCase):
    """Decode outputs must stay inside the temporary directory."""

    def test_manifest_path_label_becomes_one_file_name(self):
        self.assertEqual(
            build_package.payload_tmp_name("il2cpp_data/Metadata/global-metadata.dat-upgrade"),
            "il2cpp_data_Metadata_global-metadata.dat-upgrade.bin")
        self.assertEqual(build_package.payload_tmp_name("resources.assets-upgrade"),
                         "resources.assets-upgrade.bin")

    def test_separators_cannot_escape_the_temporary_directory(self):
        self.assertEqual(build_package.payload_tmp_name("a\\b\\c"), "a_b_c.bin")
        self.assertNotIn("/", build_package.payload_tmp_name("x/y/z"))
        self.assertEqual(build_package.payload_tmp_name("../evil"), ".._evil.bin")


class BuildEntryVariantsTest(unittest.TestCase):
    def make(self, accept):
        return build_package.build_entry_variants(
            old_variants(), NEW_STEP, NEW_SOURCE, 8, OLD_TARGET, 9, "Steam-20261128-clean", accept)

    def test_update_release_only_accepts_the_new_original(self):
        variants = self.make(False)
        self.assertEqual(len(variants), 1)
        variant = variants[0]
        self.assertEqual(variant["source_sha256"], NEW_SOURCE)
        self.assertEqual(variant["source_size"], 8)
        self.assertEqual(variant["steps"], [NEW_STEP])

    def test_re_release_keeps_every_previous_input(self):
        variants = self.make(True)
        self.assertEqual(len(variants), 3)
        for chained, original in zip(variants, old_variants()):
            self.assertEqual(chained["label"], original["label"])
            self.assertEqual(chained["source_sha256"], original["source_sha256"])
            self.assertEqual(len(chained["steps"]), len(original["steps"]) + 1)
            self.assertEqual(chained["steps"][-1], NEW_STEP)
            self.assertEqual(chained["steps"][-2]["expected_sha256"], OLD_TARGET)

    def test_re_release_accepts_the_previous_target(self):
        variants = self.make(True)
        extra = variants[-1]
        self.assertEqual(extra["source_sha256"], OLD_TARGET)
        self.assertEqual(extra["source_size"], 9)
        self.assertEqual(extra["steps"], [NEW_STEP])

    def test_chained_steps_do_not_alias_the_new_step(self):
        variants = self.make(True)
        for variant in variants:
            self.assertIsNot(variant["steps"][-1], NEW_STEP)
        variants[0]["steps"][-1]["payload_size"] = 999
        self.assertEqual(NEW_STEP["payload_size"], 3)

    def test_existing_variants_are_not_mutated(self):
        originals = old_variants()
        build_package.build_entry_variants(originals, NEW_STEP, NEW_SOURCE, 8, OLD_TARGET, 9, "x", True)
        self.assertEqual(originals, old_variants())


class PreviousTargetTest(unittest.TestCase):
    """A re-release may start the new step from a supplied copy of the old target."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="bs-test-")
        self.dir = Path(self.tmp.name)
        self.target_bytes = b"previous package target bytes"
        self.target = self.dir / "KFTypeTable.bytes"
        self.target.write_bytes(self.target_bytes)
        self.entry = {"path": "BeastSaga_Data/StreamingAssets/KFTypeTable.bytes",
                      "target_sha256": hashlib.sha256(self.target_bytes).hexdigest(),
                      "target_size": len(self.target_bytes),
                      "source_variants": old_variants()}

    def tearDown(self):
        self.tmp.cleanup()

    def test_supplied_file_matching_the_recorded_target_is_the_delta_source(self):
        # the new original is not among the recorded variants, so the replay must fail
        # first; the supplied file is accepted only because its hash matches
        source = build_package.previous_target_copy(
            self.entry, self.dir / "missing-clean", self.dir, self.dir / "xdelta3", self.dir,
            "99" * 32, self.dir)
        self.assertEqual(source, self.target)
        self.assertEqual(build_package.sha256_file(source), self.entry["target_sha256"])

    def test_supplied_file_that_differs_from_the_recorded_target_is_refused(self):
        self.target.write_bytes(self.target_bytes + b"tampered")
        with self.assertRaises(build_package.BuildError):
            build_package.previous_target_copy(
                self.entry, self.dir / "missing-clean", self.dir, self.dir / "xdelta3", self.dir,
                "99" * 32, self.dir)
        with self.assertRaises(build_package.BuildError):
            build_package.previous_target_copy(
                self.entry, self.dir / "missing-clean", self.dir, self.dir / "xdelta3", self.dir,
                "99" * 32, self.dir / "empty-supplied-dir")

    def test_recorded_source_size_comes_from_the_previous_manifest(self):
        self.assertEqual(build_package.recorded_source_size(self.entry, NEW_SOURCE), 8)
        with self.assertRaises(build_package.BuildError):
            build_package.recorded_source_size(self.entry, "99" * 32)


class BasePackageRecordTest(unittest.TestCase):
    """The base-package name is inherited, not fixed to one old release."""

    def test_identity_comes_from_the_previous_manifest(self):
        previous = {"base_package": {
            "name": "Beast Saga 한국어 패치 v1.16-20261128",
            "author": "someone",
            "source": "https://example.invalid/patch",
            "zip_sha256": "11" * 32,
        }}
        record = build_package.base_package_record(previous, NEW_TARGET)
        self.assertEqual(record["name"], "Beast Saga 한국어 패치 v1.16-20261128")
        self.assertNotIn("v0.98", record["name"])
        self.assertEqual(record["author"], "someone")
        self.assertEqual(record["source"], "https://example.invalid/patch")
        self.assertEqual(record["zip_sha256"], NEW_TARGET)
        self.assertEqual(previous["base_package"]["zip_sha256"], "11" * 32)

    def test_missing_base_package_is_a_build_error(self):
        with self.assertRaises(build_package.BuildError):
            build_package.base_package_record({}, NEW_TARGET)
        with self.assertRaises(build_package.BuildError):
            build_package.base_package_record({"base_package": {}}, NEW_TARGET)


if __name__ == "__main__":
    unittest.main()
