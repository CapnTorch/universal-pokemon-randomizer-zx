package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen3Script.java - a small assembler for Gen 3 event scripts.          --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.io.ByteArrayOutputStream;
import java.util.*;

/**
 * Builds a block of Gen 3 script commands and data with named labels. Pointers
 * to labels are filled in by {@link #build(int)} once the block's ROM offset is
 * known. Opcodes are the same in Emerald and FireRed/LeafGreen (checked against
 * both decomps' script_cmd_table.inc).
 */
public class Gen3Script {

    public static final int VAR_0x8004 = 0x8004;
    public static final int VAR_0x8005 = 0x8005;
    public static final int VAR_0x8007 = 0x8007;
    public static final int VAR_0x800B = 0x800B;
    public static final int VAR_RESULT = 0x800D;

    public static final int COND_EQ = 1;
    public static final int COND_NE = 5;

    public static final int MSGBOX_DEFAULT = 4;
    public static final int MSGBOX_YESNO = 5;

    /** givemon results in VAR_RESULT. */
    public static final int MON_GIVEN_TO_PC = 1;
    public static final int MON_CANT_GIVE = 2;

    private static final int GBA_ROM = 0x08000000;

    private final ByteArrayOutputStream out = new ByteArrayOutputStream();
    private final Map<String, Integer> labels = new HashMap<>();
    private final Map<Integer, String> fixups = new LinkedHashMap<>();

    // ---- layout ----

    public Gen3Script label(String name) {
        if (labels.put(name, out.size()) != null) {
            throw new IllegalArgumentException("duplicate label " + name);
        }
        return this;
    }

    public boolean hasLabel(String name) {
        return labels.containsKey(name);
    }

    public Gen3Script align(int n) {
        while (out.size() % n != 0) {
            out.write(0);
        }
        return this;
    }

    public Gen3Script bytes(byte... data) {
        out.write(data, 0, data.length);
        return this;
    }

    public Gen3Script u8(int v) {
        out.write(v & 0xFF);
        return this;
    }

    public Gen3Script u16(int v) {
        out.write(v & 0xFF);
        out.write((v >> 8) & 0xFF);
        return this;
    }

    public Gen3Script u32(int v) {
        u16(v);
        return u16(v >>> 16);
    }

    /** A GBA pointer to a label in this block. */
    public Gen3Script ptr(String label) {
        fixups.put(out.size(), label);
        return u32(0);
    }

    /** A GBA pointer to a ROM offset outside this block. */
    public Gen3Script ptrAbs(int romOffset) {
        return u32(romOffset + GBA_ROM);
    }

    /** Text already encoded, followed by the 0xFF terminator. */
    public Gen3Script text(String label, byte[] encoded) {
        label(label);
        bytes(encoded);
        return u8(0xFF);
    }

    // ---- commands ----

    public Gen3Script end() { return u8(0x02); }

    public Gen3Script ret() { return u8(0x03); }

    public Gen3Script call(String label) { return u8(0x04).ptr(label); }

    public Gen3Script gotoLabel(String label) { return u8(0x05).ptr(label); }

    public Gen3Script gotoAbs(int romOffset) { return u8(0x05).ptrAbs(romOffset); }

    public Gen3Script gotoIf(int condition, String label) { return u8(0x06).u8(condition).ptr(label); }

    public Gen3Script setvar(int var, int value) { return u8(0x16).u16(var).u16(value); }

    public Gen3Script copyvar(int dest, int src) { return u8(0x19).u16(dest).u16(src); }

    public Gen3Script compare(int var, int value) { return u8(0x21).u16(var).u16(value); }

    /** goto label if var == value */
    public Gen3Script gotoIfEq(int var, int value, String label) { return compare(var, value).gotoIf(COND_EQ, label); }

    public Gen3Script gotoIfNe(int var, int value, String label) { return compare(var, value).gotoIf(COND_NE, label); }

    public Gen3Script callnative(int thumbAddress) { return u8(0x23).u32(thumbAddress); }

    public Gen3Script waitstate() { return u8(0x27); }

    public Gen3Script message(String textLabel) { return u8(0x67).ptr(textLabel); }

    public Gen3Script waitmessage() { return u8(0x66); }

    public Gen3Script closemessage() { return u8(0x68); }

    public Gen3Script lock() { return u8(0x6A); }

    public Gen3Script faceplayer() { return u8(0x5A); }

    public Gen3Script release() { return u8(0x6C); }

    /** loadword 0, text ; callstd type */
    public Gen3Script msgbox(String textLabel, int type) { return u8(0x0F).u8(0).ptr(textLabel).u8(0x09).u8(type); }

    /** bufferspeciesname STR_VAR_(index+1), var */
    public Gen3Script bufferSpeciesName(int stringVarIndex, int speciesVar) {
        return u8(0x7D).u8(stringVarIndex).u16(speciesVar);
    }

    /** givemon speciesVar, level, ITEM_NONE (sets VAR_RESULT: party / PC / no room) */
    public Gen3Script givemon(int speciesVar, int level) {
        return u8(0x79).u16(speciesVar).u8(level).u16(0).u32(0).u32(0).u8(0);
    }

    public Gen3Script pokemart(String itemListLabel) { return u8(0x86).ptr(itemListLabel); }

    /** setvar 0x8004/0x8005 to a list's address, then show it with the QoL list menu. */
    public Gen3Script showList(String listLabel, int showListAddress) {
        return showListPointerOnly(listLabel).showListAgain(showListAddress);
    }

    /** setvar 0x8004/0x8005 to a list's address (the QoL list menu's argument). */
    public Gen3Script showListPointerOnly(String listLabel) {
        fixups.put(out.size() + 3, listLabel + "#lo");
        setvar(VAR_0x8004, 0);
        fixups.put(out.size() + 3, listLabel + "#hi");
        return setvar(VAR_0x8005, 0);
    }

    /** Show the list whose address is already in 0x8004/0x8005; VAR_RESULT gets the chosen id. */
    public Gen3Script showListAgain(int showListAddress) {
        return callnative(showListAddress).waitstate();
    }

    // ---- output ----

    public int size() {
        return out.size();
    }

    public int offsetOf(String label) {
        Integer off = labels.get(label);
        if (off == null) {
            throw new IllegalArgumentException("unknown label " + label);
        }
        return off;
    }

    /** @param romOffset where the block will be written (a ROM offset, not a GBA address) */
    public byte[] build(int romOffset) {
        byte[] data = out.toByteArray();
        for (Map.Entry<Integer, String> f : fixups.entrySet()) {
            String name = f.getValue();
            int pos = f.getKey();
            if (name.endsWith("#lo") || name.endsWith("#hi")) {
                int address = romOffset + offsetOf(name.substring(0, name.length() - 3)) + GBA_ROM;
                int half = name.endsWith("#lo") ? address & 0xFFFF : address >>> 16;
                data[pos] = (byte) half;
                data[pos + 1] = (byte) (half >> 8);
            } else {
                int address = romOffset + offsetOf(name) + GBA_ROM;
                for (int i = 0; i < 4; i++) {
                    data[pos + i] = (byte) (address >>> (8 * i));
                }
            }
        }
        return data;
    }
}
