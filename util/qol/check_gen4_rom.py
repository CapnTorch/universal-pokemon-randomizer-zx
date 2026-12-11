#!/usr/bin/env python3
"""Offline check of a randomized Platinum ROM against its unmodified original.

It does not run the game. It checks:
  1. The original is the exact revision the pret decomp builds (SHA-1), so every
     address in the Gen 4 QoL patches is correct for it.
  2. The ARM9's ITCM extension is consistent (copy pointers and size), every
     applied QoL patch is intact, and its hooks point into it.
  3. Catalog clerk: the stock lists, and in every mart the new clerk object, its
     script (decoded command by command) and its texts (decrypted).
  4. Bonus picker: the type and species tables, and at each of the 9 hooks the
     Call, the moved commands, the decoded subroutine, its level and its texts.

Usage (from pkmn/):
  python upr-zx/util/qol/check_gen4_rom.py --original platinum.nds --output platinum-qol.nds
"""
import argparse
import hashlib
import pathlib
import re
import struct
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
PATCH_DIR = REPO / "src/com/dabomstew/pkrandom/patches/qol"
TBL = REPO / "src/com/dabomstew/pkrandom/config/Generation4.tbl"
GAME = "pl11"
SHA1 = "0862ec35b24de5c7e2dcb88c9eea0873110d755c"
TCM_PREFIX = bytes.fromhex("111011157D7005001EFF2FE11EFF2FE1")
ARM9_RAM = 0x02000000

# Platinum field script commands the catalog clerk uses: opcode -> (name, operand sizes)
CMDS = {0x02: ("End", ""), 0x11: ("CompareVarToValue", "HH"), 0x16: ("GoTo", "i"), 0x1C: ("GoToIf", "Bi"),
        0x2C: ("Message", "B"), 0x31: ("WaitButton", ""), 0x34: ("CloseMessage", ""),
        0x35: ("CloseMessageWithoutErasing", ""), 0x45: ("InitLocalTextListMenu", "BBBBH"),
        0x46: ("AddListMenuEntry", "HHH"), 0x47: ("ShowListMenu", ""), 0x49: ("PlaySE", "H"),
        0x60: ("LockAll", ""), 0x61: ("ReleaseAll", ""), 0x68: ("FacePlayer", ""),
        0x148: ("PokeMartSpecialties", "H"),
        # bonus picker (0x04 and 0x05 are the patch's repointed commands)
        0x00: ("Noop", ""), 0x04: ("QolGiveMonOrPC", "HHH"), 0x05: ("QolPickerQuery", "HHH"), 0x1A: ("Call", "i"),
        0x1B: ("Return", ""), 0x26: ("AddVar", "HH"), 0x28: ("SetVar", "HH"), 0x29: ("SetVarFromVar", "HH"),
        0x3E: ("ShowYesNoMenu", "H"), 0x4E: ("PlayFanfare", "H"), 0x4F: ("WaitFanfare", ""),
        0x96: ("GivePokemon", "HHHH"), 0xCD: ("BufferPlayerName", "B"), 0xDA: ("BufferSpeciesNameFromVar", "BHHB"),
        0x15C: ("GiveBadge", "H"), 0x260: ("IncrementTrainerScore2", "H"), 0x2FD: ("BufferTypeName", "BH")}
SPECIES_NAMES_BANK = 412  # pl_msg.narc, TEXT_BANK_SPECIES_NAME (PokemonNamesTextOffset in gen4_offsets.ini)
TYPE_NAMES = ["Normal", "Fighting", "Flying", "Poison", "Ground", "Rock", "Bug", "Ghost", "Steel", "???",
              "Fire", "Water", "Grass", "Electric", "Psychic", "Ice", "Dragon", "Dark"]


def u16(b, o): return struct.unpack_from("<H", b, o)[0]
def u32(b, o): return struct.unpack_from("<I", b, o)[0]


class NDS:
    def __init__(self, data):
        self.rom = data
        self.fnt, self.fat = u32(data, 0x40), u32(data, 0x48)
        self.paths = {}
        self._walk(0xF000, "")

    def file(self, fid):
        return self.rom[u32(self.rom, self.fat + 8 * fid):u32(self.rom, self.fat + 8 * fid + 4)]

    def path(self, p):
        return self.file(self.paths[p])

    def _walk(self, did, prefix):
        r, ent = self.rom, self.fnt + 8 * (did & 0xFFF)
        p, fid = self.fnt + u32(r, ent), u16(r, ent + 4)
        while r[p]:
            t, n = r[p], r[p] & 0x7F
            name = r[p + 1:p + 1 + n].decode("latin1")
            p += 1 + n
            if t & 0x80:
                self._walk(u16(r, p), prefix + name + "/")
                p += 2
            else:
                self.paths[prefix + name] = fid
                fid += 1

    def arm9(self):
        return self.rom[u32(self.rom, 0x20):u32(self.rom, 0x20) + u32(self.rom, 0x2C)]


def narc(data):
    p = u16(data, 0x0C)
    n = u32(data, p + 8)
    fat = [(u32(data, p + 12 + 8 * i), u32(data, p + 16 + 8 * i)) for i in range(n)]
    p += u32(data, p + 4)
    p += u32(data, p + 4)
    return [data[p + 8 + s:p + 8 + e] for s, e in fat]


def load_tbl():
    t = {}
    for line in TBL.read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            t[int(k, 16)] = v
    return t


def decode_texts(data, tbl):
    count, seed = u16(data, 0), u16(data, 2)
    key = (seed * 0x2FD) & 0xFFFF
    out = []
    for i in range(count):
        k = (key * (i + 1)) & 0xFFFF
        k2 = k | (k << 16)
        off, length = u32(data, 4 + 8 * i) ^ k2, u32(data, 8 + 8 * i) ^ k2
        ck = (0x91BD3 * (i + 1)) & 0xFFFF
        s = []
        for j in range(length):
            c = u16(data, off + 2 * j) ^ ck
            ck = (ck + 0x493D) & 0xFFFF
            if c == 0xFFFF:
                break
            s.append({0xE000: "\\n", 0x25BC: "\\p", 0x25BD: "\\l"}.get(c, tbl.get(c, "\\x%04X" % c)))
        out.append("".join(s))
    return out


def read_patch_txt(name):
    info = {"hooks": [], "exports": {}}
    for line in (PATCH_DIR / (name + ".txt")).read_text().splitlines():
        f = line.split("#")[0].split()
        if not f:
            continue
        if f[0] == "extension":
            info["ext"] = (int(f[1], 16), int(f[2], 16))
        elif f[0] == "region":
            info["region"] = (int(f[1], 16), int(f[2], 16), int(f[3], 16))
        elif f[0] == "hook":
            info["hooks"].append((int(f[1], 16), bytes.fromhex(f[2])))
        elif f[0] == "export":
            k, v = f[1].split("=")
            info["exports"][k] = int(v, 16)
    return info


def read_ips(path):
    d, i, recs = path.read_bytes(), 5, []
    while d[i:i + 3] != b"EOF":
        off, n = int.from_bytes(d[i:i + 3], "big"), int.from_bytes(d[i + 3:i + 5], "big")
        recs.append((off, d[i + 5:i + 5 + n]))
        i += 5 + n
    return recs


def decode_script(code, start, tag, errors):
    """Every command reachable from start; returns (commands, messages, marts).

    Also fills decode_script.found: ops seen, Return count, and each command's values."""
    seen, todo, cmds, msgs, marts = set(), [start], 0, set(), []
    decode_script.found = {"ops": set(), "returns": 0, "ends": 0, "values": []}
    while todo:
        p = todo.pop()
        if p in seen:
            continue
        seen.add(p)
        while True:
            op = u16(code, p)
            if op not in CMDS:
                errors.append("%s: unknown command 0x%X at %d" % (tag, op, p))
                break
            name, fmt = CMDS[op]
            vals = struct.unpack_from("<" + fmt, code, p + 2) if fmt else ()
            size = 2 + struct.calcsize("<" + fmt)
            cmds += 1
            found = decode_script.found
            found["ops"].add(name)
            found["values"].append((name, vals))
            found["returns"] += name == "Return"
            found["ends"] += name == "End"
            if name == "Message":
                msgs.add(vals[0])
            elif name == "AddListMenuEntry":
                msgs.add(vals[0])
            elif name == "PokeMartSpecialties":
                marts.append(vals[0])
            if name in ("GoTo", "GoToIf"):
                todo.append(p + size + vals[-1])
            p += size
            if name in ("End", "GoTo", "Return"):
                break
    return cmds, msgs, marts


def check_picker(info, a9, orig, out, errors):
    """Type/species tables, and at every hook: the Call, the moved commands and the subroutine."""
    exp = info["exports"]
    reg_off, reg_ram = info["region"][0], info["region"][1]
    f = lambda ram: reg_off + ram - reg_ram
    tbl = load_tbl()
    texts, texts0 = narc(out.path("msgdata/pl_msg.narc")), narc(orig.path("msgdata/pl_msg.narc"))
    species_names = decode_texts(texts[SPECIES_NAMES_BANK], tbl)
    count = u16(a9, f(exp["Qol_PickerTypeCount"]))
    starts = [u16(a9, f(exp["Qol_PickerStarts"]) + 2 * t) for t in range(count + 1)]
    all_species = set()
    summary = []
    for t in range(count):
        typ = u16(a9, f(exp["Qol_PickerTypes"]) + 2 * t)
        lst = [u16(a9, f(exp["Qol_PickerSpecies"]) + 2 * i) for i in range(starts[t], starts[t + 1])]
        if typ >= len(TYPE_NAMES) or TYPE_NAMES[typ] == "???":
            errors.append("picker type entry %d has type ID %d" % (t, typ))
        if not lst or len(set(lst)) != len(lst) or lst != sorted(lst) or not all(1 <= s <= 493 for s in lst):
            errors.append("picker type %d: species list is empty, unsorted, repeats or out of range" % t)
        all_species |= set(lst)
        summary.append("%s %d" % (TYPE_NAMES[typ] if typ < len(TYPE_NAMES) else typ, len(lst)))
    if starts[0] != 0 or any(starts[i] > starts[i + 1] for i in range(count)):
        errors.append("picker list starts are not increasing from 0")
    print("picker: %d types (%s), %d entries, %d distinct species, e.g. %s" % (
        count, ", ".join(summary), starts[-1], len(all_species),
        ", ".join(species_names[s] for s in sorted(all_species)[:6])))

    scripts, scripts0 = narc(out.path("fielddata/script/scr_seq.narc")), narc(orig.path("fielddata/script/scr_seq.narc"))
    data = (PATCH_DIR / ("gen4_script_data_%s.txt" % GAME)).read_text()
    headers = int(re.search(r"^mapheaders (0x\w+)", data, re.M).group(1), 16)
    picks = list(re.finditer(r"^pick (\d+) (\d+) ([0-9a-f]+)\s+# (\w+)", data, re.M))
    if len(picks) != 9:
        errors.append("expected 9 picks in the map data, found %d" % len(picks))
    for m in picks:
        number, hid, moved, tag = int(m.group(1)), int(m.group(2)), bytes.fromhex(m.group(3)), m.group(4)
        h = headers + 24 * hid
        sid, tid = u16(a9, h + 4), u16(a9, h + 8)
        sf, sf0 = scripts[sid], scripts0[sid]
        at = sf0.find(moved)
        if at < 0 or sf0.find(moved, at + 1) >= 0:
            errors.append("%s: hook bytes not found exactly once in the original" % tag)
            continue
        # Same file up to the original length, apart from the hook site; the picker is appended.
        if len(sf) <= len(sf0) or sf[:at] != sf0[:at] or sf[at + len(moved):len(sf0)] != sf0[at + len(moved):]:
            errors.append("%s: script file changed outside the hook site" % tag)
            continue
        if u16(sf, at) != 0x1A or any(sf[at + 6:at + len(moved)]):
            errors.append("%s: hook site is not Call + Noops" % tag)
            continue
        sub = at + 6 + struct.unpack_from("<i", sf, at + 2)[0]
        if sub != len(sf0) or sf[sub:sub + len(moved)] != moved:
            errors.append("%s: Call does not reach the appended picker starting with the moved commands" % tag)
            continue
        cmds, msgs, _ = decode_script(sf, sub, tag, errors)
        found = decode_script.found
        gives = [v for n, v in found["values"] if n == "QolGiveMonOrPC"]
        if found["ends"] or not found["returns"]:
            errors.append("%s: picker must end in Return, never End" % tag)
        if len(set(v[1] for v in gives)) != 1:
            errors.append("%s: picker gives at more than one level" % tag)
            continue
        strings, strings0 = decode_texts(texts[tid], tbl), decode_texts(texts0[tid], tbl)
        if strings[:len(strings0)] != strings0:
            errors.append("%s: existing texts changed" % tag)
        if any(i >= len(strings) or i < len(strings0) for i in msgs) or max(msgs) > 0xFF:
            errors.append("%s: picker uses a text that is not one of the added ones (or above 255)" % tag)
        level = gives[0][1]
        if ("Lv. %d." % level) not in strings[min(msgs)]:
            errors.append("%s: intro text does not name level %d" % (tag, level))
        print("  pick %d %-32s script file %d: Call at %d -> %d, %d commands, Lv. %d, texts %d-%d of %d" % (
            number, tag, sid, at, sub, cmds, level, min(msgs), max(msgs), len(strings)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--original", required=True, type=pathlib.Path)
    ap.add_argument("--output", required=True, type=pathlib.Path)
    args = ap.parse_args()
    errors = []
    raw = args.original.read_bytes()
    if hashlib.sha1(raw).hexdigest() != SHA1:
        errors.append("original is not Platinum (U) Rev 1 as the decomp builds it")
    else:
        print("original matches the decomp build (Platinum U Rev 1)")
    orig, out = NDS(raw), NDS(args.output.read_bytes())
    a0, a9 = orig.arm9(), out.arm9()

    # ITCM extension
    ptr = a9.find(TCM_PREFIX) + len(TCM_PREFIX)
    dest = u32(a9, ptr) - ARM9_RAM
    itcm_src = u32(a9, ptr + 8) - ARM9_RAM
    itcm_size = u32(a9, dest + 4)
    ext_start, ext_size = itcm_src + 0x660, itcm_size - 0x660
    if u32(a9, ptr + 4) != len(a9) + ARM9_RAM:
        errors.append("ARM9 end pointer does not match the ARM9 size")
    if len(a9) - len(a0) != ext_size:
        errors.append("ARM9 grew by %d bytes but the ITCM extension is %d" % (len(a9) - len(a0), ext_size))
    # Everything after the extension moved intact, except the ITCM size it describes.
    moved = bytearray(a0[ext_start:])
    size_field = dest - ext_size + 4 - ext_start
    moved[size_field:size_field + 4] = struct.pack("<I", itcm_size)
    if a9[ext_start + ext_size:] != bytes(moved):
        errors.append("data after the ITCM extension was not moved intact")
    print("ITCM extension: %d bytes at ARM9 0x%X" % (ext_size, ext_start))

    applied = {}
    for ips in sorted(PATCH_DIR.glob("*_%s.ips" % GAME)):
        info = read_patch_txt(ips.stem)
        recs = read_ips(ips)
        region = info["region"]
        code_ok = a9[region[0]:region[0] + region[2]] == recs[0][1][:region[2]] if len(a9) >= region[0] + region[2] else False
        hooks_ok = all(a9[o:o + len(d)] == d for o, d in recs[1:])
        if not hooks_ok:
            print("  %-30s not applied" % ips.name)
            continue
        if info["ext"][0] != ext_start or ext_size < info["ext"][1]:
            errors.append("%s: extension mismatch" % ips.name)
        for o, want in info["hooks"]:
            if a0[o:o + len(want)] != want:
                errors.append("%s: original bytes at 0x%X differ from the patch's expectation" % (ips.name, o))
        applied[ips.stem] = info
        print("  %-30s hooks applied, code region %s" % (ips.name, "matches the build except the data the randomizer fills"
                                                          if not code_ok else "identical to the build"))

    name = "catalog_clerk_" + GAME
    if name in applied:
        info = applied[name]
        exp = info["exports"]
        reg_off, reg_ram = info["region"][0], info["region"][1]
        f = lambda ram: reg_off + ram - reg_ram
        count = u16(a9, f(exp["Qol_CatalogCount"]))
        sizes = []
        for s in range(count):
            lst = u32(a9, f(exp["Qol_CatalogLists"]) + 4 * s)
            q, items = f(lst), []
            while u16(a9, q) != 0xFFFF:
                items.append(u16(a9, q))
                q += 2
            sizes.append(len(items))
            if len(set(items)) != len(items):
                errors.append("catalog section %d lists an item twice" % s)
        print("catalog: %d sections, sizes %s" % (count, sizes))

        tbl = load_tbl()
        scripts = narc(out.path("fielddata/script/scr_seq.narc"))
        scripts0 = narc(orig.path("fielddata/script/scr_seq.narc"))
        texts = narc(out.path("msgdata/pl_msg.narc"))
        texts0 = narc(orig.path("msgdata/pl_msg.narc"))
        events = narc(out.path("fielddata/eventdata/zone_event.narc"))
        data = (PATCH_DIR / ("gen4_script_data_%s.txt" % GAME)).read_text()
        headers = int(re.search(r"^mapheaders (0x\w+)", data, re.M).group(1), 16)
        for m in re.finditer(r"^mart (\d+) (\d+) (\d+) (\d+) (\d+)\s+# (\w+)", data, re.M):
            hid, nx, nz, name_ = int(m.group(1)), int(m.group(4)), int(m.group(5)), m.group(6)
            h = headers + 24 * hid
            sid, tid, eid = u16(a9, h + 4), u16(a9, h + 8), u16(a9, h + 16)
            ev = events[eid]
            objs = 4 + 20 * u32(ev, 0)
            n = u32(ev, objs)
            clerk = [objs + 4 + 32 * i for i in range(n) if (u16(ev, objs + 28 + 32 * i), u16(ev, objs + 30 + 32 * i)) == (nx, nz)]
            if len(clerk) != 1:
                errors.append("%s: no single object at (%d, %d)" % (name_, nx, nz))
                continue
            script_id = u16(ev, clerk[0] + 10)
            sf = scripts[sid]
            starts, p = [], 0
            while u16(sf, p) != 0xFD13:
                starts.append(struct.unpack_from("<i", sf, p)[0] + p + 4)
                p += 4
            old_count = 0
            while u16(scripts0[sid], 4 * old_count) != 0xFD13:
                old_count += 1
            if script_id != old_count + 1 or script_id != len(starts):
                errors.append("%s: clerk script is %d, expected new script %d" % (name_, script_id, old_count + 1))
                continue
            cmds, msgs, marts = decode_script(sf, starts[script_id - 1], name_, errors)
            strings, strings0 = decode_texts(texts[tid], tbl), decode_texts(texts0[tid], tbl)
            if strings[:len(strings0)] != strings0:
                errors.append("%s: existing texts changed" % name_)
            if any(i >= len(strings) for i in msgs) or any(i < len(strings0) for i in msgs):
                errors.append("%s: script uses a text that is not one of the added ones" % name_)
            want = sorted(set(range(0x3F00, 0x3F00 + count)) | {0x3FFF})
            if sorted(set(marts)) != want:
                errors.append("%s: mart IDs %s, expected %s" % (name_, sorted(set(marts)), want))
            print("  %-22s object at (%d,%d) script %d: %d commands, texts %s" % (
                name_, nx, nz, script_id, cmds, [strings[i] for i in sorted(msgs)]))

    name = "bonus_picker_" + GAME
    if name in applied:
        check_picker(applied[name], a9, orig, out, errors)

    print("ALL CHECKS PASSED" if not errors else "\n".join("FAIL: " + e for e in errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
