"""work/rom -> text/en.json {id: English} and work/context.json (font, class, file, German/French hints).

Arrows, sliders, resolutions, sample text and names-only credits go to work/untranslated.json instead.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gametext import all_texts  # noqa: E402

SKIP = re.compile(r"^credits_ap_|sigh sound effect|^\d+ x \d+$|^-+x$|^[^A-Za-z]*$|sample|placeholder|lorem|gibberish|for sizing", re.I)
KEEP = re.compile(r"nameplate|memorial|credits_team_year|coronation_storyobject_date")

en, ctx, junk = {}, {}, {}
for f, pk, ts in all_texts():
    for t in ts:
        if not t.en.strip():
            continue
        c = dict(file=f, actor=t.actor, cls=t.actor_cls, font=t.shown["Font"].split(":")[1],
                 fr=t.others.get("FRENCH", ""), de=t.others.get("GERMAN", ""))
        if not SKIP.search(t.id) and (KEEP.search(t.id) or not SKIP.search(t.en)):
            en.setdefault(t.id, t.en)
            junk.pop(t.id, None)
            ctx.setdefault(t.id, c)
        elif t.id not in en:
            junk[t.id] = [t.en, c["cls"], f]
Path("work").mkdir(exist_ok=True)
Path("text/en.json").write_text(json.dumps(en, ensure_ascii=False, indent=1), encoding="utf-8")
Path("work/context.json").write_text(json.dumps(ctx, ensure_ascii=False, indent=1), encoding="utf-8")
Path("work/untranslated.json").write_text(json.dumps(junk, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(en), "strings,", sum(map(len, en.values())), "characters;", len(junk), "left out")
