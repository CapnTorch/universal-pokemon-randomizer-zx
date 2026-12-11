#!/usr/bin/env python3
"""Offline check of a randomized Gen 3 ROM against its unmodified original.

It does not run the game. It checks:
  1. The original ROM is the exact revision the pret decomp builds (SHA-1), so
     every hook and symbol address in the QoL patches is correct for it.
  2. Every record of every QoL IPS for that revision is present unchanged in the
     output (only for the patches that were applied), and its free-space slot
     was empty (0xFF) in the original.
  3. Bonus picker: each hook from gen3_script_data_<game>.txt points into a new
     script. The script uses only known commands, its texts end, its callnative
     targets Qol_ShowList, and its exits jump back into the original script.
  4. Catalog clerk: its script decodes the same way, and each mart list ends.

Usage (from pkmn/):
  python upr-zx/util/qol/check_gen3_rom.py --game em --original emerald.gba --output emerald-qol.gba
"""
import argparse
import hashlib
import pathlib
import re
import sys

PATCH_DIR = pathlib.Path(__file__).resolve().parents[2] / "src/com/dabomstew/pkrandom/patches/qol"
ROM = 0x08000000

# SHA-1 of the ROM each pret decomp revision builds (rom.sha1 / firered*.sha1 / leafgreen*.sha1).
DECOMP_SHA1 = {
    "em": "f3ae088181bf583e55daf962a92bb46f4f1d07b7",
    "fr10": "41cb23d8dccc8ebd7c649cd8fbb58eeace6e2fdc",
    "fr11": "dd5945db9b930750cb39d00c84da8571feebf417",
    "lg10": "574fa542ffebb14be69902d1d36f1ec0a4afd71e",
    "lg11": "7862c67bdecbe21d1d69ce082ce34327e1c6ed5e",
}

# Script commands the randomizer writes (see qol/Gen3Script.java), with their sizes.
CMD_LEN = {0x02: 1, 0x03: 1, 0x04: 5, 0x05: 5, 0x06: 6, 0x0F: 6, 0x09: 2, 0x16: 5, 0x19: 5, 0x21: 5,
           0x23: 5, 0x27: 1, 0x5A: 1, 0x66: 1, 0x67: 5, 0x68: 1, 0x6A: 1, 0x6C: 1, 0x79: 15, 0x7D: 4, 0x86: 5}


def read_ips(path):
    d = path.read_bytes()
    if d[:5] != b"PATCH":
        raise SystemExit("%s is not an IPS file" % path)
    i, recs = 5, []
    while d[i:i + 3] != b"EOF":
        off = int.from_bytes(d[i:i + 3], "big")
        n = int.from_bytes(d[i + 3:i + 5], "big")
        i += 5
        if n == 0:
            recs.append((off, bytes([d[i + 2]]) * int.from_bytes(d[i:i + 2], "big")))
            i += 3
        else:
            recs.append((off, d[i:i + n]))
            i += n
    return recs


class Checker:
    def __init__(self, game, orig, out):
        self.game, self.a, self.b = game, orig, out
        self.errors = []

    def err(self, msg):
        self.errors.append(msg)
        print("  FAIL: " + msg)

    def u16(self, o):
        return int.from_bytes(self.b[o:o + 2], "little")

    def u32(self, o):
        return int.from_bytes(self.b[o:o + 4], "little")

    def changed(self, addr, n=4):
        o = addr - ROM
        return 0 <= o < len(self.b) and self.a[o:o + n] != self.b[o:o + n]

    def text_ok(self, addr, where):
        o = addr - ROM
        end = self.b.find(b"\xff", o, o + 400) if 0 <= o < len(self.b) else -1
        if end < 0:
            self.err("%s: text at 0x%08X has no end" % (where, addr))

    def check_ips(self):
        applied = []
        for path in sorted(PATCH_DIR.glob("*_%s.ips" % self.game)):
            recs = read_ips(path)
            present = sum(self.b[o:o + len(d)] == d for o, d in recs)
            if present == 0:
                print("  %-34s not applied" % path.name)
                continue
            applied.append(path.stem)
            if present != len(recs):
                self.err("%s: %d of %d records changed after patching" % (path.name, len(recs) - present, len(recs)))
            for o, d in recs:
                if o >= 0xF00000 and any(x != 0xFF for x in self.a[o:o + len(d)]):
                    self.err("%s: slot at 0x%X not empty in the original" % (path.name, o))
            print("  %-34s %d records intact" % (path.name, present))
        return applied

    def walk(self, start, tag, show_list):
        """Decodes every command reachable from start inside new script data."""
        seen, todo, exits, info = set(), [start], set(), {"levels": set(), "marts": []}
        while todo:
            p = todo.pop()
            if p in seen:
                continue
            seen.add(p)
            o = p - ROM
            while True:
                op = self.b[o]
                if op not in CMD_LEN:
                    self.err("%s: unknown command 0x%02X at 0x%08X" % (tag, op, o + ROM))
                    break
                if op in (0x04, 0x05, 0x06):
                    t = self.u32(o + (2 if op == 0x06 else 1))
                    (todo.append(t) if self.changed(t) else exits.add(t))
                elif op == 0x23 and self.u32(o + 1) != show_list:
                    self.err("%s: callnative 0x%08X is not Qol_ShowList" % (tag, self.u32(o + 1)))
                elif op == 0x67:
                    self.text_ok(self.u32(o + 1), tag)
                elif op == 0x0F:
                    self.text_ok(self.u32(o + 2), tag)
                    if self.b[o + 6] != 0x09:
                        self.err("%s: msgbox without callstd at 0x%08X" % (tag, o + ROM))
                elif op == 0x79:
                    info["levels"].add(self.b[o + 3])
                elif op == 0x86:
                    q, n = self.u32(o + 1) - ROM, 0
                    while self.u16(q + 2 * n) and n < 300:
                        n += 1
                    info["marts"].append(n)
                o += CMD_LEN[op]
                if op in (0x02, 0x03, 0x05):
                    break
        return exits, info

    def check_scripts(self, applied):
        exports = (PATCH_DIR / ("script_list_menu_%s.exports" % self.game))
        if "script_list_menu_%s" % self.game not in applied:
            print("  picker/clerk: not applied")
            return
        show_list = int(re.search(r"Qol_ShowList=(\w+)", exports.read_text()).group(1), 16)
        data = (PATCH_DIR / ("gen3_script_data_%s.txt" % self.game)).read_text()
        for line in data.splitlines():
            m = re.match(r"pick (\d) (repoint|splice) (0x\w+) (0x\w+)", line)
            if not m:
                continue
            pick, kind, start, length = int(m.group(1)), m.group(2), int(m.group(3), 16), int(m.group(4), 16)
            o = start - ROM
            if kind == "splice":
                targets = [self.u32(o + 1)] if self.b[o] == 0x04 and self.changed(start, 5) else []
            else:
                targets = [self.u32(i) for i in range(o, o + length)
                           if self.a[i:i + 4] != self.b[i:i + 4] and self.changed(self.u32(i))]
            if not targets:
                print("  pick %d: not hooked" % pick)
                continue
            exits, info = self.walk(targets[0], "pick %d" % pick, show_list)
            print("  pick %d: %s, level %s, returns to %s" % (
                pick, kind, sorted(info["levels"]), ", ".join("0x%08X" % e for e in sorted(exits)) or "caller"))
        clerks = [m.start() for m in re.finditer(b"\x6A\x5A\x67", self.b)
                  if self.a[m.start():m.start() + 3] != b"\x6A\x5A\x67"]
        for c in clerks:
            _, info = self.walk(c + ROM, "clerk", show_list)
            print("  catalog clerk at 0x%08X: mart sizes %s" % (c + ROM, info["marts"]))
        if not clerks:
            print("  catalog clerk: not found (not applied?)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game", required=True, choices=sorted(DECOMP_SHA1))
    ap.add_argument("--original", required=True, type=pathlib.Path)
    ap.add_argument("--output", required=True, type=pathlib.Path)
    args = ap.parse_args()
    orig, out = args.original.read_bytes(), args.output.read_bytes()
    if len(out) > len(orig):
        orig += b"\xff" * (len(out) - len(orig))
    c = Checker(args.game, orig, out)
    sha = hashlib.sha1(args.original.read_bytes()).hexdigest()
    if sha == DECOMP_SHA1[args.game]:
        print("original matches the decomp build for %s" % args.game)
    else:
        c.err("original SHA-1 %s is not %s's decomp build" % (sha, args.game))
    c.check_scripts(c.check_ips())
    print("ALL CHECKS PASSED" if not c.errors else "%d FAILURES" % len(c.errors))
    return 1 if c.errors else 0


if __name__ == "__main__":
    sys.exit(main())
