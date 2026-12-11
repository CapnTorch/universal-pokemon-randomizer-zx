# QoL features: handoff notes

Status, setup and next steps for the quality-of-life additions to Universal
Pokemon Randomizer ZX (UPR ZX). Read this first when you pick the work up on
another computer or with another coding agent.

## 1. Goal

The owner plays Emerald, FireRed/LeafGreen, Platinum and Black/White on an
emulator. They use UPR ZX mostly for cleanup, for example removing trade
evolutions. These additions are new "Misc. Tweaks" checkboxes:

| Tweak (MiscTweak id, bit) | What it does | Status |
|---|---|---|
| Physical/Special Split (`PHYSICAL_SPECIAL_SPLIT`, 27) | Gen 3 moves use their Gen 4+ category | Gen 3 done, owner-tested |
| Modern Learnsets (`MODERN_LEARNSETS`, 28) | Gen 3 level-up learnsets from HGSS; Gen 4 moves become the closest Gen 3 move | Gen 3 done, owner-tested |
| Expanded Item Pocket (`EXPANDED_BAG_POCKETS`, 24) | Gen 3 Items pocket takes over PC item storage (Emerald 80 slots, FR/LG 72) | Gen 3 done, owner-tested |
| HMs Usable From Bag (`HMS_FROM_BAG`, 23) | Owning the HM plus the badge is enough; Fly/Flash in every Pokemon's party menu; HMs can still be taught | Gen 3 done, owner-tested. Platinum (U) Rev 1: done; ROM-checked, not yet played (Fly and Defog in the party menu; Flash is a TM in Gen 4). White (U): done for Cut, Strength, Surf, Waterfall and Dive; ROM-checked, not yet played (Fly from the party menu is not covered) |
| Bonus Pokemon Picker (`BONUS_POKEMON_PICKER`, 25, late) | In-game menu: pick any first-stage Pokemon of a type at the starter and after each gym leader win, at that leader's ace level | Gen 3 done, owner-tested. Platinum (U) Rev 1: done; ROM-checked, not yet played. White (U): done; ROM-checked, not yet played |
| $1 Catalog Clerk (`CATALOG_MART_CLERK`, 26, late) | A second clerk in every Poke Mart sells TMs, Berries, held items, vitamins, PP Up/Max and Elixirs for 1; regular clerks keep normal prices | Gen 3 done, owner-tested. Platinum (U) Rev 1: done; ROM-checked, not yet played. White (U): done (third clerk in every Pokemon Center, buying only); ROM-checked, not yet played |
| Mega Evolution | | Deferred to a separate project |

Gen 3: the owner reported on 2026-12-11 that in-emulator testing passed.

Platinum catalog clerk, ROM-checked, not yet played (2026-12-11): randomized onto a
real Platinum (U) Rev 1 ROM alone, with static/music randomization, and without the
tweak; every output passed `util/qol/check_gen4_rom.py` (ROM SHA-1 equals the
pret/pokeplatinum build; ITCM extension intact; hooks and original bytes checked;
4 catalog sections with 92 TMs, 64 Berries, 112 held items, 10 vitamins/PP items;
all 13 marts have the new clerk at (1,5) with a decodable script and text). The
owner tests it with the checklist in [asm/qol/gen4/README.md](asm/qol/gen4/README.md).

Platinum bonus picker, ROM-checked, not yet played (2026-12-11): randomized alone,
with the catalog, and with catalog + static/music randomization; every output
passed `check_gen4_rom.py` (17 types, 247 species; all 9 hooks found once,
replaced by a Call to the appended picker that starts with the moved commands
and always ends in Return; levels 5/14/22/26/32/37/41/44/50 = each leader's ace;
only new texts used). The "received" jingle ID was confirmed against the ROM's
own gift scripts.

Platinum HMs from the bag, ROM-checked, not yet played (2026-12-11): randomized
alone, with all three Platinum options, and with those plus static/music
randomization; every output passed `check_gen4_rom.py` (3 hooks over the
expected original bytes, code identical to the build). The upstream music and
roamer code in the extension is unchanged; only their randomized data differs
between runs.

White (U) catalog clerk, ROM-checked, not yet played (2026-12-11): randomized with
only this option; the output passed `util/qol/check_gen5_rom.py` (ROM SHA-1 is
White U IRAO rev 0; overlay 21 changed only at the 3 patch places; the price BL
reaches the stub; 95 TMs, 64 Berries, 144 held items, 10 vitamins/PP; in all 14
Pokemon Centers the new NPC, its decoded script and its 8 texts). The Gen 5
addresses come from a raw disassembly and from reading the ROM, not a decomp;
see `asm/qol/gen5/NOTES.md`.

White (U) bonus picker, ROM-checked, not yet played (2026-12-11): randomized alone
and with the catalog; both outputs passed `check_gen5_rom.py` (script command 0x89
points to the picker code; 17 types, 463 species, each list sorted and without
evolution targets; all 12 hooks found once and replaced by a Call to an appended
subroutine that starts with the replaced commands and ends in Return; levels
5/14/20/23/27/31/35/39/43 from the leaders' aces; 11 new texts per hook; the
script files are unchanged outside the hooks).

White (U) HMs from the bag, ROM-checked, not yet played (2026-12-11): randomized
alone and with all three White options; both outputs passed `check_gen5_rom.py`
(command 0x116 and the 2 overlay 21 calls point to the new code; HM moves
[15, 19, 57, 70, 127, 291] copied from the ROM). Fly from the party menu is not
covered on White: it needs at least 4 more party menu hooks that can't be
checked offline, so Fly still needs a Pokemon that knows it. Not yet tried
together with other randomizer settings (for example random trainers).

Gen 3 details (ROM-checked 2026-12-10, owner-tested 2026-12-11): every option was randomized onto real
Emerald (U), FireRed (U) 1.1 and LeafGreen (U) 1.1 ROMs, alone and all together,
and the output passed `util/qol/check_gen3_rom.py`:
- each ROM's SHA-1 equals the pret decomp build, so every hook and symbol address
  in the patches is exact for it;
- every IPS record is intact in the output and every slot was empty;
- all 9 picker hooks per game decode, return to the original script, and use the
  leader's ace level (Emerald 5/15/19/24/29/31/33/42/46, FR/LG 5/14/21/24/29/43/43/47/50);
- the catalog clerk script decodes, with 50 TMs, 43 Berries, 48 held items and
  10 vitamins/PP items;
- the split's category byte is right (Fire Punch, Waterfall, Crunch physical;
  Shadow Ball special), and modern learnsets match HGSS with no duplicates.

Running an emulator from the coding agent was blocked on the original machine,
so the owner tests in an emulator with the checklists in
[asm/qol/gen3/README.md](asm/qol/gen3/README.md) and
[asm/qol/gen4/README.md](asm/qol/gen4/README.md).
FireRed/LeafGreen **1.0** patches were not checked against a ROM (none available).

Decisions already made by the owner (don't reopen them without asking):
- All of Gen 3, Platinum and B/W are in scope, delivered one generation at a
  time: Gen 3 first, then Platinum, then B/W.
- The picker is an in-game menu, not a choice in the randomizer window.
- Larger bag = more distinct slots in the Gen 3 Items pocket.
- One catalog clerk per mart. Stock (owner's later decision): TMs, Berries, held
  items, vitamins, PP Up/PP Max, Elixir/Max Elixir. No balls or medicine. Only the
  catalog clerk charges 1.
- Modern learnsets come from HGSS; missing moves map to the closest Gen 3 move
  using an editable table. No new moves are added to Gen 3.
- The randomizer is built from the command line (see section 4).

## 2. Repository layout (new and changed files)

Paths are relative to this folder (`upr-zx/`).

New:
- `src/com/dabomstew/pkrandom/qol/`
  - `QolPatch.java`: applies a Gen 3 IPS after checking its free-space slot is empty.
  - `PhysicalSpecialSplit.java`: Gen 4+ category per move.
  - `ModernLearnsets.java`: loads the learnset and substitution files.
  - `BonusPickerData.java`, `CatalogData.java`: picker and catalog data (pure Java).
  - `Gen3Script.java`: small Gen 3 script assembler with labels.
  - `Gen3QolScripts.java`: the Gen 3 picker and catalog clerk scripts and menu lists.
  - `ScriptFile.java`: Gen 4/5 script file parser and writer, for the picker and clerk.
  - `Gen4Script.java`: small Gen 4 script assembler (labels, relative jumps).
  - `Gen4QolScripts.java`: the Platinum catalog clerk and bonus picker scripts and texts.
  - `QolSettingsTool.java`: command-line tool that switches tweaks on in a `.rnqs` file.
- `src/com/dabomstew/pkrandom/config/qol_gen4_learnsets.txt` (generated) and
  `qol_gen3_move_substitutions.txt` (hand-reviewed, editable by users).
- `src/com/dabomstew/pkrandom/patches/qol/*.ips`: generated engine patches (Gen 3,
  and `catalog_clerk_pl11` / `bonus_picker_pl11` `.ips` + `.txt` for Platinum), plus
  `gen3_script_data_<game>.txt` and `gen4_script_data_pl11.txt` (map/mart data);
  `catalog_clerk_wu`, `bonus_picker_wu`, `hms_from_bag_wu` and
  `gen5_script_data_wu.txt` for White (U).
- `asm/qol/gen3/`: patch build script, header stubs and README.
- `asm/qol/gen4/`: Platinum build script (`build_gen4.py`), C source in `src/`, README.
- `asm/qol/gen5/`: White (U) build script (`build_gen5.py`), assembly in `src/`, and
  `NOTES.md` (research: addresses, formats, how each Gen 5 feature works).
- `src/com/dabomstew/pkrandom/qol/Gen5Script.java`, `Gen5QolScripts.java`: BW script
  assembler and the catalog clerk script.
- `src/pptxt/PPTxtHandler.java`: `saveEntry` can now append entries (Gen 5 keys).
- `util/qol/`: `build_jar.py`, `make_gen3_learnsets.py`, `check_gen3_rom.py` and
  `check_gen4_rom.py`, `check_gen5_rom.py` (offline checks of an output ROM), testing README.
- `test/com/dabomstew/pkrandom/qol/QolSelfTest.java`: dependency-free test runner.

Changed (small, marked with comments):
- `MiscTweak.java`: new tweaks, plus a `late` flag for tweaks that must run
  after trainers and shops.
- `Randomizer.java`: calls `applyLateTweaks` before the ROM is saved, and logs
  movesets when Modern Learnsets is on.
- `romhandlers/RomHandler.java`, `AbstractRomHandler.java`: `applyLateTweaks`.
- `romhandlers/Gen3RomHandler.java`: availability (`miscTweaksAvailable`), apply
  (`applyMiscTweak`, `applyQolPatch`), and the split's category byte in
  `loadMoves`/`saveMoves`.
- `config/gen3_offsets.ini`: `PhysicalSpecialSplitTweak`, `ExpandedBagPocketsTweak`
  and `HmsFromBagTweak` in the five US sections. A tweak is only offered when its
  key exists, so other languages never see it. `CopyFrom` doesn't copy these
  keys, so each section needs its own.
- `romhandlers/AbstractDSRomHandler.java`: `extendARM9` split so the ITCM extension
  can grow more than once (`growARM9Extension`, zero-filled; `getARM9ExtensionStart/Size`).
- `romhandlers/Gen4RomHandler.java`: availability, `applyCatalogClerk`
  (lists into ARM9, new clerk object, script and texts per mart),
  `applyBonusPokemonPicker` (tables into ARM9, hook + appended script per map),
  `applyQolPatch` (also all of HMs from the bag, which is engine-only).
- `config/gen4_offsets.ini`: `CatalogClerkTweak`, `BonusPickerTweak`, `HmsFromBagTweak` and `QolMapDataTweak` in
  `[Platinum (U Rev 1)]` only.
- `newgui/Bundle.properties`: names and tooltips (`CodeTweaks.<id>.*`).
- `FileFunctions.java`: `getPatchBytes`, `getPatchText`; the substitution file can be overridden.
- `pokemon/ItemList.java`: `getHighestIndex()`.
- `.gitignore`: `asm/qol/gen3/build/`, `asm/qol/gen4/build/`.

Nothing is committed yet. The base is upstream `Ajarmar/universal-pokemon-randomizer-zx`
master at `7f00eb8` (v4.6.1). Run `git status` to see the full change set.

## 3. Setting up a new computer

Expected layout (the scripts assume `tools/` and `dist/` sit next to `upr-zx/`):

```
pkmn/
  upr-zx/                this repository
  tools/
    jdk/<jdk>/bin/                       any JDK 9+ (output targets Java 8)
    armgcc/<toolchain>/bin/              Arm GNU Toolchain (arm-none-eabi), 13.3.rel1 tested
    decomps/pokeemerald                  github.com/pret/pokeemerald
    decomps/pokefirered                  github.com/pret/pokefirered
    decomps/pokeemerald-sym              pret/pokeemerald, branch "symbols"
    decomps/pokefirered-sym              pret/pokefirered, branch "symbols"
    decomps/pokeplatinum                 github.com/pret/pokeplatinum
    decomps/pokeplatinum-xmap            pret/pokeplatinum, branch "xmap"
    pokeapi/                             only to regenerate learnsets (PokeAPI data/v2/csv)
  dist/                  built jar
```

`tools/` is not part of the repository. Copy it over, or recreate it:

1. **JDK:** Eclipse Temurin 17 (portable zip is fine).
2. **Python 3.8+.**
3. **Arm GNU Toolchain** from developer.arm.com (Windows: `mingw-w64-i686-arm-none-eabi`
   zip; Linux/macOS builds also work). Only needed to rebuild the Gen 3 patches.
4. **Decomps** (only for rebuilding patches), at the commits the patches were reviewed
   against:

   ```
   git clone https://github.com/pret/pokeemerald tools/decomps/pokeemerald
   git -C tools/decomps/pokeemerald checkout 6794a61d4d2d1efdc5a8002bd0fd05ac2a06f516
   git clone https://github.com/pret/pokefirered tools/decomps/pokefirered
   git -C tools/decomps/pokefirered checkout ce6406d8c2eaf46d543c8a2606de0c3cb1951982
   git clone -b symbols https://github.com/pret/pokeemerald tools/decomps/pokeemerald-sym
   git -C tools/decomps/pokeemerald-sym checkout 34801648e774770df81fe27968075429778ebe31
   git clone -b symbols https://github.com/pret/pokefirered tools/decomps/pokefirered-sym
   git -C tools/decomps/pokefirered-sym checkout 3b401eaf14f193946899eb7c056d5ac02a470126
   git clone https://github.com/pret/pokeplatinum tools/decomps/pokeplatinum
   git -C tools/decomps/pokeplatinum checkout 0660186c565124910371a3b0516a1b1df31b5b93
   git clone -b xmap https://github.com/pret/pokeplatinum tools/decomps/pokeplatinum-xmap
   git -C tools/decomps/pokeplatinum-xmap checkout 489c472bc7dd3ca326ca3629e76d36c447d6e4ea
   ```
   (`build_gen3.py` and `build_gen4.py` warn when a checkout is at a different commit.)
5. **ROMs** are never stored in the repository. Use your own copies.

Notes from the original machine (a corporate Windows laptop):
- A web filter blocked `.jar` downloads (JetBrains, Maven Central), so the
  IntelliJ form compiler wasn't available. That is why the build is command-line
  only. On an unrestricted computer, IntelliJ can build the normal GUI
  (open the project, build the artifact).
- Don't disable certificate or TLS checks to get around download errors.

## 4. Build and test commands

Run from `pkmn/`. Replace the JDK path with yours.

Build the jar (writes `dist/PokeRandoZX-qol.jar`):

```
python upr-zx/util/qol/build_jar.py --jdk tools/jdk/<jdk>/bin
```

Run the self-test (prints `ALL PASSED`). It isn't packed into the jar, so compile
it with the sources (Git Bash or any POSIX shell):

```
find upr-zx/src upr-zx/test -name "*.java" > srcs.txt
javac --release 8 -encoding UTF-8 -d build/classes @srcs.txt
cp -r upr-zx/src/com/dabomstew/pkrandom/config upr-zx/src/com/dabomstew/pkrandom/patches build/classes/com/dabomstew/pkrandom/
java -cp build/classes com.dabomstew.pkrandom.qol.QolSelfTest
```

Rebuild the Gen 3 patches (only after changing `asm/qol/gen3/build_gen3.py`):

```
cd upr-zx/asm/qol/gen3
python build_gen3.py --tools ../../../../tools            # all features, all 5 revisions
python build_gen3.py --tools ../../../../tools --feature hms_from_bag --game em
```

Rebuild the Platinum patches (only after changing `asm/qol/gen4/`):

```
cd upr-zx/asm/qol/gen4
python build_gen4.py --tools ../../../../tools
```

Rebuild the White (U) patches (only after changing `asm/qol/gen5/`):

```
cd upr-zx/asm/qol/gen5
python build_gen5.py --tools ../../../../tools
```

Randomize a ROM from the command line (the GUI can't be built without IntelliJ):

```
java -cp dist/PokeRandoZX-qol.jar com.dabomstew.pkrandom.qol.QolSettingsTool my.rnqs my-qol.rnqs HMS_FROM_BAG EXPANDED_BAG_POCKETS
java -jar dist/PokeRandoZX-qol.jar cli -i emerald.gba -o emerald-qol.gba -s my-qol.rnqs -l
```

Check an output ROM against its original without an emulator (prints `ALL CHECKS PASSED`):

```
python upr-zx/util/qol/check_gen3_rom.py --game em --original emerald.gba --output emerald-qol.gba
python upr-zx/util/qol/check_gen4_rom.py --original platinum.nds --output platinum-qol.nds
python upr-zx/util/qol/check_gen5_rom.py --original white.nds --output white-qol.nds
```

`my.rnqs` comes from *Save Settings* in the official 4.6.1 GUI; use `-` for
defaults; `--list` shows all tweak names. Details: [util/qol/README.md](util/qol/README.md).

Regenerate the learnset data (rarely needed):
`python upr-zx/util/qol/make_gen3_learnsets.py --csv tools/pokeapi`. The
substitution table is hand-reviewed; `--draft-substitutions` won't overwrite it
without `--force`.

## 5. How the Gen 3 engine patches work

Details in [asm/qol/gen3/README.md](asm/qol/gen3/README.md). In short:
- Each changed game function is copied from the pret decomp, edited with exact
  text replacements (each must match exactly once), and compiled with
  `arm-none-eabi-gcc -mabi=apcs-gnu -mlong-calls` (struct layout matches the
  original compiler; checked at build time).
- Undefined symbols come from the decomp `.sym` files for each revision.
- Code goes in a per-feature 64 KB slot from `0x08F00000` (split), `0x08F10000`
  (pocket), `0x08F20000` (HMs), `0x08F30000` (script list menu), `0x08F40000`
  (catalog prices). **The next feature should use `0x08F50000`.**
  The original function starts with a 16-byte jump to the new code.
- `QolPatch.applyGen3` refuses to patch if the slot isn't empty (`0xFF`).
- `QolSelfTest` checks every patch's slot and hook count, and that no two
  features hook the same bytes. Add new patches to its `GEN3_PATCHES` table.

Adding a Gen 3 engine feature:
1. Add a spec to `FEATURES` in `build_gen3.py` with a new `base`.
2. Build it, then read `build/<feature>/<game>/manifest.txt` and the generated C.
3. Add `<Name>Tweak=qol/<feature>_<game>` to the five US sections of `gen3_offsets.ini`.
4. Gate it in `Gen3RomHandler.miscTweaksAvailable` and call `applyQolPatch` in `applyMiscTweak`.
5. Add it to `GEN3_PATCHES` in `QolSelfTest`, and a testing checklist to the README.

## 5b. How the Platinum patches work

Details in [asm/qol/gen4/README.md](asm/qol/gen4/README.md). In short:
- Platinum (U) Rev 1 is byte-identical to the pret/pokeplatinum build; addresses
  come from the `xmap` branch's `platinumus.xMAP`.
- Code lives in the ARM9 ITCM extension (after upstream's music/roamer fixes),
  starting at extension + `0x200`. Each feature gets a slot; the catalog uses
  `0x0000-0x05FF`, the picker `0x0600-0x0DFF`, HMs `0x0E00-0x11FF`. **The next feature should use `0x1200`.**
- Hooks: a repointed field script command table entry (existing command, or the
  unused 0x004/0x005 for new ones; 0x006+ are also unused), or a 16-byte jump
  stub at a function start. Script hooks replace whole commands with
  `Call` + Noops and move them into the appended code (`buildHookCall`). `QolPatch.applyGen4` checks the extension, that the slot is
  zero and that every hook's original bytes match before patching.
- Scripts and texts are appended per map by `Gen4RomHandler` (`Gen4Script`,
  `Gen4QolScripts`, `ScriptFile`); new NPCs are added to the map's event data.

## 6. Conventions and gotchas

- Line endings: `Randomizer.java`, `RomHandler.java`, `FileFunctions.java`,
  `gen3_offsets.ini` and `util/qol/README.md` use CRLF; most other files use LF.
  Keep each file's existing style, or the diff becomes the whole file.
- Java 8 source level (`javac --release 8`). No new dependencies: the project
  has no build file or test framework.
- `MiscTweak` bits are stored in one int in the settings string, so new tweaks
  need no `SettingsUpdater` migration. Bits up to 28 are used.
- Late tweaks (`isLate()`) run in `applyLateTweaks`, after shops and pickup items
  and before the ROM is saved. The picker needs final trainer levels and Pokemon.
- Don't use `sed -i` from Git Bash on CRLF files: it rewrites them with LF.
- Gen 3 picker/catalog: `Gen3RomHandler.applyBonusPokemonPicker` and
  `applyCatalogClerk` check every hook address and mart map in the ROM before
  changing it (data from `patches/qol/gen3_script_data_<game>.txt`).
- The randomizer's free-space finder skips bytes that aren't `0xFF`, so patched
  slots stay safe from later data writes.
- Each new option's tooltip should name the games it supports.

## 7. Next steps

1. **Owner testing of the Platinum catalog clerk, bonus picker and HMs from
   the bag** with the checklists in `asm/qol/gen4/README.md`. Fix whatever they
   report, quoting the step. If FR/LG 1.0 ROMs become available, run
   `check_gen3_rom.py` on them too.
2. **Owner testing of the White (U) catalog clerk, bonus picker and HMs from the
   bag** with the checklists in `asm/qol/gen5/NOTES.md`. B/W has only a raw
   disassembly (`tools/decomps/pokeblack`, read-only; its policy rejects LLM
   contributions), so this is the riskiest part.
3. **Black (U)**: needs a US Black ROM. Port the three White features using the
   Black/White address shifts in `asm/qol/gen5/NOTES.md`, then re-find every
   script hook in Black's files (they are matched by bytes, so they may differ).
4. **Fly from the party menu on White** (optional): needs party menu hooks in
   overlay 91; see `asm/qol/gen5/NOTES.md`. Ask the owner first, as it can only
   be verified by playing.
5. **Mega Evolution:** separate future project.

## 8. Instructions for coding agents

- Read this file and [asm/qol/gen3/README.md](asm/qol/gen3/README.md) (and
  [asm/qol/gen4/README.md](asm/qol/gen4/README.md) for Platinum) before
  changing anything.
- No ROMs are in the repository. Never add ROMs, save files or copyrighted game
  assets.
- Run `QolSelfTest` after every change, and rebuild the patches after changing
  `build_gen3.py`. Report results honestly; nothing here has been tested on a ROM
  until the owner says so.
- Keep changes to upstream files small and commented.
- Ask the owner before changing a decision listed in section 1.
