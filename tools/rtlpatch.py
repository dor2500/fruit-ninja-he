"""Patch libil2cpp.so (arm64) so Hebrew renders right-to-left everywhere.

The game has two ways of putting localized text into a TextMeshPro label:
  * I2 Localize components: I2 converts the string to visual order, reverses it
    back and turns on TMP's right-to-left layout.
  * game code: LocalizationManager/LocalizedString returns the visual-order
    string and the code assigns it to the label. If that label also carries an
    I2 Localize component it is in RTL layout already, so the text comes out
    reversed (store cards, loading tips, ...).

The patch makes every path go through one place, TMP_Text.set_text/SetText:
  * if the string contains Hebrew letters it is visual order (I2 fixed it);
    every line is reversed back to logical order, rich-text tags are restored,
    and RTL layout is switched on, so TMP also wraps long lines correctly;
  * otherwise RTL layout is switched off.
I2's own ReverseText step and TextMeshPro_RTLFixer's RTL reset are removed so
they don't undo it.

Addresses are for Fruit Ninja 3.98.6 (908125) arm64; every site is checked
against the expected original bytes before it is changed.
"""
import struct
import sys

DELTA = 0x4000  # vaddr - file offset in the executable segment

SET_TEXT = 0x3C52330        # TMP_Text.set_text(string)
SET_TEXT_B = 0x3C5761C      # TMP_Text.SetText(string, bool)
SET_RTL = 0x3C523EC         # TMP_Text.set_isRightToLeftText(bool)
REVERSE_TEXT = 0x203079C    # I2Utils.ReverseText(string)
CAVE = 0x1EC1890            # DebugMenuAchievements.DumpAchievementState (debug menu only)
CAVE_SIZE = 0x6E4
NOP_SITES = {
    0x2030F34: None,        # LocalizeTarget_TextMeshPro_UGUI.DoLocalize: bl ReverseText
    0x2030220: None,        # LocalizeTarget_TextMeshPro_Label.DoLocalize: bl ReverseText
    0x1F42F5C: None,        # TextMeshPro_RTLFixer.FixText: bl set_isRightToLeftText
}
FIRST_INSN = 0xF81E0FFE     # str x30, [sp, #-0x20]!  (first insn of both hooked methods)

COND = {"eq": 0, "ne": 1, "hs": 2, "lo": 3, "ls": 9, "ge": 10}


class Asm:
    def __init__(self, base):
        self.base, self.items, self.labels = base, [], {}

    def label(self, n):
        self.labels[n] = self.base + 4 * len(self.items)

    def w(self, word):
        self.items.append(word)

    def rel(self, kind, target, extra=0):
        self.items.append((kind, target, extra))

    def assemble(self):
        out = []
        for i, it in enumerate(self.items):
            pc = self.base + 4 * i
            if isinstance(it, int):
                out.append(it)
                continue
            kind, target, extra = it
            dest = self.labels[target] if isinstance(target, str) else target
            off = (dest - pc) // 4
            if kind == "b":
                out.append(0x14000000 | (off & 0x3FFFFFF))
            elif kind == "bl":
                out.append(0x94000000 | (off & 0x3FFFFFF))
            elif kind == "bcond":
                out.append(0x54000000 | ((off & 0x7FFFF) << 5) | COND[extra])
            elif kind == "cbz_x":
                out.append(0xB4000000 | ((off & 0x7FFFF) << 5) | extra)
            elif kind == "cbz_w":
                out.append(0x34000000 | ((off & 0x7FFFF) << 5) | extra)
        return b"".join(struct.pack("<I", x) for x in out)


def stp_pre(a, b, n, imm): return 0xA9800000 | (((imm // 8) & 0x7F) << 15) | (b << 10) | (n << 5) | a
def stp_off(a, b, n, imm): return 0xA9000000 | (((imm // 8) & 0x7F) << 15) | (b << 10) | (n << 5) | a
def ldp_post(a, b, n, imm): return 0xA8C00000 | (((imm // 8) & 0x7F) << 15) | (b << 10) | (n << 5) | a
def ldp_off(a, b, n, imm): return 0xA9400000 | (((imm // 8) & 0x7F) << 15) | (b << 10) | (n << 5) | a
def mov_x(d, m): return 0xAA0003E0 | (m << 16) | d
def movz_w(d, imm): return 0x52800000 | (imm << 5) | d
def add_xi(d, n, imm): return 0x91000000 | (imm << 10) | (n << 5) | d
def sub_xi(d, n, imm): return 0xD1000000 | (imm << 10) | (n << 5) | d
def sub_wi(d, n, imm): return 0x51000000 | (imm << 10) | (n << 5) | d
def add_x_uxtw1(d, n, m): return 0x8B200000 | (m << 16) | (2 << 13) | (1 << 10) | (n << 5) | d
def cmp_wi(n, imm): return 0x7100001F | (imm << 10) | (n << 5)
def cmp_x(n, m): return 0xEB00001F | (m << 16) | (n << 5)
def ldr_wi(t, n, imm): return 0xB9400000 | ((imm // 4) << 10) | (n << 5) | t
def ldrh0(t, n): return 0x79400000 | (n << 5) | t
def ldrh_post(t, n, imm): return 0x78400400 | ((imm & 0x1FF) << 12) | (n << 5) | t
def strh_post(t, n, imm): return 0x78000400 | ((imm & 0x1FF) << 12) | (n << 5) | t
RET, NOP = 0xD65F03C0, 0xD503201F
SP, XZR = 31, 31


def build_cave():
    a = Asm(CAVE)
    # entry for set_text
    a.label("entry_a")
    a.w(stp_pre(29, 30, SP, -16)); a.rel("bl", "common")
    a.w(ldp_post(29, 30, SP, 16)); a.w(FIRST_INSN); a.rel("b", SET_TEXT + 4)
    # entry for SetText(string, bool)
    a.label("entry_b")
    a.w(stp_pre(29, 30, SP, -16)); a.rel("bl", "common")
    a.w(ldp_post(29, 30, SP, 16)); a.w(FIRST_INSN); a.rel("b", SET_TEXT_B + 4)

    # rev(x0 = first char, x1 = end): reverse UTF-16 units in place; uses x0,x1,x9,x10
    a.label("rev")
    a.w(sub_xi(1, 1, 2))
    a.label("rloop")
    a.w(cmp_x(0, 1)); a.rel("bcond", "rdone", "hs")
    a.w(ldrh0(9, 0)); a.w(ldrh0(10, 1))
    a.w(strh_post(10, 0, 2)); a.w(strh_post(9, 1, -2))
    a.rel("b", "rloop")
    a.label("rdone"); a.w(RET)

    # common(x0 = this, x1 = string, x2/x3 = rest): returns x0/x1/x2/x3 for the original
    a.label("common")
    a.w(stp_pre(29, 30, SP, -0x50)); a.w(stp_off(19, 20, SP, 0x10))
    a.w(stp_off(21, 22, SP, 0x20)); a.w(stp_off(23, 24, SP, 0x30)); a.w(stp_off(2, 3, SP, 0x40))
    a.w(mov_x(19, 0)); a.w(mov_x(20, 1))
    a.rel("cbz_x", "nohe", 20)
    a.w(ldr_wi(22, 20, 0x10)); a.w(add_xi(23, 20, 0x14))
    a.label("scan")
    a.rel("cbz_w", "nohe", 22)
    a.w(ldrh_post(9, 23, 2)); a.w(sub_wi(22, 22, 1))
    a.w(sub_wi(9, 9, 0x5D0)); a.w(cmp_wi(9, 0x1A)); a.rel("bcond", "hebrew", "ls")
    a.rel("b", "scan")

    a.label("hebrew")
    a.w(mov_x(0, 20)); a.w(mov_x(1, XZR)); a.rel("bl", REVERSE_TEXT)  # fresh copy (reversed)
    a.rel("cbz_x", "nohe", 0)
    a.w(mov_x(20, 0))
    a.w(add_xi(23, 20, 0x14)); a.w(ldr_wi(21, 20, 0x10)); a.w(add_x_uxtw1(24, 23, 21))
    a.w(mov_x(0, 23)); a.w(mov_x(1, 24)); a.rel("bl", "rev")       # back to visual order
    # reverse each line on its own, keeping the line order
    a.w(mov_x(22, 23)); a.w(mov_x(8, 23))
    a.label("lineloop")
    a.w(cmp_x(8, 24)); a.rel("bcond", "lastseg", "hs")
    a.w(ldrh0(9, 8)); a.w(cmp_wi(9, 0x0A)); a.rel("bcond", "nextc", "ne")
    a.w(mov_x(0, 22)); a.w(mov_x(1, 8)); a.rel("bl", "rev")
    a.w(add_xi(22, 8, 2))
    a.label("nextc")
    a.w(add_xi(8, 8, 2)); a.rel("b", "lineloop")
    a.label("lastseg")
    a.w(mov_x(0, 22)); a.w(mov_x(1, 24)); a.rel("bl", "rev")
    # rich-text tags now read ">gat<": turn each back around
    a.w(mov_x(8, 23))
    a.label("tagloop")
    a.w(cmp_x(8, 24)); a.rel("bcond", "tagdone", "hs")
    a.w(ldrh0(9, 8)); a.w(cmp_wi(9, 0x3E)); a.rel("bcond", "tnext", "ne")
    a.w(add_xi(11, 8, 2))
    a.label("tfind")
    a.w(cmp_x(11, 24)); a.rel("bcond", "tagdone", "hs")
    a.w(ldrh0(9, 11)); a.w(cmp_wi(9, 0x3C)); a.rel("bcond", "tfound", "eq")
    a.w(cmp_wi(9, 0x0A)); a.rel("bcond", "tskip", "eq")
    a.w(add_xi(11, 11, 2)); a.rel("b", "tfind")
    a.label("tfound")
    a.w(mov_x(0, 8)); a.w(add_xi(1, 11, 2)); a.rel("bl", "rev")
    a.w(mov_x(8, 11))
    a.label("tskip")
    a.w(mov_x(8, 11))
    a.label("tnext")
    a.w(add_xi(8, 8, 2)); a.rel("b", "tagloop")
    a.label("tagdone")
    a.w(mov_x(0, 19)); a.w(movz_w(1, 1)); a.w(mov_x(2, XZR)); a.rel("bl", SET_RTL)
    a.rel("b", "finish")

    a.label("nohe")
    a.w(mov_x(0, 19)); a.w(movz_w(1, 0)); a.w(mov_x(2, XZR)); a.rel("bl", SET_RTL)
    a.label("finish")
    a.w(mov_x(0, 19)); a.w(mov_x(1, 20)); a.w(ldp_off(2, 3, SP, 0x40))
    a.w(ldp_off(23, 24, SP, 0x30)); a.w(ldp_off(21, 22, SP, 0x20)); a.w(ldp_off(19, 20, SP, 0x10))
    a.w(ldp_post(29, 30, SP, 0x50)); a.w(RET)
    code = a.assemble()
    assert len(code) <= CAVE_SIZE, hex(len(code))
    return code, a.labels


# I2's ApplyRTLfix hides tags/{0} as "@@" + chr(40000+i) + "@@" while it fixes the line.
# '@' is punctuation, so the fixer splits the marker when punctuation touches it
# ("{0}!") and the tag is never put back. A marker of Hebrew letters is an
# ordinary RTL word to the fixer, and as a palindrome it survives any reversal.
MARK = 0x5E9  # shin
MARK_CMPS = (0x2027610, 0x2027630, 0x2027668, 0x2027684)  # cmp w8, #'@'
MARK_LITERAL = 2533                                       # "@@" in global-metadata


def patch_metadata(meta):
    buf = bytearray(meta)
    lo, ls, do, ds = struct.unpack_from("<4i", buf, 8)
    ln, di = struct.unpack_from("<Ii", buf, lo + 8 * MARK_LITERAL)
    assert ln == 2 and buf[do + di:do + di + 2] == b"@@", "literal moved"
    data = (chr(MARK) * 2).encode("utf-8")       # longer than "@@": put it at the end of the file
    while len(buf) % 4:
        buf.append(0)
    struct.pack_into("<Ii", buf, lo + 8 * MARK_LITERAL, len(data), len(buf) - do)
    buf += data + b"\0" * 4
    return bytes(buf)


def word(buf, va):
    return struct.unpack_from("<I", buf, va - DELTA)[0]


def put(buf, va, w):
    struct.pack_into("<I", buf, va - DELTA, w)


def patch(so_bytes):
    buf = bytearray(so_bytes)
    for va in (SET_TEXT, SET_TEXT_B):
        assert word(buf, va) == FIRST_INSN, f"unexpected code at {va:#x}"
    for va in NOP_SITES:
        assert word(buf, va) >> 26 == 0b100101, f"no bl at {va:#x}"
    assert word(buf, CAVE) != NOP, "cave already used?"
    code, labels = build_cave()
    buf[CAVE - DELTA:CAVE - DELTA + len(code)] = code
    buf[CAVE - DELTA + len(code):CAVE - DELTA + CAVE_SIZE] = struct.pack("<I", 0xD4200000) * ((CAVE_SIZE - len(code)) // 4)
    for va in NOP_SITES:
        put(buf, va, NOP)
    for va in MARK_CMPS:
        assert word(buf, va) == 0x7101011F, f"unexpected cmp at {va:#x}"
        put(buf, va, 0x7100001F | (MARK << 10) | (8 << 5))
    for va, lab in ((SET_TEXT, "entry_a"), (SET_TEXT_B, "entry_b")):
        put(buf, va, 0x14000000 | (((labels[lab] - va) // 4) & 0x3FFFFFF))
    return bytes(buf)


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    open(dst, "wb").write(patch(open(src, "rb").read()))
    print("patched", dst)
