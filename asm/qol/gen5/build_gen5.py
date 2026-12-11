#!/usr/bin/env python3
"""Builds the Gen 5 (White U) quality-of-life engine patches.

Like the Gen 3 and Gen 4 builds, this needs no ROM. Pokemon White has no
decomp with a link map, so every address and every byte a patch replaces is
listed below, with where it was found (see NOTES.md). The randomizer checks the
replaced bytes before patching, so a different ROM is refused, not broken.

Per feature it writes:

  patches/qol/<feature>_<game>.ips   records at ARM9 file offsets (the ITCM
                                     extension), valid after the randomizer has
                                     grown the extension
  patches/qol/<feature>_<game>.txt   what QolPatch.readGen5 / applyGen5 check:
                                     the extension and region, overlay patches
                                     (old bytes -> new bytes), exported symbols

and once per game gen5_script_data_<game>.txt (map data the Java side uses).

Usage: python build_gen5.py --tools <pkmn/tools> [--feature NAME]
"""
import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gen4"))
from build_gen4 import Toolchain, write_ips  # noqa: E402  (shared helpers)

REPO = HERE.parents[2]
PATCH_OUT = REPO / "src" / "com" / "dabomstew" / "pkrandom" / "patches" / "qol"
BUILD_DIR = HERE / "build"

GAMES = {
    "wu": {
        "name": "White (U)",
        "code": "IRAO",
        # From the decompressed ARM9's TCM copying pointers (RAM base 0x02004000):
        # the ITCM image is at this file offset and is 0x820 bytes.
        "arm9_ram": 0x02004000,
        "itcm_file_offset": 0x0A5EA0,
        "itcm_ram": 0x01FF8000,
        "itcm_size": 0x820,
        "overlays": {10: 0x02155180, 21: 0x02187F20},   # RAM address of each patched overlay
    },
}

QOL_REGION_OFFSET = 0x200   # into the ITCM extension; upstream tweaks use the first 300 bytes
ITCM_LIMIT = 0x8000         # ITCM is 32 KB

ASFLAGS = ["-mthumb", "-mcpu=arm946e-s"]


def thumb_bl(at, target):
    """Thumb BL from address at to Thumb code at target (ARMv5 encoding)."""
    off = (target & ~1) - (at + 4)
    if not -0x400000 <= off < 0x400000 or off & 1:
        raise SystemExit("BL from 0x%08X cannot reach 0x%08X" % (at, target))
    off = (off >> 1) & 0x3FFFFF
    return struct.pack("<HH", 0xF000 | (off >> 11), 0xF800 | (off & 0x7FF))


# Overlay patches: (overlay, RAM address, old bytes, new bytes as a function of the exports, note)
def catalog_patches(ex):
    return [
        (21, 0x021B39D8, struct.pack("<I", 0x021DE1C8), struct.pack("<I", ex["Qol_ShopLists"]),
         "mart list builder: literal of the list pointer table"),
        (21, 0x021B39E0, struct.pack("<I", 0x021D95F6), struct.pack("<I", ex["Qol_ShopCounts"]),
         "mart list builder: literal of the list count table"),
        (21, 0x021B398E, thumb_bl(0x021B398E, 0x0201102C), thumb_bl(0x021B398E, ex["Qol_ShopPrice"]),
         "mart list builder: bl price discount -> Qol_ShopPrice"),
    ]


# The script command table (overlay 10, 0x261 handlers); entry 0x89 is NULL in the game.
SCRIPT_COMMANDS = 0x0217064C
PICKER_OPCODE = 0x89


def picker_patches(ex):
    at = SCRIPT_COMMANDS + 4 * (PICKER_OPCODE - 1)
    # The neighbours (0x88, 0x8A) are in the old and new bytes, so a different table is refused.
    old = struct.pack("<III", 0x021AEBD1, 0, 0x021AEC3D)
    new = struct.pack("<III", 0x021AEBD1, ex["Qol_ScrCmd_PickerQuery"], 0x021AEC3D)
    return [(10, at, old, new, "script command table: entry 0x89 (NULL) -> Qol_ScrCmd_PickerQuery")]


# Script command 0x116 (FindPartySlotWithMove) and the overlay 21 party search for Surf/Waterfall.
FIND_SLOT_OPCODE = 0x116
FIND_SLOT_HANDLER = 0x0215BB15            # the game's handler (Thumb)
FIELD_PARTY_SEARCH = 0x0218B650           # overlay 21: (game data, move) -> slot or 6
FIELD_SEARCH_CALLS = [(0x0218B612, "Surf: water + A"), (0x0218B048, "Waterfall: climbing while surfing")]


def hms_patches(ex):
    at = SCRIPT_COMMANDS + 4 * FIND_SLOT_OPCODE
    patches = [(10, at, struct.pack("<I", FIND_SLOT_HANDLER),
                struct.pack("<I", ex["Qol_ScrCmd_FindPartySlotWithMove"]),
                "script command table: entry 0x116 FindPartySlotWithMove -> Qol_ScrCmd_FindPartySlotWithMove")]
    for call, note in FIELD_SEARCH_CALLS:
        patches.append((21, call, thumb_bl(call, FIELD_PARTY_SEARCH),
                        thumb_bl(call, ex["Qol_FindPartySlotWithMove"]),
                        "bl party search -> Qol_FindPartySlotWithMove (%s)" % note))
    return patches


FEATURES = {
    "catalog_clerk": {
        "slot": (0x0000, 0x0600),
        "source": "catalog_clerk.s",
        "patches": {"wu": catalog_patches},
        "thumb": ["Qol_ShopPrice"],
        "exports": ["Qol_ShopPrice", "Qol_ShopLists", "Qol_ShopCounts", "Qol_CatalogItems"],
        # The game's tables the randomizer copies into Qol_ShopLists / Qol_ShopCounts (overlay 21).
        "consts": {"wu": {"Vanilla_ShopLists": 0x021DE1C8, "Vanilla_ShopCounts": 0x021D95F6,
                          "Vanilla_ShopListCount": 26, "Overlay21_Ram": 0x02187F20}},
    },
    "bonus_picker": {
        "slot": (0x0600, 0x0700),
        "source": "bonus_picker.s",
        "patches": {"wu": picker_patches},
        "thumb": ["Qol_ScrCmd_PickerQuery"],
        "exports": ["Qol_ScrCmd_PickerQuery", "Qol_PickerTypeCount", "Qol_PickerTypes",
                    "Qol_PickerStarts", "Qol_PickerSpecies"],
        "consts": {"wu": {"Picker_Opcode": PICKER_OPCODE}},
    },
    "hms_from_bag": {
        "slot": (0x0D00, 0x0200),
        "source": "hms_from_bag.s",
        "patches": {"wu": hms_patches},
        "thumb": ["Qol_FindPartySlotWithMove", "Qol_ScrCmd_FindPartySlotWithMove"],
        "exports": ["Qol_FindPartySlotWithMove", "Qol_ScrCmd_FindPartySlotWithMove", "Qol_HmMoves"],
        "consts": {"wu": {"Item_HM01": 420, "Hm_Count": 6}},
    },
}

# Pokemon Centers (all share one map): zone ID. The catalog clerk is a copy of the clerk at
# (11,16), placed at (11,17), the free tile behind the counter between the two mart clerks.
PC_ZONES = {"wu": [1, 8, 20, 41, 65, 99, 109, 115, 122, 146, 398, 407, 413, 425]}
CLERK = (11, 16)
NEW_CLERK = (11, 17)

# Bonus picker hooks: (pick, zone, the commands the hook replaces, where). Each must occur
# exactly once in the zone's script file. Pick 0 replaces the starter's GivePokemon; picks
# 1-8 replace the "received the badge" message (EventGrayMessage + its close) that follows
# SetBadge and the badge fanfare. Striaton has one leader script per triplet, Opelucid two.
PICKS = {"wu": [
    (0, 391, "0c011080218000000500", "Nuvema Town, player's room: GivePokemon 0x8010, 0x8021, 0, 5"),
    (1, 7, "3400140000003600", "Striaton Gym: badge message after Chili"),
    (1, 7, "3400150000003600", "Striaton Gym: badge message after Cress"),
    (1, 7, "3400160000003600", "Striaton Gym: badge message after Cilan"),
    (2, 19, "3400020002003600", "Nacrene Gym (Lenora)"),
    (3, 29, "3400020000003600", "Castelia Gym (Burgh)"),
    (4, 63, "3400020000003600", "Nimbasa Gym (Elesa)"),
    (5, 97, "3400020000003600", "Driftveil Gym (Clay)"),
    (6, 108, "3400020000003600", "Mistralton Gym (Skyla)"),
    (7, 114, "3400020000003600", "Icirrus Gym (Brycen)"),
    (8, 121, "34000a0000003600", "Opelucid Gym (Iris), first script"),
    (8, 121, "3400020000003600", "Opelucid Gym (Iris), second script"),
]}
# SE "received a Pokemon" fanfare, as the fossil and starter gift scripts play it.
SEQ_RECEIVE_POKEMON = 0x518


def build_feature(fname, gkey, tc):
    feat, game = FEATURES[fname], GAMES[gkey]
    ext_file = game["itcm_file_offset"] + game["itcm_size"]
    ext_ram = game["itcm_ram"] + game["itcm_size"]
    slot_off, slot_size = feat["slot"]
    base_ram = ext_ram + QOL_REGION_OFFSET + slot_off
    base_file = ext_file + QOL_REGION_OFFSET + slot_off
    if base_ram + slot_size > game["itcm_ram"] + ITCM_LIMIT:
        raise SystemExit("%s does not fit in ITCM" % fname)

    work = BUILD_DIR / fname / gkey
    work.mkdir(parents=True, exist_ok=True)
    obj, elf, binf = work / (fname + ".o"), work / (fname + ".elf"), work / (fname + ".bin")
    tc.run("as", *ASFLAGS, "-o", obj, HERE / "src" / feat["source"])
    lds = work / "link.ld"
    lds.write_text("SECTIONS {\n  . = 0x%08X;\n  .qol : { *(.text*) *(.rodata*) *(.data*) *(.bss*) }\n"
                   "  /DISCARD/ : { *(.ARM.*) *(.comment) }\n}\n" % base_ram)
    tc.run("ld", "-T", lds, "-o", elf, obj)
    tc.run("objcopy", "-O", "binary", "-j", ".qol", elf, binf)
    blob = binf.read_bytes()
    if len(blob) > slot_size:
        raise SystemExit("%s is %d bytes, its slot holds %d" % (fname, len(blob), slot_size))
    exports = {}
    for line in tc.run("nm", elf).splitlines():
        parts = line.split()
        if len(parts) == 3:
            exports[parts[2]] = int(parts[0], 16)
    for name in feat.get("thumb", []):
        exports[name] |= 1

    stem = "%s_%s" % (fname, gkey)
    write_ips(PATCH_OUT / (stem + ".ips"), [(base_file, blob)])
    lines = ["# GENERATED by asm/qol/gen5/build_gen5.py. Checked by QolPatch.applyGen5.",
             "# extension <ARM9 file offset of the ITCM extension> <bytes it must have>",
             "extension 0x%06X 0x%X" % (ext_file, QOL_REGION_OFFSET + slot_off + slot_size),
             "# region <ARM9 file offset> <RAM address> <bytes>",
             "region 0x%06X 0x%08X 0x%X" % (base_file, base_ram, len(blob)),
             "# ovlpatch <overlay> <offset in the overlay> <bytes it replaces> <new bytes>  # where"]
    manifest = ["feature %s, game %s" % (fname, gkey),
                "code at 0x%08X (ARM9 file 0x%06X), %d of %d bytes" % (base_ram, base_file, len(blob), slot_size)]
    for ovl, ram, old, new, note in feat["patches"][gkey](exports):
        off = ram - game["overlays"][ovl]
        lines.append("ovlpatch %d 0x%05X %s %s  # 0x%08X %s" % (ovl, off, old.hex(), new.hex(), ram, note))
        manifest.append("overlay %d 0x%08X: %s -> %s (%s)" % (ovl, ram, old.hex(), new.hex(), note))
    for name in feat["exports"]:
        lines.append("export %s=0x%08X" % (name, exports[name]))
        manifest.append("export %s 0x%08X" % (name, exports[name]))
    for name, value in sorted(feat.get("consts", {}).get(gkey, {}).items()):
        lines.append("export %s=0x%08X" % (name, value))
    (PATCH_OUT / (stem + ".txt")).write_text("\n".join(lines) + "\n")
    (work / "manifest.txt").write_text("\n".join(manifest) + "\n")
    print("built %s (%d bytes at 0x%08X)" % (stem, len(blob), base_ram))


def write_script_data(gkey):
    lines = ["# GENERATED by asm/qol/gen5/build_gen5.py. Map data for Gen5RomHandler.",
             "# pc <zone> <clerk x> <clerk y> <new clerk x> <new clerk y>"]
    lines += ["pc %d %d %d %d %d" % ((z,) + CLERK + NEW_CLERK) for z in PC_ZONES[gkey]]
    lines += ["# pick <number> <zone> <command bytes the hook replaces>  # where",
              "# (0 = after the starter, 1-8 = after each badge; received-Pokemon fanfare = 0x%X)"
              % SEQ_RECEIVE_POKEMON]
    lines += ["pick %d %d %s  # %s" % p for p in PICKS[gkey]]
    (PATCH_OUT / ("gen5_script_data_%s.txt" % gkey)).write_text("\n".join(lines) + "\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tools", required=True, type=Path)
    ap.add_argument("--feature", choices=sorted(FEATURES))
    ap.add_argument("--game", choices=sorted(GAMES))
    args = ap.parse_args()
    tc = Toolchain(args.tools.resolve())
    PATCH_OUT.mkdir(parents=True, exist_ok=True)
    for gkey in ([args.game] if args.game else sorted(GAMES)):
        for fname in ([args.feature] if args.feature else sorted(FEATURES)):
            build_feature(fname, gkey, tc)
        write_script_data(gkey)
    return 0


if __name__ == "__main__":
    sys.exit(main())
