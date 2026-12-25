# What Remains of Edith Finch — Arabic Translation / تعريب ما تبقى من إديث فينش

<div dir="rtl">

تعريب غير رسمي كامل للعبة **What Remains of Edith Finch** على نينتندو سويتش: السرد العائم في عالم اللعبة، ودفتر
إديث، وقصص أفراد العائلة ورسائلهم، والقصة المصورة، والقوائم والخيارات وفريق العمل، وشجرة العائلة المرسومة، مع خط
عربي يناسب صوت كل شخصية ونص من اليمين إلى اليسار.

**⬇️ [حمّل التعريب من صفحة الإصدارات](../../releases/latest)**

</div>

An unofficial fan Arabic localization of **What Remains of Edith Finch** (Nintendo Switch). It replaces the game's
**English** text: the narration floating in the world, Edith's journal, every family member's story, the comic's
captions, menus, options and credits roles, plus the drawn family tree and button prompts.

> This project contains **no game files**. You need your own copy of the game: the installer builds the mod from it.
> Not affiliated with or endorsed by Giant Sparrow, Annapurna Interactive or Nintendo.

|           |                                                       |
| --------- | ----------------------------------------------------- |
| Game      | What Remains of Edith Finch (`010038900DFE0000`)      |
| Version   | **1.0.0** (v0; the installer refuses other game data) |
| Language  | System language **English**                           |
| Tested on | Eden emulator                                         |

## Install

1. Download `Edith-Finch-Arabic.zip` from [Releases](../../releases/latest) and extract it.
2. Double-click `Edith-Finch-Arabic.exe`. It finds Eden, your keys and your game (Eden's game folders, NAND, or an
   NSP / XCI next to the program) and builds the mod from your copy (less than a minute).
3. In Eden: right-click the game → **Properties** → **Add-Ons** → make sure **iTzFaisal-Arabic** is checked.
4. Set the system language to **English** and start the game.

Other emulators or a console: run `Edith-Finch-Arabic.exe --out <folder>` and copy the `romfs` folder it writes to
the emulator's mod folder; see [docs/INSTALL.md](docs/INSTALL.md). Linux/macOS: `uv run installer/install.py`.

To uninstall, untick or delete the `iTzFaisal-Arabic` mod folder. No game file is modified.

<div dir="rtl">

## طريقة التثبيت

1. حمّل الملف `Edith-Finch-Arabic.zip` من [صفحة الإصدارات](../../releases/latest) وفك ضغطه.
2. شغّل `Edith-Finch-Arabic.exe` بنقرة مزدوجة. سيعثر على Eden وعلى مفاتيحك ولعبتك، ثم يبني التعريب من نسختك.
3. في Eden: انقر بالزر الأيمن على اللعبة ← **Properties** ← **Add-Ons**، وتأكد أن **iTzFaisal-Arabic** مفعّل.
4. اجعل لغة النظام **الإنجليزية** وشغّل اللعبة.

لإزالة التعريب ألغِ تفعيله أو احذف مجلده.

</div>

## Status

- All of the game's story, menu and interface text is translated (machine-assisted translation by Claude with a fixed
  glossary and style guide; corrections are welcome).
- Checked in game (Eden): title, menu, options, journal, the walk to the house, Molly's room, Calvin's swing, the
  kite, Gregory's bath, Barbara's comic, Walter, Sam's subtitles, the ending, credits, and the replay menu.
- **Not checked in game**, only in the layout preview: parts of Lewis's story, the last pages of some letters, the
  viewmaster captions, and some rooms of the house. The game was not played from start to finish.
- Left in English: people's names in the credits, the title on the journal's cover, and text drawn into other art
  (posters, book spines, the comic's sound effects).

Found a mistake? Open an issue with a screenshot.

## Build from source

Requires [uv](https://docs.astral.sh/uv/), your own NSP and keys.

```sh
uv sync
uv run tools/romfs_dump.py --title-id 010038900DFE0000 --nsp <your NSP> --out work/rom
uv run tools/extract_text.py     # text/en.json (git-ignored)
uv run tools/build_mod.py        # -> dist/iTzFaisal-Arabic (tested build)
uv run tools/make_patches.py     # -> patches/ (verified identical to the tested build)
uv run tools/build_release.py    # -> dist/Edith-Finch-Arabic.zip (installer)
```

`uv run tools/preview.py out.png <regex of ids>` draws texts as the game will show them.

## How it works

- The game (Unreal Engine 4.20) has no font files: each letter is a 3D mesh, and every sentence is a cooked component
  in a level file with the position of each letter baked in.
- The build shapes the Arabic with HarfBuzz, adds each joined letter form to the game's mesh fonts as a new mesh,
  and lays out every sentence again from right to left inside its original panel.
- The family tree and the button prompts are redrawn and encoded back to the console's texture layout.
- The result is one extra `_P.pak`. The release ships only binary patches; the installer reads your copy, checks every
  file by SHA-256 and builds that pak.

## License

- Translations and tools: [CC BY-NC-SA 4.0](LICENSE). You may share and adapt them non-commercially, with credit and
  under the same license.
- Fonts in `fonts/`: SIL Open Font License 1.1, see `fonts/*-OFL.txt`.
- _What Remains of Edith Finch_ and its characters belong to their owners. This is an unofficial fan project.
