package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  QolPatch.java - applies the quality-of-life IPS patches safely.       --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import com.dabomstew.pkrandom.FileFunctions;
import com.dabomstew.pkrandom.exceptions.RandomizationException;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/**
 * The Gen 3 QoL patches (built by asm/qol/gen3/build_gen3.py) put their code in
 * a reserved region starting at {@link #GEN3_REGION_START}, and replace the
 * first bytes of a few game functions with jumps into it.
 *
 * Before patching, this checks that every byte the patch puts in the reserved
 * region is currently free (0xFF). If something else already uses that space
 * (a ROM hack, or a patch from another tool), randomization stops with a clear
 * message instead of corrupting the ROM.
 */
public final class QolPatch {

    /** ROM offset of the reserved region (GBA address 0x08F00000). */
    public static final int GEN3_REGION_START = 0xF00000;

    private QolPatch() {
    }

    public static class Record {
        public final int offset;
        public final int length;

        Record(int offset, int length) {
            this.offset = offset;
            this.length = length;
        }
    }

    public static void applyGen3(byte[] rom, String patchName) throws IOException {
        byte[] ips = FileFunctions.getPatchBytes(patchName);
        String problem = checkFreeSpace(rom, parseRecords(ips), GEN3_REGION_START);
        if (problem != null) {
            throw new RandomizationException("Cannot apply " + patchName + ": " + problem
                    + " This ROM may already be modified. Try an unmodified ROM.");
        }
        FileFunctions.applyPatch(rom, patchName);
    }

    /** A Gen 4 patch as described by its .txt file (see asm/qol/gen4/build_gen4.py). */
    public static class Gen4Patch {
        public int extensionStart = -1, extensionSize = -1;
        public int regionOffset = -1, regionRam = -1, regionSize = -1;
        public final List<Integer> hookOffsets = new ArrayList<>();
        public final List<byte[]> hookExpected = new ArrayList<>();
        public final java.util.Map<String, Integer> exports = new java.util.HashMap<>();
        /** Gen 5: changes to overlays (Gen 4 patches have none). */
        public final List<OverlayPatch> overlayPatches = new ArrayList<>();

        /** ARM9 file offset of a RAM address inside this patch's region. */
        public int fileOffset(int ram) {
            if (ram < regionRam || ram >= regionRam + regionSize) {
                throw new IllegalArgumentException(String.format("0x%08X is outside the patch region", ram));
            }
            return regionOffset + (ram - regionRam);
        }

        public int export(String name) {
            Integer v = exports.get(name);
            if (v == null) {
                throw new RandomizationException("QoL patch does not export " + name);
            }
            return v;
        }
    }

    /** Gen 5: bytes of an overlay that a patch replaces (offset into the decompressed overlay). */
    public static class OverlayPatch {
        public final int overlay, offset;
        public final byte[] expected, replacement;

        public OverlayPatch(int overlay, int offset, byte[] expected, byte[] replacement) {
            if (expected.length != replacement.length) {
                throw new IllegalArgumentException("Overlay patch changes the length of the code");
            }
            this.overlay = overlay;
            this.offset = offset;
            this.expected = expected;
            this.replacement = replacement;
        }
    }

    /**
     * Gen 5: checks that every overlay patch of p finds the bytes it was built for, then
     * applies them. overlays gives the (decompressed) overlay by number. Returns the changed
     * overlays by number, for the caller to write back. Nothing is changed if any check fails.
     */
    public static java.util.Map<Integer, byte[]> applyOverlayPatches(Gen4Patch p, String patchName,
                                           java.util.function.IntFunction<byte[]> overlays) {
        java.util.Map<Integer, byte[]> data = new java.util.HashMap<>();
        for (OverlayPatch op : p.overlayPatches) {
            byte[] ovl = data.computeIfAbsent(op.overlay, overlays::apply);
            boolean ok = op.offset >= 0 && op.offset + op.expected.length <= ovl.length;
            for (int i = 0; ok && i < op.expected.length; i++) {
                ok = ovl[op.offset + i] == op.expected[i];
            }
            if (!ok) {
                throw new RandomizationException(String.format("Cannot apply %s: the code at overlay %d, "
                        + "offset 0x%X is not what the patch expects. This ROM may already be modified. "
                        + "Try an unmodified ROM.", patchName, op.overlay, op.offset));
            }
        }
        for (OverlayPatch op : p.overlayPatches) {
            System.arraycopy(op.replacement, 0, data.get(op.overlay), op.offset, op.replacement.length);
        }
        return data;
    }

    public static Gen4Patch readGen4(String patchName) throws IOException {
        Gen4Patch p = new Gen4Patch();
        for (String line : FileFunctions.getPatchText(patchName + ".txt").split("\\R")) {
            int hash = line.indexOf('#');
            String[] f = (hash >= 0 ? line.substring(0, hash) : line).trim().split("\\s+");
            if (f[0].equals("extension")) {
                p.extensionStart = Integer.decode(f[1]);
                p.extensionSize = Integer.decode(f[2]);
            } else if (f[0].equals("region")) {
                p.regionOffset = Integer.decode(f[1]);
                p.regionRam = (int) Long.decode(f[2]).longValue();
                p.regionSize = Integer.decode(f[3]);
            } else if (f[0].equals("hook")) {
                p.hookOffsets.add(Integer.decode(f[1]));
                p.hookExpected.add(hexBytes(f[2]));
            } else if (f[0].equals("ovlpatch")) {
                p.overlayPatches.add(new OverlayPatch(Integer.parseInt(f[1]), Integer.decode(f[2]),
                        hexBytes(f[3]), hexBytes(f[4])));
            } else if (f[0].equals("export")) {
                String[] kv = f[1].split("=");
                p.exports.put(kv[0], (int) Long.decode(kv[1]).longValue());
            }
        }
        if (p.extensionStart < 0 || p.regionOffset < 0) {
            throw new IOException(patchName + ".txt has no extension or region line");
        }
        return p;
    }

    /**
     * Applies a Gen 4 QoL patch to the ARM9, whose ITCM extension must already have
     * {@link Gen4Patch#extensionSize} bytes starting at extensionStart. Checks first that
     * the extension is where the patch was built for, that the patch's region is still
     * empty (zero), and that every hook replaces exactly the bytes it was built for.
     */
    public static Gen4Patch applyGen4(byte[] arm9, String patchName, int extensionStart, int extensionSize)
            throws IOException {
        Gen4Patch p = readGen4(patchName);
        String problem = null;
        if (extensionStart != p.extensionStart) {
            problem = String.format("its code space starts at 0x%X in this ROM, not 0x%X.", extensionStart, p.extensionStart);
        } else if (extensionSize < p.extensionSize) {
            problem = String.format("its code space is 0x%X bytes, it needs 0x%X.", extensionSize, p.extensionSize);
        } else {
            for (int i = p.regionOffset; i < p.regionOffset + p.regionSize && problem == null; i++) {
                if (arm9[i] != 0) {
                    problem = String.format("ARM9 space at 0x%X is already in use.", i);
                }
            }
            for (int h = 0; h < p.hookOffsets.size() && problem == null; h++) {
                int off = p.hookOffsets.get(h);
                byte[] want = p.hookExpected.get(h);
                for (int i = 0; i < want.length; i++) {
                    if (arm9[off + i] != want[i]) {
                        problem = String.format("the code at ARM9 0x%X is not what the patch expects.", off);
                        break;
                    }
                }
            }
        }
        if (problem != null) {
            throw new RandomizationException("Cannot apply " + patchName + ": " + problem
                    + " This ROM may already be modified. Try an unmodified ROM.");
        }
        FileFunctions.applyPatch(arm9, patchName);
        return p;
    }

    public static byte[] hexBytes(String hex) {
        byte[] b = new byte[hex.length() / 2];
        for (int i = 0; i < b.length; i++) {
            b[i] = (byte) Integer.parseInt(hex.substring(2 * i, 2 * i + 2), 16);
        }
        return b;
    }

    /** @return null if all records at or above regionStart write only over 0xFF bytes. */
    static String checkFreeSpace(byte[] rom, List<Record> records, int regionStart) {
        for (Record r : records) {
            if (r.offset < regionStart) {
                continue; // function hook outside the reserved region
            }
            if (r.offset + r.length > rom.length) {
                return String.format("the patch needs ROM space up to 0x%X, but the ROM is only 0x%X bytes.",
                        r.offset + r.length, rom.length);
            }
            for (int i = r.offset; i < r.offset + r.length; i++) {
                if (rom[i] != (byte) 0xFF) {
                    return String.format("ROM space at 0x%X is already in use.", i);
                }
            }
        }
        return null;
    }

    static List<Record> parseRecords(byte[] ips) throws IOException {
        if (ips.length < 8 || ips[0] != 'P' || ips[1] != 'A' || ips[2] != 'T' || ips[3] != 'C' || ips[4] != 'H') {
            throw new IOException("not a valid IPS file");
        }
        List<Record> records = new ArrayList<>();
        int pos = 5;
        while (pos + 3 <= ips.length) {
            if (ips[pos] == 'E' && ips[pos + 1] == 'O' && ips[pos + 2] == 'F' && pos + 3 == ips.length) {
                return records;
            }
            int offset = ((ips[pos] & 0xFF) << 16) | ((ips[pos + 1] & 0xFF) << 8) | (ips[pos + 2] & 0xFF);
            int size = ((ips[pos + 3] & 0xFF) << 8) | (ips[pos + 4] & 0xFF);
            pos += 5;
            if (size == 0) { // RLE record: u16 count, u8 value
                size = ((ips[pos] & 0xFF) << 8) | (ips[pos + 1] & 0xFF);
                pos += 3;
            } else {
                pos += size;
            }
            records.add(new Record(offset, size));
        }
        throw new IOException("IPS file has no EOF marker");
    }
}
