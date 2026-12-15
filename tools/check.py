"""Check Hebrew translations against the English source.

Flags unknown keys, and any placeholder / rich-text tag / line-break count that
differs from the English string. Prints coverage per table.
"""
import json, glob, os, re, sys, collections

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOK = re.compile(r"\{[^}]*\}|<[^>]+>|%[a-z]|\[[A-Za-z0-9_\-]+\]|\n")

bad = 0
for name in ("main", "events"):
    en = json.load(open(os.path.join(ROOT, "translations", f"en_{name}.json"), encoding="utf-8"))
    src = {}
    for f in glob.glob(os.path.join(ROOT, "translations", "src", f"{name}_*.json")):
        src.update(json.load(open(f, encoding="utf-8")))
    he = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "translations", f"he_{name}_*.json"))):
        for k, v in json.load(open(f, encoding="utf-8")).items():
            he[k] = v
            if k not in en:
                print(f"[{name}] unknown key {k} in {os.path.basename(f)}"); bad += 1
                continue
            a = collections.Counter(TOK.findall(en[k]))
            b = collections.Counter(TOK.findall(v))
            # tags inside links keep their URL; compare tag names only for <link=...>
            if a != b:
                print(f"[{name}] {k}: tokens differ\n   en {dict(a)}\n   he {dict(b)}"); bad += 1
    missing = [k for k in src if k not in he]
    print(f"{name}: {len(he)}/{len(src)} translated, {len(missing)} missing")
    if "-v" in sys.argv and missing:
        print("   ", missing[:40])
sys.exit(1 if bad else 0)
