# Gen 5 (Black/White) research notes

Status (2026-12-11): the **catalog clerk is built for White (U)** (`build_gen5.py`,
`src/catalog_clerk.s`, `Gen5RomHandler.applyCatalogClerk`) and passes
`util/qol/check_gen5_rom.py`; nobody has played it yet. Bonus picker and HMs
from the bag are not started. These notes record what was found, so later
sessions don't need to repeat the search.

## Target ROM

- **White (U/E, NDSi Enhanced)**, game code `IRAO`, rev 0, SHA-1
  `bc696a0dfb448c7b3a8a206f0f8214411a039208`.
- No US Black ROM is available yet. Black (U) support needs one.

## Reference

- `tools/decomps/pokeblack`: the `squiddonaut/pokeblack` disassembly, cloned
  shallow at `67d91a78b16caccbd4fbecdddf8a74c823d208a6`. It is used read-only
  and is never contributed to (its policy rejects LLM-written changes).
- It is mostly raw `ndsdisasm` output (`asm/overlay_NNN_ADDR.s`, `FUN_<addr>`
  names), and it builds Black (U) and White (U). `white.us/rom.sha1` matches our
  White ROM.
- Its addresses are Black (U) addresses. To get the White address, add the
  shift from `white.us/addr_shift.txt` (ARM9) or `white.us/overlay_shift.txt`
  (overlays):
  - Overlay 21: +0x20 below Black `0x021B6848`, +0x1C up to `0x021B69AF`,
    +0x18 up to `0x021DD9BF`, +0x20 from `0x021DD9C0`.
  - Overlay 10 (decomp file `overlay_010_02155160.s`): +0x20 at the table below.
- The `pokebw2` decomp (B2W2, not B/W) documents the VM:
  - `VM_Run` reads a u16 opcode and calls `commands[cmd](vm, env)` while
    `cmd < commandCount`.
  - Commands from `extraCommandStart` go to `extraCommands`.
  - A handler returns TRUE to yield.

## Script command table

Found in White by scanning for runs of Thumb pointers, then confirmed in the
decomp.

| | Black (decomp) | White (ROM) |
|---|---|---|
| Table | `0x0217062C` (overlay 10 file) | `0x0217064C` (ROM overlay 10) |
| Count | 0x261 (609), read from the u32 at `0x021705D8` | same, at `0x021705F8` |

Evidence that this is the field script table:
- Entry 0 is `mov r0,#0; bx lr` (Nop) and entry 1 is the same.
- Entry 2 calls the VM-stop helper and returns 1 (End).
- Entry 3 sets a native wait callback (ReturnAfterDelay).
- Later handlers read u8 or u16 arguments from `vm+0x14` (the script pointer)
  and use the work registers at `vm+0x1C`.

The count is confirmed. The field VM setup (`FUN_02158BFC`, Black) passes
`{0x100, 0x40, commands = 0x0217062C, count = [0x021705D8]}` to the VM.

Opcode numbers must be read from the ROM table, not by counting lines in the
decomp: a few NULL entries share one `.byte` line there.

**Free opcodes:** the table entries for `0x89`, `0x8F`, `0x90`, `0x91`, `0x99`,
`0x9A`, `0x9C`, `0x9D` and `0x1B3` are NULL in White. No vanilla script can use
them (the VM would jump to address 0), so QoL commands can take these slots
without replacing anything.

**Command names:** `tools/refs/beaterscript/BW.yml` (from BeaterScript, used
as reference data only) names 178 commands with parameter types, e.g.
CallRoutine 0x04 (s32), EndRoutine 0x05, UnconditionalJump 0x1E,
ConditionalJump 0x1F, StoreInVar 0x28, CopyVar 0x29, LockAll 0x2E, UnlockAll
0x2F, NPCMessage 0x3C, CloseMessageOnKeypress 0x3F, YesNoBox 0x47, FacePlayer
0x74, PlayFanfare 0xA9, WaitFanfare 0xAA, Menu 0xB2, GivePokemon 0x10C. These
names are unverified until checked against handlers.

Not yet done:
- Name the Gen 5 opcodes we need (Call/Return, mart, message, yes/no, give
  Pokemon) by matching handlers against BeaterScript's BW command list.
- Find a free or unused command to repoint, as the Platinum picker did.

## Marts (`scrcmd_shop.c`, overlay 21)

The string `scrcmd_shop.c` sits at Black `0x021DE210`. All addresses below
are Black; for White add the overlay 21 shift above (+0x20 for all of these).

- **Mart script command: `0x149`** (handler Black `0x021B2FD8`, White table
  entry `0x021B2FF9`; not in BW.yml). It reads two u16 arguments:
  `FUN_02159B10` (var or value: the shop kind) and `FUN_02159AE8` (a var).
  It allocates the shop state (`kind` stored at `+2`, and at `+3` unless the
  kind is `0xF7`-`0xFF`) and starts the shop task (`0x021B3158`).

- `0x021B3258`: shop setup. It gets a shop kind from `FUN_021B3B14`.
  - Kinds `0xF7`-`0xFF` take special paths (0xFE/0xFD use `FUN_021B39C4`;
    0xF8 uses `FUN_021B3A64`; 0xFF computes the badge count and falls through).
  - Any other kind calls `FUN_021B38E0(shop, kind, badgeCount, 0)`.
- `FUN_021B38E0(shop, kind, badges, shopId)` builds the item list:
  - If `kind == 0xFF`, the list index is `_021D946C[shopId]` (a specialty
    shop). Otherwise it is `badges + 6` (the regular mart grows with badges).
  - Lists: the pointer table `_021DE1A8[index]` (26 u16 lists). Checked in
    White: the table is at `0x021DE1C8`, and list 0 is at overlay file offset
    `0x51530` (Poke Ball, Potion). The table order is not UPR's
    `ShopItemOffsets` order, which is sorted by offset.
  - Counts: the u8 table `_021D95DE[index]`.
  - For each item: `FUN_021B385C` adds the list row, and
    `FUN_02020FE4(item, 0, heapId)` probably gets the price (param 0 looks
    like the price; not yet confirmed in ARM9). The result is stored at
    `shop + 0x24 + 8*i`.
- Catalog idea (same as Platinum):
  - Hook `FUN_021B38E0` so that out-of-range shop IDs open catalog sections
    the randomizer writes.
  - Hook the price read so that catalog items cost 1 (selling pays 0).

## Code space

White's ITCM copy is 0x820 bytes at `0x01FF8000` (ARM9 RAM base `0x02004000`;
the ARM9 is BLZ-compressed in the ROM). The ITCM is 32 KB, so about 30 KB is
free for UPR's extension plus QoL code. `growARM9Extension` (shared with
Platinum, in `AbstractDSRomHandler`) works with the BW prefix (used on White).

UPR already extends the BW ARM9 (`Gen5RomHandler.extendARM9`,
`TCMCopyingPrefix=1030A0E3013053E2FDFFFF1AF8FFFFEA`, `Arm9ExtensionSize=300`
for the music fix and the Shedinja fix). The QoL code would go in a region
after those, like the Platinum ITCM extension (see "Code layout in the ITCM").

## Zones, NPCs, scripts and texts (all read from White)

- **Zone headers:** `a/0/1/2` file 0, 48 bytes per zone (427 zones). u16
  fields: `+6` script file (`a/0/5/7`), `+8` level script, `+10` text bank
  (`a/0/0/3`), `+20` wild set, `+22` entity file (`a/1/2/5`), `+26` name
  (u8, as UPR reads it). `+4` is the map matrix (`a/0/0/9`).
- **Script files:** u32 relative offsets, `0xFD13`, body (UPR's `ScriptFile`).
  A script ID below the shared ranges is the zone's own script `ID - 1`.
- **Shared script IDs:** overlay 10 has a table of 0x2E entries, 10 bytes each,
  `{first, last, scriptFile, textArchive, textBank}`, at Black `0x021701A8` /
  White `0x021701C8` (`FUN_02158CD0`). Examples: 2000-2099 -> file 854; 2100-2199
  -> 855 (2100 is the nurse); 10110-10119 -> file 871, text bank 424 (the mart).
- **Entity files (`a/1/2/5`):** u32 size, then u8 counts (furniture, NPCs, warps,
  triggers), then furniture 0x14 each, NPCs 0x24 each, warps 0x14, triggers
  0x16. 16 more bytes follow the counted part. NPC fields (u16): `+0` id, `+2`
  sprite, `+4` movement, `+8` flag, `+10` script, `+12` facing, `+28` x, `+30` y.
- **Text banks:** Gen 5 encrypted text (`PPTxtHandler`). The check script's
  decoder: the key for an entry is its last char XOR 0xFFFF, applied backwards
  and rotated right by 3 per char.
- **Map permissions:** map file (`a/0/0/8`, "WB" container) section 2 is
  `u16 w, u16 h`, then 8 bytes per tile. Byte 6 bit 0 = blocked; byte 4 = 0xD4
  on counter tiles you can talk across.

## Pokemon Centers (marts)

14 zones: 1, 8, 20, 41, 65, 99, 109, 115, 122, 146, 398, 407, 413, 425. All use
the same map, layout and placements:
- the nurse (shared script 2100) is at (7,10);
- two mart clerks (sprite `0x4D`, local scripts) are at (11,16) and (11,18),
  behind a vertical counter at x=10 (counter tiles at rows 16-18);
- (11,17) is free floor behind the counter, and (9,17) faces it across the
  counter. **The catalog clerk goes at (11,17).**

The clerks' local scripts set vars `0x8000` (shop kind) and `0x8001`, then run
the shared mart script 10110 (file 871, text bank 424). At offset 642 that
script runs `0x149 0x8021 0x802A`, i.e. `Mart kind=var 0x8021, result=0x802A`.
Its Buy/Sell/Quit menu is `Menu(0x1F, 1, 0, 1, var)` (0xB2), then
`SetWindowText(text, 0xFFFF, value)` (0xAF) per entry, then `PauseAndClose`
(0xB0). B returns `0xFFFE`.

## White catalog design (built; ROM-checked, not played)

How the mart builds its list (White `0x021B3900`, Black `FUN_021B38E0`): for a
regular kind (`< 0xF7`, stored as u8), list index = kind + 6, list =
`table[index]` (literal at `0x021B39D8`), count = `counts[index]` (literal at
`0x021B39E0`). Price = `FUN_0201102C(ItemData price)` (bl at `0x021B398E`);
`FUN_0201102C` applies a percent discount.

1. Copy the 26 list pointers and 26 counts into the ITCM, add one entry per
   catalog section, and repoint the two literals to the copies. Section k uses
   kind `20 + k` (index `26 + k`), so no code change is needed for the lists.
2. Redirect the `bl 0x0201102C` at `0x021B398E` to a small stub. The caller's
   `[sp+4]` holds `index * 4` (stored at `0x021B392A`), so the stub returns 1 when
   `[sp+4] >= 26 * 4` and otherwise tail-calls `0x0201102C`. The clerk offers
   Buy only, so the sell screen is unaffected.
3. Each Pokemon Center: add a clerk NPC at (11,17) (copy of the (11,16) clerk,
   new id and script), a local script (LockAll, FacePlayer, message, section
   menu, `0x149` with kind `20 + choice`, loop, goodbye, UnlockAll, End), and
   texts appended to the zone's text bank.

Confirmed: on selection the shop copies the listed price (`shop+0x24+8*i`) into
its purchase state (Black `0x021B34D2`), so purchases charge the listed price.
`FUN_0201102C` has only this one caller in overlay 21.

## Testing checklist: catalog clerk (emulator, unmodified White U)

Randomize with only "$1 Catalog Clerk" (plus whatever you normally use), then:

1. In any Pokemon Center, a third clerk stands behind the right-hand counter,
   between the two mart clerks. Talk to them from the front of the counter.
2. They greet you, and a menu lists TMs, Berries, Held items, Vitamins & PP and
   No thanks!
3. Each section opens the normal shop screen. Every item shows a price of 1, and
   buying takes 1 per item.
4. Leaving the shop asks whether you want another section. No thanks! or B ends
   the talk, and you can walk away normally.
5. The two regular clerks still sell at normal prices, and selling to them still
   works.
6. Try two different towns' Pokemon Centers, and save and reload in front of the
   clerk.

Report the step number and what happened if something looks wrong.

## Code layout in the ITCM (White U)

The QoL region starts at the ARM9 extension + 0x200 (file `0xA66C0` + 0x200 in
the decompressed ARM9). The extension grows to 0x1100 bytes. Slots, as offsets
into the QoL region:

| Slot | Size | RAM | Feature |
|---|---|---|---|
| 0x0000 | 0x600 | `0x01FF8A20` | catalog clerk (lists, counts, price stub) |
| 0x0600 | 0x700 | `0x01FF9020` | bonus picker (script command and tables) |
| 0x0D00 | 0x200 | `0x01FF9720` | HMs from the bag |

`QolSelfTest` checks that the slots don't overlap and that each patch fits.

## Script commands used by the picker (read from White)

The command table is in overlay 10 (base `0x02155180`) at `0x0217064C`, 0x261
entries. Argument readers: `0x02159B30` (var or value), `0x02159B08` (var
pointer), `0x0215A604` (ctx -> gameData). Vars `0x8000+n` index `ctx+0x7C` with
no bounds check; the game uses up to `0x8054`.

| Opcode | Args | Meaning |
|---|---|---|
| 0x00 | | Nop |
| 0x04 / 0x05 | s32 | Call (relative) / Return |
| 0x19 / 0x1A | var, u16 / var, var | Compare |
| 0x1F | u8 cond, s32 | Jump if (1 = equal, 5 = not equal) |
| 0x26 / 0x29 | var, var-or-value / dst, src | AddVar / CopyVar |
| 0x47 | var | Yes/No box, 0 = Yes |
| 0x4C / 0x56 / 0x57 | u8 buffer (+ var-or-value) | Player / type (text bank 199) / species name |
| 0xA9 / 0xAA | u16 | Fanfare / wait for it (0x518 = received a Pokemon) |
| 0xAF / 0xB0 / 0xB2 | | Menu entry / show menu / new menu (6 rows, scrolls, at most 32 entries; B = `0xFFFE`) |
| 0x10C | result var, species, form, level | GivePokemon (1 = done, 0 = party full) |
| 0x122 | same | Give to the PC (0 = full) |

Placeholders: player `\xF000\x0100\x0001\x000N`, species
`\xF000\x0101\x0001\x000N`, type `\xF000\x0103\x0001\x000N`; page break
`\xF000\xBE01\x0000`.

## White bonus picker design (built; ROM-checked, not played)

- Table entry 0x89 was NULL. It now points to `Qol_ScrCmd_PickerQuery`
  (`asm/qol/gen5/src/bonus_picker.s`): `0x89 list, index, resultVar`. List 0xFF
  returns the index-th type, any other list the index-th species of that type;
  past the end it returns 0xFFFF. The randomizer writes the types and species
  (sorted, no evolution targets, as in Gen 3) into the ITCM tables.
- The script is the Gen 4 picker ported to Gen 5 commands
  (`Gen5QolScripts.buildPicker`): intro; type menu; species pages of 26 plus
  "More..."; Take X?; GivePokemon, else the PC, else "no room"; skip prompt.
  It uses vars `0x802A`-`0x802E`, which none of the hooked files use, and 11
  new texts in the zone's text bank.
- Hooks: a 6-byte Call (plus Nops) replaces the commands below. The picker
  subroutine starts with the commands it replaced and ends in Return.

| Pick | Zone (script file) | Replaced commands |
|---|---|---|
| Starter, Lv. 5 | 391 (782), the player's room | `GivePokemon 0x8010, 0x8021, 0, 5` (picker runs after the starter) |
| Gym 1 | 7 (14), Striaton | badge message after Chili, Cress and Cilan (3 hooks) |
| Gyms 2-7 | 19, 29, 63, 97, 108, 114 | badge message (`0x34 ... 0x36`) |
| Gym 8 | 121 (242), Opelucid | badge message in both of Iris's scripts |

  Levels are each leader's ace level in the output ROM's trainer data (the
  unrandomized ROM gives 5/14/20/23/27/31/35/39/43).

## White HMs from the bag design (built; ROM-checked, not played)

- The field-move scripts (shared file 867, IDs 10000-10015) ask
  `FindPartySlotWithMove` (command 0x116: result var, move) for Cut, Strength,
  Surf, Waterfall and Dive (moves 15, 70, 57, 127, 291). Table entry 0x116 now
  points to `Qol_ScrCmd_FindPartySlotWithMove`.
- Overlay 21 (base `0x02187F20`) calls the party search `0x0218B650(gameData,
  move)` directly when you press A facing water (`0x0218B612`) and for
  Waterfall while surfing (`0x0218B048`). Both BLs now call
  `Qol_FindPartySlotWithMove`.
- `Qol_FindPartySlotWithMove`: the first Pokemon that knows the move;
  otherwise, if the move is an HM move and that HM (items 420-425) is in the
  TM/HM pocket (`*(gameData+0x190) + 0x624`, 109 entries), the first Pokemon
  that isn't an Egg; otherwise 6 (none). Badge checks stay in the scripts.
- `Qol_HmMoves` holds the 6 HM moves; the randomizer copies them from the ROM's
  HM table (ARM9 `0x0209EB70`), so randomized HM moves still match.
- **Not covered:** Fly from the party menu. Party menu entries come from the
  Pokemon's moves (overlay 91, `0x021B9A04`), and adding one needs at least 4
  more hooks that can't be checked without play testing. Fly still needs a
  Pokemon that knows it. Flash is a TM in Gen 5.

## Testing checklist: bonus picker (emulator, unmodified White U)

1. New game. After Bianca and Cheren take their starters and you get yours in
   your room: "You may also choose a bonus Pokemon to start with!"
2. The type menu shows 17 types (6 rows, scrolls). Pick one: a species list
   with "More..." at the end when there are more than 26. B on the species list
   goes back to the types; B on the types asks "Skip the bonus Pokemon?".
3. Choose a species and answer No to "Take X?": back to the list. Then Yes: the
   jingle and "[Player] received X!". It's in the party at Lv. 5.
4. The scene goes on normally (the first battle with Cheren and Bianca).
5. Beat Chili, Cress or Cilan: after the badge message the picker appears at
   the leader's ace level. The gym script finishes and the badge is shown.
6. With a full party: "X was sent to the PC." Check the box.
7. Burgh, Elesa, Clay, Skyla, Brycen and Iris: the picker appears after each.
8. Save, reset, load: the picked Pokemon are there.

## Testing checklist: HMs from the bag (emulator, unmodified White U)

Use a party in which nobody knows the HM moves.

1. With HM01 Cut (and the badge the game requires, if any): talk to a Cut
   tree. "Would you like to use Cut?" and the first non-Egg Pokemon cuts it.
   The game's own badge rules still apply.
2. Strength (HM04): push a boulder.
3. Surf (HM03): face water and press A: the Surf prompt appears and you ride the
   first Pokemon. Surfing also works from the field-move prompt.
4. Waterfall (HM05) while surfing, and Dive (HM06) on dark water.
5. An Egg in the first slot: the next Pokemon is used.
6. A Pokemon that knows the move is still used first.
7. Fly still needs a Pokemon that knows it (not covered on White).
8. Save, reset, load: all of the above still works.
