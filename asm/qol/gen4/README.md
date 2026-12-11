# Gen 4 quality-of-life patches (Platinum)

Supported revision: **Platinum (U) Rev 1** (SHA-1 `0862ec35b24de5c7e2dcb88c9eea0873110d755c`),
the ROM pret's pokeplatinum decomp builds. Only that ini section
(`[Platinum (U Rev 1)]` in `config/gen4_offsets.ini`) names the patches, so other
revisions and languages never get the options.

| Feature | Status |
|---|---|
| $1 Catalog Clerk (`CATALOG_MART_CLERK`) | Done, checked offline on a ROM, not yet played |
| Bonus Pokemon Picker (`BONUS_POKEMON_PICKER`) | Done, checked offline on a ROM, not yet played |
| HMs Usable From Bag (`HMS_FROM_BAG`) | Done, checked offline on a ROM, not yet played |

The physical/special split, modern learnsets and a larger Items pocket aren't
needed in Platinum: it already has all three.

## How a patch works

- **Where the code goes.** New code runs from ITCM. The randomizer grows the
  ITCM part of the ARM9 (`AbstractDSRomHandler.growARM9Extension`). The first
  `0x200` bytes of that extension belong to upstream tweaks (music fix 240
  bytes, roamers 184 bytes); QoL features follow, each in its own slot:

  | Slot (from extension + 0x200) | RAM | Feature |
  |---|---|---|
  | `0x0000`-`0x05FF` | `0x01FF8860` | Catalog clerk |
  | `0x0600`-`0x0DFF` | `0x01FF8E60` | Bonus picker |
  | `0x0E00`-`0x11FF` | `0x01FF9660` | HMs from the bag |
  | `0x1200`+ | | free for the next feature |

  The extension is only grown when a QoL option is on, and the layout is the
  same whether or not an upstream tweak extended the ARM9 first. The larger
  ARM9 image still ends inside the static BSS, which the game clears only after
  copying ITCM out, so nothing else moves. ITCM holds 32 KB in all.
- **Hooks.** Either a 16-byte jump at a function's start (same stub as Gen 3),
  or a repointed entry in the field script command table (`gFieldScriptCommands`):
  an existing command, or one the game never uses (0x004, 0x005) for a new command.
- **Safety checks** (`qol/QolPatch.applyGen4`): the extension is where the patch
  was built for, the patch's region is still zero, and every hook replaces
  exactly the bytes the build expects (recorded in the patch's `.txt` file).
  Any mismatch stops randomization with a message.
- **Addresses** come from the decomp's link map (branch `xmap`); struct offsets
  the C code uses were read from the ROM's own code (see the comments in `src/`).

## Rebuilding

Needs Python 3.8+, the Arm GNU Toolchain, and in the tools folder:

```
tools/decomps/pokeplatinum        pret/pokeplatinum at 0660186c565124910371a3b0516a1b1df31b5b93
tools/decomps/pokeplatinum-xmap   pret/pokeplatinum branch "xmap" at 489c472bc7dd3ca326ca3629e76d36c447d6e4ea
```

The xmap commit is generated from that main commit (same subject line). Then:

```
python build_gen4.py --tools ../../../../tools
```

It writes `patches/qol/<feature>_pl11.ips` and `.txt`, plus
`gen4_script_data_pl11.txt` (map header table, the marts and the picker hooks), and a manifest in
`build/<feature>/pl11/`. It also checks that the script opcodes in
`qol/Gen4Script.java` match the decomp's command table.

## Catalog clerk

- **Engine** (`src/catalog_clerk.c`):
  - Script command `PokeMartSpecialties` (0x148) is repointed. Mart IDs
    `0x3F00`+ open catalog section N from lists the randomizer writes; `0x3FFF`
    ends the catalog. Other IDs behave as before.
  - `Item_LoadParam` returns a price of 1 while the catalog is open. This covers
    the mart's prices and the Bag's sell screen, so selling there pays 0.
- **Map data** (Java, `Gen4RomHandler.applyCatalogClerk`): every regular Poke
  Mart (13: Jubilife, Canalave, Oreburgh, Eterna, Hearthome, Pastoria,
  Sunyshore, Snowpoint, Fight Area, Sandgem, Floaroma, Solaceon, Survival Area)
  gets a third clerk behind the left end of the counter at (1, 5). The script and
  texts are appended to that mart's own script file and text bank.
- **Stock:** TMs (92), Berries (64), held items (pocket Items with a hold effect,
  112) and vitamins / PP Up / PP Max / Elixir / Max Elixir (10), from
  `CatalogData` like Gen 3. No balls, medicine, key items or HMs.

## Bonus Pokemon picker

- **Engine** (`src/bonus_picker.c`): two script commands the game never uses
  are repointed:
  - `0x004 GiveMonOrPC species, level, resultVar` builds the Pokemon exactly like
    `GivePokemon` (Poke Ball, met here, random IVs, no item), adds it to the
    party, or to the first free PC box when the party is full. Result: 0 party,
    1 PC, 2 no room. Either way it is registered as caught.
  - `0x005 PickerQuery list, index, resultVar` reads tables the randomizer
    writes: list `0xFF` is the type menu (type IDs), list N the species of type
    entry N. `0xFFFF` past the end. This keeps the species lists in one place
    instead of in every hooked map's script file.
- **Scripts** (`Gen4QolScripts.buildPicker`, written by
  `Gen4RomHandler.applyBonusPokemonPicker` after trainers are final): appended
  to the hooked map's script file, with 10 texts appended to its text bank. The
  menus are list menus filled in a loop (`BufferTypeName` /
  `BufferSpeciesNameFromVar` + one "{name}" entry text), 26 species per page plus
  "More..." (the last page's "More..." returns to the first). Uses temporary
  vars `0x8008`-`0x800B`, which none of the hooked scripts read.
- **Hooks** (from `gen4_script_data_pl11.txt`): the listed commands are found
  exactly once in the map's script file, copied to the start of the picker
  subroutine, and replaced by `Call picker` plus Noops, so the original script
  carries on afterwards.

  | Pick | Map | Replaced commands | Level (unrandomized) |
  |---|---|---|---|
  | 0 | Route 201 | `GivePokemon` of the starter | 5 |
  | 1-8 | each Gym (leader room) | `GiveBadge` + `IncrementTrainerScore2` | ace of that leader: 14, 22, 26, 32, 37, 41, 44, 50 |

  Gym order is Platinum's: Roark, Gardenia, Fantina, Maylene, Wake, Byron,
  Candice, Volkner. Each pick happens right after the badge fanfare, before the
  leader explains the badge and gives the TM.
- **Choices:** every species nothing evolves into, listed under each of its
  types (`BonusPickerData`, as Gen 3): 17 types, 247 species, 343 entries.

Known limits: a skipped pick can't be claimed later. No nickname prompt.

## HMs usable from the bag

- **Engine only** (`src/hms_from_bag.c`, no map changes). When no party Pokemon
  knows an HM move but that HM is in the bag, the game acts as if the first
  Pokemon that isn't an Egg knew it (its name and cut-in are shown). Which item
  teaches which move comes from the ROM (`Item_MoveForTMHM`). Badge checks are
  the game's own and unchanged. Hooks:
  - `Party_HasMonWithMove` (jump): the overworld Surf prompt (water + A) and
    going down waterfalls while surfing.
  - Script command `FindPartySlotWithMove` (0x09A, repointed): the Cut, Rock
    Smash, Strength, Rock Climb, Surf and Waterfall scripts, and the Canalave
    library rival (who already accepted HM04 in the bag).
  - `GetContextMenuEntriesForPartyMon` (jump): the party menu adds FLY and DEFOG
    for every Pokemon while HM02 / HM05 are in the bag. A Pokemon shows at most 4
    field moves, so one that already knows 4 doesn't get them.
- Flash is TM70 in Platinum, so it isn't covered. HMs can still be taught.

## Testing checklist (emulator, unmodified Platinum Rev 1)

Randomize with only the option being tested checked first, then together with
your usual settings. Use save states. Note the step if anything goes wrong.

### Catalog clerk

1. Enter the Jubilife Mart. A third clerk stands behind the counter, left of the
   other two. Walk to the tile in front of the counter's left end and talk to them.
2. "This is the catalog counter! Everything here is just $1." and a list:
   TMs, Berries, Held items, Vitamins & PP. B leaves ("Please come again!").
3. Open TMs: the list scrolls through all 92 TMs, each priced 1. Buy one: money
   goes down by 1. Buy several at once.
4. Back in the menu ("Would you like to see another section?"), open Berries,
   Held items and Vitamins & PP the same way.
5. Choose Sell at the catalog clerk: items sell for 0.
6. Talk to the regular clerk and the specialty clerk: normal prices, and
   selling pays normally again.
7. Visit two more marts (for example Oreburgh and Pastoria): the clerk is there too.
8. Veilstone Department Store: normal prices on every floor.
9. Save, reset, load: the clerk is still there and prices are normal at the
   regular clerks.
10. With "Randomize static Pokemon" and "Correct static music" also on, check
    that a legendary's battle music and a roaming Pokemon (Mesprit) still work.

### Bonus Pokemon picker

1. New game. Right after choosing your starter on Route 201: "You may also
   choose a bonus Pokemon to start with! It will join you at Lv. 5."
2. The type list shows 17 types. Pick Water: the species list scrolls, and the
   last entry is "More..." which shows the next page (and wraps to the first).
   B on a species list goes back to the types; B on the types asks "Skip the
   bonus Pokemon?" (No returns to the types).
3. Choose a species, answer "Take X?" with No: back to the same list. Then Yes:
   the jingle plays and "[Player] received X!". It's in the party at Lv. 5, in a
   Poke Ball, met on Route 201, and in the Pokedex as caught.
4. The scene continues normally: Rowan leaves, the rival battle works with two
   Pokemon in the party.
5. Beat Roark: after the badge fanfare the picker appears at Lv. 14. Afterwards
   Roark still explains the badge and gives TM76, and the badge is on the
   Trainer Card.
6. With a full party, pick at the next gym: "X was sent to the PC." Check the box.
7. Fantina (gym 3, leader room) and Volkner (gym 8, last room): the picker
   appears and the scripts finish normally.
8. Save, reset, load: the picked Pokemon are there.

### HMs from the bag

Use a party in which nobody knows the HM moves.

1. With HM01 and the Forest Badge, talk to a Cut tree: "Would you like to use
   Cut?", the first Pokemon's name and cut-in, and the tree is cut. Without the
   badge the game still refuses.
2. Rock Smash (HM06, Coal Badge), Strength (HM04, Mine Badge): same. Strength
   boulders can be pushed afterwards.
3. Surf (HM03, Fen Badge): face water and press A: the Surf prompt appears and
   you ride the first Pokemon.
4. Waterfall (HM07, Beacon Badge) going up, and surfing down a waterfall.
   Rock Climb (HM08, Icicle Badge) on a rocky wall.
5. Party menu: every non-Egg Pokemon lists FLY once you have HM02. With the
   Cobble Badge it opens the map; without it the game says so. A Pokemon that
   knows 4 field moves doesn't get the extra entry.
6. Defog (HM05) in a foggy area (for example Route 210 north): DEFOG in the party
   menu clears the fog (Relic Badge needed).
7. Teach Fly from the bag: it's learned normally and FLY is listed once.
8. An Egg in the first slot: the next Pokemon is used.
9. Save, reset, load: all of the above still works.
