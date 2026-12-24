"""Tests for the FairyGUI package string-table rewriter.

Run with:  python -m unittest tools/test_fgui_pkg.py

Unity-free: the fixtures are tiny packages built byte by byte in this file, so
the string-table rewrite (append, re-point, shift, offset fix-up) and its
independent verification are exercised without UnityPy or a game install.
"""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import fgui_pkg as F  # noqa: E402

NULL = F.NULL
EMPTY = F.EMPTY
T_TEXT = F.T_TEXT
# A package index table always keeps seven slots (ByteBuffer.Seek); a shorter
# list is padded with zero offsets here so no block position shifts.
SEGMENTS = 7


def _u16(v: int) -> bytes:
    return struct.pack(">H", v)


def _s(text: str) -> bytes:
    raw = text.encode("utf-8")
    return _u16(len(raw)) + raw


def _sindex(index: int) -> bytes:
    return _u16(index)


def index_table(offsets: list[int]) -> bytes:
    return bytes([len(offsets), 0]) + b"".join(struct.pack(">i", o) for o in offsets)


def blocks_with_offsets(blocks: list[bytes | None]) -> bytes:
    """One long-offset index table of `SEGMENTS` slots, then the blocks.

    Every offset is measured from the start of the index table, so the table is
    always `2 + 4*SEGMENTS` bytes wide: passing fewer than seven blocks pads the
    missing slots with 0 (an absent block) instead of shortening the table, which
    used to move every block by 8 bytes.
    """
    if len(blocks) > SEGMENTS:
        raise ValueError(f"{len(blocks)} blocks do not fit {SEGMENTS} slots")
    padded = list(blocks) + [None] * (SEGMENTS - len(blocks))
    table_len = 2 + 4 * SEGMENTS
    offsets, cursor = [], table_len
    for block in padded:
        if block is None:
            offsets.append(0)
        else:
            offsets.append(cursor)
            cursor += len(block)
    pads = b"".join(b for b in padded if b)
    return index_table(offsets) + pads


def build_package(strings: list[str], elements: list[tuple[str, str]] | None = None,
                  pkg_id: str = "ab", pkg_name: str = "Test",
                  item_id: str = "ncomp", item_name: str = "Comp",
                  count_override: int | None = None,
                  entry_len_override: tuple[int, int] | None = None,
                  null_tips: bool = False,
                  child_len_override: int | None = None,
                  component_len_override: int | None = None,
                  slot_overflow: bool = False,
                  tail: bytes = b"\x00\x01trailing") -> bytes:
    """A minimal package: one component item whose children are text fields.

    The string table starts with `strings`; element ids, texts and item names
    reuse the first matching entry, so two elements with the same text really
    share one string index.  The main package keeps a valid empty extras block
    (5) and a trailing block (6) after the string table so the block bounds and
    offset fix-up work on real following bytes.

    `count_override` writes a bogus string count, `entry_len_override`
    (index, length) writes a bogus per-entry length, `null_tips` adds the
    empty tips slot real packages carry (65534), `child_len_override` and
    `component_len_override` overrun the child/component record, and
    `slot_overflow` moves a child's text slot one byte before its range ends.
    """
    elements = elements or [("n5_pnme", "덮기")]
    table = list(strings)
    index_of: dict[str, int] = {}
    for index, value in enumerate(table):
        index_of.setdefault(value, index)

    def table_index(value: str) -> int:
        if value not in index_of:
            index_of[value] = len(table)
            table.append(value)
        return index_of[value]

    item_id_index = table_index(item_id)
    item_name_index = table_index(item_name)
    rebuilt = []
    for i, (name, text) in enumerate(elements):
        block0 = bytes([T_TEXT]) + b"\x00\x00\x00\x00" + _sindex(table_index(name))
        block1 = _sindex(NULL) if null_tips else None
        block6 = _sindex(table_index(text))
        inner = blocks_with_offsets([block0, block1, None, None, None, None, block6])
        if slot_overflow and i == 0:
            bad = bytearray(inner)
            struct.pack_into(">i", bad, 2 + 4 * 6, len(bad) - 1)
            inner = bytes(bad)
        data_len = len(inner)
        if child_len_override is not None and i == 0:
            data_len = child_len_override
        rebuilt.append(_u16(data_len) + inner)
    children = b"".join(rebuilt)
    raw_children = _u16(len(elements)) + children
    component_raw = blocks_with_offsets([None, None, raw_children])
    component_len = len(component_raw)
    if component_len_override is not None:
        component_len = component_len_override
    item = (bytes([F.I_COMPONENT]) + _sindex(table_index(item_id)) + _sindex(table_index(item_name))
            + _sindex(table_index(item_name)) + _sindex(EMPTY)
            + b"\x00" + struct.pack(">i", 10) + struct.pack(">i", 10)
            + b"\x00" + struct.pack(">i", component_len) + component_raw
            + _sindex(NULL) + b"\x00\x00")
    items_block = struct.pack(">h", 1) + struct.pack(">i", len(item)) + item
    parts = []
    for index, value in enumerate(table):
        raw = value.encode("utf-8")
        if entry_len_override and entry_len_override[0] == index:
            parts.append(_u16(entry_len_override[1]) + raw)
        else:
            parts.append(_s(value))
    count = len(table) if count_override is None else count_override
    string_block = struct.pack(">i", count) + b"".join(parts)
    extras_block = struct.pack(">i", 0)
    body = blocks_with_offsets([struct.pack(">h", 0), items_block, None, None,
                                string_block, extras_block, tail])
    header = (b"FGUI" + struct.pack(">i", 7) + b"\x00" + _s(pkg_id) + _s(pkg_name)
              + b"\x00" * 20)
    return header + body


class PackageParseTest(unittest.TestCase):
    def test_fixture_round_trip(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        pkg = F.Package(data)
        self.assertEqual(pkg.id, "ab")
        self.assertEqual(pkg.name, "Test")
        self.assertEqual(pkg.strings[0], b"n5_pnme")
        self.assertEqual(len(pkg.slots), 1)
        self.assertEqual(F.key_of(pkg, pkg.slots[0]), "abncomp-n5_pnme")
        self.assertEqual(pkg.slot_value(pkg.slots[0]), "덮기")
        self.assertFalse(pkg.use_short)

    def test_empty_tips_slot_carries_no_value(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")], null_tips=True)
        pkg = F.Package(data)
        self.assertEqual([s["field"] for s in pkg.slots], ["tips", "text"])
        self.assertIsNone(pkg.slot_value(pkg.slots[0]))
        self.assertEqual(pkg.slot_value(pkg.slots[1]), "덮기")
        self.assertEqual(F.suffix_of("tips"), "-tips")


class PackagePatchTest(unittest.TestCase):
    ROWS = [{"key": "abncomp-n5_pnme", "source": "덮기", "korean": "무"}]

    def test_new_string_is_appended_and_the_slot_repointed(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        out, report, skipped = F.patch(base, self.ROWS)
        self.assertEqual(skipped, [])
        self.assertEqual(report["strings_added"], 1)
        base_pkg = F.Package(base)
        new_index = len(base_pkg.strings)
        self.assertEqual(report["changes"][0]["index"], new_index)
        pkg = F.Package(out)
        self.assertEqual(pkg.strings[:new_index], base_pkg.strings)  # existing entries untouched
        self.assertEqual(pkg.strings[new_index], "무".encode())
        self.assertEqual(pkg.slot_value(pkg.slots[0]), "무")
        self.assertEqual(F.verify(base, out, report["changes"]), [])
        self.assertEqual(len(out), len(base) + 2 + len("무".encode()))

    def test_shared_index_is_not_rewritten_for_other_elements(self):
        base = build_package(["n5_pnme", "n6_pnme", "덮기"],
                             [("n5_pnme", "덮기"), ("n6_pnme", "덮기")])
        pkg = F.Package(base)
        self.assertEqual([s["index"] for s in pkg.slots], [2, 2],
                         "both elements really share one string index")
        rows = [{"key": "abncomp-n5_pnme", "source": "덮기", "korean": "무"}]
        out, report, _ = F.patch(base, rows)
        out_pkg = F.Package(out)
        self.assertEqual([out_pkg.slot_value(s) for s in out_pkg.slots], ["무", "덮기"])
        self.assertEqual([s["index"] for s in out_pkg.slots],
                         [len(pkg.strings), 2])
        self.assertEqual(F.verify(base, out, report["changes"]), [])

    def test_existing_identical_string_is_reused(self):
        base = build_package(["n5_pnme", "덮기", "무"], [("n5_pnme", "덮기")])
        out, report, _ = F.patch(base, self.ROWS)
        self.assertEqual(report["strings_added"], 0)
        self.assertEqual(report["changes"][0]["index"], 2)  # existing "무" entry reused
        self.assertEqual(F.Package(out).slot_value(F.Package(out).slots[0]), "무")
        self.assertEqual(F.verify(base, out, report["changes"]), [])

    def test_blocks_after_the_string_table_move_with_their_offsets(self):
        # The string table grows in the middle of the package, so every block that
        # holds no string index must stay byte-identical and its offset has to
        # move by the same delta; the items block may change only the two planned
        # index bytes (checked by F.verify).  The fixture really has blocks 5 and
        # 6 after block 4.
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        out, report, _ = F.patch(base, self.ROWS)
        base_pkg, out_pkg = F.Package(base), F.Package(out)
        self.assertTrue(base_pkg.block_content(5))
        self.assertTrue(base_pkg.block_content(6))
        self.assertEqual(base_pkg.block_content(4)[4:], out_pkg.block_content(4)[4:]
                         [:len(base_pkg.block_content(4)) - 4])
        self.assertEqual(out_pkg.strings, base_pkg.strings + ["무".encode()])
        delta = out_pkg.strings_end - base_pkg.strings_end
        self.assertEqual(delta, 2 + len("무".encode()))
        for index in (0, 2, 5, 6):
            self.assertEqual(base_pkg.block_content(index), out_pkg.block_content(index), index)
        for index in (5, 6):
            self.assertEqual(out_pkg.offs[index], base_pkg.offs[index] + delta)
            self.assertEqual(out_pkg.blocks[index], base_pkg.blocks[index] + delta)
        self.assertEqual(F.verify(base, out, report["changes"]), [])

    def test_source_mismatch_and_unknown_key_are_skipped_not_invented(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        rows = [{"key": "abncomp-n5_pnme", "source": "없음", "korean": "무"},
                {"key": "abncomp-n7_pnme", "source": "덮기", "korean": "무"}]
        out, report, skipped = F.patch(base, rows)
        self.assertEqual(out, base)
        self.assertEqual(report["changes"], [])
        self.assertEqual(sorted(s["reason"] for s in skipped), ["key not in package", "source mismatch"])
        self.assertEqual(skipped[0]["current"], ["덮기"])

    def test_row_already_at_its_target_is_not_planned_or_skipped(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        rows = [{"key": "abncomp-n5_pnme", "source": "덮기", "korean": "덮기"}]
        out, report, skipped = F.patch(base, rows)
        self.assertEqual(out, base)
        self.assertEqual(report["changes"], [])
        self.assertEqual(skipped, [])
        self.assertEqual(F.verify(base, out, report["changes"]), [])

    def test_verify_catches_an_unplanned_change(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        out, report, _ = F.patch(base, self.ROWS)
        broken = bytearray(out)
        broken[len(broken) - 1] ^= 0x20
        self.assertTrue(F.verify(base, bytes(broken), report["changes"]))
        # a plan that claims a different index is refused too
        wrong = [dict(report["changes"][0], index=1)]
        self.assertTrue(F.verify(base, out, wrong))

    def test_two_rows_sharing_the_same_korean_text_append_once(self):
        base = build_package(["n5_pnme", "n6_pnme", "덮기", "덮기"],
                             [("n5_pnme", "덮기"), ("n6_pnme", "덮기")])
        rows = [{"key": "abncomp-n5_pnme", "source": "덮기", "korean": "무"},
                {"key": "abncomp-n6_pnme", "source": "덮기", "korean": "무"}]
        out, report, _ = F.patch(base, rows)
        self.assertEqual(report["strings_added"], 1)
        self.assertEqual({c["index"] for c in report["changes"]},
                         {len(F.Package(base).strings)})
        self.assertEqual(F.verify(base, out, report["changes"]), [])


class MalformedPackageTest(unittest.TestCase):
    """A broken package must fail at once instead of looping or inventing values."""

    def test_cursor_refuses_to_read_past_the_end(self):
        buf = F.Buf(b"\x00\x01")
        buf.pos = 1
        with self.assertRaises(F.PkgError):
            buf.ushort()
        with self.assertRaises(F.PkgError):
            F.Buf(b"").u8()
        with self.assertRaises(F.PkgError):
            F.Buf(b"abc", 1).skip(3)
        with self.assertRaises(F.PkgError) as caught:
            F.Buf(b"abc", 4)
        self.assertIn("outside the package", str(caught.exception))

    def test_absurd_string_count_is_rejected_before_reading(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             count_override=250_000_000)
        with self.assertRaises(F.PkgError) as caught:
            F.Package(data)
        self.assertIn("cannot fit", str(caught.exception))

    def test_negative_string_count_is_rejected(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")], count_override=-3)
        with self.assertRaises(F.PkgError) as caught:
            F.Package(data)
        self.assertIn("negative string count", str(caught.exception))

    def test_string_entry_longer_than_the_file_is_rejected(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             entry_len_override=(0, 40_000))
        with self.assertRaises(F.PkgError) as caught:
            F.Package(data)
        self.assertIn("read past the end", str(caught.exception))

    def test_string_count_cannot_read_into_following_blocks(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             tail=b"\x00" * 64)
        pkg = F.Package(base)
        block4_remaining = pkg.strings_end - (pkg.blocks[4] + 4)
        count = block4_remaining // 2 + 2  # fits the file, not block 4
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             count_override=count, tail=b"\x00" * 64)
        with self.assertRaisesRegex(F.PkgError, "cannot fit"):
            F.Package(data)

    def test_component_child_length_beyond_its_block_is_rejected(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             child_len_override=1000)
        with self.assertRaisesRegex(F.PkgError, "component child length"):
            F.Package(data)

    def test_component_length_beyond_its_item_is_rejected(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             component_len_override=1_000_000)
        with self.assertRaisesRegex(F.PkgError, "sub-block length"):
            F.Package(data)

    def test_slot_read_past_its_block_end_is_rejected(self):
        data = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")],
                             slot_overflow=True)
        with self.assertRaisesRegex(F.PkgError, "slot at"):
            F.Package(data)

    def test_required_block_pointing_at_the_end_is_rejected(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        index_pos = F.Package(base).index_pos
        end_offset = len(base) - index_pos
        for block in (1, 4):
            broken = bytearray(base)
            struct.pack_into(">i", broken, index_pos + 2 + 4 * block, end_offset)
            with self.assertRaisesRegex(
                    F.PkgError, rf"required block {block} at .* points at the end"):
                F.Package(bytes(broken))

    def test_optional_block_pointing_at_the_end_is_empty(self):
        base = build_package(["n5_pnme", "덮기"], [("n5_pnme", "덮기")])
        index_pos = F.Package(base).index_pos
        broken = bytearray(base)
        struct.pack_into(">i", broken, index_pos + 2 + 4 * 6,
                         len(base) - index_pos)
        pkg = F.Package(bytes(broken))
        self.assertEqual(pkg.block_content(6), b"")

    def test_short_block_list_is_padded_to_seven_slots(self):
        # Five blocks: the index table stays 2 + 4*7 bytes wide, so every block
        # payload keeps the position the parser expects for that slot.
        blocks = [b"\x00", b"\x01\x02", None, b"abcd", b"\x00\x00\x00\x01"]
        body = blocks_with_offsets(blocks)
        table_len = 2 + 4 * SEGMENTS
        self.assertEqual((body[0], body[1]), (SEGMENTS, 0))
        offs = struct.unpack(f">{SEGMENTS}i", body[2:table_len])
        self.assertEqual(tuple(offs), (table_len, table_len + 1, 0, table_len + 3,
                                       table_len + 7, 0, 0))
        self.assertEqual(F.seek_at(body, 0, 4), table_len + 7)
        self.assertIsNone(F.seek_at(body, 0, 6))
        self.assertEqual(body[table_len + 7:], b"\x00\x00\x00\x01")


class SuffixTest(unittest.TestCase):
    def test_field_to_key_suffix(self):
        self.assertEqual(F.suffix_of("text"), "")
        self.assertEqual(F.suffix_of("prompt"), "-prompt")
        self.assertEqual(F.suffix_of("tips"), "-tips")
        self.assertEqual(F.suffix_of("texts_3"), "-texts_3")
        self.assertEqual(F.suffix_of("texts_def"), "-texts_def")
        self.assertEqual(F.suffix_of("text-2"), "-2")
        self.assertEqual(F.suffix_of("text-2-0"), "-2-0")
        self.assertIsNone(F.suffix_of("unknown"))

    def test_rejects_a_non_package(self):
        with self.assertRaises(F.PkgError):
            F.Package(b"<xml>not a package</xml>")


if __name__ == "__main__":
    unittest.main()
