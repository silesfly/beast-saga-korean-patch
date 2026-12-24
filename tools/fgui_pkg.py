"""FairyGUI binary package: parse element string slots and rewrite string tables.

Beast Saga ships its UI as FairyGUI packages serialised inside the
`resources.assets` TextAssets (`Xxx_fui`).  A package is a header plus a small
index table and seven numbered blocks (`ByteBuffer.Seek`):

  0 dependencies, 1 items, 2 component gear data, 3 atlas sprites,
  4 string table (u32 count, then u16-length UTF-8 entries),
  5 extra string overrides (u16 index + i32 length + bytes),
  6 spare (the game reads component child data from its own per-child tables).

The string table is what the game draws.  `TranslationHelper` only rewrites
*that* table when a `languageXX` XML value matches the element key
(`<pkgId><itemId>-<elementId>[-suffix]`), so a package default that still holds
old text keeps rendering regardless of the XML.  This module resolves a key to
the 2-byte string indices that element reads, appends new strings for changed
text (so a shared index never leaks the change to other elements), and rewrites
the string table block plus every following block offset.

Nothing here guesses: an element is only touched when the value it currently
resolves to equals the recorded source, and `verify` re-parses the rewritten
package and proves that every block and every element value is unchanged apart
from the recorded strings and indices.
"""
from __future__ import annotations

import struct

NULL = 65534
EMPTY = 65533
MAGIC = 0x46475549

I_IMAGE, I_MOVIECLIP, I_SOUND, I_COMPONENT, I_ATLAS, I_FONT, I_SWF, I_MISC = range(8)
I_UNKNOWN, I_SPINE, I_DRAGONE = 8, 9, 10
T_IMAGE, T_MOVIECLIP, T_SWF, T_GRAPH, T_LOADER, T_GROUP, T_TEXT, T_RICHTEXT = range(8)
T_INPUT, T_COMPONENT, T_LIST, T_LABEL, T_BUTTON, T_COMBO, T_PROGRESS, T_SLIDER = range(8, 16)
T_SCROLLBAR, T_TREE, T_LOADER3D = 16, 17, 18

TEXT_TYPES = (T_TEXT, T_RICHTEXT, T_INPUT)


class PkgError(RuntimeError):
    pass


class Buf:
    """Big-endian cursor over the package bytes; every read is bounded.

    A malformed package must fail at once instead of yielding empty values:
    reading past the end raises `PkgError`, so a wrong count (`_read_strings`)
    can no longer spin over an endless run of empty strings.
    """

    __slots__ = ("data", "pos", "end")

    def __init__(self, data, pos=0, end=None):
        if end is None or end > len(data):
            end = len(data)
        if pos < 0 or pos > end:
            raise PkgError(f"cursor {pos} outside the package ({end} bytes)")
        self.data, self.pos, self.end = data, pos, end

    def need(self, n):
        """Raise unless `n` more bytes are available at the cursor."""
        if n < 0:
            raise PkgError(f"negative length {n} at {self.pos}")
        if self.pos + n > self.end:
            raise PkgError(f"read past the end: {n} bytes at {self.pos}, "
                           f"buffer holds {self.end}")
        return self.pos

    def u8(self):
        start = self.need(1)
        v = self.data[start]
        self.pos = start + 1
        return v

    def short(self):
        start = self.need(2)
        v = int.from_bytes(self.data[start:start + 2], "big", signed=True)
        self.pos = start + 2
        return v

    def ushort(self):
        start = self.need(2)
        v = int.from_bytes(self.data[start:start + 2], "big")
        self.pos = start + 2
        return v

    def int(self):
        start = self.need(4)
        v = int.from_bytes(self.data[start:start + 4], "big", signed=True)
        self.pos = start + 4
        return v

    def skip(self, n):
        self.pos = self.need(n) + n

    def until(self, end):
        """A bounded view of the bytes from this cursor to `end`."""
        return Buf(self.data, self.pos, end)

    def raw_string(self):
        n = self.ushort()
        start = self.need(n)
        s = self.data[start:start + n]
        self.pos = start + n
        return s


def index_table(buf, at):
    tmp = buf.pos
    buf.pos = at
    seg = buf.u8()
    use_short = buf.u8() == 1
    offs = [buf.short() if use_short else buf.int() for _ in range(seg)]
    buf.pos = tmp
    return seg, use_short, offs


def block_bounds(data, index_pos, block, end=None, required=False):
    """(start, stop) of `block` in the index table at `index_pos`.

    The index table and every present block offset have to stay inside the
    owning range (`end`: the package, component or child length).  An offset
    that leaves its range is malformed and raises PkgError instead of reading
    into a following block.  An optional block with no offset, or whose offset
    points exactly at the end, is empty and returns None.  A `required` block
    must carry bytes: a missing offset or one pointing at the end raises
    PkgError instead of reading as an empty block.
    """
    if end is None or end > len(data):
        end = len(data)
    if index_pos < 0 or index_pos + 2 > end:
        raise PkgError(f"index table at {index_pos} outside its block ({end} bytes)")
    seg = data[index_pos]
    use_short = data[index_pos + 1] == 1
    width = 2 if use_short else 4
    table_end = index_pos + 2 + width * seg
    if table_end > end:
        raise PkgError(f"index table of {seg} blocks at {index_pos} exceeds its range ({end})")
    offs = []
    for i in range(seg):
        pos = index_pos + 2 + width * i
        offs.append(int.from_bytes(data[pos:pos + width], "big", signed=True))
    for off in offs:
        if off > 0 and index_pos + off > end:
            raise PkgError(f"block offset {off} at {index_pos} exceeds its range ({end})")
    if block >= seg:
        if required:
            raise PkgError(f"required block {block} missing from index table at {index_pos}")
        return None
    off = offs[block]
    if off <= 0:
        if required:
            raise PkgError(f"required block {block} has no offset at {index_pos}")
        return None
    start = index_pos + off
    if start >= end:
        if required:
            raise PkgError(f"required block {block} at {start} points at the end of its range ({end})")
        return None  # an offset at the end marks an empty optional block
    later = [o for o in offs if o > off]
    stop = index_pos + min(later) if later else end
    return start, stop


def seek_at(data, index_pos, block, end=None):
    """Absolute position of `block` inside the index table at `index_pos`."""
    bounds = block_bounds(data, index_pos, block, end)
    return None if bounds is None else bounds[0]


def seek(buf, index_pos, block):
    bounds = block_bounds(buf.data, index_pos, block)
    if bounds is None:
        return False
    buf.pos = bounds[0]
    return True


class Package:
    """Parsed view of one FGUI package held as the full TextAsset bytes."""

    def __init__(self, data: bytes):
        self.data = data
        b = Buf(data)
        if len(data) < 12 or int.from_bytes(data[:4], "big") != MAGIC:
            raise PkgError("not a FairyGUI package")
        b.pos = 4
        self.version = b.int()
        self.compressed = b.u8() == 1
        if self.compressed:
            raise PkgError("compressed packages are not supported")
        self.id = _text(b.raw_string())
        self.name = _text(b.raw_string())
        b.skip(20)
        self.index_pos = b.pos
        self.seg, self.use_short, self.offs = index_table(b, self.index_pos)
        for off in self.offs:
            if off > 0 and self.index_pos + off > len(data):
                raise PkgError(f"{self.name}: block offset {off} outside the package "
                               f"({len(data)} bytes)")
        self.blocks = {i: (self.index_pos + o) for i, o in enumerate(self.offs) if o > 0}
        self.block_sizes = {}
        self.strings: list[bytes] = []
        self.strings_end = None
        self.extras: list[tuple[int, bytes]] = []
        self.slots: list[dict] = []
        self._read_strings()
        self._read_items()
        self._read_elements()

    # --- strings ---------------------------------------------------------
    def _read_strings(self):
        self.strings_end = self.blocks.get(4)
        start, stop = block_bounds(self.data, self.index_pos, 4, required=True)
        self.strings_end = start
        b = Buf(self.data, start, stop)
        n = b.int()
        if n < 0:
            raise PkgError(f"{self.name}: negative string count {n}")
        # Every string costs at least its own 2-byte length prefix, so a count
        # that cannot fit in the bytes of this block after the count itself is
        # rejected before the loop starts instead of running into an endless
        # series of reads (or into the following blocks).
        if n * 2 > b.end - b.pos:
            raise PkgError(f"{self.name}: {n} strings cannot fit in "
                           f"{b.end - b.pos} bytes")
        for _ in range(n):
            self.strings.append(b.raw_string())
        self.strings_end = b.pos
        extra_bounds = block_bounds(self.data, self.index_pos, 5)
        if extra_bounds is not None:
            b2 = Buf(self.data, extra_bounds[0], extra_bounds[1])
            cnt = b2.int()
            if cnt < 0 or cnt * 6 > b2.end - b2.pos:
                raise PkgError(f"{self.name}: extra string count {cnt} does not fit "
                               f"in {b2.end - b2.pos} bytes")
            for _ in range(cnt):
                idx = b2.ushort()
                ln = b2.int()
                raw_start = b2.need(ln)
                self.extras.append((idx, self.data[raw_start:raw_start + ln]))
                b2.pos = raw_start + ln

    def value(self, index):
        if index is None or index < 0 or index >= len(self.strings):
            return None
        return _text(self.strings[index])

    def slot_value(self, slot):
        idx = slot["index"]
        for start, raw in self.extras:
            if start == idx:
                return _text(raw)
        return self.value(idx)

    # --- items -----------------------------------------------------------
    def _s(self, b):
        i = b.ushort()
        if i == NULL:
            return None
        if i == EMPTY:
            return ""
        return self.value(i)

    def _read_items(self):
        self.items = []
        b = self._block_buf(self.index_pos, 1, len(self.data), required=True)
        count = b.short()
        if count < 0:
            raise PkgError(f"{self.name}: negative item count {count}")
        for _ in range(count):
            n = b.int()
            if n < 0 or b.pos + n > b.end:
                raise PkgError(f"{self.name}: item length {n} at {b.pos} exceeds "
                               f"its block ({b.end})")
            nxt = b.pos + n
            ib = b.until(nxt)
            item = {"type": ib.u8()}
            item["id"] = self._s(ib)
            item["name"] = self._s(ib)
            item["path"] = self._s(ib)
            item["file"] = self._s(ib)
            item["exported"] = ib.u8() == 1
            ib.int()  # width
            ib.int()  # height
            t = item["type"]
            if t == I_IMAGE:
                opt = ib.u8()
                if opt == 1:
                    ib.skip(20)
                ib.skip(1)
            elif t == I_MOVIECLIP:
                ib.skip(1)
                item["raw"] = self._sub(ib)
            elif t == I_FONT:
                item["raw"] = self._sub(ib)
            elif t == I_COMPONENT:
                item["objectType"] = ib.u8()
                item["raw"] = self._sub(ib)
            elif t in (I_SPINE, I_DRAGONE):
                ib.skip(8)
            if self.version >= 2:
                branch = self._s(ib)
                if branch is not None:
                    item["name"] = branch + "/" + item["name"]
                for _ in range(ib.u8()):
                    self._s(ib)
                for _ in range(ib.u8()):
                    self._s(ib)
            self.items.append(item)
            b.pos = nxt

    def _sub(self, b):
        n = b.int()
        if n < 0 or b.pos + n > b.end:
            raise PkgError(f"{self.name}: sub-block length {n} at {b.pos} exceeds "
                           f"its range ({b.end})")
        start = b.pos
        b.pos += n
        return (start, n)

    # --- elements --------------------------------------------------------
    def at(self, index_pos: int, block: int):
        """Cursor at `index_pos + block offset`, or None when the block is empty."""
        b = Buf(self.data)
        return b.pos if seek_at(self.data, index_pos, block) is None else None

    def _read_elements(self):
        for item in self.items:
            if item["type"] != I_COMPONENT or not item.get("raw"):
                continue
            start, size = item["raw"]
            try:
                for child in self._children(start, size):
                    self._element(item, child)
            except (IndexError, ValueError, struct.error) as exc:  # pragma: no cover - malformed package
                raise PkgError(f"{self.name}: component {item['name']!r} unreadable: {exc}") from exc

    def _children(self, start, size):
        """Child records of a component item: block 2 of its own mini index table."""
        end = start + size
        if end <= start:
            return []
        b = self._block_buf(start, 2, end)
        if b is None:
            return []
        out = []
        count = b.short()
        if count < 0:
            raise PkgError(f"{self.name}: negative child count {count}")
        for _ in range(count):
            data_len = b.short()
            if data_len < 0:
                raise PkgError(f"{self.name}: negative child length {data_len}")
            child_pos = b.pos
            child_end = child_pos + data_len
            if child_end > b.end:
                raise PkgError(f"{self.name}: component child length {data_len} at "
                               f"{child_pos} exceeds its block ({b.end})")
            out.append({"pos": child_pos, "len": data_len, "end": child_end})
            b.pos = child_end
        return out

    def _slot(self, element, name, pos, end=None):
        limit = len(self.data) if end is None else end
        if pos < 0 or pos + 2 > limit:
            raise PkgError(f"{self.name}: {name} slot at {pos} outside its block ({limit})")
        idx = int.from_bytes(self.data[pos:pos + 2], "big")
        element["fields"][name] = idx
        self.slots.append({"item_id": element["item_id"], "item": element["item"],
                           "element": element["id"], "field": name, "abs": pos,
                           "index": None if idx in (NULL, EMPTY) else idx})

    def _block_buf(self, index_pos, block, end, required=False):
        bounds = block_bounds(self.data, index_pos, block, end, required=required)
        if bounds is None:
            return None
        return Buf(self.data, bounds[0], bounds[1])

    def _slot_text(self, element, b):
        self._slot(element, "text", b.pos, b.end)

    def _element(self, item, child):
        cur = child["pos"]
        end = child.get("end", len(self.data))
        b = self._block_buf(cur, 0, end)
        if b is None:
            return
        base = b.u8()
        b.skip(4)
        eid = b.ushort()
        element = {"item_id": item["id"], "item": item["name"],
                   "id": self.value(eid) if eid not in (NULL, EMPTY) else None,
                   "type": base, "fields": {}}
        if base == T_COMPONENT:
            etype = self._block_buf(cur, 6, end)
            if etype is not None:
                element["type"] = etype.u8()
        self._element_fields(element, cur, element["type"], end)
        return element

    def _element_fields(self, e, cur, etype, end):
        b = self._block_buf(cur, 1, end)
        if b is not None:
            self._slot(e, "tips", b.pos, b.end)
        if etype in TEXT_TYPES:
            b = self._block_buf(cur, 6, end)
            if b is not None:
                self._slot_text(e, b)
            b = self._block_buf(cur, 4, end)
            if b is not None:
                self._slot(e, "prompt", b.pos, b.end)
        elif etype in (T_LABEL, T_BUTTON):
            b = self._block_buf(cur, 6, end)
            if b is not None and b.u8() == etype:
                self._slot_text(e, b)
                if etype == T_BUTTON:
                    self._slot(e, "text-0", b.pos + 2, b.end)
        elif etype == T_COMBO:
            b = self._block_buf(cur, 6, end)
            if b is not None and b.u8() == etype:
                count = b.short()
                if count < 0:
                    raise PkgError(f"{self.name}: negative combo count {count}")
                for k in range(count):
                    nxt = b.ushort() + b.pos
                    if nxt > b.end:
                        raise PkgError(f"{self.name}: combo entry {k} exceeds its block ({b.end})")
                    self._slot(e, f"text-{k}", b.pos, nxt)
                    b.pos = nxt
                self._slot_text(e, b)
        elif etype in (T_LIST, T_TREE):
            b = self._block_buf(cur, 8, end)
            if b is not None:
                b.skip(2)
                count = b.short()
                if count < 0:
                    raise PkgError(f"{self.name}: negative list count {count}")
                for k in range(count):
                    nxt = b.ushort() + b.pos
                    if nxt > b.end:
                        raise PkgError(f"{self.name}: list entry {k} exceeds its block ({b.end})")
                    entry = b.until(nxt)
                    entry.skip(2)
                    if etype == T_TREE:
                        entry.skip(2)
                    self._slot(e, f"text-{k}", entry.pos, nxt)
                    self._slot(e, f"text-{k}-0", entry.pos + 2, nxt)
                    b.pos = nxt
        b = self._block_buf(cur, 2, end)
        if b is not None:
            count = b.short()
            if count < 0:
                raise PkgError(f"{self.name}: negative gear count {count}")
            for _ in range(count):
                nxt = b.ushort() + b.pos
                if nxt > b.end:
                    raise PkgError(f"{self.name}: gear entry exceeds its block ({b.end})")
                entry = b.until(nxt)
                if entry.u8() == 6:
                    entry.skip(2)
                    page_count = entry.short()
                    if page_count < 0:
                        raise PkgError(f"{self.name}: negative gear page count {page_count}")
                    for j in range(page_count):
                        page = entry.ushort()
                        if page not in (NULL, EMPTY):
                            self._slot(e, f"texts_{j}", entry.pos, nxt)
                        entry.skip(2)
                    if entry.u8() == 1:
                        self._slot(e, "texts_def", entry.pos, nxt)
                b.pos = nxt

    # --- block content ---------------------------------------------------
    def block_content(self, index):
        """Bytes of one block: from its offset to the next block's offset."""
        starts = sorted(self.blocks.values())
        start = self.blocks.get(index)
        if start is None:
            return b""
        later = [s for s in starts if s > start]
        return self.data[start:(later[0] if later else len(self.data))]


def _text(raw) -> str:
    return raw.decode("utf-8", "surrogateescape")


def _utf8(value: str) -> bytes:
    return value.encode("utf-8", "surrogateescape")


FIELD_SUFFIX = {"text": "", "prompt": "-prompt", "tips": "-tips", "texts_def": "-texts_def"}


def suffix_of(field: str) -> str | None:
    """Element field name -> translation-key suffix (None when not translatable)."""
    if field in FIELD_SUFFIX:
        return FIELD_SUFFIX[field]
    if field.startswith("texts_"):
        return "-texts_" + field[len("texts_"):]
    if field.startswith("text-"):
        rest = field[len("text-"):]
        if rest.endswith("-0"):
            return f"-{rest[:-2]}-0"
        return "-" + rest
    return None


def key_of(pkg: Package, slot: dict) -> str | None:
    suffix = suffix_of(slot["field"])
    if suffix is None:
        return None
    return f"{pkg.id}{slot['item_id']}-{slot['element']}{suffix}"


def find_slots(pkg: Package, key: str) -> list[dict]:
    """Every slot in this package whose translation key equals `key`."""
    out = []
    for slot in pkg.slots:
        if key_of(pkg, slot) == key:
            out.append(slot)
    return out


def patched_indices(base: Package, out: Package, changes: list[dict], n0: int) -> list[str]:
    """Compare slot lists of the same package before and after a rewrite."""
    problems = []
    if len(base.slots) != len(out.slots):
        problems.append(f"{base.name}: slot count {len(base.slots)} -> {len(out.slots)}")
        return problems
    plan = {c["key"]: c for c in changes}
    for a, b in zip(base.slots, out.slots):
        key = key_of(base, a)
        hit = plan.get(key) if key else None
        if hit is not None:
            if b["index"] != hit["index"]:
                problems.append(f"{base.name}/{key}: index {b['index']} != planned {hit['index']}")
            if out.slot_value(b) != hit["korean"]:
                problems.append(f"{base.name}/{key}: value {out.slot_value(b)!r} != planned")
        elif a["index"] != b["index"]:
            problems.append(f"{base.name}/{a['item_id']}-{a['element']} {a['field']}: "
                            f"index {a['index']} -> {b['index']} without a row")
    # Rows that share one Korean text share one appended string, so count the
    # distinct new indices rather than the rows.
    added = {c["index"] for c in changes if c["index"] >= n0}
    if len(out.strings) != n0 + len(added):
        problems.append(f"{base.name}: string count {len(out.strings)} != {n0 + len(added)}")
    return problems


def verify(base_bytes: bytes, out_bytes: bytes, changes: list[dict]) -> list[str]:
    """Prove the rewritten package differs only in the planned strings and indices.

    `changes` holds one entry per patched row: its translation key, the Korean
    text and the string index the row's slots now point at.  Everything else --
    every other block, every other element value and every pre-existing string
    entry -- must be byte-identical.
    """
    base, out = Package(base_bytes), Package(out_bytes)
    problems = []
    n0 = len(base.strings)
    if out.strings[:n0] != base.strings:
        problems.append(f"{base.name}: existing string entries changed")
    planned = {c["key"]: c for c in changes}
    added = {c["index"]: c["korean"] for c in changes if c["index"] >= n0}
    appended = [_utf8(added[index]) for index in sorted(added)]
    if out.strings[n0:] != appended:
        problems.append(f"{base.name}: appended strings {out.strings[n0:]!r} != {appended!r}")
    for index in sorted(set(base.blocks) | set(out.blocks)):
        bc, oc = base.block_content(index), out.block_content(index)
        if index == 4:
            # The entry count lives in the first four bytes and is rewritten in
            # place; every original entry after it must survive untouched.
            if not oc[4:].startswith(bc[4:]):
                problems.append(f"{base.name}: string block lost its original bytes")
            continue
        if index == 5:
            if out.extras != base.extras:
                problems.append(f"{base.name}: extra string block changed")
            continue
        if index == 1:
            continue  # element string indices live here; checked slot by slot below
        if bc != oc:
            problems.append(f"{base.name}: block {index} changed ({len(bc)} -> {len(oc)} bytes)")
    # inside the items block only the two bytes of a planned index may differ
    if len(base.block_content(1)) != len(out.block_content(1)):
        problems.append(f"{base.name}: items block changed size")
    else:
        allowed = {s["abs"] for s in base.slots if key_of(base, s) in planned}
        bc, oc = base.block_content(1), out.block_content(1)
        start = base.blocks[1]
        for i, (a, b) in enumerate(zip(bc, oc)):
            if a == b:
                continue
            pos = start + i
            if not any(pos in (p, p + 1) for p in allowed):
                problems.append(f"{base.name}: unexpected byte change at items block offset {i}")
    problems.extend(patched_indices(base, out, changes, n0))
    for key, slot_base, slot_out in _same_keys(base, out):
        if key in planned:
            continue
        if base.slot_value(slot_base) != out.slot_value(slot_out):
            problems.append(f"{base.name}/{key}: value changed to {out.slot_value(slot_out)!r}")
    return problems


def _same_keys(base: Package, out: Package):
    for a, b in zip(base.slots, out.slots):
        key = key_of(base, a)
        if key is not None:
            yield key, a, b


def _rebuild_strings(pkg: Package, appended: list[bytes]) -> bytes:
    entries = [struct.pack(">H", len(s)) + s for s in pkg.strings]
    entries += [struct.pack(">H", len(s)) + s for s in appended]
    return struct.pack(">I", len(entries)) + b"".join(entries)


def patch(data: bytes, rows: list[dict], apply: bool = True) -> tuple[bytes, dict, list[dict]]:
    """Append the Korean strings, repoint the matching slots, rewrite block 4.

    A string index is shared by several elements in these packages, so nothing is
    overwritten: the value is appended (once per distinct text) and only the slots
    of the recorded key are pointed at it.
    """
    pkg = Package(data)
    skipped: list[dict] = []
    planned: list[dict] = []       # rows that will change
    appended: list[bytes] = []
    # A target that the package already holds reuses that entry instead of
    # appending a duplicate; the first occurrence wins.
    by_value: dict[str, int] = {}
    for index, entry in enumerate(pkg.strings):
        by_value.setdefault(_text(entry), index)
    for r in rows:
        slots = find_slots(pkg, r["key"])
        if not slots:
            skipped.append({**r, "reason": "key not in package"})
            continue
        values = sorted({pkg.slot_value(s) or "" for s in slots})
        if values != [r["source"]]:
            skipped.append({**r, "reason": "source mismatch", "current": values})
            continue
        if values == [r["korean"]]:
            continue  # already at the recorded target: no rewrite, not a skip
        if not r["korean"]:
            skipped.append({**r, "reason": "empty target"})
            continue
        if r["korean"] in by_value:
            index = by_value[r["korean"]]
        else:
            index = len(pkg.strings) + len(appended)
            if index > 65532:
                raise PkgError(f"{pkg.name}: string table full")
            by_value[r["korean"]] = index
            appended.append(_utf8(r["korean"]))
        planned.append({"key": r["key"], "korean": r["korean"], "index": index,
                        "slots": slots, "abs": slots[0]["abs"]})
    if not planned or not apply:
        return data, {"applied": {}, "planned": [p["key"] for p in planned],
                      "changes": [], "strings_added": 0, "block_delta": 0}, skipped

    new_block = _rebuild_strings(pkg, appended)
    block_start = pkg.blocks[4]
    old_len = pkg.strings_end - block_start
    delta = len(new_block) - old_len
    if delta < 0:
        raise PkgError(f"{pkg.name}: string block shrank")
    insert_at = pkg.strings_end
    data_out = bytearray(data[:insert_at] + new_block[old_len:] + data[insert_at:])
    # The rebuilt block starts with the new entry count, which replaces the old
    # count in place; only the entries after the old end are inserted at `insert_at`.
    data_out[block_start:block_start + 4] = new_block[:4]

    offsets = list(pkg.offs)
    for i, off in enumerate(offsets):
        if off > 0 and pkg.index_pos + off > block_start:
            offsets[i] = off + delta
    if pkg.use_short and max(offsets) > 32767:
        raise PkgError(f"{pkg.name}: short block offsets overflow ({max(offsets)})")
    for i, o in enumerate(offsets):
        pos = pkg.index_pos + 2 + i * (2 if pkg.use_short else 4)
        data_out[pos:pos + (2 if pkg.use_short else 4)] = struct.pack(
            ">h" if pkg.use_short else ">i", o)

    for plan in planned:
        for slot in plan["slots"]:
            pos = slot["abs"] + (delta if slot["abs"] >= insert_at else 0)
            data_out[pos:pos + 2] = struct.pack(">H", plan["index"])
    report = {
        "applied": {p["key"]: {"slots": len(p["slots"]), "index": p["index"]} for p in planned},
        "changes": planned,
        "strings_added": len(appended),
        "block_delta": delta,
    }
    return bytes(data_out), report, skipped
