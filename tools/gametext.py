"""Shared access to the game's texts: which packages hold them, stable ids, layout properties.

A text actor (class *Text*_BP_C) owns 12 TextTypography objects, one per language. The English one has no LanguageCode
property. Id = the actor's PhraseId (lower case), or file/actor when it has none; the same id with another English
string gets ~2, ~3 ... in file order.
"""
import json
import struct
from pathlib import Path

from uasset import Package
from uepak import Pak

PAK = Path("work/rom/FinchGame/Content/Paks/FinchGame-Switch.pak")
X = Path("work/x")
LIST = Path("text/text_packages.json")


def unpack(names):
    """extract packages (+ .uexp) from the user's pak into work/x if missing"""
    pk = None
    for n in names:
        for q in (n, n.rsplit(".", 1)[0] + ".uexp"):
            d = X / q
            if not d.exists():
                pk = pk or Pak(PAK)
                d.parent.mkdir(parents=True, exist_ok=True)
                d.write_bytes(pk.read(q))


def packages():
    """packages with TextTypography objects (list kept in text/: file names only)"""
    if not LIST.exists():
        pk = Pak(PAK)
        LIST.write_text(json.dumps(sorted(
            n for n in pk.entries if n.startswith("finchgame/") and n.endswith((".uasset", ".umap"))
            and "/fonts/mesh/" not in n and b"TextTypography\0" in pk.read(n)), indent=0), encoding="utf-8")
    names = json.loads(LIST.read_text(encoding="utf-8"))
    unpack(names)
    return names


class Text:
    __slots__ = "file pk exp props tail shown actor actor_cls phrase en others pos id".split()


def texts(file):
    """English layouts of one package"""
    pk = Package(X / file)
    out, by_actor = [], {}
    for e in pk.exports:
        if pk.clsname(e) != "TextTypography":
            continue
        props, tail = pk.props(e)
        s = pk.showp(props)
        a = by_actor.setdefault(e["outer"], {"others": {}})
        if "LanguageCode" in s:
            a["others"][s["LanguageCode"].replace("#GS_LANG_", "")] = s.get("TextString", "")
            continue
        t = Text()
        t.file, t.pk, t.exp, t.props, t.tail, t.shown = file, pk, e, props, tail, s
        t.en = s.get("TextString", "")
        o = pk.exports[e["outer"] - 1]
        t.actor, t.actor_cls = o["name"], pk.clsname(o)
        ap = pk.props(o)
        t.phrase = (pk.showp(ap[0]).get("PhraseId") or "") if ap else ""
        raw = next((q.value for q in props if pk.nm(q.name) == "RelativePositions"), None)
        t.pos = []
        if raw:
            n, = struct.unpack_from("<i", raw, 0)
            t.pos = [struct.unpack_from("<3f", raw, 53 + 12 * i) for i in range(n)]
        t.others = a["others"]
        out.append(t)
    return pk, out


def all_texts():
    """-> [(file, package, [Text with .id])]"""
    seen = {}
    res = []
    for f in packages():
        pk, ts = texts(f)
        for t in ts:
            base = t.phrase.lower() or f"{f.replace('finchgame/content/', '').rsplit('.', 1)[0]}/{t.actor}".lower()
            v = seen.setdefault(base, [])
            if t.en not in v:
                v.append(t.en)
            i = v.index(t.en)
            t.id = base + (f"~{i + 1}" if i else "")
        res.append((f, pk, ts))
    return res
