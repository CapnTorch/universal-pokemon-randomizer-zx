# Gen 3 quality-of-life patches

The patches are built **without a ROM**. `build_gen3.py` copies the functions it
changes from the pret decompilations, applies a short list of exact text edits
(or uses a short hand-written replacement), compiles them with the Arm GNU
Toolchain, and writes one IPS per ROM revision to
`src/com/dabomstew/pkrandom/patches/qol/`.

Supported revisions: Emerald (U), FireRed (U) 1.0/1.1, LeafGreen (U) 1.0/1.1.
Each `[... (U) ...]` section of `config/gen3_offsets.ini` names its own patches,
so other languages and ROM hacks never get the options.

## How a patch works

- New code goes in a reserved region at `0x08F00000`, which is empty (`0xFF`) in
  vanilla ROMs. Each feature has its own 64 KB slot, so any combination can be
  applied:

  | Slot | Feature |
  |---|---|
  | `0x08F00000` | Physical/special split |
  | `0x08F10000` | Expanded Items pocket |
  | `0x08F20000` | HMs from the bag |
  | `0x08F30000` | Script list menu (bonus picker and catalog clerk) |
  | `0x08F40000` | Catalog prices |
  | `0x08F50000`+ | free for future features |

  Before patching, `qol/QolPatch.java` checks that the slot is still empty and
  refuses to patch otherwise, for example on a ROM hack.
- The first 16 bytes of each replaced function become a jump to its new version
  (`bx pc; nop; ldr ip,[pc]; bx ip; .word target|1`). That jump changes no
  argument registers. No two features replace the same function
  (`QolSelfTest` checks this).
- Struct layouts are checked during the build: the size of each table the
  patch uses must equal its size in the ROM's symbol file. Features that rely
  on a save-block layout also check it with `_Static_assert`.

## Rebuilding

You need Python 3.8+, the Arm GNU Toolchain (arm-none-eabi, tested with 13.3),
and these clones in one tools folder:

```
tools/
  armgcc/<toolchain>/bin/arm-none-eabi-gcc
  decomps/pokeemerald        (pret/pokeemerald)
  decomps/pokefirered        (pret/pokefirered)
  decomps/pokeemerald-sym    (pret/pokeemerald, branch "symbols")
  decomps/pokefirered-sym    (pret/pokefirered, branch "symbols")
```

Then run `python build_gen3.py --tools <tools folder>` (add `--feature NAME` or
`--game em` to build only part). The script warns if a decomp is not at the
commit the patches were reviewed against (`DECOMP_COMMITS`). Generated C sources
and a manifest (hook addresses and every ROM symbol used) are kept in
`build/<feature>/<game>/` for review.

### Writing a function spec

Each entry in a feature's `functions` list describes one replaced function.
Any value can be given once or as `{"em": ..., "frlg": ...}`.

| Key | Meaning |
|---|---|
| `src` | Decomp source file. Its real headers are included. |
| `name` | Function to replace (its address comes from the `.sym` file). |
| `edits` | Exact text edits to the copied function: `("replace", old, new)` must match once; `("move", start, end, before)`. |
| `body` | Hand-written replacement instead of `edits`. |
| `helper` | C code placed before the function (shared helpers, asserts). |
| `statics` | `extern` declarations for `static` functions and variables of the source file. |
| `defines`, `structs`, `enums` | Copied from the source (`enums` takes `(file, name in enum)`). |
| `strings` | `{c_name: "text"}` encoded with the decomp's `charmap.txt`. |
| `includes`, `skip_includes` | Extra headers, or headers that need files the decomp generates at build time. |
| `sym_hints` | Per family: `{name: anchor}` for a static name defined in several files; the copy nearest the anchor (another static of the same file) is used. |
| `families` | Limit a function to `("em",)` or `("frlg",)`. |
| `hook` | `False` for new code that doesn't replace a game function (list it in the feature's `exports`). |

A feature's `exports` are written to `<feature>_<game>.exports` (`name=0x08F3xxxx`),
so scripts the randomizer writes can `callnative` them.

The build also writes `gen3_script_data_<game>.txt`: where the bonus picker hooks
into the starter and gym-leader scripts (from the decomp's script labels), and
where each Poke Mart gets its catalog clerk (from the decomp's map data). The
format is described above `PICK_HOOKS` in `build_gen3.py`.

## Features

### Physical/special split (`physical_special_split_*.ips`)

Replaces three functions:

| Function | Change |
|---|---|
| `CalculateBaseDamage` | Picks Attack/Defense or Sp. Atk/Sp. Def by the move's category. Type-boosting items and Thick Fat use the matching stat. Weather and Flash Fire now apply to physical Fire/Water moves too. |
| `Cmd_datahpupdate` | Counter and Mirror Coat track damage by category. |
| `Cmd_accuracycheck` | Hustle's accuracy drop follows category. |

The randomizer writes each move's category into the unused byte `+9` of its
12-byte move entry (0 = physical, 1 = special, 2 = status). A move marked status
keeps the old type rule.

Known limits: the summary screen does not show categories, and the built-in
AI's Counter/Mirror Coat hints still assume the old type rule.

### Expanded Items pocket (`expanded_bag_pockets_*.ips`)

In the save data, PC item storage sits directly before the bag's Items pocket
(Emerald: 50 + 30 slots, FR/LG: 30 + 42). The Items pocket now starts at the PC
slots and uses both: **80 slots in Emerald, 72 in FireRed/LeafGreen**. The save
format does not change.

| Function | Change |
|---|---|
| `SetBagItemsPointers` / `SetBagPocketsPointers` | Items pocket starts at `pcItems`, with the combined capacity. |
| `AddPCItem` | Goes to the bag (new-game Potion, give-item fallback, `addpcitem`). |
| `CheckPCHasItem` | Always false; the bag check covers those items. |
| `SavePlayerBag` | Keeps the borrowed slots correct when a link battle or Union Room visit restores the bag. |
| `AllocateBagItemListBuffers` / `TryAllocListMenuBuffers` | Bag list buffers sized for the bigger pocket. |
| `PlayerPC_ItemStorage` / `Task_PlayerPcItemStorage` | PC > Item Storage shows "Stored items are now kept in the BAG's ITEMS POCKET." |
| `BackUpPlayerBag`, `RestorePlayerBag` (FR/LG) | Teachy TV demos save and restore the borrowed slots too. |

Known limits:
- PC item storage is gone.
- **Start a new save.** On an old save, items stored in the PC show up in the
  bag with wrong quantities, because PC quantities are stored unencrypted.
- Emerald's Wally catching tutorial briefly shows your own items in the bag
  (display only; nothing changes).

### HMs from the bag (`hms_from_bag_*.ips`)

Owning the HM, plus the usual badge, is enough to use its field move.

| Function | Change |
|---|---|
| `ScrCmd_checkpartymove` | If no Pokemon knows the move but its HM is in the bag, picks a party Pokemon anyway: the first that could learn the HM, otherwise the first that isn't an Egg. It appears in the field animation. Covers Cut, Strength, Rock Smash, Surf, Waterfall and Dive. |
| `PartyHasMonWithSurf` | Owning HM03 counts (walking into water; FR/LG fast currents). |
| `SetPartyMonFieldSelectionActions` | FLY and FLASH appear in every Pokemon's party menu while you own the HM. |

Badge checks are unchanged: the game's own scripts and party-menu checks still
apply. Teaching an HM works as before, so you can still teach Fly or Flash if
you want them on a Pokemon. The party menu shows at most 8 entries; a Pokemon
that already knows four field moves won't get the extra entries.

### Script list menu (`script_list_menu_*.ips`)

New code only; no game function is replaced. `Qol_ShowList` shows a scrollable
list from data the randomizer writes (the address is passed in `0x8004`/`0x8005`)
and returns the chosen entry's id in `VAR_RESULT`, or `0xFFFF` for B. Both the
bonus picker and the catalog clerk use it.

### Bonus Pokemon picker (randomizer-written scripts + the list menu)

The randomizer writes the picker script after trainers are final, so levels
follow randomized trainers. Hooks (from `gen3_script_data_<game>.txt`):

| Pick | Emerald | FireRed/LeafGreen |
|---|---|---|
| Starter (Lv. 5) | after Birch's nickname prompt | after Oak's nickname prompt |
| Gyms 1-8 | each leader's "defeated" script; Norman: just before "received the Balance Badge" | each leader's "defeated" script |

Flow: type list, then species list (B goes back), then "Take X?" (No goes back to
the species list). B on the type list asks whether to skip the pick. The
Pokemon comes from `givemon`, so it goes to the PC when the party is full.
Choices: every species that nothing evolves into, listed under each of its
types. The level is that leader's highest-level Pokemon.

Known limits: a skipped pick can't be claimed later. The pick happens right after
the battle, before the leader hands over the badge.

### Catalog clerk (`catalog_prices_*.ips` + randomizer-written script + map data)

Every regular Poke Mart (12 per game) gets a second clerk behind the counter,
directly above the first. In Verdanturf (Emerald) and Vermilion (FR/LG) the NPC
standing where you talk to the new clerk moves one tile right. The clerk sells,
for 1 each: **TMs, Berries, held items, and vitamins / PP Up / PP Max / Elixir /
Max Elixir**. No balls, medicine, key items or HMs.

`GetItemPrice` / `ItemId_GetPrice` returns 1 while `VAR_0x800B` is `0xCA7A`, which
the clerk's script sets only while its mart is open. Regular clerks keep normal
prices. Selling to the catalog clerk pays 0, so sell to the regular clerk.

## Testing checklist (emulator, unmodified ROM)

Randomize with **only** the option being tested checked. Use save states. If
anything crashes or looks wrong, note the game, revision (1.0/1.1) and the step.

### Physical/special split

1. The game boots, and a wild battle works.
2. **Physical Fire move:** a Fire Punch or Blaze Kick user's damage goes up with
   Attack (Swords Dance), not Sp. Atk (Growth).
3. **Special Ghost move:** Shadow Ball's damage follows Sp. Atk.
4. **Counter vs Shadow Ball fails, Mirror Coat vs Shadow Ball works.** Also try
   Counter against Crunch.
5. **Weather:** Waterfall does more damage in rain.
6. **Hustle** (Togepi/Corsola): physical moves still miss more often, and
   special moves don't.
7. Save, reset, load, and battle again.

### Expanded Items pocket (new game)

1. Start a new game. The Potion that used to be in the PC is in the bag.
2. PC > Item Storage shows the new message and returns to the PC menu.
3. Collect or buy more than 30 (Emerald) / 42 (FR/LG) different Items-pocket
   items. Scroll the whole list, use, toss, give and register items, and
   reorder them with SELECT.
4. Save, reset and load: every item and quantity is unchanged.
5. FR/LG: watch a Teachy TV demo, then check the bag is unchanged.
6. Optional: a link battle or Union Room visit, then check the bag.

### HMs from the bag

Use a party with no Pokemon that knows the HM moves.

1. With HM01 and the badge, cut a tree. Without the badge it still refuses.
2. Surf (walk into water and press A), Strength, Rock Smash, Waterfall, and
   Dive (Emerald) the same way.
3. Party menu: FLY appears for every Pokemon once you have HM02. With the badge
   it opens the map; without it the game says you need the badge.
4. FLASH in a dark cave the same way.
5. Teach Fly from the bag: it is learned normally and FLY is listed once.
6. A party that includes an Egg: the Egg is never chosen.

### Bonus Pokemon picker

1. New game. Right after naming (or not naming) your starter, the picker
   appears: "You may also choose a bonus POKéMON..." at Lv. 5.
2. The type list scrolls (arrows appear); each species list scrolls. B on a
   species list goes back to types; B on types asks to skip.
3. Pick one: the "received" message shows its name, and it's in your party.
4. Beat the first gym leader: the picker appears before the badge, at the
   level of the leader's strongest Pokemon. Check the badge and TM are still
   given afterwards.
5. With a full party, pick again: it goes to the PC ("was sent to the PC").
6. Emerald: Norman (gym 5) and Tate & Liza (gym 7, double battle).
7. Save, reset, load: the picked Pokemon are there and in the Pokedex.

### Catalog clerk

1. Enter the first Poke Mart: a second clerk stands behind the counter above
   the usual one. Talk to them from the tile in front of the counter.
2. The section list shows TMs, BERRIES, HELD ITEMS, VITAMINS & PP.
3. Each section opens the normal mart with prices of 1. Buy a TM and a PP Up; money goes down by 1 each.
4. The regular clerk still charges normal prices.
5. Verdanturf (Emerald) / Vermilion (FR/LG): the moved NPC is one tile right and
   can still be talked to.
6. FR/LG Viridian Mart before delivering Oak's Parcel: the parcel scene still
   plays normally.
