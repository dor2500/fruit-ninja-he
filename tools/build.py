"""Build the Hebrew Fruit Ninja APK set.

Usage: python -I tools/build.py <folder with base.apk + splits> <out folder>

Patches the asset pack split:
  * I2Languages / I2EventLanguages: the English column becomes Hebrew, its code
    becomes "he" so I2 runs its right-to-left handling; Google live-sync URL blanked.
  * Font "arabic" (source of the dynamic TMP font LanguageNameAR, which sits in
    the global TMP fallback list) gets a Hebrew TTF, so Hebrew letters render.
Then re-zips, zipaligns and signs base + both splits with one key.
"""
import sys, os, json, struct, zipfile, subprocess, shutil, glob
sys.path.insert(0, os.path.dirname(__file__))
import i2
import io
import UnityPy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rtlpatch
import propatch
import ttspatch
import gpu
import rebrand
import universal
MODE = os.environ.get("MODE", "3D").upper()
UNIVERSAL_NAME = "SamAltmanNinja-2D.apk" if MODE == "2D" else "SamAltmanNinja.apk"
REBRAND = os.environ.get("REBRAND", "1") == "1"

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, OUT = sys.argv[1], sys.argv[2]
TMP = os.path.join(OUT, "_work")
HEB_FONT = os.environ.get("HEB_FONT", "C:/Windows/Fonts/segoeuib.ttf")
SDK = os.path.join(os.environ["LOCALAPPDATA"], "Android", "Sdk", "build-tools", "36.0.0")
KEY = os.path.join(ROOT, "fruitninja-he.jks")
KEYPASS = open(os.path.join(ROOT, "keypass.txt")).read().strip()
KEEP_EN = {"LANGUAGE_SANITY_CHECK"}  # game compares this with the language name

MAIN_ID, EVENTS_ID, ARABIC_FONT_ID = 110569, 110568, 6216
LANG_CODE = os.environ.get("LANG_CODE", "he")
# LanguageNameAR keeps glyphs baked from the old Arabic font. TMP reuses a baked
# glyph whenever the new font's glyph index matches one of them, so the Hebrew
# font must have no Hebrew glyph at those indices (Gisha's yod collides; Segoe UI
# Bold, Arial Bold and Tahoma Bold don't). check_font() enforces this.
BAKED_GLYPHS_FILE = os.path.join(ROOT, "tools", "ar_baked_glyphs.json")


def check_font(path):
    from fontTools.ttLib import TTFont
    baked = set(json.load(open(BAKED_GLYPHS_FILE)))
    t = TTFont(path, lazy=True)
    cm, rev = t.getBestCmap(), t.getReverseGlyphMap()
    bad = [chr(c) for c in range(0x5D0, 0x5EB) if c in cm and rev[cm[c]] in baked]
    missing = [chr(c) for c in range(0x5D0, 0x5EB) if c not in cm]
    assert not bad and not missing, f"{path}: collides {bad}, missing {missing}"


def w_str(s):
    b = s.encode("utf-8")
    out = struct.pack("<i", len(b)) + b
    return out + b"\0" * (-len(out) % 4)


def rebuild_i2(raw, he, tag):
    d = i2.parse(raw)
    n_he = 0
    body = bytearray(d["header"]) + d["pre"]  # header already ends with m_Name
    body += struct.pack("<i", len(d["terms"]))
    for t in d["terms"]:
        langs = list(t["langs"])
        if t["term"] in he and t["term"] not in KEEP_EN and langs:
            langs[0] = he[t["term"]]
            n_he += 1
        body += w_str(t["term"]) + struct.pack("<i", t["type"])
        body += struct.pack("<i", len(langs)) + b"".join(w_str(x) for x in langs)
        f = t["flags"]
        body += struct.pack("<i", len(f)) + f + b"\0" * (-len(f) % 4)
        body += struct.pack("<i", len(t["touch"])) + b"".join(w_str(x) for x in t["touch"])
    tail = bytearray(raw[d["tail_off"]:])
    # language 0: "English"/"en" -> code "he" (keep the name: game code looks it up)
    old = w_str("English") + w_str("en")
    assert tail.find(old) >= 0, "English language entry not found"
    tail = tail.replace(old, w_str("English") + w_str(LANG_CODE), 1)
    # blank Google live sync so the sheet can't overwrite the column at runtime
    p = tail.find(b"https://script.google.com")
    if p > 0:
        ln = struct.unpack_from("<i", tail, p - 4)[0]
        end = p - 4 + ((4 + ln + 3) & ~3)
        tail[p - 4:end] = w_str("")
    print(f"  {tag}: {n_he}/{len(d['terms'])} terms in Hebrew")
    return bytes(body + tail)


def load_he(name):
    he = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "translations", f"he_{name}*.json"))):
        he.update(json.load(open(f, encoding="utf-8")))
    return he


RELEASES_URL = "https://github.com/dor2500/fruit-ninja-he/releases"
OLD_URLS = (
    "https://docs.halfbrick.com/TermsOfService.htm",
    "https://halfbrick.com/tos",
    "https://discord.gg/halfbrick",
)


def patch_pack(datapack_in, datapack_out, res_in=None, res_out=None):
    env = UnityPy.load(datapack_in)
    he_main, he_ev = load_he("main"), load_he("events")
    if REBRAND:
        he_main["APPLICATION_NAME"] = rebrand.APP_NAME
    done = set()
    url_reps = 0
    for o in env.objects:
        if o.assets_file.name != "resources.assets":
            continue
        if o.type.name == "MonoBehaviour" and o.path_id in (MAIN_ID, EVENTS_ID):
            raw = o.get_raw_data()
            new = rebuild_i2(raw, he_main if o.path_id == MAIN_ID else he_ev,
                             "main" if o.path_id == MAIN_ID else "events")
            for u in OLD_URLS:
                old_b = w_str(u)
                if old_b in new:
                    new = new.replace(old_b, w_str(RELEASES_URL))
                    url_reps += 1
            o.set_raw_data(new)
            done.add(o.path_id)
        elif o.type.name == "MonoBehaviour":
            raw = o.get_raw_data()
            new = raw
            for u in OLD_URLS:
                old_b = w_str(u)
                if old_b in new:
                    new = new.replace(old_b, w_str(RELEASES_URL))
                    url_reps += 1
            if new is not raw:
                o.set_raw_data(new)
        elif o.type.name == "Font" and o.path_id == ARABIC_FONT_ID:
            f = o.read()
            check_font(HEB_FONT)
            data = open(HEB_FONT, "rb").read()
            f.m_FontData = list(data) if isinstance(f.m_FontData, list) else data
            f.save()
            done.add(o.path_id)
    assert done == {MAIN_ID, EVENTS_ID, ARABIC_FONT_ID}, done
    print(f"  updates URL patched in {url_reps} places -> {RELEASES_URL}")
    if os.environ.get("GPU", "1") == "1":
        print(f"fruits -> hardware ({MODE} mode)...")
        assert gpu.apply(env, mode=MODE) > 40
    if REBRAND:
        print("rebrand: logo...")
        assert rebrand.apply_logos(env) == 3
    if res_in and res_out and os.environ.get("TTS", "1") == "1":
        res_bytes, _ = ttspatch.apply(env, open(res_in, "rb").read())
        open(res_out, "wb").write(res_bytes)
    bundle = list(env.files.values())[0]
    open(datapack_out, "wb").write(bundle.save(packer="original"))


def rezip(src_apk, dst_apk, replace):
    with zipfile.ZipFile(src_apk) as zi, zipfile.ZipFile(dst_apk, "w") as zo:
        for info in zi.infolist():
            n = info.filename
            if n.startswith("META-INF/") and n.split("/")[-1].upper().endswith((".SF", ".RSA", ".EC", ".DSA", "MANIFEST.MF")):
                continue
            data = open(replace[n], "rb").read() if n in replace else zi.read(n)
            zi2 = zipfile.ZipInfo(n, date_time=info.date_time)
            zi2.compress_type = info.compress_type
            zi2.external_attr = info.external_attr
            zo.writestr(zi2, data)


def align_sign(unsigned, final):
    subprocess.run([os.path.join(SDK, "zipalign.exe"), "-f", "-p", "4", unsigned, final], check=True)
    subprocess.run([os.path.join(SDK, "apksigner.bat"), "sign", "--ks", KEY, "--ks-pass", "pass:" + KEYPASS,
                    "--ks-key-alias", "fruitninja-he", final], check=True)
    os.remove(unsigned)


def main():
    os.makedirs(TMP, exist_ok=True)
    pack = os.path.join(SRC, "split_UnityDataAssetPack.apk")
    dp_in = os.path.join(TMP, "datapack.unity3d")
    res_in = os.path.join(TMP, "resources.resource")
    with zipfile.ZipFile(pack) as z:
        open(dp_in, "wb").write(z.read("assets/bin/Data/datapack.unity3d"))
        open(res_in, "wb").write(z.read("assets/bin/Data/resources.resource"))
    dp_out = os.path.join(TMP, "datapack_he.unity3d")
    res_out = os.path.join(TMP, "resources_he.resource")
    print("patching datapack...")
    patch_pack(dp_in, dp_out, res_in, res_out)
    # base requires a density split this APKMirror set doesn't ship: drop that requirement
    with zipfile.ZipFile(os.path.join(SRC, "base.apk")) as z:
        man = bytearray(z.read("AndroidManifest.xml"))
    needle = "base__abi,base__density".encode("utf-16-le")
    i = man.find(needle)
    if i > 0:
        struct.pack_into("<H", man, i - 2, len("base__abi"))
        man[i + 18:i + 20] = b"\0\0"
    man_out = os.path.join(TMP, "AndroidManifest.xml")
    open(man_out, "wb").write(man)
    # RTL fix in the IL2CPP code (see rtlpatch.py)
    so_name = "lib/arm64-v8a/libil2cpp.so"
    with zipfile.ZipFile(os.path.join(SRC, "split_config.arm64_v8a.apk")) as z:
        so = z.read(so_name)
    so_out = os.path.join(TMP, "libil2cpp.so")
    so = rtlpatch.patch(so)
    if os.environ.get("PRO", "1") == "1":
        so = propatch.patch(so)
    open(so_out, "wb").write(so)
    meta_name = "assets/bin/Data/Managed/Metadata/global-metadata.dat"
    with zipfile.ZipFile(os.path.join(SRC, "base.apk")) as z:
        meta = z.read(meta_name)
    meta_out = os.path.join(TMP, "global-metadata.dat")
    open(meta_out, "wb").write(rtlpatch.patch_metadata(meta))
    base_rep = {"AndroidManifest.xml": man_out, meta_name: meta_out}
    if REBRAND:
        with zipfile.ZipFile(os.path.join(SRC, "base.apk")) as z:
            arsc = rebrand.patch_arsc(z.read("resources.arsc"))
        base_rep["resources.arsc"] = os.path.join(TMP, "resources.arsc")
        open(base_rep["resources.arsc"], "wb").write(arsc)
        dname = "assets/bin/Data/data.unity3d"
        with zipfile.ZipFile(os.path.join(SRC, "base.apk")) as z:
            open(os.path.join(TMP, "data_in.unity3d"), "wb").write(z.read(dname))
        rebrand.patch_base_data(os.path.join(TMP, "data_in.unity3d"), os.path.join(TMP, "data.unity3d"))
        base_rep[dname] = os.path.join(TMP, "data.unity3d")
        base_rep.update(rebrand.patch_icons(os.path.join(SRC, "base.apk"), TMP))
    pack_rep = {"assets/bin/Data/datapack.unity3d": dp_out}
    if os.path.exists(res_out):
        pack_rep["assets/bin/Data/resources.resource"] = res_out
    for name, rep in [("base.apk", base_rep),
                      ("split_config.arm64_v8a.apk", {so_name: so_out}),
                      ("split_UnityDataAssetPack.apk", pack_rep)]:
        print("packing", name)
        u = os.path.join(TMP, name + ".unsigned")
        rezip(os.path.join(SRC, name), u, rep)
        align_sign(u, os.path.join(OUT, name))
    print("packing one universal APK")
    u = os.path.join(TMP, "universal.unsigned")
    universal.merge(os.path.join(OUT, "base.apk"), os.path.join(OUT, "split_config.arm64_v8a.apk"),
                    os.path.join(OUT, "split_UnityDataAssetPack.apk"), u)
    align_sign(u, os.path.join(OUT, UNIVERSAL_NAME))
    shutil.rmtree(TMP)
    print("done ->", OUT)


if __name__ == "__main__":
    main()
