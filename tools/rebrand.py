"""Rename the game (personal joke build): launcher label, in-game name, menu logo.

The logo is lettering drawn here with a system font; nothing of the original
logo art is kept.
"""
import struct

from PIL import Image, ImageDraw, ImageFilter, ImageFont

APP_NAME = "פדיקור לסם אלטמן"
LOGO_RIGHT = "פדיקור"     # first word(s), drawn in the right-hand logo sprite
LOGO_LEFT = "לסם אלטמן"         # second word, left-hand sprite
FONT = "C:/Windows/Fonts/ahronbd.ttf"
OLD_LABEL = "Fruit Ninja"

# sprite texture name -> (word, style)
LOGOS = {"LogoNinja": (LOGO_RIGHT, "color"), "LogoFruit": (LOGO_LEFT, "steel")}
TINY = "LogoTiny"
LETTER_COLORS = [(150, 70, 200), (225, 45, 55), (250, 140, 30), (245, 210, 40),
                 (120, 200, 60), (40, 180, 160), (60, 130, 230)]


def visual(s):
    """Hebrew without digits or Latin: visual order is the reversed string."""
    return s[::-1]


def fit_font(text, w, h):
    size = 300
    while size > 10:
        f = ImageFont.truetype(FONT, size)
        x0, y0, x1, y1 = f.getbbox(text, stroke_width=int(size * 0.09))
        if x1 - x0 <= w and y1 - y0 <= h:
            return f
        size -= 4
    return ImageFont.truetype(FONT, size)


def draw_logo(word, style, W, H, box):
    """box: (x0, y0, x1, y1) area to fill, inside a WxH transparent image."""
    S = 2
    W2, H2 = W * S, H * S
    bx0, by0, bx1, by1 = (v * S for v in box)
    text = visual(word)
    font = fit_font(text, bx1 - bx0, (by1 - by0) * 0.92)
    sw = max(3, int(font.size * 0.09))
    x0, y0, x1, y1 = font.getbbox(text, stroke_width=sw)
    ox = bx0 + (bx1 - bx0 - (x1 - x0)) / 2 - x0
    oy = by0 + (by1 - by0 - (y1 - y0)) / 2 - y0

    out = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    # 3D depth: dark copies stepped down-right
    depth = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    dd = ImageDraw.Draw(depth)
    for k in range(int(font.size * 0.1), 0, -1):
        dd.text((ox + k * 0.5, oy + k), text, font=font, fill=(25, 15, 35, 255), stroke_width=sw,
                stroke_fill=(25, 15, 35, 255))
    out.alpha_composite(depth)
    # outline
    od = ImageDraw.Draw(out)
    od.text((ox, oy), text, font=font, fill=(30, 20, 40, 255), stroke_width=sw, stroke_fill=(30, 20, 40, 255))
    # fill
    mask = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(mask).text((ox, oy), text, font=font, fill=255)
    fill = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fill)
    if style == "color":
        # one color per letter, left to right on screen
        x = ox
        letters = list(text)
        widths = [font.getlength(ch) for ch in letters]
        ci = 0
        for ch, wch in zip(letters, widths):
            if ch.strip():
                c = LETTER_COLORS[ci % len(LETTER_COLORS)]
                ci += 1
                fd.rectangle((x, 0, x + wch + 1, H2), fill=c + (255,))
            x += wch
    else:
        for y in range(H2):
            t = (y - (oy + y0)) / max(1, (y1 - y0))
            g = int(235 - 120 * max(0, min(1, t)))
            fd.line((0, y, W2, y), fill=(g, g, min(255, g + 12), 255))
    # glossy top half
    gloss = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    mid = oy + y0 + (y1 - y0) * 0.45
    for y in range(int(oy + y0), int(mid)):
        a = int(90 * (1 - (y - (oy + y0)) / max(1, mid - (oy + y0))))
        gd.line((0, y, W2, y), fill=(255, 255, 255, a))
    fill.alpha_composite(gloss)
    out.paste(fill, (0, 0), mask)
    # soft drop shadow under everything
    shadow = out.split()[-1].filter(ImageFilter.GaussianBlur(6 * S))
    base = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    base.putalpha(shadow.point(lambda a: a * 0.5))
    base.alpha_composite(out)
    return base.resize((W, H), Image.LANCZOS)


def apply_logos(env, log=print):
    done = 0
    for o in env.objects:
        if o.type.name != "Texture2D":
            continue
        name = o.peek_name()
        if name in LOGOS or name == TINY:
            t = o.read()
            W, H = t.m_Width, t.m_Height
            if name == TINY:
                img = draw_logo(APP_NAME, "color", W, H, (8, 4, W - 8, H - 4))
            else:
                word, style = LOGOS[name]
                img = draw_logo(word, style, W, H, (10, 20, W - 10, H - 10))
            t.set_image(img, target_format=t.m_TextureFormat if t.m_TextureFormat in (4, 47) else 4,
                        mipmap_count=t.m_MipCount)
            t.save()
            done += 1
    log(f"  {done} logo textures redrawn")
    return done


# ------------------------------------------------------------ resources.arsc

def _pool_entries(chunk, utf8):
    hsize, size, count, styles, flags, sstart, ystart = struct.unpack_from("<HIIIIII", chunk, 2)
    offs = struct.unpack_from(f"<{count}I", chunk, hsize)
    data = chunk[sstart:ystart if styles else size]

    def entry_len(o):
        if utf8:
            p = o
            for _ in range(2):  # char count, then byte count
                b = data[p]
                p += 2 if b & 0x80 else 1
                if _ == 1:
                    n = ((b & 0x7F) << 8 | data[p - 1]) if b & 0x80 else b
            return p - o + n + 1
        n = struct.unpack_from("<H", data, o)[0]
        p = o + 2
        if n & 0x8000:
            n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
            p += 2
        return p - o + 2 * n + 2
    return hsize, count, styles, flags, sstart, ystart, offs, data, entry_len


def _utf8_entry(s):
    b = s.encode("utf-8")

    def ln(n):
        return bytes([n]) if n < 0x80 else bytes([0x80 | (n >> 8), n & 0xFF])
    return ln(len(s)) + ln(len(b)) + b + b"\0"


def patch_arsc(arsc, old=OLD_LABEL, new=APP_NAME):
    buf = bytearray(arsc)
    ttype, thsize, tsize, npkg = struct.unpack_from("<HHII", buf, 0)
    assert ttype == 2
    p = thsize
    ctype = struct.unpack_from("<H", buf, p)[0]
    assert ctype == 1, "global string pool expected"
    csize = struct.unpack_from("<I", buf, p + 4)[0]
    chunk = bytes(buf[p:p + csize])
    hsize, count, styles, flags, sstart, ystart, offs, data, elen = _pool_entries(chunk, True)
    utf8 = bool(flags & 0x100)
    assert utf8, "utf-8 pool expected"
    target = _utf8_entry(old)
    raw = {}
    for o in sorted(set(offs)):
        raw[o] = data[o:o + elen(o)]
    hits = [o for o, r in raw.items() if r == target]
    assert len(hits) == 1, hits
    raw[hits[0]] = _utf8_entry(new)
    newdata, remap = bytearray(), {}
    for o in sorted(raw):
        remap[o] = len(newdata)
        newdata += raw[o]
    while len(newdata) % 4:
        newdata += b"\0"
    style_offs = chunk[hsize + 4 * count:hsize + 4 * count + 4 * styles]
    style_data = chunk[ystart:csize] if styles else b""
    head = bytearray(chunk[:hsize])
    new_sstart = hsize + 4 * count + 4 * styles
    new_ystart = new_sstart + len(newdata) if styles else 0
    body = struct.pack(f"<{count}I", *[remap[o] for o in offs]) + style_offs + newdata + style_data
    new_csize = hsize + len(body)
    struct.pack_into("<I", head, 4, new_csize)
    struct.pack_into("<I", head, 20, new_sstart)
    struct.pack_into("<I", head, 24, new_ystart)
    newchunk = bytes(head) + body
    out = bytearray(buf[:p]) + newchunk + buf[p + csize:]
    struct.pack_into("<I", out, 4, len(out))
    return bytes(out)


def draw_large(W, H):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    split = int(W * 0.42)  # left: second word (shorter), right: first words
    img.alpha_composite(draw_logo(LOGO_LEFT, "steel", split, H, (10, 12, split - 4, H - 12)), (0, 0))
    img.alpha_composite(draw_logo(LOGO_RIGHT, "color", W - split, H, (4, 12, W - split - 10, H - 12)), (split, 0))
    return img


def patch_base_data(path_in, path_out, log=print):
    """data.unity3d in base.apk: the large logo used by the menu and loading screen."""
    import UnityPy
    env = UnityPy.load(open(path_in, "rb").read())
    n = 0
    for o in env.objects:
        if o.type.name == "Texture2D" and o.peek_name() == "LogoLarge":
            t = o.read()
            t.set_image(draw_large(t.m_Width, t.m_Height), target_format=t.m_TextureFormat,
                        mipmap_count=t.m_MipCount)
            t.save()
            n += 1
    assert n == 1, n
    bundle = list(env.files.values())[0]
    open(path_out, "wb").write(bundle.save(packer="original"))
    log("  large logo redrawn")


def patch_icons(base_apk_path, tmp_dir, log=print):
    """Replace adaptive launcher icons (ic_launcher_background/foreground) with Sam Altman + Katana."""
    import io, os, zipfile
    import gpu
    icon_dir = os.path.join(tmp_dir, "icons")
    os.makedirs(icon_dir, exist_ok=True)
    rep = {}
    with zipfile.ZipFile(base_apk_path) as z:
        for name in z.namelist():
            if "ic_launcher_" not in name or not name.endswith(".png"):
                continue
            orig = Image.open(io.BytesIO(z.read(name)))
            w, h = orig.size
            if name.endswith("ic_launcher_background.png"):
                bg = Image.new("RGBA", (w, h), (14, 22, 36, 255))
                d = ImageDraw.Draw(bg)
                for y in range(h):
                    t = y / max(1, h - 1)
                    col = (int(12 + 10 * t), int(26 + 38 * t), int(40 + 36 * t), 255)
                    d.line((0, y, w, y), fill=col)
                out_p = os.path.join(icon_dir, name.replace("/", "_"))
                bg.save(out_p, "PNG")
                rep[name] = out_p
            elif name.endswith("ic_launcher_foreground.png"):
                fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                ps = int(min(w, h) * 0.56)
                sam = gpu.draw_sam_portrait(ps, ps)
                fg.alpha_composite(sam, ((w - ps) // 2, (h - ps) // 2))
                d = ImageDraw.Draw(fg)
                # Diagonal katana slash highlight
                d.line((int(w * 0.16), int(h * 0.80), int(w * 0.84), int(h * 0.20)),
                       fill=(255, 245, 200, 235), width=max(2, int(w * 0.035)))
                d.line((int(w * 0.16), int(h * 0.80), int(w * 0.84), int(h * 0.20)),
                       fill=(16, 220, 175, 160), width=max(3, int(w * 0.06)))
                out_p = os.path.join(icon_dir, name.replace("/", "_"))
                fg.save(out_p, "PNG")
                rep[name] = out_p
    log(f"  launcher icons replaced: {len(rep)}")
    return rep
