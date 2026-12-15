"""Merge base + ABI split + install-time asset pack into one installable APK."""
import struct
import zipfile

SIG = (".SF", ".RSA", ".EC", ".DSA")


def _strings(xml):
    """String pool of a binary XML: list of python strings."""
    p = 8
    t, hs, size, count, styles, flags, sstart, ystart = struct.unpack_from("<HHIIIIII", xml, p)
    assert t == 1
    offs = struct.unpack_from(f"<{count}I", xml, p + hs)
    out = []
    for o in offs:
        q = p + sstart + o
        if flags & 0x100:
            n = xml[q]; q += 2 if n & 0x80 else 1
            b = xml[q]; q += 1
            if b & 0x80:
                b = ((b & 0x7F) << 8) | xml[q]; q += 1
            out.append(xml[q:q + b].decode("utf-8"))
        else:
            n = struct.unpack_from("<H", xml, q)[0]; q += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", xml, q)[0]; q += 2
            out.append(xml[q:q + 2 * n].decode("utf-16-le"))
    return out, p + size


def drop_required_splits(manifest):
    """Zero the resource id of android:requiredSplitTypes so the installer ignores it."""
    buf = bytearray(manifest)
    strs, p = _strings(buf)
    t, hs, size = struct.unpack_from("<HHI", buf, p)
    assert t == 0x0180, "resource map expected after the string pool"
    ids = list(struct.unpack_from(f"<{(size - hs) // 4}I", buf, p + hs))
    n = 0
    for i, rid in enumerate(ids):
        if rid == 0x0101064E:  # requiredSplitTypes
            assert strs[i] == "requiredSplitTypes", strs[i]
            struct.pack_into("<I", buf, p + hs + 4 * i, 0)
            n += 1
    assert n == 1, n
    # the installer also looks the attribute up by name: rename it (same length)
    for enc in ("utf-16-le", "utf-8"):
        old, new = "requiredSplitTypes".encode(enc), "requiredSplitTypeX".encode(enc)
        if buf.count(old) == 1:
            i = buf.find(old)
            buf[i:i + len(old)] = new
            break
    else:
        raise AssertionError("attribute name not found once")
    return bytes(buf)


def merge(base, abi, pack, out):
    seen = set()
    with zipfile.ZipFile(out, "w") as zo:
        for path, keep in ((base, None), (abi, "lib/"), (pack, "assets/")):
            with zipfile.ZipFile(path) as zi:
                for info in zi.infolist():
                    n = info.filename
                    if n.startswith("META-INF/") and n.upper().endswith(SIG + ("MANIFEST.MF",)):
                        continue
                    if keep and not n.startswith(keep):
                        continue
                    if n in seen:
                        continue
                    seen.add(n)
                    data = zi.read(n)
                    if n == "AndroidManifest.xml":
                        data = drop_required_splits(data)
                    zi2 = zipfile.ZipInfo(n, date_time=info.date_time)
                    zi2.compress_type = info.compress_type
                    zi2.external_attr = info.external_attr
                    zo.writestr(zi2, data)
