package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  ScriptFile.java - editable view of one Gen 4/5 script NARC file.      --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.io.ByteArrayOutputStream;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/**
 * Gen 4 and Gen 5 script files have the same layout:
 *
 * <pre>
 *   u32 rel[0], rel[1], ... rel[n-1]   (script k starts at 4k + 4 + rel[k])
 *   u16 0xFD13                         (end of header)
 *   body                               (script code and data)
 * </pre>
 *
 * Jumps and calls inside the body are relative, so they stay valid as long as
 * the body moves as one block. This class stores absolute script starts as
 * offsets into the body, which makes adding header entries safe.
 *
 * Two ways to add code:
 * <ul>
 *   <li>{@link #appendCode} adds bytes to the end of the body and leaves the header
 *       alone, so every existing absolute offset stays valid. Use this for code
 *       that is only reached through a jump or call patched into an existing script.</li>
 *   <li>{@link #addScript} also adds a header entry and returns the new 1-based
 *       script ID, for example for a new NPC's script. This moves the body by 4
 *       bytes, so absolute offsets saved elsewhere (ini ScriptEntry values) go stale.
 *       Only call it after all other edits to the file are done.</li>
 * </ul>
 */
public class ScriptFile {

    public static final int TERMINATOR = 0xFD13;

    /** Script starts, as offsets into {@link #body}. */
    private final List<Integer> scriptStarts = new ArrayList<>();
    private final ByteArrayOutputStream body = new ByteArrayOutputStream();

    public ScriptFile(byte[] data) {
        int pos = 0;
        List<Integer> absoluteStarts = new ArrayList<>();
        while (true) {
            if (pos + 2 > data.length) {
                throw new IllegalArgumentException("Script header has no 0xFD13 terminator");
            }
            if (readU16(data, pos) == TERMINATOR) {
                break;
            }
            absoluteStarts.add(readS32(data, pos) + pos + 4);
            pos += 4;
        }
        int bodyStart = pos + 2;
        for (int abs : absoluteStarts) {
            scriptStarts.add(abs - bodyStart);
        }
        body.write(data, bodyStart, data.length - bodyStart);
    }

    public int getScriptCount() {
        return scriptStarts.size();
    }

    /** Absolute offset in the serialized file where a script starts (1-based ID). */
    public int getScriptOffset(int scriptId) {
        return headerSize() + scriptStarts.get(scriptId - 1);
    }

    public List<Integer> getScriptOffsets() {
        List<Integer> result = new ArrayList<>();
        for (int i = 1; i <= scriptStarts.size(); i++) {
            result.add(getScriptOffset(i));
        }
        return Collections.unmodifiableList(result);
    }

    /**
     * Appends code with no header change. No padding is added: script operands
     * are read byte by byte, so code does not need to be aligned.
     *
     * @return the absolute offset in the serialized file where the code starts
     */
    public int appendCode(byte[] code) {
        int start = body.size();
        body.write(code, 0, code.length);
        return headerSize() + start;
    }

    /** Appends code as a new script with a header entry. @return its 1-based script ID */
    public int addScript(byte[] code) {
        int start = body.size();
        body.write(code, 0, code.length);
        scriptStarts.add(start);
        return scriptStarts.size();
    }

    /**
     * Overwrites bytes at an absolute offset in the serialized file. The
     * replacement must stay inside the body.
     */
    public void patch(int absoluteOffset, byte[] bytes) {
        int at = absoluteOffset - headerSize();
        byte[] b = body.toByteArray();
        if (at < 0 || at + bytes.length > b.length) {
            throw new IllegalArgumentException("Patch outside script body: " + absoluteOffset);
        }
        System.arraycopy(bytes, 0, b, at, bytes.length);
        body.reset();
        body.write(b, 0, b.length);
    }

    public byte[] toBytes() {
        int hs = headerSize();
        byte[] b = body.toByteArray();
        byte[] out = new byte[hs + b.length];
        for (int i = 0; i < scriptStarts.size(); i++) {
            int pos = i * 4;
            writeS32(out, pos, hs + scriptStarts.get(i) - (pos + 4));
        }
        writeU16(out, hs - 2, TERMINATOR);
        System.arraycopy(b, 0, out, hs, b.length);
        return out;
    }

    /**
     * The value for a relative jump or call operand: script commands measure the
     * target from the end of the 4-byte operand.
     */
    public static int relativeOperand(int operandOffset, int targetOffset) {
        return targetOffset - (operandOffset + 4);
    }

    private int headerSize() {
        return scriptStarts.size() * 4 + 2;
    }

    static int readU16(byte[] d, int o) {
        return (d[o] & 0xFF) | ((d[o + 1] & 0xFF) << 8);
    }

    static int readS32(byte[] d, int o) {
        return (d[o] & 0xFF) | ((d[o + 1] & 0xFF) << 8) | ((d[o + 2] & 0xFF) << 16) | ((d[o + 3] & 0xFF) << 24);
    }

    static void writeU16(byte[] d, int o, int v) {
        d[o] = (byte) v;
        d[o + 1] = (byte) (v >> 8);
    }

    static void writeS32(byte[] d, int o, int v) {
        d[o] = (byte) v;
        d[o + 1] = (byte) (v >> 8);
        d[o + 2] = (byte) (v >> 16);
        d[o + 3] = (byte) (v >> 24);
    }
}
