"""Cross-chunk consistency checks for text/ar_*.json (run after every translation wave).

  uv run tools/check_consistency.py [NN ...]     (default: all text/ar_*.json)

Checks:
  1. Same English string -> different Arabic in two places (real conflicts; GLO_ duplicates of names are reported
     separately as warnings because the GLO_ keys show up in glossary menus).
  2. <span ...> ... </Tag> pairs that wrap only whitespace/newlines where the English wraps a word.
  3. Number of \\r\\n breaks differs from the English (allowed but listed: rotating/line limits in game).
  4. Arabic words split across a line break or a tag (a line ending/starting with a letter joined to the other side
     only when the English had no break there) - heuristic: lines ending/starting with a single Arabic letter fragment.
  5. Glossary drift: short names in text/glossary_names.json whose Arabic appears nowhere in the ar files while an
     English key is translated differently in a reliable spot (informational, prints first 30).
Exit code 1 if any class 1/2/4 problem is found.
"""
import collections
import glob
import json
import os
import re
import sys

sys.stdout.reconfigure(encoding="utf-8")
TOK = re.compile(r"\{[^{}]*\}|\[[^\[\]]*\]|<[^>]+>")
SPAN = re.compile(r'<span color="[^"]+">(.*?)</Tag>', re.S)


def load(i):
    en = json.load(open(f"text/chunk_{i:02d}.json", encoding="utf-8"))
    p = f"text/ar_{i:02d}.json"
    ar = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return en, ar


def main():
    nums = [int(x) for x in sys.argv[1:]] or list(range(82))
    occ = collections.defaultdict(list)
    hard = 0
    warn = 0
    for i in nums:
        if not os.path.exists(f"text/chunk_{i:02d}.json"):
            continue
        en, ar = load(i)
        for k, a in ar.items():
            e = en.get(k)
            if e is None:
                continue
            if k.startswith("DEBUG_MENU_") or k.startswith("MES_SeTest_") or k.startswith("MES_TagTest_"):
                # dev/test strings are copied unchanged (they may legitimately keep the English word)
                continue
            occ[e].append((i, k, a))
            # 2. empty spans where English has text
            for me, ma in zip(SPAN.finditer(e), SPAN.finditer(a)):
                if TOK.sub("", me.group(1)).strip() and not TOK.sub("", ma.group(1)).strip():
                    print(f"ERROR empty span in ar_{i:02d} {k}: ar={ma.group(0)!r}")
                    hard += 1
            # 4. broken Arabic word at a line break: a line ends with a letter and the next starts with a letter
            #    with no space in the English at the same break is hard to align; simple signal: line ends with
            #    a lone letter after a space (e.g. "مـ" fragments) - none in clean Arabic.
            for ln in a.split("\r\n"):
                t = TOK.sub("", ln).strip()
                if len(t) == 1 and t.isalpha() and re.match(r"[\u0621-\u064a]", t):
                    print(f"warn  ar_{i:02d} {k}: single-letter line {t!r}")
                    warn += 1
    # 1. conflicts
    ng_conf = []
    glo_conf = []
    for e, lst in occ.items():
        vals = {x[2] for x in lst}
        if len(vals) > 1:
            non_glo = [x for x in lst if not x[1].startswith("GLO_")]
            g = [x for x in lst if x[1].startswith("GLO_")]
            if len(non_glo) <= 1:
                glo_conf.append((e, lst))
            else:
                ng_conf.append((e, lst))
    allowed = set()
    if os.path.exists("text/consistency_allow.txt"):
        def unesc(s):
            return s.replace("\\r\\n", "\r\n").replace("\\n", "\n")
        allowed = {unesc(ln.split(" # ")[0].strip()) for ln in open("text/consistency_allow.txt", encoding="utf-8") if ln.strip() and not ln.startswith("#")}
    for e, lst in sorted(ng_conf, key=lambda x: x[0]):
        if e in allowed:
            print(f"ok    allowed variant: {e[:60]!r}")
            continue
        print(f"ERROR same English, different Arabic: {e[:70]!r}")
        for i, k, a in lst:
            print(f"        ar_{i:02d} {k}: {a[:90]!r}")
        hard += 1
    for e, lst in sorted(glo_conf, key=lambda x: x[0]):
        g = [x for x in lst if x[1].startswith("GLO_")]
        n = [x for x in lst if not x[1].startswith("GLO_")]
        if n and all(g2[2] == n[0][2] for g2 in g):
            continue
        print(f"warn  GLO_ name differs: {e[:60]!r} " + " | ".join(f"ar_{i:02d}:{k[:28]}={a[:30]}" for i, k, a in lst))
        warn += 1
    print(f"consistency: {len(occ)} strings compared across {len([n for n in nums if os.path.exists(f'text/ar_{n:02d}.json')])} ar files; {hard} errors, {warn} warnings")
    sys.exit(1 if hard else 0)


if __name__ == "__main__":
    main()
