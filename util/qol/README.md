# Testing the quality-of-life features

The randomizer window can't be built without IntelliJ, so testing uses command-line
mode. You need Java 8 or newer to run it.

## 1. Build the jar (or use the one in `pkmn/dist/`)

```
python build_jar.py --jdk <JDK bin folder>
```

This writes `pkmn/dist/PokeRandoZX-qol.jar`.

## 2. Make a settings file

Start from your usual settings. In the **official** randomizer (UPR ZX 4.6.1),
choose your options (for example, the impossible-evolution fix) and use
*Save Settings* to get a `.rnqs` file. Then switch on the new options:

```
java -cp PokeRandoZX-qol.jar com.dabomstew.pkrandom.qol.QolSettingsTool my.rnqs my-qol.rnqs PHYSICAL_SPECIAL_SPLIT MODERN_LEARNSETS EXPANDED_BAG_POCKETS HMS_FROM_BAG BONUS_POKEMON_PICKER CATALOG_MART_CLERK
```

Use `-` instead of `my.rnqs` to start from default settings, and `--list` to see
every option name.

## 3. Randomize

```
java -jar PokeRandoZX-qol.jar cli -i emerald.gba -o emerald-qol.gba -s my-qol.rnqs -l
```

`-l` also writes a log next to the output ROM that lists every Pokemon's new
learnset, so you can check them without playing.

## 4. Check the output ROM (optional, no emulator)

`check_gen3_rom.py` compares the randomized ROM with your unmodified one. It
confirms the original is the exact revision the patches were built for, that
every applied QoL patch is intact, and that the bonus picker and catalog clerk
scripts decode correctly (levels, return points, mart lists):

```
python check_gen3_rom.py --game em --original emerald.gba --output emerald-qol.gba
```

`--game` is one of `em`, `fr10`, `fr11`, `lg10`, `lg11`. It prints
`ALL CHECKS PASSED` or lists each failure. It doesn't replace playing the game.

For Platinum, `check_gen4_rom.py` does the same (ARM9 extension, patch hooks,
catalog stock, each mart's new clerk, script and texts, and every bonus
picker hook, its level and texts):

```
python check_gen4_rom.py --original platinum.nds --output platinum-qol.nds
```

For White (U), `check_gen5_rom.py` finds which QoL options are in the ROM and
checks them: the ARM9 extension and overlay patches; the catalog lists and each
Pokemon Center's new clerk, script and texts; the bonus picker's tables, hooks,
levels and texts; and the HMs from the bag code and HM move table:

```
python check_gen5_rom.py --original white.nds --output white-qol.nds
```

## What to check

- **Physical/Special Split, Expanded Item Pocket, HMs Usable From Bag, Bonus
  Pokemon Picker, $1 Catalog Clerk:** see the
  checklists in `asm/qol/gen3/README.md` (Platinum: `asm/qol/gen4/README.md`;
  White: `asm/qol/gen5/NOTES.md`). Test each one alone first.
- **Modern Learnsets:** in the log, check that:
  - Charmander learns Flame Wheel at 25 (Fire Fang in Gen 4).
  - Absol learns Crunch (Night Slash in Gen 4).
  - Sneasel learns Powder Snow at 49 (Ice Shard in Gen 4).
  - No Pokemon learns a move twice.

  In game, catch or receive a few Pokemon and level them up past a new move.
- Both options can be combined with your usual settings.

Option availability:

| Option | Games |
|---|---|
| Physical/Special Split | Emerald (U), FireRed/LeafGreen (U) 1.0 and 1.1 |
| Expanded Item Pocket | Emerald (U), FireRed/LeafGreen (U) 1.0 and 1.1 |
| HMs Usable From Bag | Emerald (U), FireRed/LeafGreen (U) 1.0 and 1.1, Platinum (U) Rev 1, White (U) (no Fly from the party menu) |
| Bonus Pokemon Picker | Emerald (U), FireRed/LeafGreen (U) 1.0 and 1.1, Platinum (U) Rev 1, White (U) |
| $1 Catalog Clerk | Emerald (U), FireRed/LeafGreen (U) 1.0 and 1.1, Platinum (U) Rev 1, White (U) |
| Modern Learnsets | every Gen 3 game (it only changes data) |
