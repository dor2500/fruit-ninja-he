# סם אלטמן נינג'ה (Fruit Ninja 3.98.6, Hebrew + GPUs)

A personal build of Fruit Ninja 3.98.6 (908125, arm64):
- the whole game is translated into Hebrew;
- the classic fruits are graphics cards (original art drawn by `tools/gpu.py`);
- the name and logo are "סם אלטמן נינג'ה".

For personal use only. Do not publish it.

## Installing on a phone

The new signature is not the original one, so the original Fruit Ninja must be uninstalled first.
That deletes local progress that isn't saved to a cloud account.

The simplest way is the single file `build\SamAltmanNinja.apk` (≈343MB, arm64).
Copy it to the phone and open it, or:

```powershell
adb uninstall com.halfbrick.fruitninjafree
```
```powershell
adb install build\SamAltmanNinja.apk
```

`tools/universal.py` produces it.
- It merges the base, the ABI split and the install-time asset pack into one APK.
- It renames `requiredSplitTypes` in the manifest so the installer doesn't ask for the splits.

## Building

```powershell
python -I tools\build.py "<APKMirror folder with base.apk and the splits>" build
```

Environment variables:
- `GPU=0`: keeps the fruits.
- `REBRAND=0`: keeps the name and logo (pure Hebrew translation).
- `HEB_FONT`: path to the font. It must pass `check_font`.
- `LANG_CODE`: defaults to `he`.

## What's in tools/

- `build.py`: the full pipeline.
  1. Writes the translations (`translations/*.json`) into I2.
  2. Replaces the font.
  3. Runs gpu/rebrand.
  4. Patches the IL2CPP code and metadata.
  5. Signs with `fruitninja-he.jks`.
- `rtlpatch.py`: Hebrew display fixes in `libil2cpp.so` and `global-metadata.dat`.
  - It hooks `TMP_Text.set_text`/`SetText`. Hebrew text goes back to logical order, and TMP's RTL mode lays it out, wrapping included.
  - I2's `@@` marker for `{0}`/tags becomes `שש` (a Hebrew palindrome), so punctuation next to a placeholder doesn't break it.
- `gpu.py`: paints the cards into `FruitAtlas` and builds the card meshes (whole / halves / outline), cut on the original axis.
- `rebrand.py`: the launcher label (resources.arsc), `APPLICATION_NAME`, and the logos (`LogoFruit`/`LogoNinja`/`LogoTiny` and `LogoLarge` in base).

## Known limitations

- During the winter seasonal event, the menu logo is an image the server sends, so the original logo appears there.
- Themed fruits (Bluey, PAC-MAN, event fruits) stay fruits.
- Custom Sam Altman + Katana adaptive launcher icon (`tools/rebrand.py`).
- 15 in-game Hebrew TTS voice lines for combos, criticals, start, and game over (`tools/ttspatch.py`).
- Pro unlocks & No-Ads / clean menu patches (`tools/propatch.py`).

## Screenshots

| תפריט ראשי | לובי קלאסי |
| :---: | :---: |
| ![Main Menu](screenshots/live_menu.png) | ![Classic Lobby](screenshots/classic-lobby.png) |

| חיתוך כרטיסי מסך | כרטיס מסך חצוי |
| :---: | :---: |
| ![Gameplay GPUs](screenshots/live_action1.png) | ![GPU Sliced](screenshots/live_action2.png) |

| מעבדים וזכרונות RAM באוויר | חיתוך מעבד וזיכרון RAM |
| :---: | :---: |
| ![Hardware CPU & RAM](screenshots/live_hardware1.png) | ![Hardware Sliced](screenshots/live_hardware2.png) |

| מסך סיום בעברית | משימות RTL |
| :---: | :---: |
| ![Game Over](screenshots/live_gameover.png) | ![Missions RTL](screenshots/missions-rtl.png) |
