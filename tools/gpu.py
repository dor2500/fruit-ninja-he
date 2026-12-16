"""Turn the classic fruits into graphics cards.

Every classic fruit is drawn from FruitAtlas (2048x1024, a 4x4 grid of
512x256 cells, one per fruit: skin on the left half, cut face on the right).
This module
  * paints an original graphics-card texture (shroud with fans, backplate,
    cut cross-section, RGB strip, PCIe contacts, I/O bracket) into a 256x256
    slot of each fruit's cell, in colors that echo the fruit,
  * replaces the fruit's whole / half / outline meshes with a card-shaped box,
    sized from the original mesh and cut along the same axis as the original
    halves, so the game's slicing still lines up.
All art is drawn here procedurally: no logos, no brand names.
"""
import math
import random
import struct

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from UnityPy.helpers.MeshHelper import MeshHandler

ATLAS = "FruitAtlas"
AW, AH = 2048, 1024
SLOT = 256

# name -> (cell column, cell row from the top, slot column in the cell, scheme)
# scheme: shroud, accent, pcb
FRUITS = {
    "Watermelon":   (0, 0, 0, ((34, 36, 40), (70, 230, 100), (20, 110, 55))),
    "Plum":         (1, 0, 0, ((70, 34, 92), (205, 130, 255), (25, 25, 30))),
    "Lemon":        (2, 0, 0, ((242, 214, 50), (40, 40, 44), (25, 25, 30))),
    "Pineapple":    (3, 0, 0, ((205, 165, 45), (255, 244, 140), (20, 95, 50))),
    "AppleGreen":   (0, 1, 0, ((125, 200, 65), (235, 255, 205), (25, 25, 30))),
    "Banana":       (1, 1, 0, ((250, 222, 70), (70, 55, 25), (20, 100, 55))),
    "Pear":         (2, 1, 0, ((172, 192, 75), (95, 72, 30), (20, 100, 55))),
    "Dragon":       (3, 1, 0, ((232, 45, 145), (130, 255, 130), (25, 25, 30))),
    "Orange":       (0, 2, 0, ((246, 132, 24), (42, 42, 46), (20, 100, 55))),
    "Kiwifruit":    (1, 2, 0, ((112, 82, 44), (145, 225, 65), (20, 100, 55))),
    "Coconut":      (2, 2, 0, ((92, 62, 42), (242, 238, 228), (25, 25, 30))),
    "Passionfruit": (3, 2, 0, ((92, 42, 112), (252, 212, 64), (20, 100, 55))),
    "Lime":         (0, 3, 0, ((62, 172, 62), (22, 62, 22), (25, 25, 30))),
    "Mango":        (1, 3, 0, ((250, 152, 42), (232, 62, 42), (20, 100, 55))),
    "Strawberry":   (1, 3, 1, ((212, 32, 44), (255, 240, 205), (20, 100, 55))),
    "AppleRed":     (2, 3, 1, ((182, 22, 32), (255, 205, 64), (25, 25, 30))),
    "Peach":        (3, 3, 0, ((250, 172, 142), (255, 242, 222), (20, 100, 55))),
}
# 256x256 columns that keep their original pixels: the outline meshes sample a
# dark spot in them, and other variants of these fruits still use them
KEEP = {(2, 3, 0), (3, 2, 1)}

# hardware & tech kind per fruit: gpu, cpu, ram, ssd, cooler, mobo, psu, sbc, sam
HW_KIND = {
    "Watermelon":   "gpu",
    "Dragon":       "floppy",
    "Mango":        "bsod",
    "Orange":       "aichip",
    "Passionfruit": "sam",
    "Lemon":        "cpu",
    "AppleGreen":   "phone",
    "Peach":        "vr",
    "Banana":       "ram",
    "Pineapple":    "server",
    "Strawberry":   "sam_cry",
    "Plum":         "ssd",
    "Kiwifruit":    "keyboard",
    "Lime":         "sbc",
    "Coconut":      "psu",
    "AppleRed":     "cooler",
    "Pear":         "mobo",
}

HW_RATIO = {
    "gpu":      (1.00, 0.46, 0.20),
    "cpu":      (0.76, 0.76, 0.14),
    "ram":      (1.15, 0.30, 0.09),
    "ssd":      (1.05, 0.28, 0.08),
    "cooler":   (0.82, 0.82, 0.24),
    "mobo":     (0.88, 0.84, 0.16),
    "psu":      (0.86, 0.76, 0.42),
    "sbc":      (0.92, 0.62, 0.14),
    "sam":      (0.84, 0.84, 0.26),
    "sam_cry":  (0.84, 0.84, 0.26),
    "aichip":   (0.86, 0.86, 0.16),
    "keyboard": (1.18, 0.42, 0.14),
    "mouse":    (0.82, 0.48, 0.24),
    "phone":    (1.02, 0.52, 0.07),
    "vr":       (0.94, 0.54, 0.36),
    "server":   (1.20, 0.38, 0.22),
    "floppy":   (0.84, 0.88, 0.08),
    "bsod":     (0.88, 0.78, 0.44),
}

# regions inside a slot (x0, y0, x1, y1), image coordinates
R_FRONT = (0, 0, 256, 100)
R_BACK = (0, 100, 256, 160)
R_CUT = (0, 160, 160, 256)
R_TOP = (160, 160, 256, 184)
R_BOTTOM = (160, 184, 256, 208)
R_BRACKET = (160, 208, 256, 232)
R_VENT = (160, 232, 256, 256)

S = 2  # draw at 2x, then downsample


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def draw_fan(d, cx, cy, r, accent, rng):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(18, 18, 20))
    d.ellipse((cx - r * 0.93, cy - r * 0.93, cx + r * 0.93, cy + r * 0.93), fill=(44, 46, 50))
    n = rng.choice((7, 9, 11))
    a0 = rng.random() * math.tau
    for i in range(n):
        a = a0 + i * math.tau / n
        pts = []
        for t in np.linspace(0, 1, 6):
            rr = r * (0.3 + 0.6 * t)
            aa = a + 0.9 * t
            pts.append((cx + rr * math.cos(aa), cy + rr * math.sin(aa)))
        for t in np.linspace(1, 0, 6):
            rr = r * (0.3 + 0.6 * t)
            aa = a + 0.9 * t + 0.42 - 0.12 * t
            pts.append((cx + rr * math.cos(aa), cy + rr * math.sin(aa)))
        d.polygon(pts, fill=(92, 96, 104), outline=(60, 62, 68))
    d.ellipse((cx - r * 0.32, cy - r * 0.32, cx + r * 0.32, cy + r * 0.32), fill=(26, 26, 30))
    d.ellipse((cx - r * 0.2, cy - r * 0.2, cx + r * 0.2, cy + r * 0.2), fill=accent)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=accent, width=max(2, int(r * 0.06)))


def paint_slot(scheme, rng):
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    # front: shroud with fans
    x0, y0, x1, y1 = box(R_FRONT)
    for y in range(y0, y1):
        d.line((x0, y, x1, y), fill=shade(shroud, 1.12 - 0.3 * (y - y0) / (y1 - y0)))
    for k in range(3):  # angular accent cuts
        x = x0 + (k + 0.6) * (x1 - x0) / 3.2
        d.polygon([(x, y0), (x + 26, y0), (x - 30, y1), (x - 56, y1)], fill=shade(shroud, 0.8))
    d.rectangle((x0, y0, x1 - 1, y0 + 6), fill=accent)
    nf = 3 if rng.random() < 0.6 else 2
    r = (y1 - y0) * 0.36
    for i in range(nf):
        cx = x0 + (i + 0.5) * (x1 - x0) / nf
        draw_fan(d, cx, (y0 + y1) / 2 + 4, r, accent, rng)
    d.rectangle((x0, y0, x1 - 1, y1 - 1), outline=shade(shroud, 0.45), width=4)

    # back: backplate
    x0, y0, x1, y1 = box(R_BACK)
    base = mix(shade(shroud, 0.35), (40, 42, 46), 0.6)
    d.rectangle((x0, y0, x1, y1), fill=base)
    for y in range(y0, y1, 3):
        d.line((x0, y, x1, y), fill=shade(base, 1.08 if (y // 3) % 2 else 0.95))
    d.rectangle((x0 + 60, y0 + 22, x1 - 60, y1 - 22), outline=shade(accent, 0.8), width=3)
    for i in range(0, 9):
        d.line((x0 + 80 + i * 40, y0 + 34, x0 + 60 + i * 40, y1 - 34), fill=shade(base, 0.7), width=6)
    for sx, sy in ((x0 + 18, y0 + 18), (x1 - 18, y0 + 18), (x0 + 18, y1 - 18), (x1 - 18, y1 - 18)):
        d.ellipse((sx - 7, sy - 7, sx + 7, sy + 7), fill=(150, 152, 158), outline=(60, 60, 64), width=2)

    # cut cross-section: shroud / fins and heat pipes / PCB / backplate (top to bottom)
    x0, y0, x1, y1 = box(R_CUT)
    h = y1 - y0
    b1, b2, b3 = y0 + int(h * 0.16), y0 + int(h * 0.64), y0 + int(h * 0.80)
    d.rectangle((x0, y0, x1, b1), fill=shroud)
    d.rectangle((x0, y0, x1, y0 + 5), fill=accent)
    d.rectangle((x0, b1, x1, b2), fill=(196, 200, 206))
    for x in range(x0, x1, 9):
        d.line((x, b1, x, b2), fill=(120, 124, 132), width=3)
    for i in range(4):
        cx, cy = x0 + (i + 0.5) * (x1 - x0) / 4, (b1 + b2) / 2 + (10 if i % 2 else -10)
        d.ellipse((cx - 15, cy - 15, cx + 15, cy + 15), fill=(190, 105, 50), outline=(120, 60, 25), width=4)
    d.rectangle((x0, b2, x1, b3), fill=pcb)
    d.rectangle((x0 + 90, b2 + 3, x0 + 210, b3 - 3), fill=(30, 30, 34))
    d.rectangle((x0 + 120, b2 + 8, x0 + 180, b3 - 8), fill=(170, 172, 178))
    for x in range(x0 + 10, x1 - 10, 22):
        if not (x0 + 85 < x < x0 + 215):
            d.rectangle((x, b2 + 6, x + 12, b3 - 6), fill=(25, 25, 28))
    d.rectangle((x0, b3, x1, y1), fill=mix(shade(shroud, 0.35), (40, 42, 46), 0.6))

    # top edge: RGB strip
    x0, y0, x1, y1 = box(R_TOP)
    d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.7))
    for x in range(x0 + 6, x1 - 6):
        t = (x - x0) / (x1 - x0)
        c = tuple(int(127 + 127 * math.sin(math.tau * (t + k / 3))) for k in range(3))
        d.line((x, y0 + 14, x, y1 - 14), fill=mix(c, accent, 0.35))

    # bottom edge: PCB with gold contacts
    x0, y0, x1, y1 = box(R_BOTTOM)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for x in range(x0 + 8, x1 - 8, 8):
        d.rectangle((x, y0 + 10, x + 4, y1 - 10), fill=(232, 190, 70))

    # bracket end: I/O plate
    x0, y0, x1, y1 = box(R_BRACKET)
    d.rectangle((x0, y0, x1, y1), fill=(176, 180, 186))
    for i, w in enumerate((30, 30, 30, 22)):
        px = x0 + 12 + i * 44
        d.rectangle((px, y0 + 14, px + w, y1 - 14), fill=(28, 28, 32), outline=(90, 92, 98), width=2)

    # vent end
    x0, y0, x1, y1 = box(R_VENT)
    d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.8))
    for x in range(x0 + 10, x1 - 10, 16):
        d.rectangle((x, y0 + 10, x + 8, y1 - 10), fill=(20, 20, 24))

    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_cpu_slot(scheme, rng):
    """Desktop CPU: metallic IHS front, gold LGA pad grid back, silicon die cut."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    # front: substrate + nickel-plated IHS heatspreader
    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for px in range(x0 + 12, x1 - 12, 18):
        d.rectangle((px, y0 + 8, px + 8, y0 + 16), fill=(210, 175, 70))
        d.rectangle((px, y1 - 16, px + 8, y1 - 8), fill=(210, 175, 70))
    ix0, iy0, ix1, iy1 = x0 + 48, y0 + 22, x1 - 48, y1 - 22
    for y in range(iy0, iy1):
        f = 1.08 - 0.22 * (y - iy0) / max(1, (iy1 - iy0))
        d.line((ix0, y, ix1, y), fill=shade((186, 192, 200), f))
    d.rectangle((ix0, iy0, ix1, iy1), outline=(110, 115, 122), width=4)
    # etched laser markings on IHS
    d.rectangle((ix0 + 28, iy0 + 24, ix1 - 28, iy0 + 40), fill=accent)
    for k in range(3):
        d.rectangle((ix0 + 36, iy0 + 54 + k * 20, ix1 - 70 - k * 24, iy0 + 64 + k * 20), fill=(72, 76, 84))
    d.polygon([(ix0 + 10, iy1 - 10), (ix0 + 30, iy1 - 10), (ix0 + 10, iy1 - 30)], fill=(235, 190, 50))

    # back: gold LGA contact pad matrix + central SMD caps
    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for y in range(y0 + 10, y1 - 10, 12):
        for x in range(x0 + 14, x1 - 14, 14):
            if (x0 + 150 < x < x1 - 150) and (y0 + 30 < y < y1 - 30):
                continue
            d.rectangle((x, y, x + 8, y + 7), fill=(228, 185, 65))
    d.rectangle((x0 + 156, y0 + 32, x1 - 156, y1 - 32), fill=shade(pcb, 0.7))
    for x in range(x0 + 166, x1 - 170, 20):
        d.rectangle((x, y0 + 44, x + 10, y0 + 58), fill=(175, 140, 95))
        d.rectangle((x, y1 - 58, x + 10, y1 - 44), fill=(175, 140, 95))

    # cut cross-section: IHS + TIM + silicon die + PCB
    x0, y0, x1, y1 = box(R_CUT)
    h = y1 - y0
    b1, b2, b3 = y0 + int(h * 0.25), y0 + int(h * 0.55), y0 + int(h * 0.75)
    d.rectangle((x0, y0, x1, b1), fill=(176, 182, 190))
    d.rectangle((x0, b1, x1, b2), fill=(120, 124, 132))
    d.rectangle((x0 + 70, b1 + 4, x1 - 70, b2 - 2), fill=(55, 80, 130), outline=accent, width=3)
    d.rectangle((x0, b2, x1, y1), fill=pcb)
    for x in range(x0 + 12, x1 - 12, 18):
        d.rectangle((x, y1 - 14, x + 10, y1 - 4), fill=(228, 185, 65))

    # edges
    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=pcb)
        d.rectangle((x0, y0 + 10, x1, y1 - 10), fill=(176, 182, 190))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_ram_slot(scheme, rng):
    """DDR5 RGB RAM stick: angular heatspreader, top RGB bar, gold DIMM pins."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    # front & back: brushed anodized heatspreader + diagonal fins
    for reg in (R_FRONT, R_BACK):
        x0, y0, x1, y1 = box(reg)
        for y in range(y0, y1):
            d.line((x0, y, x1, y), fill=shade(shroud, 1.1 - 0.28 * (y - y0) / max(1, (y1 - y0))))
        for k in range(6):
            cx = x0 + 50 + k * 72
            d.polygon([(cx, y0 + 10), (cx + 34, y0 + 10), (cx + 10, y1 - 10), (cx - 24, y1 - 10)],
                      fill=shade(shroud, 0.72), outline=accent)
        d.rectangle((x0, y0, x1, y0 + 10), fill=accent)
        d.rectangle((x0 + 160, (y0 + y1) // 2 - 14, x1 - 160, (y0 + y1) // 2 + 14), fill=(24, 24, 28), outline=accent, width=3)

    # cut cross-section: heatspreader walls + DRAM chips + PCB
    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.6))
    d.rectangle((x0 + 14, y0 + 28, x1 - 14, y1 - 28), fill=pcb)
    for x in range(x0 + 24, x1 - 40, 44):
        d.rectangle((x, y0 + 40, x + 30, y1 - 40), fill=(25, 25, 30), outline=(90, 95, 105), width=2)

    # top edge: full rainbow RGB diffuser
    x0, y0, x1, y1 = box(R_TOP)
    d.rectangle((x0, y0, x1, y1), fill=(22, 22, 26))
    for x in range(x0 + 4, x1 - 4):
        t = (x - x0) / max(1, (x1 - x0))
        c = tuple(int(127 + 127 * math.sin(math.tau * (t + k / 3))) for k in range(3))
        d.line((x, y0 + 6, x, y1 - 6), fill=c)

    # bottom edge: gold DIMM contact pins
    x0, y0, x1, y1 = box(R_BOTTOM)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for x in range(x0 + 8, x1 - 8, 7):
        if abs(x - (x0 + x1) // 2) < 12:
            continue
        d.rectangle((x, y0 + 8, x + 4, y1 - 6), fill=(235, 195, 65))

    for reg in (R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.75))
        d.rectangle((x0 + 10, y0 + 14, x1 - 10, y1 - 14), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_ssd_slot(scheme, rng):
    """NVMe M.2 SSD: PCB with controller + NAND chips, heatsink label, M-key edge."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    # front: M.2 PCB + controller + 2 NAND packages + copper stripe
    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    d.rectangle((x0 + 18, y0 + 14, x1 - 44, y1 - 14), fill=(28, 30, 36), outline=accent, width=3)
    # controller chip
    d.rectangle((x0 + 36, y0 + 34, x0 + 130, y1 - 34), fill=(160, 165, 172), outline=(70, 72, 78), width=3)
    # NAND flash packages
    for nx in (x0 + 152, x0 + 286):
        d.rectangle((nx, y0 + 28, nx + 112, y1 - 28), fill=(20, 20, 24), outline=(75, 78, 86), width=2)
        d.rectangle((nx + 16, y0 + 48, nx + 96, y0 + 62), fill=accent)
    # M-key gold pins on right
    for y in range(y0 + 22, y1 - 22, 12):
        if y0 + 82 < y < y0 + 106:
            continue
        d.rectangle((x1 - 38, y, x1 - 6, y + 7), fill=(235, 195, 65))

    # back: dark PCB + copper traces + label
    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for x in range(x0 + 24, x1 - 24, 24):
        d.line((x, y0 + 10, x + 16, y1 - 10), fill=shade(pcb, 1.35), width=2)
    d.rectangle((x0 + 110, y0 + 22, x1 - 110, y1 - 22), fill=(225, 225, 230), outline=accent, width=3)

    # cut cross-section: copper heatsink + NAND + PCB
    x0, y0, x1, y1 = box(R_CUT)
    h = y1 - y0
    d.rectangle((x0, y0, x1, y0 + int(h * 0.25)), fill=(195, 110, 55))
    d.rectangle((x0, y0 + int(h * 0.25), x1, y0 + int(h * 0.68)), fill=(28, 28, 34))
    d.rectangle((x0, y0 + int(h * 0.68), x1, y1), fill=pcb)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=pcb)
        d.rectangle((x0 + 8, y0 + 12, x1 - 8, y1 - 12), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_cooler_slot(scheme, rng):
    """RGB PC cooling fan / AIO unit: glowing fan ring, curved blades, radiator cut."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    # front: square fan frame + large central RGB fan
    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.85), outline=accent, width=4)
    for sx, sy in ((x0 + 20, y0 + 20), (x1 - 20, y0 + 20), (x0 + 20, y1 - 20), (x1 - 20, y1 - 20)):
        d.ellipse((sx - 9, sy - 9, sx + 9, sy + 9), fill=(170, 175, 182))
    draw_fan(d, (x0 + x1) / 2, (y0 + y1) / 2, (y1 - y0) * 0.44, accent, rng)

    # back: fan hub struts + spec sticker
    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(26, 28, 32))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for ang in (0.4, 2.0, 3.6, 5.2):
        d.line((cx, cy, cx + 180 * math.cos(ang), cy + 60 * math.sin(ang)), fill=(65, 68, 74), width=12)
    d.ellipse((cx - 40, cy - 40, cx + 40, cy + 40), fill=accent, outline=(220, 220, 225), width=3)

    # cut cross-section: aluminum radiator fins + copper heatpipes
    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(185, 190, 198))
    for x in range(x0, x1, 10):
        d.line((x, y0, x, y1), fill=(105, 110, 118), width=3)
    for i in range(4):
        cx = x0 + (i + 0.5) * (x1 - x0) / 4
        d.ellipse((cx - 16, (y0 + y1) / 2 - 16, cx + 16, (y0 + y1) / 2 + 16),
                  fill=(195, 110, 50), outline=(120, 60, 25), width=4)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=shade(shroud, 0.7))
        d.rectangle((x0 + 10, y0 + 14, x1 - 10, y1 - 14), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def draw_sam_portrait(w: int, h: int, crying: bool = False) -> Image.Image:
    """Draw a stylized cartoon portrait of Sam Altman (normal or crying with tears)."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w // 2, h // 2
    s = min(w, h) / 256.0
    # Background tech halo
    d.ellipse((cx - 118*s, cy - 118*s, cx + 118*s, cy + 118*s), fill=(20, 32, 52, 255), outline=(16, 163, 127, 255), width=max(3, int(6*s)))
    # Shoulders / dark blazer & grey tee
    d.chord((cx - 102*s, cy + 36*s, cx + 102*s, cy + 150*s), 180, 360, fill=(34, 38, 48, 255))
    d.polygon([(cx - 28*s, cy + 52*s), (cx + 28*s, cy + 52*s), (cx + 16*s, cy + 118*s), (cx - 16*s, cy + 118*s)], fill=(195, 200, 210, 255))
    # Neck
    d.rectangle((cx - 20*s, cy + 20*s, cx + 20*s, cy + 62*s), fill=(228, 186, 154, 255))
    # Head
    d.ellipse((cx - 56*s, cy - 78*s, cx + 56*s, cy + 44*s), fill=(240, 198, 166, 255), outline=(190, 145, 115, 255), width=max(1, int(2*s)))
    # Ears
    d.ellipse((cx - 64*s, cy - 26*s, cx - 48*s, cy + 4*s), fill=(230, 185, 152, 255))
    d.ellipse((cx + 48*s, cy - 26*s, cx + 64*s, cy + 4*s), fill=(230, 185, 152, 255))
    # Short swept brown hair
    d.chord((cx - 60*s, cy - 90*s, cx + 60*s, cy - 16*s), 185, 355, fill=(78, 56, 42, 255))
    d.polygon([(cx - 56*s, cy - 42*s), (cx - 42*s, cy - 82*s), (cx + 20*s, cy - 88*s), (cx + 54*s, cy - 48*s), (cx + 28*s, cy - 58*s), (cx - 24*s, cy - 56*s)], fill=(78, 56, 42, 255))
    # Eyebrows
    if crying:
        d.line((cx - 38*s, cy - 28*s, cx - 14*s, cy - 38*s), fill=(62, 44, 32, 255), width=max(2, int(4*s)))
        d.line((cx + 14*s, cy - 38*s, cx + 38*s, cy - 28*s), fill=(62, 44, 32, 255), width=max(2, int(4*s)))
    else:
        d.line((cx - 38*s, cy - 34*s, cx - 14*s, cy - 36*s), fill=(62, 44, 32, 255), width=max(2, int(4*s)))
        d.line((cx + 14*s, cy - 36*s, cx + 38*s, cy - 34*s), fill=(62, 44, 32, 255), width=max(2, int(4*s)))
    # Eyes (blue-grey)
    for ex in (cx - 24*s, cx + 24*s):
        d.ellipse((ex - 9*s, cy - 24*s, ex + 9*s, cy - 10*s), fill=(255, 255, 255, 255))
        d.ellipse((ex - 5*s, cy - 22*s, ex + 5*s, cy - 12*s), fill=(65, 115, 155, 255))
        d.ellipse((ex - 2*s, cy - 19*s, ex + 2*s, cy - 15*s), fill=(20, 20, 25, 255))
    # Big cartoon tears when crying
    if crying:
        for ex in (cx - 24*s, cx + 24*s):
            d.rounded_rectangle((ex - 6*s, cy - 10*s, ex + 6*s, cy + 32*s), radius=int(5*s), fill=(70, 185, 255, 230))
            d.ellipse((ex - 8*s, cy + 26*s, ex + 8*s, cy + 40*s), fill=(120, 215, 255, 245))
    # Signature thin glasses
    gw = max(2, int(3*s))
    d.rounded_rectangle((cx - 42*s, cy - 28*s, cx - 6*s, cy - 4*s), radius=int(6*s), outline=(45, 48, 56, 255), width=gw)
    d.rounded_rectangle((cx + 6*s, cy - 28*s, cx + 42*s, cy - 4*s), radius=int(6*s), outline=(45, 48, 56, 255), width=gw)
    d.line((cx - 6*s, cy - 18*s, cx + 6*s, cy - 18*s), fill=(45, 48, 56, 255), width=gw)
    # Nose & mouth (sad frown when crying, smirk otherwise)
    d.line((cx, cy - 14*s, cx - 3*s, cy + 6*s, cx + 5*s, cy + 8*s), fill=(195, 148, 118, 255), width=max(1, int(2*s)))
    if crying:
        d.arc((cx - 20*s, cy + 16*s, cx + 20*s, cy + 36*s), 195, 345, fill=(140, 60, 60, 255), width=max(2, int(4*s)))
    else:
        d.arc((cx - 20*s, cy + 10*s, cx + 20*s, cy + 28*s), 15, 165, fill=(165, 92, 82, 255), width=max(2, int(3*s)))
    # OpenAI-style emerald hexagon badge on chest
    bx, by = cx + 42*s, cy + 78*s
    d.regular_polygon((bx, by, 14*s), n_sides=6, fill=(16, 163, 127, 255), outline=(255, 255, 255, 255))
    return im


def paint_sam_slot(scheme, rng, always_cry=False):
    """Sam Altman sliceable character: portrait front, crying Sam Altman on back/always_cry."""
    W = SLOT * S
    im = Image.new("RGB", (W, W), (18, 28, 46))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    p_norm = draw_sam_portrait(200, 200, crying=always_cry)
    p_cry = draw_sam_portrait(200, 200, crying=True)
    for reg, portrait in ((R_FRONT, p_norm), (R_BACK, p_cry)):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(18, 28, 46))
        ph = y1 - y0 - 8
        p_res = portrait.resize((ph, ph), Image.LANCZOS)
        im.paste(p_res, ((x0 + x1 - ph) // 2, y0 + 4), p_res)
        d.rectangle((x0, y0, x1 - 1, y1 - 1), outline=(70, 185, 255) if always_cry else (16, 163, 127), width=4)

    # cut cross-section: glowing AI neural core
    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(14, 24, 38))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    for rad, col in ((78, (16, 163, 127)), (54, (40, 220, 175)), (28, (220, 255, 245))):
        d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=col)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(16, 163, 127))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_mobo_slot(scheme, rng):
    """Mini-ITX Motherboard: PCB, CPU socket, VRM heatsinks, PCIe x16 slot, RAM slots."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(26, 28, 34), outline=accent, width=4)
    # VRM heatsinks
    d.rectangle((x0 + 20, y0 + 16, x0 + 90, y1 - 36), fill=(64, 68, 76), outline=accent, width=2)
    d.rectangle((x0 + 100, y0 + 14, x0 + 280, y0 + 48), fill=(64, 68, 76), outline=accent, width=2)
    # CPU Socket
    d.rectangle((x0 + 130, y0 + 62, x0 + 250, y1 - 44), fill=(185, 190, 198), outline=(90, 94, 100), width=4)
    # Dual RAM slots
    for rx in (x0 + 290, x0 + 322):
        d.rectangle((rx, y0 + 24, rx + 18, y1 - 32), fill=(18, 18, 22), outline=accent, width=2)
    # PCIe x16 reinforced slot
    d.rectangle((x0 + 110, y1 - 28, x1 - 40, y1 - 10), fill=(190, 195, 205), outline=(40, 42, 48), width=2)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    for x in range(x0 + 20, x1 - 20, 20):
        d.line((x, y0 + 8, x + 24, y1 - 8), fill=shade(pcb, 1.4), width=2)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=pcb)
    d.rectangle((x0, y0 + 24, x1, y1 - 24), fill=(195, 145, 55))

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(48, 52, 60))
        d.rectangle((x0 + 10, y0 + 12, x1 - 10, y1 - 12), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_psu_slot(scheme, rng):
    """Modular 1600W PSU: fan grille front, modular sockets back, copper coils cut."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(24, 26, 30), outline=accent, width=4)
    draw_fan(d, (x0 + x1) / 2, (y0 + y1) / 2, (y1 - y0) * 0.43, accent, rng)
    for y in range(y0 + 16, y1 - 16, 16):
        d.line((x0 + 120, y, x1 - 120, y), fill=(120, 124, 132), width=3)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(28, 30, 36))
    for i in range(6):
        px = x0 + 36 + i * 74
        d.rectangle((px, y0 + 24, px + 54, y1 - 24), fill=(14, 14, 18), outline=accent, width=3)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(36, 38, 44))
    for cx in (x0 + 80, x0 + 160, x0 + 240):
        d.ellipse((cx - 34, (y0 + y1) // 2 - 34, cx + 34, (y0 + y1) // 2 + 34), fill=(195, 115, 45), outline=(235, 165, 70), width=6)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(28, 30, 36))
        d.rectangle((x0 + 12, y0 + 10, x1 - 12, y1 - 10), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_sbc_slot(scheme, rng):
    """Single-Board Computer (Raspberry Pi style): green PCB, GPIO header, SoC, USB/Ethernet."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (0, 0, 0))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(20, 125, 58), outline=(235, 195, 65), width=4)
    # 40-pin GPIO header
    for gx in range(x0 + 28, x0 + 280, 12):
        d.rectangle((gx, y0 + 12, gx + 6, y0 + 24), fill=(235, 195, 65))
        d.rectangle((gx, y0 + 28, gx + 6, y0 + 40), fill=(235, 195, 65))
    # Broadcom SoC
    d.rectangle((x0 + 150, y0 + 70, x0 + 240, y0 + 150), fill=(185, 190, 198), outline=(50, 52, 58), width=3)
    # USB & Ethernet ports on right
    d.rectangle((x1 - 78, y0 + 20, x1 - 10, y0 + 82), fill=(195, 200, 208), outline=(70, 74, 80), width=3)
    d.rectangle((x1 - 78, y0 + 100, x1 - 10, y1 - 18), fill=(195, 200, 208), outline=(70, 74, 80), width=3)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(16, 98, 46))
    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(20, 125, 58))
    d.rectangle((x0, y0 + 60, x1, y1 - 60), fill=(195, 145, 55))

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(20, 125, 58))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_aichip_slot(scheme, rng):
    """OpenAI / Neural AI Core Chip: dark emerald substrate, glowing hexagonal AI core."""
    W = SLOT * S
    im = Image.new("RGB", (W, W), (12, 22, 30))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    for reg in (R_FRONT, R_BACK):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(16, 28, 36), outline=(16, 163, 127), width=4)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        for dx in (-140, -90, 90, 140):
            d.line((cx + dx, y0 + 14, cx + dx // 2, cy), fill=(24, 110, 88), width=4)
            d.line((cx + dx, y1 - 14, cx + dx // 2, cy), fill=(24, 110, 88), width=4)
        rad = (y1 - y0) * 0.36
        d.regular_polygon((cx, cy, rad), n_sides=6, fill=(16, 163, 127), outline=(220, 255, 240), width=4)
        d.regular_polygon((cx, cy, rad * 0.52), n_sides=6, fill=(12, 24, 32), outline=(80, 245, 200), width=3)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(12, 24, 32))
    d.rectangle((x0 + 20, y0 + 40, x1 - 20, y1 - 40), fill=(16, 163, 127), outline=(200, 255, 240), width=4)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(16, 163, 127))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_keyboard_slot(scheme, rng):
    """Mechanical RGB Keyboard: aluminum deck, keycap rows, rainbow underglow."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (22, 24, 30))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(32, 34, 42), outline=accent, width=4)
    rows = 4
    kw, kh = 28, 30
    for r in range(rows):
        ky = y0 + 22 + r * 40
        for kx in range(x0 + 24, x1 - 36, 36):
            t = (kx - x0) / max(1, (x1 - x0))
            col = tuple(int(127 + 127 * math.sin(math.tau * (t + k / 3))) for k in range(3))
            d.rectangle((kx, ky, kx + kw, ky + kh), fill=(48, 50, 58), outline=col, width=2)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(26, 28, 34))
    d.rectangle((x0 + 140, y0 + 30, x1 - 140, y1 - 30), fill=(180, 184, 192))

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(32, 34, 42))
    d.rectangle((x0, y0 + 48, x1, y1 - 48), fill=pcb)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(28, 30, 36))
        for x in range(x0 + 4, x1 - 4):
            t = (x - x0) / max(1, (x1 - x0))
            c = tuple(int(127 + 127 * math.sin(math.tau * (t + k / 3))) for k in range(3))
            d.line((x, y0 + 10, x, y1 - 10), fill=c)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_mouse_slot(scheme, rng):
    """Wireless RGB Gaming Mouse: matte shell, glowing scroll wheel, optical sensor back."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (18, 20, 26))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(26, 28, 34))
    d.rounded_rectangle((x0 + 36, y0 + 16, x1 - 36, y1 - 16), radius=54, fill=shroud, outline=accent, width=5)
    # Left/right click split + RGB scroll wheel
    d.line((x0 + 180, y0 + 16, x0 + 180, y1 - 16), fill=(18, 18, 22), width=5)
    d.rounded_rectangle((x0 + 82, (y0 + y1) // 2 - 14, x0 + 148, (y0 + y1) // 2 + 14), radius=10, fill=accent)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(22, 24, 30))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    d.ellipse((cx - 22, cy - 22, cx + 22, cy + 22), fill=(230, 40, 50), outline=(120, 124, 132), width=3)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=shroud)
    d.rectangle((x0 + 24, y0 + 36, x1 - 24, y1 - 36), fill=pcb)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=shroud)
        d.rectangle((x0 + 10, y0 + 12, x1 - 10, y1 - 12), fill=accent)
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_phone_slot(scheme, rng):
    """AI Smartphone: edge-to-edge OLED with AI waveform front, triple-cam island back."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (16, 18, 24))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rounded_rectangle((x0 + 8, y0 + 8, x1 - 8, y1 - 8), radius=24, fill=(12, 18, 30), outline=(190, 195, 205), width=4)
    cy = (y0 + y1) // 2
    for x in range(x0 + 32, x1 - 32, 12):
        amp = int(42 * abs(math.sin((x - x0) * 0.04))) + 10
        d.line((x, cy - amp, x, cy + amp), fill=accent, width=6)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=shroud)
    d.rounded_rectangle((x0 + 20, y0 + 16, x0 + 116, y1 - 16), radius=16, fill=(22, 24, 28), outline=(160, 165, 172), width=3)
    for lx, ly in ((x0 + 48, y0 + 38), (x0 + 48, y1 - 38), (x0 + 88, (y0 + y1) // 2)):
        d.ellipse((lx - 14, ly - 14, lx + 14, ly + 14), fill=(35, 65, 110), outline=(200, 205, 215), width=2)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(24, 26, 32))
    d.rectangle((x0 + 16, y0 + 40, x1 - 16, y1 - 40), fill=(40, 140, 110))

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(185, 190, 198))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_vr_slot(scheme, rng):
    """VR / Spatial Headset: curved glass visor, dual cyan lenses inside."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (18, 20, 28))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rounded_rectangle((x0 + 16, y0 + 14, x1 - 16, y1 - 14), radius=42, fill=(22, 28, 42), outline=(210, 215, 225), width=5)
    for lx in (x0 + 150, x1 - 150):
        d.ellipse((lx - 54, (y0 + y1) // 2 - 44, lx + 54, (y0 + y1) // 2 + 44), fill=(24, 165, 210), outline=accent, width=4)

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(32, 34, 42))
    for lx in (x0 + 150, x1 - 150):
        d.ellipse((lx - 42, (y0 + y1) // 2 - 36, lx + 42, (y0 + y1) // 2 + 36), fill=(70, 200, 240), outline=(220, 225, 230), width=4)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(32, 34, 42))
    d.rectangle((x0 + 20, y0 + 36, x1 - 20, y1 - 36), fill=pcb)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(210, 215, 225))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_server_slot(scheme, rng):
    """1U AI Datacenter Server Blade: drive bays, emerald status LEDs, dual SFP+ ports."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (18, 22, 28))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    d.rectangle((x0, y0, x1, y1), fill=(34, 38, 46), outline=(140, 148, 160), width=4)
    for i in range(6):
        bx = x0 + 18 + i * 76
        d.rectangle((bx, y0 + 20, bx + 64, y1 - 20), fill=(20, 22, 26), outline=(80, 86, 96), width=2)
        d.rectangle((bx + 8, y0 + 28, bx + 26, y0 + 38), fill=(16, 220, 140) if i % 2 == 0 else (60, 180, 255))

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(28, 32, 38))
    for rx in range(x0 + 28, x1 - 28, 40):
        d.rectangle((rx, y0 + 20, rx + 26, y1 - 20), fill=(18, 20, 24), outline=accent, width=2)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(30, 34, 40))
    d.rectangle((x0 + 12, y0 + 48, x1 - 12, y1 - 48), fill=(20, 110, 65))

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(38, 42, 50))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_floppy_slot(scheme, rng):
    """Easter Egg: 3.5-inch 1.44MB Retro Floppy Disk with sliding metal shutter."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), (20, 22, 28))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    for reg in (R_FRONT, R_BACK):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0 + 16, y0 + 8, x1 - 16, y1 - 8), fill=(32, 64, 155), outline=(220, 225, 235), width=4)
        # Metal shutter on top
        d.rectangle((x0 + 120, y0 + 8, x0 + 310, y0 + 82), fill=(195, 200, 210), outline=(90, 95, 105), width=3)
        d.rectangle((x0 + 230, y0 + 18, x0 + 286, y0 + 72), fill=(32, 64, 155))
        # White paper label on bottom
        d.rectangle((x0 + 68, y0 + 96, x1 - 68, y1 - 14), fill=(242, 240, 232), outline=(180, 178, 170), width=2)
        d.rectangle((x0 + 68, y0 + 96, x1 - 68, y0 + 114), fill=(220, 55, 55))
        for ly in (y0 + 132, y0 + 154):
            d.line((x0 + 86, ly, x1 - 86, ly), fill=(120, 130, 150), width=4)

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(24, 42, 95))
    d.rectangle((x0 + 12, y0 + 48, x1 - 12, y1 - 48), fill=(50, 35, 28))

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(32, 64, 155))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def paint_bsod_slot(scheme, rng):
    """Easter Egg: Retro CRT Monitor showing a Blue Screen of Death ':('."""
    W = SLOT * S
    im = Image.new("RGB", (W, W), (20, 22, 28))
    d = ImageDraw.Draw(im)

    def box(r):
        return tuple(v * S for v in r)

    x0, y0, x1, y1 = box(R_FRONT)
    # Beige retro CRT bezel
    d.rounded_rectangle((x0 + 12, y0 + 8, x1 - 12, y1 - 8), radius=18, fill=(212, 206, 188), outline=(140, 135, 120), width=4)
    # BSOD blue screen
    sx0, sy0, sx1, sy1 = x0 + 36, y0 + 24, x1 - 36, y1 - 24
    d.rectangle((sx0, sy0, sx1, sy1), fill=(12, 105, 205))
    # Sad face ':(' in white
    d.ellipse((sx0 + 38, sy0 + 34, sx0 + 52, sy0 + 48), fill=(255, 255, 255))
    d.ellipse((sx0 + 38, sy0 + 74, sx0 + 52, sy0 + 88), fill=(255, 255, 255))
    d.arc((sx0 + 62, sy0 + 26, sx0 + 106, sy0 + 96), 110, 250, fill=(255, 255, 255), width=7)
    # Fake error lines
    for ly in (sy0 + 34, sy0 + 56, sy0 + 78, sy0 + 100):
        d.rectangle((sx0 + 118, ly, sx1 - 32, ly + 10), fill=(225, 240, 255))

    x0, y0, x1, y1 = box(R_BACK)
    d.rectangle((x0, y0, x1, y1), fill=(195, 188, 170))
    for vx in range(x0 + 48, x1 - 48, 22):
        d.rectangle((vx, y0 + 28, vx + 10, y1 - 28), fill=(65, 62, 56))

    x0, y0, x1, y1 = box(R_CUT)
    d.rectangle((x0, y0, x1, y1), fill=(30, 32, 38))
    d.ellipse(((x0 + x1) // 2 - 48, (y0 + y1) // 2 - 48, (x0 + x1) // 2 + 48, (y0 + y1) // 2 + 48), fill=(195, 120, 50), outline=(235, 165, 70), width=6)

    for reg in (R_TOP, R_BOTTOM, R_BRACKET, R_VENT):
        x0, y0, x1, y1 = box(reg)
        d.rectangle((x0, y0, x1, y1), fill=(205, 198, 180))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


PAINTERS = {
    "gpu": paint_slot,
    "cpu": paint_cpu_slot,
    "ram": paint_ram_slot,
    "ssd": paint_ssd_slot,
    "cooler": paint_cooler_slot,
    "mobo": paint_mobo_slot,
    "psu": paint_psu_slot,
    "sbc": paint_sbc_slot,
    "sam": paint_sam_slot,
    "sam_cry": lambda scheme, rng: paint_sam_slot(scheme, rng, always_cry=True),
    "aichip": paint_aichip_slot,
    "keyboard": paint_keyboard_slot,
    "mouse": paint_mouse_slot,
    "phone": paint_phone_slot,
    "vr": paint_vr_slot,
    "server": paint_server_slot,
    "floppy": paint_floppy_slot,
    "bsod": paint_bsod_slot,
}


def paint_chunks(scheme, rng):
    """Right half of a cell: board chunks (jiblets and pieces sample it)."""
    shroud, accent, pcb = scheme
    W = SLOT * S
    im = Image.new("RGB", (W, W), pcb)
    d = ImageDraw.Draw(im)
    for _ in range(60):
        x, y = rng.randrange(W), rng.randrange(W)
        d.line((x, y, x + rng.randrange(-120, 120), y), fill=(200, 170, 70), width=4)
        d.line((x, y, x, y + rng.randrange(-120, 120)), fill=(200, 170, 70), width=4)
    for _ in range(14):
        w, h = rng.randrange(30, 110), rng.randrange(30, 110)
        x, y = rng.randrange(W - w), rng.randrange(W - h)
        d.rectangle((x, y, x + w, y + h), fill=(24, 24, 28), outline=(80, 80, 88), width=3)
    d.rectangle((W * 0.3, W * 0.3, W * 0.7, W * 0.7), fill=(30, 30, 34), outline=accent, width=6)
    d.rectangle((W * 0.38, W * 0.38, W * 0.62, W * 0.62), fill=(175, 178, 184))
    return im.resize((SLOT, SLOT), Image.LANCZOS)


def slot_origin(col, row, half):
    return col * 512 + half * 256, row * 256


def paint_atlas(orig):
    atlas = orig.convert("RGB").copy()
    rng = random.Random(2026)
    for name, (col, row, half, scheme) in FRUITS.items():
        x, y = slot_origin(col, row, half)
        painter = PAINTERS[HW_KIND.get(name, "gpu")]
        atlas.paste(painter(scheme, rng), (x, y))
    for name, (col, row, half, scheme) in FRUITS.items():
        other = 1 - half
        if (col, row, other) in KEEP or any(v[:3] == (col, row, other) for v in FRUITS.values()):
            continue
        x, y = slot_origin(col, row, other)
        atlas.paste(paint_chunks(scheme, rng), (x, y))
    return atlas


# ---------------------------------------------------------------- meshes

def region_uv(slot_xy, reg, inset=2):
    sx, sy = slot_xy
    x0, y0, x1, y1 = reg
    u0, u1 = (sx + x0 + inset) / AW, (sx + x1 - inset) / AW
    v0, v1 = 1 - (sy + y1 - inset) / AH, 1 - (sy + y0 + inset) / AH
    return u0, v0, u1, v1


def card_faces(lo, hi, axes, uvs, cut_side=None):
    """Box from lo to hi (3-vectors). axes = (a, b, c): length, height, thickness.
    Returns a list of quads: (4 corners, normal, 4 uvs)."""
    a, b, c = axes
    quads = []

    def corner(av, bv, cv):
        p = [0.0, 0.0, 0.0]
        p[a], p[b], p[c] = av, bv, cv
        return p

    def quad(fixed_axis, side, reg_uv, along_u, along_v):
        # along_u / along_v: (axis, flip) mapped to the uv rectangle
        u0, v0, u1, v1 = reg_uv
        n = [0.0, 0.0, 0.0]
        n[fixed_axis] = 1.0 if side else -1.0
        val = hi[fixed_axis] if side else lo[fixed_axis]
        pts, tex = [], []
        for su, sv in ((0, 0), (1, 0), (1, 1), (0, 1)):
            p = [0.0, 0.0, 0.0]
            p[fixed_axis] = val
            au, fu = along_u
            av_, fv = along_v
            p[au] = (hi[au] if su else lo[au]) if not fu else (lo[au] if su else hi[au])
            p[av_] = (hi[av_] if sv else lo[av_]) if not fv else (lo[av_] if sv else hi[av_])
            pts.append(p)
            tex.append((u0 + (u1 - u0) * su, v0 + (v1 - v0) * sv))
        quads.append((pts, n, tex))

    quad(c, True, uvs["front"], (a, False), (b, False))
    quad(c, False, uvs["back"], (a, True), (b, False))
    quad(b, True, uvs["top"], (a, False), (c, False))
    quad(b, False, uvs["bottom"], (a, False), (c, False))
    for side in (True, False):
        if cut_side is not None and side == cut_side:
            quad(a, side, uvs["cut"], (b, False), (c, False))
        else:
            quad(a, side, uvs["bracket"] if side else uvs["vent"], (b, False), (c, False))
    return quads


def build_mesh(quads, winding):
    pos, nrm, uv, idx = [], [], [], []
    for pts, n, tex in quads:
        base = len(pos)
        pos += pts
        nrm += [n] * 4
        uv += tex
        p = np.array(pts)
        tri = [(0, 1, 2), (0, 2, 3)]
        cr = np.cross(p[1] - p[0], p[2] - p[0])
        if (np.dot(cr, n) > 0) != (winding > 0):
            tri = [(0, 2, 1), (0, 3, 2)]
        for t in tri:
            idx += [base + i for i in t]
    return np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32), np.array(idx, np.uint16)


def mesh_arrays(m):
    h = MeshHandler(m)
    h.process()
    cnt = m.m_VertexData.m_VertexCount

    def arr(x, k):
        return np.array(x, float).reshape(cnt, -1)[:, :k] if x else None
    v, uv, col, n = arr(h.m_Vertices, 3), arr(h.m_UV0, 2), arr(h.m_Colors, 4), arr(h.m_Normals, 3)
    tris = np.array(h.m_IndexBuffer, int).reshape(-1, 3) if h.m_IndexBuffer else None
    return v, uv, col, n, tris


def winding_of(v, n, tris):
    if n is None or tris is None or len(tris) == 0:
        return 1
    a, b, c = v[tris[:, 0]], v[tris[:, 1]], v[tris[:, 2]]
    cr = np.cross(b - a, c - a)
    s = np.sum(cr * (n[tris[:, 0]] + n[tris[:, 1]] + n[tris[:, 2]]))
    return 1 if s > 0 else -1


def write_mesh(obj, tree, pos, nrm, uv, idx, colors):
    has_col = colors is not None
    stride = 12 + 12 + (4 if has_col else 0) + 8
    n = len(pos)
    buf = bytearray()
    for i in range(n):
        buf += struct.pack("<3f", *pos[i]) + struct.pack("<3f", *nrm[i])
        if has_col:
            buf += bytes(int(max(0, min(255, round(x)))) for x in colors[i])
        buf += struct.pack("<2f", *uv[i])
    assert len(buf) == stride * n
    vd = tree["m_VertexData"]
    chans = vd["m_Channels"]
    for ch in chans:
        ch.update(stream=0, offset=0, format=0, dimension=0)
    chans[0].update(offset=0, format=0, dimension=3)
    chans[1].update(offset=12, format=0, dimension=3)
    off = 24
    if has_col:
        chans[3].update(offset=24, format=2, dimension=4)
        off = 28
    chans[4].update(offset=off, format=0, dimension=2)
    vd["m_VertexCount"] = n
    vd["m_DataSize"] = bytes(buf)
    lo, hi = pos.min(0), pos.max(0)
    center, ext = (lo + hi) / 2, (hi - lo) / 2
    aabb = {"m_Center": dict(zip("xyz", map(float, center))), "m_Extent": dict(zip("xyz", map(float, ext)))}
    tree["m_IndexFormat"] = 0
    tree["m_IndexBuffer"] = list(idx.astype("<u2").tobytes())
    sm = tree["m_SubMeshes"][0]
    sm.update(firstByte=0, indexCount=len(idx), topology=0, baseVertex=0, firstVertex=0, vertexCount=n, localAABB=aabb)
    tree["m_SubMeshes"] = [sm]
    tree["m_LocalAABB"] = aabb
    if "m_StreamData" in tree:
        tree["m_StreamData"].update(offset=0, size=0, path="")
    for k in ("m_BakedConvexCollisionMesh", "m_BakedTriangleCollisionMesh"):
        if k in tree:
            tree[k] = b"" if isinstance(tree[k], (bytes, bytearray)) else []
    obj.save_typetree(tree)


def classify(name):
    """-> (fruit, part) with part in whole/half_a/half_b/outline/outline_a/outline_b, or None."""
    for f in FRUITS:
        if not name.startswith(f):
            continue
        rest = name[len(f):]
        table = {"Whole": "whole", "Half1": "half_a", "HalfTop": "half_a", "Half2": "half_b",
                 "HalfBottom": "half_b", "Outline": "outline", "Half1Outline": "outline_a",
                 "Half2Outline": "outline_b"}
        if rest in table:
            return f, table[rest]
    return None


def nearest_colors(src_v, src_c, dst_v):
    d = ((dst_v[:, None, :] - src_v[None, :, :]) ** 2).sum(-1)
    return src_c[d.argmin(1)]


def apply(env, log=print, mode="3D"):
    objs = [o for o in env.objects if o.type.name == "Mesh"]
    groups = {}
    for o in objs:
        c = classify(o.peek_name())
        if c:
            groups.setdefault(c[0], []).append((o, c[1]))

    # atlas
    tex = [o for o in env.objects if o.type.name == "Texture2D" and o.peek_name() == ATLAS]
    assert len(tex) == 1, len(tex)
    t = tex[0].read()
    atlas = paint_atlas(t.image)
    t.set_image(atlas, target_format=45, mipmap_count=t.m_MipCount)  # ETC2_RGB
    t.save()

    # Replace Sensei dialogue/avatar portraits with Sam Altman
    sam_count = 0
    for o in env.objects:
        if o.type.name == "Texture2D" and o.peek_name() in ("DialogueSensei01", "DialogueSensei03", "AvatarSensei"):
            st = o.read()
            sam_im = draw_sam_portrait(st.m_Width, st.m_Height, crying=(o.peek_name() == "DialogueSensei03"))
            st.set_image(sam_im, target_format=st.m_TextureFormat, mipmap_count=st.m_MipCount)
            st.save()
            sam_count += 1
    log(f"  Sam Altman Sensei portraits replaced: {sam_count}")

    # Replace leaderboard rival avatars with AI model badges (GPT-5, Claude, Gemini)
    rival_colors = {
        "AvatarKatsuro": ((16, 163, 127), 6),  # GPT-5 emerald hex
        "AvatarMari":    ((218, 119, 86), 8),  # Claude warm coral spark
        "AvatarRinjin":  ((66, 133, 244), 4),  # Gemini blue star
    }
    for o in env.objects:
        if o.type.name == "Texture2D" and o.peek_name() in rival_colors:
            rt = o.read()
            rw, rh = rt.m_Width, rt.m_Height
            col, sides = rival_colors[o.peek_name()]
            rim = Image.new("RGBA", (rw, rh), (16, 20, 30, 255))
            rd = ImageDraw.Draw(rim)
            rd.regular_polygon((rw // 2, rh // 2, min(rw, rh) * 0.38), n_sides=sides, fill=col + (255,), outline=(255, 255, 255, 255), width=max(2, rw // 32))
            rt.set_image(rim, target_format=rt.m_TextureFormat, mipmap_count=rt.m_MipCount)
            rt.save()
    log("  AI rival avatars replaced")

    # Replace Bomb texture with Rogue AI / Bug Virus eye
    for o in env.objects:
        if o.type.name == "Texture2D" and o.peek_name() == "Bomb":
            bt = o.read()
            bw, bh = bt.m_Width, bt.m_Height
            bim = Image.new("RGBA", (bw, bh), (18, 16, 22, 255))
            bd = ImageDraw.Draw(bim)
            for y in range(0, bh, max(8, bh // 16)):
                bd.line((0, y, bw, y), fill=(48, 14, 22, 255), width=max(2, bh // 64))
            for x in range(0, bw, max(8, bw // 16)):
                bd.line((x, 0, x, bh), fill=(48, 14, 22, 255), width=max(2, bw // 64))
            cx, cy = bw // 2, bh // 2
            r = min(bw, bh) * 0.24
            bd.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(180, 20, 30, 255), outline=(255, 90, 90, 255), width=max(3, int(r * 0.14)))
            bd.ellipse((cx - r * 0.45, cy - r * 0.45, cx + r * 0.45, cy + r * 0.45), fill=(255, 220, 120, 255))
            bt.set_image(bim, target_format=bt.m_TextureFormat, mipmap_count=bt.m_MipCount)
            bt.save()
            log("  Rogue AI Bomb texture replaced")
            break

    # Enhance BGMountainDojo with Cyber AI Datacenter skyline
    for o in env.objects:
        if o.type.name == "Texture2D" and o.peek_name() == "BGMountainDojo":
            dt = o.read()
            dw, dh = dt.m_Width, dt.m_Height
            dim = Image.new("RGBA", (dw, dh), (10, 18, 32, 255))
            dd = ImageDraw.Draw(dim)
            for y in range(dh):
                t = y / max(1, dh - 1)
                dd.line((0, y, dw, y), fill=(int(8 + 14 * t), int(18 + 38 * t), int(34 + 46 * t), 255))
            rng = random.Random(42)
            for bx in range(0, dw, 48):
                bh_r = rng.randint(int(dh * 0.28), int(dh * 0.72))
                dd.rectangle((bx + 2, dh - bh_r, bx + 42, dh), fill=(14, 24, 38, 255), outline=(16, 163, 127, 140), width=1)
                for ly in range(dh - bh_r + 10, dh - 8, 14):
                    if rng.random() < 0.55:
                        dd.rectangle((bx + 8, ly, bx + 34, ly + 4), fill=(24, 210, 165, 190))
            dt.set_image(dim, target_format=dt.m_TextureFormat, mipmap_count=dt.m_MipCount)
            dt.save()
            log("  Cyber AI Dojo background replaced")
            break

    done = 0
    for fruit, items in groups.items():
        col, row, half, _ = FRUITS[fruit]
        slot = slot_origin(col, row, half)
        uvs = {k: region_uv(slot, r) for k, r in (("front", R_FRONT), ("back", R_BACK), ("cut", R_CUT),
               ("top", R_TOP), ("bottom", R_BOTTOM), ("bracket", R_BRACKET), ("vent", R_VENT))}
        data = {}
        for o, part in items:
            m = o.read()
            data[o.path_id] = (o, part, m, *mesh_arrays(m))
        # skip variants that use another texture (uv spread over the whole image)
        def own(d):
            uv = d[4]
            return uv is not None and (uv.max(0) - uv.min(0)).max() < 0.7
        wholes = [d for d in data.values() if d[1] == "whole" and own(d)]
        if not wholes:
            log(f"  {fruit}: no atlas mesh, skipped")
            continue
        wv = np.concatenate([d[3] for d in wholes])
        lo, hi = wv.min(0), wv.max(0)
        center, ext = (lo + hi) / 2, (hi - lo) / 2
        ha = [d for d in data.values() if d[1] == "half_a" and own(d)]
        hb = [d for d in data.values() if d[1] == "half_b" and own(d)]
        if ha and hb:
            ca = np.concatenate([d[3] for d in ha]).mean(0)
            cb = np.concatenate([d[3] for d in hb]).mean(0)
            a = int(np.argmax(np.abs(ca - cb)))
            cut = (ca[a] + cb[a]) / 2
            a_is_hi = ca[a] > cb[a]
        else:
            a, cut, a_is_hi = int(np.argmax(ext)), center[int(np.argmax(ext))], True
        others = [i for i in range(3) if i != a]
        b = max(others, key=lambda i: ext[i])
        c = [i for i in others if i != b][0]
        e = sorted(ext)
        L = 2.2 * math.sqrt(e[2] * e[1])  # long fruits (banana) get a moderate card
        ra, rb, rc = HW_RATIO[HW_KIND.get(fruit, "gpu")]
        if str(mode).upper() == "2D":
            rc = 0.015  # ultra-thin flat 2D arcade card mode
        size = [0.0, 0.0, 0.0]
        size[a], size[b], size[c] = L * ra, L * rb, L * rc
        clo = center - np.array(size) / 2
        chi = center + np.array(size) / 2
        clo[a], chi[a] = center[a] - L / 2, center[a] + L / 2
        cut = min(max(cut, clo[a] + L * 0.2), chi[a] - L * 0.2)
        winding = winding_of(wholes[0][3], wholes[0][6], wholes[0][7])
        outline_uv = None
        for d in data.values():
            if d[1].startswith("outline") and d[4] is not None:
                vals, counts = np.unique(np.round(d[4], 4), axis=0, return_counts=True)
                outline_uv = vals[counts.argmax()]
                break
        for pid, (o, part, m, v, uv, colv, nv, tris) in data.items():
            if not part.startswith("outline") and not own(data[pid]):
                continue
            if part.startswith("outline") and uv is not None and (uv.max(0) - uv.min(0)).max() >= 0.7 \
                    and fruit != "Pineapple":
                continue
            plo, phi = clo.copy(), chi.copy()
            cut_side = None
            kind = part.replace("outline_", "half_") if part != "outline" else "whole"
            if kind == "half_a" or kind == "half_b":
                upper = (kind == "half_a") == a_is_hi
                if upper:
                    plo[a] = cut
                    cut_side = False
                else:
                    phi[a] = cut
                    cut_side = True
            if part.startswith("outline"):
                pad = L * 0.035
                plo, phi = plo - pad, phi + pad
            quads = card_faces(plo, phi, (a, b, c), uvs, cut_side)
            pos, nrm, uvn, idx = build_mesh(quads, winding)
            if part.startswith("outline"):
                ouv = outline_uv if outline_uv is not None else np.array([0.615, 0.015])
                uvn = np.tile(np.array(ouv, np.float32), (len(pos), 1))
            colors = nearest_colors(v, colv, pos) if colv is not None else None
            write_mesh(o, o.read_typetree(), pos, nrm, uvn, idx, colors)
            done += 1
        log(f"  {fruit}: cut axis {'xyz'[a]}, card {L:.2f}")
    log(f"  {done} meshes replaced")
    return done


if __name__ == "__main__":
    import sys
    import UnityPy
    env = UnityPy.load(sys.argv[1])
    t = [o for o in env.objects if o.type.name == "Texture2D" and o.peek_name() == ATLAS][0].read()
    paint_atlas(t.image).save(sys.argv[2])
    print("atlas preview ->", sys.argv[2])
