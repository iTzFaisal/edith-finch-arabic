# iTzFaisal-Arabic — تعريب What Remains of Edith Finch

## العربية

<div dir="rtl">

تعريب كامل لنصوص لعبة **What Remains of Edith Finch** على محاكي **Eden**. يحل التعريب محل اللغة الإنجليزية: إذا
كانت لغة النظام في المحاكي إنجليزية، تظهر اللعبة بالعربية مباشرة.

### المتطلبات

- اللعبة مضافة إلى Eden وتعمل.
- مفاتيح جهازك (`prod.keys`) مثبتة في Eden كالمعتاد.
- ذاكرة متاحة نحو 1 جيجابايت أثناء التثبيت.

### التثبيت

1. حمّل `Edith-Finch-Arabic.zip` وفك الضغط.
2. شغّل `Edith-Finch-Arabic.exe` بنقرة مزدوجة. سيعثر البرنامج تلقائيا على Eden وعلى اللعبة، ثم يبني التعريب من نسختك.
3. في Eden: انقر بزر الفأرة الأيمن على اللعبة ← Properties ← Add-Ons، وتأكد أن **iTzFaisal-Arabic** مفعّل.
4. اجعل لغة النظام إنجليزية: Emulation ← Configure ← System ← Language ← **English**.

إذا لم يعثر البرنامج على اللعبة، ضع ملف اللعبة (NSP أو XCI) بجانب البرنامج وشغّله مرة أخرى، أو اسحبه وأفلته فوقه.

لا يحتوي هذا التعريب على أي ملف من ملفات اللعبة: البرنامج يبني ملفات التعريب من نسختك أنت.

</div>

---

## English

Full Arabic translation of the text of **What Remains of Edith Finch** for the **Eden** emulator. It replaces English:
with the emulator's system language set to English, the game shows Arabic.

### Requirements

- The game added to Eden and working.
- Your console keys (`prod.keys`) set up in Eden as usual.
- About 1 GB of free RAM while installing.

### Install

1. Download `Edith-Finch-Arabic.zip` and extract it.
2. Double-click `Edith-Finch-Arabic.exe`. It finds Eden and your game and builds the mod from your copy.
3. In Eden: right-click the game → Properties → Add-Ons → make sure **iTzFaisal-Arabic** is checked.
4. System language English: Emulation → Configure → System → Language → **English**.

If the game isn't found, put its NSP / XCI next to the program (or drag it onto the program) and run it again.

### Where it looks

- Eden's user folder: `%APPDATA%\eden`, or a portable `user` folder next to the program. Other yuzu-family emulators
  (Citron, Sudachi, Suyu, Torzu, yuzu) are also detected.
- Your game: Eden's game folders, games installed into Eden's NAND, and NSPs / XCIs next to the program.
- Already dumped the RomFS? `Edith-Finch-Arabic.exe --romfs <RomFS folder>`.

### Other emulators / console (untested)

Run the program with `--out <folder>` to write the mod anywhere. It contains a single file under `romfs/`. Copy
`romfs` to the emulator's mod folder, or on a console to `sd:/atmosphere/contents/010038900DFE0000/romfs`.

### Uninstall

Untick **iTzFaisal-Arabic** under Add-Ons, or delete `%APPDATA%\eden\load\010038900DFE0000\iTzFaisal-Arabic`.

### Troubleshooting

| Message                        | Fix                                                                          |
| ------------------------------ | ---------------------------------------------------------------------------- |
| ... was not found              | Add the game folder in Eden, or put the NSP / XCI next to the program        |
| Could not find Eden            | Start Eden once with your keys installed                                     |
| titlekek_xx missing            | Your keys are older than the game; dump newer keys from your console         |
| ... is different / is missing  | Your copy is not version 1.0.0, the only one the mod supports                |
| Text shows English             | Check the mod is ticked under Add-Ons and the system language is English     |

Linux / macOS: run the script from the source code: `uv run installer/install.py`.
