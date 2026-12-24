"""Tests for the display-leak asset patcher and the data table it applies.

Run with:  python -m unittest tools/test_patch_assets.py

Unity-free on purpose: the checked pieces are the pure comparisons (object
footprint, placeholder signature, XML well-formedness) plus the invariants of
`translations/display-leaks-*.tsv`, so the suite runs anywhere the repo is cloned.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from patch_assets import (  # noqa: E402
    ASSET_META, CJK, META_KIND, PKG_KIND, XML_FIELD, PatchError, added_string_count,
    anchor_offsets, anchor_span_problems, diff_spans, find_offsets, footprint_problems,
    load_rows, object_set_diff, replace_anchors, row_validation, token_signature,
    xml_well_formed,
)

DATA = HERE.parent / "translations" / "display-leaks-v1.16-20261128.tsv"


class ObjectFootprintTest(unittest.TestCase):
    def test_added_and_removed_objects_are_reported(self):
        base = {1: "a", 2: "b"}
        out = {1: "a", 3: "c"}
        added, removed = object_set_diff(base, out)
        self.assertEqual((added, removed), ([3], [2]))
        problems, criteria = footprint_problems("x.assets", base, out, {1})
        self.assertTrue(any("object set changed" in p and "+1 -1" in p for p in problems), problems)
        self.assertEqual(criteria["object_set"]["added"], [3])
        self.assertEqual(criteria["object_set"]["removed"], [2])

    def test_clean_footprint_passes(self):
        base = {1: "a", 2: "b", 3: "c"}
        out = {1: "a2", 2: "b", 3: "c"}
        problems, criteria = footprint_problems("x.assets", base, out, {1})
        self.assertEqual(problems, [])
        self.assertEqual(criteria["objects"]["changed_path_ids"], [1])

    def test_unplanned_change_and_missing_target(self):
        base = {1: "a", 2: "b"}
        out = {1: "a", 2: "b2"}
        problems, _ = footprint_problems("x.assets", base, out, {1})
        self.assertTrue(any("no target" in p for p in problems), problems)
        self.assertTrue(any("unchanged" in p for p in problems), problems)


class PlaceholderSignatureTest(unittest.TestCase):
    def test_token_inside_colour_tag_is_counted(self):
        source = "[color=#{t1=ffffff}]{t2=金刚}[/color]"
        dropped = "[color=#ffffff]{t2=금강}[/color]"          # {t1=…} lost inside the tag
        kept = "[color=#{t1=ffffff}]{t2=금강}[/color]"
        self.assertNotEqual(token_signature(source), token_signature(dropped))
        self.assertEqual(token_signature(source), token_signature(kept))

    def test_newline_count_and_numbered_placeholders(self):
        source = "a\nb{t0=1}\n{t1=2}"
        self.assertEqual(token_signature(source)[1], 2)
        self.assertNotEqual(token_signature(source), token_signature("a\nb{t0=1}"))

    def test_dollar_brace_placeholder_is_part_of_the_signature(self):
        source = "${player}님, 안녕\n${count}개"
        self.assertEqual(token_signature(source),
                         token_signature("${player}님, 안녕\n${count}개"))
        self.assertNotEqual(token_signature(source),
                            token_signature("${player}님, 안녕 ${count}개"))
        self.assertNotEqual(token_signature(source),
                            token_signature("${count}님, 안녕\n${count}개"))
        self.assertIn("${player}", token_signature(source)[0])


class XmlWellFormednessTest(unittest.TestCase):
    TABLE = ('<?xml version="1.0" encoding="utf-8"?>\n<doc>\n'
             '  <string name="n0" mz="n0">한국어 값</string>\n'
             '  <string name="n1" mz="n1">[color=#ff0000]{t1=이름}[/color] 표시</string>\n'
             '</doc>')

    def test_table_with_korean_values_parses(self):
        self.assertTrue(xml_well_formed(self.TABLE))
        self.assertTrue(xml_well_formed(self.TABLE.replace("한국어 값", "a &amp; b")))

    def test_raw_angle_bracket_or_ampersand_breaks_the_table(self):
        # values are spliced verbatim, so these must be caught by the parse check
        self.assertFalse(xml_well_formed(self.TABLE.replace("한국어 값", "a < b")))
        self.assertFalse(xml_well_formed(self.TABLE.replace("한국어 값", "a & b")))
        self.assertFalse(xml_well_formed(self.TABLE.replace("</doc>", "")))


class RowValidationTest(unittest.TestCase):
    ROW = {"kind": "pkg:Test_fui", "source": "[color=#ff0000]{t1=名字}[/color]\n显示",
           "korean": "[color=#ff0000]{t1=이름}[/color]\n표시"}

    def test_output_must_match_source_slots_tokens_and_newlines(self):
        source_values = {self.ROW["source"]}
        self.assertIsNone(row_validation(self.ROW, self.ROW["korean"], source_values))
        self.assertEqual(row_validation(self.ROW, self.ROW["korean"], {"다른 값"}),
                         "source mismatch")
        self.assertEqual(row_validation(self.ROW, "다른 값", source_values),
                         "value not applied")
        lost_tag = dict(self.ROW, korean="{t1=이름}\n표시")
        self.assertEqual(row_validation(lost_tag, lost_tag["korean"], source_values),
                         "placeholder mismatch")
        lost_newline = dict(self.ROW, korean="[color=#ff0000]{t1=이름}[/color]표시")
        self.assertEqual(row_validation(lost_newline, lost_newline["korean"], source_values),
                         "placeholder mismatch")


class AddedStringCountTest(unittest.TestCase):
    class Pkg:
        def __init__(self, strings):
            self.strings = strings

    def test_reused_targets_do_not_count_as_new_strings(self):
        base = self.Pkg([b"a", b"b"])
        self.assertEqual(added_string_count(base, base), 0)
        self.assertEqual(added_string_count(base, self.Pkg([b"a", b"b", b"c"])), 1)


class PackageDefaultsTsvTest(unittest.TestCase):
    def test_written_tsv_header_is_readable_by_patch_assets(self):
        import audit_package_defaults

        row = {"kind": "xml:languageCH", "asset": "resources.assets", "path_id": 254,
               "key": "dbfd7hw3eg2t3-n1_eg2t", "source": "自定义", "korean": "사용자 지정",
               "package": "Cheat_fui", "package_path_id": 253,
               "element": "GetAwardLabel/n1_eg2t", "value": "自定义",
               "chinese": True, "shares": 1}
        result = {"correct": [], "stale": [row], "missing": [], "no_value": []}
        with tempfile.TemporaryDirectory(prefix="bs-audit-test-") as tmp:
            tsv = Path(tmp) / "stale.tsv"
            md = Path(tmp) / "stale.md"
            audit_package_defaults.write_lists(result, tsv, md)
            text = tsv.read_text(encoding="utf-8")
            self.assertIn("\nkind\tasset\tpath_id\tkey\tsource\tkorean\n", text)
            rows = load_rows(tsv)
        self.assertEqual(len(rows), 1)
        parsed = rows[0]
        self.assertEqual(parsed["kind"], "pkg:Cheat_fui")
        self.assertEqual(parsed["asset"], "resources.assets")
        self.assertEqual(parsed["path_id"], 253)
        self.assertEqual(parsed["key"], row["key"])
        self.assertEqual(parsed["source"], "自定义")
        self.assertEqual(parsed["korean"], "사용자 지정")


class DataTableTest(unittest.TestCase):
    """The rows are the reviewed contract; keep them self-consistent."""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_rows(DATA)
        cls.xml = [r for r in cls.rows if r["kind"].startswith(XML_FIELD)]
        cls.meta = [r for r in cls.rows if r["kind"] == META_KIND]

    def test_row_kinds_and_counts(self):
        self.assertEqual(len(self.rows), 344)
        self.assertEqual(len(self.xml), 312)
        self.assertEqual(sum(1 for r in self.rows if r["kind"] == "text-font"), 1)
        self.assertEqual(len(self.meta), 0,
                         "the KFTypeTable label is a StreamingAssets table, not a metadata anchor")
        self.assertEqual(sum(1 for r in self.rows if r["kind"].startswith(PKG_KIND)), 31)
        self.assertEqual([r for r in self.rows if r["kind"] == "book-title"], [],
                         "data-set internal names must never be patch targets")

    def test_no_chinese_or_raw_specials_in_korean(self):
        for r in self.xml:
            self.assertIsNone(CJK.search(r["korean"]), r["key"])
            # values are spliced verbatim: an unescaped & or < would break the XML
            self.assertNotIn("&", r["korean"].replace("&amp;", ""), r["key"])
            self.assertNotIn("<", r["korean"], r["key"])

    def test_same_source_means_same_korean(self):
        by_source: dict[str, set[str]] = {}
        for r in self.xml + self.meta:
            by_source.setdefault(r["source"], set()).add(r["korean"])
        conflicts = {s: k for s, k in by_source.items() if len(k) > 1}
        self.assertEqual(conflicts, {}, "identical source text translated differently")

    def test_placeholder_signatures_survive(self):
        for r in self.xml:
            self.assertEqual(token_signature(r["source"]), token_signature(r["korean"]), r["key"])

    def test_meta_rows_keep_their_byte_length(self):
        for r in self.meta:
            self.assertEqual(r["asset"], ASSET_META, r["key"])
            self.assertEqual(len(r["source"].encode("utf-8")), len(r["korean"].encode("utf-8")), r["key"])


class MetadataAnchorTest(unittest.TestCase):
    """Pure byte-level rules for the IL2CPP string-literal anchors."""

    ROWS = [{"kind": META_KIND, "asset": ASSET_META, "path_id": 0, "key": "label",
             "source": "편법마음오행", "korean": "편법심법오행"}]

    @staticmethod
    def blob(copies: int = 3) -> bytes:
        # the metadata heap stores the label run three times, plus a prose sentence
        return ("경맥퇴법편법마음오행전체" * copies).encode() + b"..." + "주로 편법·퇴법·마음에 적용된다".encode()

    def test_anchor_offsets_mark_only_the_rewritten_literal(self):
        self.assertEqual(anchor_offsets("편법마음오행", "편법심법오행"), [(6, 6)])
        self.assertEqual(anchor_offsets("덮기", "삭제"), [(0, 6)])
        self.assertEqual(anchor_offsets("abc", "abc"), [])

    def test_every_copy_is_rewritten_and_nothing_else_changes(self):
        base = self.blob()
        out, applied, skipped = replace_anchors(base, self.ROWS)
        self.assertEqual(skipped, [])
        self.assertEqual(applied, {"label": 3})
        self.assertEqual(len(out), len(base))
        self.assertEqual(anchor_span_problems(base, out, self.ROWS), [])
        starts = find_offsets(base, "편법마음오행".encode())
        self.assertEqual(diff_spans(base, out), [(s + 6, 6) for s in starts])
        self.assertIn("주로 편법·퇴법·마음에 적용된다".encode(), out,
                      "prose that merely mentions the word must stay untouched")

    def test_an_unplanned_change_is_reported(self):
        base = self.blob()
        out, _, _ = replace_anchors(base, self.ROWS)
        broken = bytearray(out)
        broken[0] ^= 0x20
        self.assertTrue(anchor_span_problems(base, bytes(broken), self.ROWS))
        # a length change would break the metadata length table, so it is refused
        with self.assertRaises(PatchError):
            diff_spans(base, out + b"x")

    def test_missing_anchor_is_skipped_not_invented(self):
        rows = [dict(self.ROWS[0], source="없는앵커값!!", korean="없는앵커값!!")]
        out, applied, skipped = replace_anchors(b"plain", rows)
        self.assertEqual((out, applied), (b"plain", {}))
        self.assertEqual(skipped[0]["reason"], "anchor not found")


if __name__ == "__main__":
    unittest.main()
