#!/usr/bin/env python3
"""Builds the Gen 4 (Platinum) quality-of-life engine patches.

Like the Gen 3 build, this needs no ROM. It reads addresses from the pret
pokeplatinum link map (branch "xmap"), compiles the C sources in src/ with the
Arm GNU Toolchain at a fixed address in the ITCM extension, and writes per
feature:

  patches/qol/<feature>_<game>.ips   records at ARM9 file offsets, valid after the
                                     randomizer has grown the ARM9's ITCM extension
  patches/qol/<feature>_<game>.txt   what QolPatch.applyGen4 checks before patching:
                                     the region, each hook with the bytes it expects
                                     to replace, and exported symbols

and once per game gen4_script_data_<game>.txt (map data the Java side uses).

Where the code goes: the randomizer grows the ITCM part of the ARM9 (see
AbstractDSRomHandler.growARM9Extension). The first QOL_REGION_OFFSET bytes of
that extension belong to upstream tweaks (music fix, roamers); QoL features
follow, each in its own slot.

Usage: python build_gen4.py --tools <pkmn/tools> [--feature NAME]
"""
import argparse
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PATCH_OUT = REPO / "src" / "com" / "dabomstew" / "pkrandom" / "patches" / "qol"
BUILD_DIR = HERE / "build"

# Commits the patches were reviewed against. The xmap branch is generated from
# the main commit with the same subject ("start requiring prototypes (#1338)").
DECOMP_COMMITS = {
    "pokeplatinum": "0660186c565124910371a3b0516a1b1df31b5b93",
    "pokeplatinum-xmap": "489c472bc7dd3ca326ca3629e76d36c447d6e4ea",
}

GAMES = {
    "pl11": {
        "name": "Platinum (U) Rev 1",
        "decomp": "pokeplatinum",
        "xmap": "pokeplatinum-xmap/platinumus.xMAP",
        # From the ARM9's TCM copying pointers: ITCM image at this file offset, 0x660 bytes.
        "itcm_file_offset": 0x101D20,
        "itcm_ram": 0x01FF8000,
        "itcm_size": 0x660,
    },
}

ARM9_RAM = 0x02000000
QOL_REGION_OFFSET = 0x200   # into the ITCM extension; upstream tweaks use the first 424 bytes
ITCM_LIMIT = 0x8000         # ITCM is 32 KB

CFLAGS = ["-mthumb", "-mcpu=arm946e-s", "-mlong-calls", "-Os", "-ffreestanding", "-fno-builtin",
          "-fno-common", "-fno-zero-initialized-in-bss", "-Wall", "-Werror", "-nostdlib"]

# Field script command numbers used by qol/Gen4Script.java. The build checks them
# against the decomp's command table.
SCRIPT_OPCODES = {
    "SCRCMD_END": 0x02, "SCRCMD_COMPAREVARTOVALUE": 0x11, "SCRCMD_CALLCOMMONSCRIPT": 0x14,
    "SCRCMD_GOTO": 0x16, "SCRCMD_CALL": 0x1A, "SCRCMD_RETURN": 0x1B, "SCRCMD_GOTOIF": 0x1C,
    "SCRCMD_SETVARFROMVALUE": 0x28, "SCRCMD_SETVARFROMVAR": 0x29, "SCRCMD_MESSAGE": 0x2C,
    "SCRCMD_WAITBUTTON": 0x31, "SCRCMD_CLOSEMESSAGE": 0x34, "SCRCMD_CLOSEMESSAGEWITHOUTERASING": 0x35,
    "SCRCMD_INITLOCALTEXTLISTMENU": 0x45, "SCRCMD_ADDLISTMENUENTRY": 0x46, "SCRCMD_SHOWLISTMENU": 0x47,
    "SCRCMD_PLAYSE": 0x49, "SCRCMD_LOCKALL": 0x60, "SCRCMD_RELEASEALL": 0x61, "SCRCMD_FACEPLAYER": 0x68,
    "SCRCMD_POKEMARTSPECIALTIES": 0x148,
    # bonus picker
    "SCRCMD_NOOP": 0x00, "SCRCMD_UNUSED_004": 0x04, "SCRCMD_UNUSED_005": 0x05, "SCRCMD_ADDVAR": 0x26,
    "SCRCMD_SHOWYESNOMENU": 0x3E, "SCRCMD_PLAYFANFARE": 0x4E, "SCRCMD_WAITFANFARE": 0x4F,
    "SCRCMD_GIVEPOKEMON": 0x96, "SCRCMD_BUFFERPLAYERNAME": 0xCD, "SCRCMD_BUFFERSPECIESNAMEFROMVAR": 0xDA,
    "SCRCMD_GIVEBADGE": 0x15C, "SCRCMD_INCREMENTTRAINERSCORE2": 0x260, "SCRCMD_BUFFERTYPENAME": 0x2FD,
}

# Each feature: a slot in the QoL region, its C source, and its hooks.
#   ("stub", function, replacement, expected first 16 bytes): the function starts with a jump
#   ("cmd", opcode name, replacement): the field script command table entry is repointed
# Expected bytes are the retail ROM's (checked by the randomizer before patching).
FEATURES = {
    "catalog_clerk": {
        "slot": (0x0000, 0x0600),
        "source": "catalog_clerk.c",
        "hooks": {
            "pl11": [
                ("cmd", "SCRCMD_POKEMARTSPECIALTIES", "Qol_ScrCmd_PokeMartSpecialties"),
                ("stub", "Item_LoadParam", "Qol_Item_LoadParam", "70b50c1c0021151cfff7a6ff061c211c"),
            ],
        },
        "exports": ["Qol_CatalogOpen", "Qol_CatalogCount", "Qol_CatalogLists", "Qol_CatalogItems"],
    },
    "bonus_picker": {
        "slot": (0x0600, 0x0800),
        "source": "bonus_picker.c",
        "hooks": {
            "pl11": [
                ("cmd", "SCRCMD_UNUSED_004", "Qol_ScrCmd_GiveMonOrPC"),
                ("cmd", "SCRCMD_UNUSED_005", "Qol_ScrCmd_PickerQuery"),
            ],
        },
        "exports": ["Qol_PickerTypeCount", "Qol_PickerTypes", "Qol_PickerStarts", "Qol_PickerSpecies"],
    },
    "hms_from_bag": {
        "slot": (0x0E00, 0x0400),
        "source": "hms_from_bag.c",
        "hooks": {
            "pl11": [
                ("stub", "Party_HasMonWithMove", "Qol_Party_HasMonWithMove", "f8b500900d1c25f0a7fb071c0026002f"),
                ("cmd", "SCRCMD_FINDPARTYSLOTWITHMOVE", "Qol_ScrCmd_FindPartySlotWithMove"),
                ("stub", "GetContextMenuEntriesForPartyMon", "Qol_GetContextMenuEntriesForPartyMon",
                 "f0b583b00191394900904058384a0099"),
            ],
        },
        "exports": [],
    },
}

# Where the bonus picker runs: pick 0 right after the starter is given, picks 1-8 right after
# each gym badge (Platinum gym order). The randomizer finds the listed commands (exactly once)
# in the map's script file, moves them to the start of the appended picker code, and puts a
# Call to it (plus Noops) in their place. (map, decomp command lines, encoded bytes)
SEQ_FANFA4 = 1158  # index in res/sound/pl_sound_data.json seqInfo; checked by build
PICKS = [
    ("ROUTE_201", ["GivePokemon VAR_0x8000, 5, ITEM_NONE, VAR_RESULT"],
     struct.pack("<5H", 0x96, 0x8000, 5, 0, 0x800C)),
]
GYMS = [("OREBURGH_CITY_GYM", "COAL"), ("ETERNA_CITY_GYM", "FOREST"), ("HEARTHOME_CITY_GYM_LEADER_ROOM", "RELIC"),
        ("VEILSTONE_CITY_GYM", "COBBLE"), ("PASTORIA_CITY_GYM", "FEN"), ("CANALAVE_CITY_GYM", "MINE"),
        ("SNOWPOINT_CITY_GYM", "ICICLE"), ("SUNYSHORE_CITY_GYM_ROOM_3", "BEACON")]

# Poke Marts that get a catalog clerk: behind the counter at (1, 5), where the counter's
# left end (1, 6) lets the player talk to them from (1, 7). Every regular mart shares the
# same counter layout (checked by hand against each map's collision data on 2026-12-11).
# The randomizer only checks that the clerk is at (3, 5) and that nothing is at x=1, z=5..7.
MARTS = ["JUBILIFE_CITY", "CANALAVE_CITY", "OREBURGH_CITY", "ETERNA_CITY", "HEARTHOME_CITY",
         "PASTORIA_CITY", "SUNYSHORE_CITY", "SNOWPOINT_CITY", "FIGHT_AREA", "SANDGEM_TOWN",
         "FLOAROMA_TOWN", "SOLACEON_TOWN", "SURVIVAL_AREA"]
CLERK_X, CLERK_Z = 1, 5
COMMON_CLERK_X, COMMON_CLERK_Z = 3, 5


class Toolchain:
    def __init__(self, tools):
        bins = sorted((tools / "armgcc").glob("*/bin"))
        if not bins:
            raise SystemExit("Arm GNU Toolchain not found under %s/armgcc" % tools)
        self.bin = bins[0]

    def run(self, tool, *args):
        exe = self.bin / ("arm-none-eabi-" + tool)
        r = subprocess.run([str(exe)] + [str(a) for a in args], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("%s failed:\n%s%s" % (tool, r.stdout, r.stderr))
        return r.stdout


def check_commits(decomps):
    for name, want in DECOMP_COMMITS.items():
        try:
            have = subprocess.run(["git", "-C", str(decomps / name), "rev-parse", "HEAD"],
                                  capture_output=True, text=True).stdout.strip()
        except OSError:
            have = ""
        if have != want:
            print("WARNING: %s is at %s, patches were reviewed against %s" % (name, have or "?", want))


def load_xmap(path):
    """name -> (address, size, section, object) for every symbol with an address."""
    syms, dups = {}, set()
    pat = re.compile(r"^\s+([0-9A-F]{8}) ([0-9A-F]{8}) (\.\w+)\s+(\S+)\t\((.*)\)\s*$")
    for line in path.read_text(encoding="latin1").splitlines():
        m = pat.match(line)
        if not m or m.group(4).startswith("$") or m.group(4).startswith("."):
            continue
        name = m.group(4)
        entry = (int(m.group(1), 16), int(m.group(2), 16), m.group(3), m.group(5).strip())
        if name in syms and syms[name][0] != entry[0]:
            dups.add(name)
        syms[name] = entry
    return syms, dups


def symbol_value(syms, dups, name):
    if name in dups:
        raise SystemExit("symbol %s is defined more than once in the xMAP" % name)
    if name not in syms:
        raise SystemExit("symbol %s not in the xMAP" % name)
    addr, size, section, obj = syms[name]
    if section == ".text":
        if not obj.startswith("src_"):
            raise SystemExit("%s is SDK code (%s); mark its instruction set by hand" % (name, obj))
        return addr | 1  # game code is Thumb
    return addr


def check_opcodes(decomp):
    table = (decomp / "include" / "data" / "scripts" / "scrcmd.h").read_text()
    names = re.findall(r"^ScriptCommand\((\w+),", table, re.M)
    for name, num in SCRIPT_OPCODES.items():
        if names.index(name) != num:
            raise SystemExit("opcode %s is %d in the decomp, not %d" % (name, names.index(name), num))
    return names


def hook_stub(addr, target):
    """Jump from a Thumb function start to a Thumb target without touching r0-r3."""
    out = b""
    if addr % 4 == 2:
        out += struct.pack("<H", 0x46C0)
    out += struct.pack("<HH", 0x4778, 0x46C0)              # bx pc ; nop
    out += struct.pack("<III", 0xE59FC000, 0xE12FFF1C, target | 1)  # ldr ip,[pc] ; bx ip ; .word
    return out


def write_ips(path, records):
    out = bytearray(b"PATCH")
    for offset, data in records:
        for i in range(0, len(data), 0xFFFF):
            chunk, off = data[i:i + 0xFFFF], offset + i
            if off == 0x454F46 or off > 0xFFFFFF:
                raise SystemExit("IPS offset 0x%X cannot be encoded" % off)
            out += struct.pack(">I", off)[1:] + struct.pack(">H", len(chunk)) + chunk
    out += b"EOF"
    path.write_bytes(bytes(out))


def build_feature(fname, gkey, tools, tc):
    feat, game = FEATURES[fname], GAMES[gkey]
    decomps = tools / "decomps"
    syms, dups = load_xmap(decomps / game["xmap"])
    opcodes = check_opcodes(decomps / game["decomp"])

    ext_file = game["itcm_file_offset"] + game["itcm_size"]
    ext_ram = game["itcm_ram"] + game["itcm_size"]
    slot_off, slot_size = feat["slot"]
    base_ram = ext_ram + QOL_REGION_OFFSET + slot_off
    base_file = ext_file + QOL_REGION_OFFSET + slot_off
    if base_ram + slot_size > game["itcm_ram"] + ITCM_LIMIT:
        raise SystemExit("%s does not fit in ITCM" % fname)

    work = BUILD_DIR / fname / gkey
    work.mkdir(parents=True, exist_ok=True)
    obj = work / (fname + ".o")
    tc.run("gcc", "-c", *CFLAGS, "-o", obj, HERE / "src" / feat["source"])

    # Undefined symbols come from the link map.
    imports = {}
    for line in tc.run("nm", "-u", obj).splitlines():
        name = line.split()[-1]
        imports[name] = symbol_value(syms, dups, name)
    lds = work / "link.ld"
    lds.write_text("SECTIONS {\n  . = 0x%08X;\n  .qol : { *(.text*) *(.rodata*) *(.data*) *(.bss*) }\n"
                   "  /DISCARD/ : { *(.ARM.*) *(.comment) }\n}\n" % base_ram
                   + "".join("%s = 0x%08X;\n" % kv for kv in sorted(imports.items())))
    elf = work / (fname + ".elf")
    binf = work / (fname + ".bin")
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

    records = [(base_file, blob)]
    hooks = []
    for hook in feat["hooks"][gkey]:
        if hook[0] == "stub":
            _, func, repl, expect = hook
            addr, size = syms[func][0], syms[func][1]
            stub = hook_stub(addr, exports[repl])
            if size < len(stub):
                raise SystemExit("%s is too short (%d bytes) for a hook" % (func, size))
            expect = bytes.fromhex(expect)
            if len(expect) != len(stub):
                raise SystemExit("%s: expected bytes must cover the %d-byte stub" % (func, len(stub)))
            records.append((addr - ARM9_RAM, stub))
            hooks.append((addr - ARM9_RAM, expect, func, "0x%08X" % addr))
        else:
            _, opname, repl = hook
            table = syms["gFieldScriptCommands"][0]
            index = opcodes.index(opname)
            # The function the table entry holds now, by its decomp name.
            m = re.search(r"ScriptCommand\(%s,\s*(\w+)\)" % opname,
                          (decomps / game["decomp"] / "include/data/scripts/scrcmd.h").read_text())
            orig_fn = m.group(1)
            expect = struct.pack("<I", symbol_value(syms, dups, orig_fn))
            entry = table + 4 * index - ARM9_RAM
            records.append((entry, struct.pack("<I", exports[repl] | 1)))
            hooks.append((entry, expect, "%s[%d] %s" % ("gFieldScriptCommands", index, orig_fn), ""))

    stem = "%s_%s" % (fname, gkey)
    write_ips(PATCH_OUT / (stem + ".ips"), records)
    lines = ["# GENERATED by asm/qol/gen4/build_gen4.py. Checked by QolPatch.applyGen4.",
             "# extension <ARM9 file offset of the ITCM extension> <bytes it must have>",
             "extension 0x%06X 0x%X" % (ext_file, QOL_REGION_OFFSET + slot_off + slot_size),
             "# region <ARM9 file offset> <RAM address> <bytes>",
             "region 0x%06X 0x%08X 0x%X" % (base_file, base_ram, len(blob))]
    lines += ["# hook <ARM9 file offset> <bytes it replaces>  # where"]
    for off, expect, what, addr in hooks:
        lines.append("hook 0x%06X %s  # %s %s" % (off, expect.hex(), what, addr))
    for name in feat["exports"]:
        lines.append("export %s=0x%08X" % (name, exports[name]))
    (PATCH_OUT / (stem + ".txt")).write_text("\n".join(lines) + "\n")

    manifest = ["feature %s, game %s" % (fname, gkey),
                "code at 0x%08X (ARM9 file 0x%06X), %d of %d bytes" % (base_ram, base_file, len(blob), slot_size)]
    manifest += ["hook %s at 0x%06X" % (what, off) for off, _, what, _ in hooks]
    manifest += ["uses %s 0x%08X" % kv for kv in sorted(imports.items())]
    manifest += ["export %s 0x%08X" % (n, exports[n]) for n in feat["exports"]]
    (work / "manifest.txt").write_text("\n".join(manifest) + "\n")
    print("built %s (%d bytes at 0x%08X)" % (stem, len(blob), base_ram))


def write_script_data(gkey, tools):
    """Map data for the randomizer: the map header table and each mart's header ID."""
    game = GAMES[gkey]
    decomp = tools / "decomps" / game["decomp"]
    syms, dups = load_xmap(tools / "decomps" / game["xmap"])
    headers = []
    for l in (decomp / "generated" / "map_headers.txt").read_text().splitlines():
        l = l.strip()
        if l == "MAP_HEADER_COUNT":
            break
        if l.startswith("MAP_HEADER_") and "=" not in l:
            headers.append(l)
    addr, size = syms["sMapHeaders"][0], syms["sMapHeaders"][1]
    if size != 24 * len(headers):
        raise SystemExit("sMapHeaders is %d bytes, expected %d headers of 24" % (size, len(headers)))
    lines = ["# GENERATED by asm/qol/gen4/build_gen4.py from the pret decomp.",
             "# mapheaders <ARM9 file offset> <count>",
             "mapheaders 0x%06X %d" % (addr - ARM9_RAM, len(headers)),
             "# mart <map header ID> <regular clerk x z> <catalog clerk x z>  # map"]
    for town in MARTS:
        name = "MAP_HEADER_%s_MART" % town
        stem = name[len("MAP_HEADER_"):].lower()
        events = json.loads((decomp / "res/field/maps" / stem / "events.json").read_text())
        objs = events["object_events"]
        if not any(o["x"] == COMMON_CLERK_X and o["z"] == COMMON_CLERK_Z
                   and o["script"].endswith("_CommonVendor") for o in objs):
            raise SystemExit("%s: regular clerk not at (%d, %d)" % (stem, COMMON_CLERK_X, COMMON_CLERK_Z))
        for o in objs:
            if o["x"] == CLERK_X and o["z"] in (CLERK_Z, CLERK_Z + 1, CLERK_Z + 2):
                raise SystemExit("%s: %s stands where the catalog clerk needs room" % (stem, o["id"]))
        lines.append("mart %d %d %d %d %d  # %s" % (headers.index(name), COMMON_CLERK_X, COMMON_CLERK_Z,
                                                   CLERK_X, CLERK_Z, stem))
    lines += pick_lines(decomp, headers)
    (PATCH_OUT / ("gen4_script_data_%s.txt" % gkey)).write_text("\n".join(lines) + "\n")
    print("wrote gen4_script_data_%s.txt" % gkey)


def pick_lines(decomp, headers):
    """'pick' lines: each hook's map and the exact command bytes it replaces."""
    def enum(name):
        return [l.strip() for l in (decomp / "generated" / name).read_text().splitlines() if l.strip()]
    badges, scores = enum("badges.txt"), enum("trainer_score_events.txt")
    score = scores.index("TRAINER_SCORE_EVENT_BADGE_EARNED")
    picks = list(PICKS)
    for gym, badge in GYMS:
        picks.append((gym, ["GiveBadge BADGE_ID_" + badge,
                            "IncrementTrainerScore2 TRAINER_SCORE_EVENT_BADGE_EARNED"],
                      struct.pack("<4H", SCRIPT_OPCODES["SCRCMD_GIVEBADGE"], badges.index("BADGE_ID_" + badge),
                                  SCRIPT_OPCODES["SCRCMD_INCREMENTTRAINERSCORE2"], score)))
    seqs = [s["name"] for s in json.loads((decomp / "res/sound/pl_sound_data.json").read_text())["seqInfo"]]
    if seqs.index("SEQ_FANFA4") != SEQ_FANFA4:
        raise SystemExit("SEQ_FANFA4 is %d in the decomp, not %d" % (seqs.index("SEQ_FANFA4"), SEQ_FANFA4))
    out = ["# pick <number> <map header ID> <command bytes the hook replaces>  # map",
           "# (0 = after the starter, 1-8 = after each badge; SEQ_FANFA4 = %d)" % SEQ_FANFA4]
    for n, (mapname, cmds, code) in enumerate(picks):
        stem = mapname.lower()
        src = [l.strip() for l in (decomp / "res/field/maps" / stem / "scripts.s").read_text().splitlines()]
        found = [i for i in range(len(src) - len(cmds) + 1) if src[i:i + len(cmds)] == cmds]
        if len(found) != 1:
            raise SystemExit("%s: hook commands found %d times, expected once" % (stem, len(found)))
        if len(code) < 6 or len(code) % 2:
            raise SystemExit("%s: hook must replace an even number of bytes, at least 6" % stem)
        out.append("pick %d %d %s  # %s" % (n, headers.index("MAP_HEADER_" + mapname), code.hex(), stem))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tools", required=True, type=Path)
    ap.add_argument("--feature", choices=sorted(FEATURES))
    ap.add_argument("--game", choices=sorted(GAMES))
    args = ap.parse_args()
    tools = args.tools.resolve()
    check_commits(tools / "decomps")
    tc = Toolchain(tools)
    PATCH_OUT.mkdir(parents=True, exist_ok=True)
    for gkey in ([args.game] if args.game else sorted(GAMES)):
        for fname in ([args.feature] if args.feature else sorted(FEATURES)):
            build_feature(fname, gkey, tools, tc)
        write_script_data(gkey, tools)
    return 0


if __name__ == "__main__":
    sys.exit(main())
