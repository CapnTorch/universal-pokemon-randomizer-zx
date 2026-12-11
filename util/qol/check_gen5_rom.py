#!/usr/bin/env python3
"""Offline check of a randomized Pokemon White (U) ROM against its unmodified original.

It does not run the game. It finds which QoL features the output has and checks:
  1. The original is White (U) IRAO rev 0 (SHA-1), the ROM the Gen 5 patches were built for.
  2. The ARM9's ITCM extension is consistent (copy pointers and size, data after it moved
     intact) and each present feature's code is intact.
  Catalog clerk:
  3. Overlay 21 differs from the original only at the patch's three places, and the
     redirected BL reaches Qol_ShopPrice.
  4. The catalog list tables: the game's 26 lists copied unchanged, then one list per
     section, with every item in the right bag pocket.
  5. Every Pokemon Center: the new clerk NPC, its script (decoded command by command)
     and its texts (decrypted), and that nothing else in those files changed.
  Bonus picker:
  6. Overlay 10 has the patch at the script command table entry for PickerQuery (other
     changes there are upstream UPR's roamer code and only noted).
  7. The type and species tables: real types, species sorted, each of the listed type,
     and nothing evolves into it.
  8. Every hook: found once in the original, replaced by Call + Nops in the output, the
     subroutine starts with the replaced commands, every path ends in Return, only new
     texts are used, the level is the leader's ace (5 for the starter), and nothing else
     in the script and text files changed.
  HMs from the bag:
  9. Overlay 10's command 0x116 entry and overlay 21's two party-search BLs point at the
     patch, the code is the build's, and Qol_HmMoves holds the ROM's HM moves.

Usage (from pkmn/):
  python upr-zx/util/qol/check_gen5_rom.py --original white.nds --output white-qol.nds
"""
import argparse
import hashlib
import struct
import sys

from check_gen4_rom import NDS, narc, u16, u32, read_patch_txt, read_ips, PATCH_DIR

GAME = "wu"
SHA1 = "bc696a0dfb448c7b3a8a206f0f8214411a039208"
ARM9_RAM = 0x02004000
TCM_PREFIX = bytes.fromhex("1030A0E3013053E2FDFFFF1AF8FFFFEA")
VANILLA_LISTS = 26
FIRST_KIND = VANILLA_LISTS - 6
QOL_REGION_OFFSET = 0x200

# The commands Gen5Script emits: opcode -> (name, argument sizes in bytes)
CMDS = {
    0x02: ("End", []), 0x19: ("CompareVarToValue", [2, 2]), 0x1E: ("Jump", [4]),
    0x1F: ("JumpIf", [1, 4]), 0x28: ("SetVar", [2, 2]), 0x2E: ("LockAll", []),
    0x2F: ("UnlockAll", []), 0x30: ("ReleaseEvent", []), 0x32: ("WaitButton", []),
    0x3D: ("Message", [2, 2, 2, 2]), 0x3E: ("CloseMessage", []), 0x74: ("FacePlayer", []),
    0xA6: ("PlaySe", [2]), 0xAF: ("MenuEntry", [2, 2, 2]), 0xB0: ("MenuShow", []),
    0xB2: ("Menu", [1, 1, 2, 1, 2]), 0x149: ("Mart", [2, 2]),
    # bonus picker
    0x00: ("Nop", []), 0x05: ("Return", []), 0x26: ("AddVar", [2, 2]), 0x29: ("CopyVar", [2, 2]),
    0x34: ("GrayMessage", [2, 2]), 0x36: ("CloseGrayMessage", []), 0x47: ("YesNo", [2]),
    0x4C: ("BufferPlayer", [1]), 0x56: ("BufferType", [1, 2]), 0x57: ("BufferSpecies", [1, 2]),
    0x89: ("PickerQuery", [2, 2, 2]), 0xA9: ("PlayFanfare", [2]), 0xAA: ("WaitFanfare", []),
    0x10C: ("GivePokemon", [2, 2, 2, 2]), 0x122: ("GivePokemonToPc", [2, 2, 2, 2]),
}
PICKER_VARS = range(0x802A, 0x802F)
PICKER_TEXTS = 11  # per hook (Gen5QolScripts.buildPicker)
# Gym leader trainer IDs (first fight) in pick order, as Gen5Constants tags them for B/W.
GYM_LEADERS = [0x0C, 0x15, 0x16, 0x17, 0x18, 0x19, 0x83, 0x84]
SPECIES_COUNT = 649
HM_MOVE_TABLE = 0x0209EB70  # ARM9: moves of HM01-HM06, inside the TM/HM table
LABELS = {"TMs": 2, "Berries": 3, "Held items": 0, "Vitamins & PP": None}


def blz_decompress(data):
    """Nintendo backwards LZ (ARM9 and overlay compression)."""
    hdr = u32(data, len(data) - 8)
    header_len, enc_len = hdr >> 24, hdr & 0xFFFFFF
    inc_len = u32(data, len(data) - 4)
    if inc_len == 0:
        return bytes(data)
    out = bytearray(data) + bytearray(inc_len)
    src, dst, end = len(data) - header_len, len(out), len(data) - enc_len
    while src > end:
        src -= 1
        flags = data[src]
        for _ in range(8):
            if src <= end:
                break
            if flags & 0x80:
                src -= 2
                v = data[src] | (data[src + 1] << 8)
                disp, n = (v & 0x0FFF) + 3, (v >> 12) + 3
                for _ in range(n):
                    dst -= 1
                    out[dst] = out[dst + disp]
            else:
                src -= 1
                dst -= 1
                out[dst] = data[src]
            flags = (flags << 1) & 0xFF
    return bytes(out)


def arm9(nds):
    """The decompressed ARM9 (compressed if the module params say so)."""
    raw = nds.arm9()
    p = raw.find(TCM_PREFIX) + len(TCM_PREFIX)  # in the part BLZ leaves uncompressed
    comp_end = u32(raw, p + 20)                  # module params: end of the compressed part, or 0
    if comp_end == 0:
        return bytes(raw)
    n = comp_end - ARM9_RAM
    return blz_decompress(raw[:n]) + bytes(raw[n:])


def overlay(nds, num):
    o = u32(nds.rom, 0x50) + 32 * num
    fid, flags = u32(nds.rom, o + 24), u32(nds.rom, o + 28)
    data = nds.file(fid)
    return (blz_decompress(data) if flags & 0x01000000 else bytes(data)), u32(nds.rom, o + 4)


def decode_texts(data):
    ne, so = u16(data, 2), u32(data, 12)
    out = []
    for i in range(ne):
        off, ln = u32(data, so + 4 + 8 * i), u16(data, so + 8 + 8 * i)
        key, s = (0x7C89 + 0x2983 * i) & 0xFFFF, ""
        for j in range(ln):
            c = u16(data, so + off + 2 * j) ^ key
            key = ((key << 3) | (key >> 13)) & 0xFFFF
            if c == 0xFFFF:
                break
            s += "\n" if c == 0xFFFE else (chr(c) if 0x20 <= c < 0xD800 else "{%04X}" % c)
        out.append(s)
    return out


def script_starts(d):
    p, r = 0, []
    while u16(d, p) != 0xFD13:
        r.append(struct.unpack_from("<i", d, p)[0] + p + 4)
        p += 4
    return r, p + 2


def decode_script(d, start, errors, tag):
    """Linear decode until End; returns [(offset, name, args)]."""
    p, ops = start, []
    while p + 2 <= len(d):
        op = u16(d, p)
        if op not in CMDS:
            errors.append("%s: unknown opcode 0x%X at %d" % (tag, op, p))
            return ops
        name, sizes = CMDS[op]
        q, args = p + 2, []
        for s in sizes:
            v = int.from_bytes(d[q:q + s], "little", signed=(s == 4))
            args.append(v)
            q += s
        if name == "Jump":
            args.append(q + args[0])
        if name == "JumpIf":
            args.append(q + args[1])
        ops.append((p, name, args))
        p = q
        if name == "End":
            return ops
    errors.append("%s: no End" % tag)
    return ops


def known_patch_bytes(num):
    """Offsets in overlay num that any Gen 5 QoL patch changes."""
    out = set()
    for feat in ("catalog_clerk", "bonus_picker", "hms_from_bag"):
        for line in (PATCH_DIR / ("%s_%s.txt" % (feat, GAME))).read_text().splitlines():
            f = line.split("#")[0].split()
            if f and f[0] == "ovlpatch" and int(f[1]) == num:
                off, old, new = int(f[2], 16), bytes.fromhex(f[3]), bytes.fromhex(f[4])
                out.update(i for i in range(off, off + len(old)) if old[i - off] != new[i - off])
    return out


def decode_tree(d, start, errors, tag):
    """Decode every command reachable from start (following jumps); returns {offset: (name, args, end)}."""
    ops, todo = {}, [start]
    while todo:
        p = todo.pop()
        while p not in ops:
            if p + 2 > len(d):
                errors.append("%s: runs off the end of the file" % tag)
                break
            op = u16(d, p)
            if op not in CMDS:
                errors.append("%s: unknown opcode 0x%X at %d" % (tag, op, p))
                break
            name, sizes = CMDS[op]
            q, args = p + 2, []
            for sz in sizes:
                args.append(int.from_bytes(d[q:q + sz], "little", signed=(sz == 4)))
                q += sz
            ops[p] = (name, args, q)
            if name in ("Jump", "JumpIf"):
                todo.append(q + args[-1])
            if name in ("Jump", "Return", "End"):
                break
            p = q
    return ops


def check_picker(orig, out, a9, errors):
    info = read_patch_txt("bonus_picker_%s" % GAME)
    ex, region = info["exports"], info["region"]
    ram = lambda a: region[0] + (a - region[1])  # noqa: E731
    recs = read_ips(PATCH_DIR / ("bonus_picker_%s.ips" % GAME))
    code_len = ex["Qol_PickerTypeCount"] - region[1]
    if a9[region[0]:region[0] + code_len] != recs[0][1][:code_len]:
        errors.append("picker code in the ARM9 differs from the build")

    # Overlay 10: only the command table entry
    o0, _ = overlay(orig, 10)
    o1, _ = overlay(out, 10)
    patched = set()
    for line in (PATCH_DIR / ("bonus_picker_%s.txt" % GAME)).read_text().splitlines():
        f = line.split("#")[0].split()
        if f and f[0] == "ovlpatch":
            off, old, new = int(f[2], 16), bytes.fromhex(f[3]), bytes.fromhex(f[4])
            if o0[off:off + len(old)] != old:
                errors.append("original overlay 10 at 0x%X is not what the patch expects" % off)
            if o1[off:off + len(new)] != new:
                errors.append("overlay 10 at 0x%X does not have the patch's bytes" % off)
            patched.update(range(off, off + len(old)))
    patched |= known_patch_bytes(10)
    diff = [i for i in range(max(len(o0), len(o1))) if i not in patched
            and (i >= len(o0) or i >= len(o1) or o0[i] != o1[i])]
    if diff:
        print("note: overlay 10 has %d other changed bytes (first at 0x%X; upstream roamer code)" % (len(diff), diff[0]))
    opcode = ex["Picker_Opcode"]
    print("picker: overlay 10 command 0x%X -> 0x%08X" % (opcode, ex["Qol_ScrCmd_PickerQuery"]))

    # Tables
    personal = narc(out.path("a/0/1/6"))
    evos = narc(out.path("a/0/1/9"))
    evolved = set()
    for sp in range(1, SPECIES_COUNT + 1):
        for k in range(7):
            if u16(evos[sp], 6 * k):
                evolved.add(u16(evos[sp], 6 * k + 4))
    count = u16(a9, ram(ex["Qol_PickerTypeCount"]))
    types = [u16(a9, ram(ex["Qol_PickerTypes"] + 2 * t)) for t in range(count)]
    starts = [u16(a9, ram(ex["Qol_PickerStarts"] + 2 * t)) for t in range(count + 1)]
    total = 0
    for t in range(count):
        ids = [u16(a9, ram(ex["Qol_PickerSpecies"] + 2 * k)) for k in range(starts[t], starts[t + 1])]
        total += len(ids)
        if not ids or ids != sorted(set(ids)) or not all(1 <= i <= SPECIES_COUNT for i in ids):
            errors.append("picker type %d: species list empty, unsorted or out of range" % types[t])
            continue
        if any(types[t] not in (personal[i][6], personal[i][7]) for i in ids):
            errors.append("picker type %d: lists a species of another type" % types[t])
        if any(i in evolved for i in ids):
            errors.append("picker type %d: lists a species something evolves into" % types[t])
    if len(set(types)) != count or count != 17 or any(t > 16 for t in types) or starts[0] != 0:
        errors.append("picker type table is not the 17 types, each once")
    if ex["Qol_PickerSpecies"] + 2 * starts[count] > region[1] + region[2]:
        errors.append("picker species run past the patch region")
    print("picker: %d types, %d entries" % (count, total))

    # Leader aces from the output's trainers
    trdata, trpoke = narc(out.path("a/0/9/2")), narc(out.path("a/0/9/3"))
    levels = [5]
    for tid in GYM_LEADERS:
        tr, pk = trdata[tid], trpoke[tid]
        size = 8 + (2 if tr[0] & 2 else 0) + (8 if tr[0] & 1 else 0)
        levels.append(max(u16(pk, size * k + 2) for k in range(tr[3])))

    # Hooks
    data = (PATCH_DIR / ("gen5_script_data_%s.txt" % GAME)).read_text().splitlines()
    picks = [l.split("#")[0].split()[1:] for l in data if l.startswith("pick ")]
    zh = narc(out.path("a/0/1/2"))[0]
    s0, s1 = narc(orig.path("a/0/5/7")), narc(out.path("a/0/5/7"))
    t0, t1 = narc(orig.path("a/0/0/3")), narc(out.path("a/0/0/3"))
    per_file = {}
    for number, zone, hexb in picks:
        number, zone, moved = int(number), int(zone), bytes.fromhex(hexb)
        sid, tid = u16(zh, zone * 48 + 6), u16(zh, zone * 48 + 10)
        per_file.setdefault((sid, tid), []).append((number, zone, moved))
    for (sid, tid), hooks in per_file.items():
        old, new = s0[sid], s1[sid]
        tag = "script file %d" % sid
        if any(old.find(bytes([v & 0xFF, v >> 8])) >= 0 for v in PICKER_VARS):
            errors.append("%s: the original uses one of the picker's vars" % tag)
        expect = bytearray(old)
        old_t, new_t = decode_texts(t0[tid]), decode_texts(t1[tid])
        if new_t[:len(old_t)] != old_t:
            errors.append("%s: existing texts changed" % tag)
        if len(new_t) != len(old_t) + PICKER_TEXTS * len(hooks):
            errors.append("%s: %d texts added, expected %d" % (tag, len(new_t) - len(old_t), PICKER_TEXTS * len(hooks)))
        for number, zone, moved in hooks:
            htag = "pick %d (zone %d)" % (number, zone)
            at = old.find(moved)
            if at < 0 or old.find(moved, at + 1) >= 0:
                errors.append("%s: hooked commands not found exactly once in the original" % htag)
                continue
            if u16(new, at) != 0x04 or any(new[at + 6:at + len(moved)]):
                errors.append("%s: not Call + Nops at the hook" % htag)
                continue
            sub = at + 6 + struct.unpack_from("<i", new, at + 2)[0]
            expect[at:at + len(moved)] = new[at:at + len(moved)]
            if sub < len(old) or new[sub:sub + len(moved)] != moved:
                errors.append("%s: subroutine is not appended or does not start with the moved commands" % htag)
                continue
            ops = decode_tree(new, sub, errors, htag)
            names = [v[0] for v in ops.values()]
            if "End" in names or "Return" not in names:
                errors.append("%s: a path does not end in Return" % htag)
            for o, (n, a, q) in ops.items():
                if n in ("Jump", "JumpIf") and q + a[-1] not in ops:
                    errors.append("%s: jump at %d to %d is not a command" % (htag, o, q + a[-1]))
            body = {o: v for o, v in ops.items() if o >= sub + len(moved)}
            msgs = [a[1] for n, a, _ in body.values() if n == "Message"] + \
                   [a[0] for n, a, _ in body.values() if n == "MenuEntry"]
            if any(m < len(old_t) or m >= len(new_t) for m in msgs):
                errors.append("%s: uses a text that is not one of the added ones" % htag)
            lv = {a[3] for n, a, _ in body.values() if n in ("GivePokemon", "GivePokemonToPc")}
            if lv != {levels[number]}:
                errors.append("%s: gives at level %s, leader's ace is %d" % (htag, sorted(lv), levels[number]))
            if not any(u16(new, o) == opcode for o in body):
                errors.append("%s: does not use PickerQuery" % htag)
            print("%s: hook at %d -> subroutine at %d, %d commands, Lv. %d" % (
                htag, at, sub, len(ops), levels[number]))
        if bytes(expect) != new[:len(old)]:
            errors.append("%s: changed outside the hooks" % tag)
    sid, tid = min(per_file)
    print("added texts (script file %d):" % sid, decode_texts(t1[tid])[-PICKER_TEXTS:])


def check_hms(orig, out, a9, errors):
    info = read_patch_txt("hms_from_bag_%s" % GAME)
    ex, region = info["exports"], info["region"]
    recs = read_ips(PATCH_DIR / ("hms_from_bag_%s.ips" % GAME))
    code_len = ex["Qol_HmMoves"] - region[1]
    if a9[region[0]:region[0] + code_len] != recs[0][1][:code_len]:
        errors.append("HMs code in the ARM9 differs from the build")
    ovl = {}
    for line in (PATCH_DIR / ("hms_from_bag_%s.txt" % GAME)).read_text().splitlines():
        f = line.split("#")[0].split()
        if f and f[0] == "ovlpatch":
            num, off, old, new = int(f[1]), int(f[2], 16), bytes.fromhex(f[3]), bytes.fromhex(f[4])
            if num not in ovl:
                ovl[num] = (overlay(orig, num)[0], overlay(out, num)[0])
            o0, o1 = ovl[num]
            if o0[off:off + len(old)] != old:
                errors.append("original overlay %d at 0x%X is not what the HMs patch expects" % (num, off))
            if o1[off:off + len(new)] != new:
                errors.append("overlay %d at 0x%X does not have the HMs patch's bytes" % (num, off))
            print("HMs: overlay %d 0x%05X %s -> %s" % (num, off, old.hex(), new.hex()))
    ram = lambda a: region[0] + (a - region[1])  # noqa: E731
    moves = [u16(a9, ram(ex["Qol_HmMoves"] + 2 * k)) for k in range(ex["Hm_Count"])]
    rom = [u16(a9, HM_MOVE_TABLE - ARM9_RAM + 2 * k) for k in range(ex["Hm_Count"])]
    if moves != rom or 0 in moves:
        errors.append("Qol_HmMoves %s is not the ROM's HM moves %s" % (moves, rom))
    print("HMs: HM01-HM%02d teach %s" % (len(moves), moves))


def thumb_bl_target(at, b):
    hi, lo = u16(b, 0), u16(b, 2)
    if hi & 0xF800 != 0xF000 or lo & 0xF800 != 0xF800:
        return None
    off = ((hi & 0x7FF) << 11) | (lo & 0x7FF)
    if off & 0x200000:
        off -= 0x400000
    return at + 4 + 2 * off


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--original", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    errors = []
    raw = open(args.original, "rb").read()
    if hashlib.sha1(raw).hexdigest() != SHA1:
        errors.append("original is not White (U) IRAO rev 0")
    else:
        print("original is White (U) IRAO rev 0")
    orig, out = NDS(raw), NDS(open(args.output, "rb").read())
    a0, a9 = arm9(orig), arm9(out)

    # ITCM extension
    ptr = a9.find(TCM_PREFIX) + len(TCM_PREFIX)
    dest = u32(a9, ptr) - ARM9_RAM
    itcm_src = u32(a9, ptr + 8) - ARM9_RAM
    itcm_size = u32(a9, dest + 4)
    p0 = a0.find(TCM_PREFIX) + len(TCM_PREFIX)
    vanilla_itcm = u32(a0, u32(a0, p0) - ARM9_RAM + 4)
    ext_start, ext_size = itcm_src + vanilla_itcm, itcm_size - vanilla_itcm
    if u32(a9, ptr + 4) != len(a9) + ARM9_RAM:
        errors.append("ARM9 end pointer does not match the ARM9 size")
    if len(a9) - len(a0) != ext_size:
        errors.append("ARM9 grew by %d bytes but the ITCM extension is %d" % (len(a9) - len(a0), ext_size))
    moved = bytearray(a0[ext_start:])
    size_field = dest - ext_size + 4 - ext_start
    moved[size_field:size_field + 4] = struct.pack("<I", itcm_size)
    if a9[ext_start + ext_size:] != bytes(moved):
        errors.append("data after the ITCM extension was not moved intact")
    print("ITCM extension: %d bytes at ARM9 0x%X" % (ext_size, ext_start))

    o10_0, _ = overlay(orig, 10)
    o10_1, _ = overlay(out, 10)
    o21_0, b21 = overlay(orig, 21)
    o21_1, _ = overlay(out, 21)
    has_catalog = o21_0[0x021B398E - b21:0x021B3992 - b21] != o21_1[0x021B398E - b21:0x021B3992 - b21]
    picker_entry = 0x0217064C + 4 * 0x89 - 0x02155180
    has_picker = o10_0[picker_entry:picker_entry + 4] != o10_1[picker_entry:picker_entry + 4]
    hms_entry = 0x0217064C + 4 * 0x116 - 0x02155180
    has_hms = o10_0[hms_entry:hms_entry + 4] != o10_1[hms_entry:hms_entry + 4]
    print("features found: %s" % ", ".join(n for n, f in (("catalog clerk", has_catalog),
                                                           ("bonus picker", has_picker),
                                                           ("HMs from the bag", has_hms)) if f))
    if not (has_catalog or has_picker or has_hms):
        errors.append("no QoL feature found in the output")
    if has_picker:
        check_picker(orig, out, a9, errors)
    if has_hms:
        check_hms(orig, out, a9, errors)
    if has_catalog:
        check_catalog(orig, out, a9, ext_start, errors)

    if errors:
        print("\nFAILED:")
        for e in errors:
            print("  " + e)
        return 1
    print("\nALL CHECKS PASSED")
    return 0


def check_catalog(orig, out, a9, ext_start, errors):
    info = read_patch_txt("catalog_clerk_%s" % GAME)
    ex = info["exports"]
    region = info["region"]
    if ext_start != info["ext"][0]:
        errors.append("extension at 0x%X, patch built for 0x%X" % (ext_start, info["ext"][0]))
    ram = lambda a: region[0] + (a - region[1])  # noqa: E731  ARM9 file offset of a region RAM address
    recs = read_ips(PATCH_DIR / ("catalog_clerk_%s.ips" % GAME))
    code_len = ex["Qol_ShopLists"] - region[1]
    if a9[region[0]:region[0] + code_len] != recs[0][1][:code_len]:
        errors.append("catalog code in the ARM9 differs from the build")

    # Overlay 21
    o0, base = overlay(orig, 21)
    o1, _ = overlay(out, 21)
    patched = set()
    for line in (PATCH_DIR / ("catalog_clerk_%s.txt" % GAME)).read_text().splitlines():
        f = line.split("#")[0].split()
        if f and f[0] == "ovlpatch":
            off, old, new = int(f[2], 16), bytes.fromhex(f[3]), bytes.fromhex(f[4])
            if o0[off:off + len(old)] != old:
                errors.append("original overlay 21 at 0x%X is not what the patch expects" % off)
            if o1[off:off + len(new)] != new:
                errors.append("overlay 21 at 0x%X does not have the patch's bytes" % off)
            patched.update(range(off, off + len(old)))
    patched |= known_patch_bytes(21)
    diff = [i for i in range(min(len(o0), len(o1))) if o0[i] != o1[i] and i not in patched]
    if diff:
        print("note: overlay 21 has %d other changed bytes (first at 0x%X)" % (len(diff), diff[0]))
    bl_at = 0x021B398E
    target = thumb_bl_target(bl_at, o1[bl_at - base:bl_at - base + 4])
    if target != ex["Qol_ShopPrice"] & ~1:
        errors.append("the mart's price BL goes to %s, not Qol_ShopPrice" % (hex(target) if target else None))
    else:
        print("price BL at 0x%08X -> Qol_ShopPrice 0x%08X" % (bl_at, target))

    # List tables
    lists, counts, items = ex["Qol_ShopLists"], ex["Qol_ShopCounts"], ex["Qol_CatalogItems"]
    vl, vc = ex["Vanilla_ShopLists"] - base, ex["Vanilla_ShopCounts"] - base
    for i in range(VANILLA_LISTS):
        if u32(a9, ram(lists + 4 * i)) != u32(o1, vl + 4 * i) or a9[ram(counts + i)] != o1[vc + i]:
            errors.append("vanilla list %d was not copied" % i)
    item_data = narc(out.path("a/0/2/4"))
    pocket = lambda i: (u16(item_data[i], 8) >> 7) & 0xF  # noqa: E731
    sections, nxt = [], items
    for s in range((counts - lists) // 4 - VANILLA_LISTS):
        p, n = u32(a9, ram(lists + 4 * (VANILLA_LISTS + s))), a9[ram(counts + VANILLA_LISTS + s)]
        if p == 0:
            if n:
                errors.append("section %d has a count but no list" % s)
            continue
        if p != nxt or n == 0:
            errors.append("section %d list at 0x%08X (%d items), expected at 0x%08X" % (s, p, n, nxt))
        ids = [u16(a9, ram(p + 2 * k)) for k in range(n)]
        sections.append(ids)
        nxt = p + 2 * n
    if nxt > region[1] + region[2]:
        errors.append("catalog items run past the patch region")
    print("catalog: %d sections, %s items" % (len(sections), [len(s) for s in sections]))

    # Pokemon Centers
    data = (PATCH_DIR / ("gen5_script_data_%s.txt" % GAME)).read_text().splitlines()
    pcs = [list(map(int, l.split()[1:])) for l in data if l.startswith("pc ")]
    zh = narc(out.path("a/0/1/2"))[0]
    s0, s1 = narc(orig.path("a/0/5/7")), narc(out.path("a/0/5/7"))
    t0, t1 = narc(orig.path("a/0/0/3")), narc(out.path("a/0/0/3"))
    e0, e1 = narc(orig.path("a/1/2/5")), narc(out.path("a/1/2/5"))
    labels = None
    for zone, cx, cy, nx, ny in pcs:
        tag = "zone %d" % zone
        h = zone * 48
        sid, tid, eid = u16(zh, h + 6), u16(zh, h + 10), u16(zh, h + 22)
        # NPC
        old, new = e0[eid], e1[eid]
        npcs, n0 = 8 + 0x14 * old[4], old[5]
        if new[5] != n0 + 1 or len(new) != len(old) + 0x24 or u32(new, 0) != u32(old, 0) + 0x24:
            errors.append("%s: entity file was not grown by one NPC" % tag)
            continue
        ins = npcs + 0x24 * n0
        if new[4:5] != old[4:5] or new[6:ins] != old[6:ins] or new[ins + 0x24:] != old[ins:]:
            errors.append("%s: entity file changed outside the new NPC" % tag)
        clerk = [npcs + 0x24 * i for i in range(n0) if (u16(old, npcs + 0x24 * i + 28), u16(old, npcs + 0x24 * i + 30)) == (cx, cy)]
        npc = new[ins:ins + 0x24]
        if len(clerk) != 1:
            errors.append("%s: no unique clerk at (%d,%d)" % (tag, cx, cy))
            continue
        ref = bytearray(old[clerk[0]:clerk[0] + 0x24])
        max_id = max(u16(old, npcs + 0x24 * i) for i in range(n0))
        struct.pack_into("<H", ref, 0, max_id + 1)
        struct.pack_into("<H", ref, 8, 0)
        struct.pack_into("<H", ref, 28, nx)
        struct.pack_into("<H", ref, 30, ny)
        # Script
        st0, b0 = script_starts(s0[sid])
        st1, b1 = script_starts(s1[sid])
        struct.pack_into("<H", ref, 10, len(st1))
        if npc != bytes(ref):
            errors.append("%s: new NPC is not the clerk copy expected" % tag)
        if len(st1) != len(st0) + 1 or s1[sid][b1:b1 + len(s0[sid]) - b0] != s0[sid][b0:]:
            errors.append("%s: script file changed other than one added script" % tag)
            continue
        if [a - b1 for a in st1[:-1]] != [a - b0 for a in st0]:
            errors.append("%s: existing script starts moved" % tag)
        ops = decode_script(s1[sid], st1[-1], errors, tag)
        # Texts
        old_t, new_t = decode_texts(t0[tid]), decode_texts(t1[tid])
        if new_t[:len(old_t)] != old_t:
            errors.append("%s: existing texts changed" % tag)
        added = new_t[len(old_t):]
        first = len(old_t)
        marts = [a[0] for _, n, a in ops if n == "Mart"]
        if marts != [FIRST_KIND + i for i in range(len(sections))]:
            errors.append("%s: Mart kinds %s" % (tag, marts))
        msgs = [a[1] for _, n, a in ops if n == "Message"] + [a[0] for _, n, a in ops if n == "MenuEntry"]
        if any(m < first or m >= len(new_t) for m in msgs):
            errors.append("%s: a message ID is outside the added texts" % tag)
        for off, n, a in ops:
            if n in ("Jump", "JumpIf") and not any(o == a[-1] for o, _, _ in ops):
                errors.append("%s: jump at %d goes to %d, not a command start" % (tag, off, a[-1]))
        if [n for _, n, _ in ops[:3]] != ["LockAll", "PlaySe", "FacePlayer"] or ops[-3:][-1][1] != "End":
            errors.append("%s: script does not start/end like the vanilla clerks" % tag)
        entries = [a[0] - first for _, n, a in ops if n == "MenuEntry"]
        sec_labels = [added[i] for i in entries[:-1]]
        labels = labels or sec_labels
        if sec_labels != labels or added[entries[-1]] != "No thanks!":
            errors.append("%s: menu labels %s" % (tag, sec_labels))
        print("%s: NPC id %d script %d at (%d,%d), %d commands, texts %d-%d" % (
            tag, max_id + 1, len(st1), nx, ny, len(ops), first, len(new_t) - 1))

    # Items per section, by label
    for ids, label in zip(sections, labels or []):
        want = LABELS.get(label)
        bad = [i for i in ids if not (0 < i < len(item_data)) or (want is not None and pocket(i) != want)]
        if bad:
            errors.append("section %s: items in the wrong pocket %s" % (label, bad[:5]))
        if label == "TMs" and any(not (328 <= i <= 419 or 618 <= i <= 620) for i in ids):
            errors.append("section TMs: an item that is not TM01-TM95")
        if label == "Held items" and any(item_data[i][2] == 0 for i in ids):
            errors.append("section Held items: an item without a hold effect")
    print("sections:", list(zip(labels or [], [len(s) for s in sections])))
    print("added texts (zone %d):" % pcs[0][0], decode_texts(t1[u16(zh, pcs[0][0] * 48 + 10)])[-(4 + len(sections)):])


if __name__ == "__main__":
    sys.exit(main())
