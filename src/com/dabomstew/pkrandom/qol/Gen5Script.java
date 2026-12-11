package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen5Script.java - small assembler for Black/White field scripts.      --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.io.ByteArrayOutputStream;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Builds Black/White field script code with named labels. Jumps are relative
 * (target minus the end of the 4-byte operand), as in Gen 4.
 *
 * Black/White has no decomp with command names. The opcodes and argument sizes
 * here come from BeaterScript's BW.yml and were checked by decoding the White (U)
 * scripts that use them the same way (the Pokemon Center mart clerks, the
 * shared mart script 10110, the gym leaders, the starter and fossil gifts) and,
 * for the commands the picker relies on, by disassembling their handlers; see
 * asm/qol/gen5/NOTES.md.
 */
public class Gen5Script {

    public static final int NOP = 0x00;
    public static final int END = 0x02;
    public static final int CALL = 0x04;               // "CallRoutine", s32 relative
    public static final int RETURN = 0x05;             // "EndRoutine"
    public static final int COMPARE_VAR_TO_VALUE = 0x19;
    public static final int JUMP = 0x1E;
    public static final int JUMP_IF = 0x1F;
    public static final int ADD_VAR = 0x26;            // var += var or value
    public static final int SET_VAR = 0x28;
    public static final int COPY_VAR = 0x29;           // dst = src (both vars)
    public static final int LOCK_ALL = 0x2E;
    public static final int UNLOCK_ALL = 0x2F;
    public static final int RELEASE_EVENT = 0x30;      // "ExecuteSpecialEvent"; vanilla runs it before UnlockAll
    public static final int WAIT_BUTTON = 0x32;
    public static final int MESSAGE = 0x3D;            // "NonNPCMessage"
    public static final int CLOSE_MESSAGE = 0x3E;
    public static final int YES_NO = 0x47;             // stores 0 for Yes
    public static final int BUFFER_PLAYER_NAME = 0x4C; // "OTNameToStrbuf" buffer
    public static final int BUFFER_TYPE_NAME = 0x56;   // buffer, type (var or value): text bank 199
    public static final int BUFFER_SPECIES_NAME = 0x57; // buffer, species (var or value): species names
    public static final int FACE_PLAYER = 0x74;
    public static final int PLAY_SE = 0xA6;
    public static final int PLAY_FANFARE = 0xA9;
    public static final int WAIT_FANFARE = 0xAA;
    public static final int MENU_ENTRY = 0xAF;         // "SetWindowText"
    public static final int MENU_SHOW = 0xB0;          // "PauseAndClose"
    public static final int MENU = 0xB2;
    public static final int GIVE_POKEMON = 0x10C;      // resultVar, species, form, level; result 0 = party full
    public static final int GIVE_POKEMON_TO_PC = 0x122; // same arguments; result 0 = boxes full
    public static final int MART = 0x149;

    public static final int COND_EQ = 1;
    public static final int COND_NE = 5;
    public static final int YES = 0;
    /** What a menu stores when the player presses B. */
    public static final int MENU_CANCEL = 0xFFFE;
    /** The sound the Pokemon Center clerks play when spoken to. */
    public static final int SE_TALK = 0x547;
    /** First argument of the message command in every vanilla use: the script's own text bank. */
    static final int MESSAGE_BANK = 0x400;

    private final ByteArrayOutputStream out = new ByteArrayOutputStream();
    private final Map<String, Integer> labels = new HashMap<>();
    private final Map<Integer, String> fixups = new LinkedHashMap<>();

    public Gen5Script label(String name) {
        if (labels.put(name, out.size()) != null) {
            throw new IllegalArgumentException("duplicate label " + name);
        }
        return this;
    }

    public Gen5Script u8(int v) {
        out.write(v);
        return this;
    }

    public Gen5Script u16(int v) {
        out.write(v);
        out.write(v >> 8);
        return this;
    }

    private Gen5Script op(int opcode) {
        return u16(opcode);
    }

    private Gen5Script rel(String label) {
        fixups.put(out.size(), label);
        for (int i = 0; i < 4; i++) {
            out.write(0);
        }
        return this;
    }

    public Gen5Script end() { return op(END); }

    public Gen5Script jump(String label) { return op(JUMP).rel(label); }

    public Gen5Script jumpIfEq(int var, int value, String label) {
        return op(COMPARE_VAR_TO_VALUE).u16(var).u16(value).op(JUMP_IF).u8(COND_EQ).rel(label);
    }

    public Gen5Script jumpIfNe(int var, int value, String label) {
        return op(COMPARE_VAR_TO_VALUE).u16(var).u16(value).op(JUMP_IF).u8(COND_NE).rel(label);
    }

    /** Copies bytes as they are (commands moved from a hooked script). */
    public Gen5Script raw(byte[] code) {
        out.write(code, 0, code.length);
        return this;
    }

    public Gen5Script ret() { return op(RETURN); }

    public Gen5Script setVar(int var, int value) { return op(SET_VAR).u16(var).u16(value); }

    public Gen5Script copyVar(int dst, int src) { return op(COPY_VAR).u16(dst).u16(src); }

    public Gen5Script addVar(int var, int valueOrVar) { return op(ADD_VAR).u16(var).u16(valueOrVar); }

    public Gen5Script yesNo(int resultVar) { return op(YES_NO).u16(resultVar); }

    public Gen5Script bufferPlayerName(int buffer) { return op(BUFFER_PLAYER_NAME).u8(buffer); }

    public Gen5Script bufferTypeName(int buffer, int typeOrVar) { return op(BUFFER_TYPE_NAME).u8(buffer).u16(typeOrVar); }

    public Gen5Script bufferSpeciesName(int buffer, int speciesOrVar) {
        return op(BUFFER_SPECIES_NAME).u8(buffer).u16(speciesOrVar);
    }

    public Gen5Script playFanfare(int id) { return op(PLAY_FANFARE).u16(id); }

    public Gen5Script waitFanfare() { return op(WAIT_FANFARE); }

    public Gen5Script givePokemon(int resultVar, int speciesOrVar, int level) {
        return op(GIVE_POKEMON).u16(resultVar).u16(speciesOrVar).u16(0).u16(level);
    }

    public Gen5Script givePokemonToPc(int resultVar, int speciesOrVar, int level) {
        return op(GIVE_POKEMON_TO_PC).u16(resultVar).u16(speciesOrVar).u16(0).u16(level);
    }

    /** The picker's engine command (asm/qol/gen5/src/bonus_picker.s): list, index (vars or values), result var. */
    public Gen5Script pickerQuery(int opcode, int list, int index, int resultVar) {
        return op(opcode).u16(list).u16(index).u16(resultVar);
    }

    public Gen5Script lockAll() { return op(LOCK_ALL); }

    public Gen5Script unlockAll() { return op(UNLOCK_ALL); }

    public Gen5Script releaseEvent() { return op(RELEASE_EVENT); }

    public Gen5Script waitButton() { return op(WAIT_BUTTON); }

    public Gen5Script message(int textId) { return op(MESSAGE).u16(MESSAGE_BANK).u16(textId).u16(0).u16(0); }

    public Gen5Script closeMessage() { return op(CLOSE_MESSAGE); }

    public Gen5Script facePlayer() { return op(FACE_PLAYER); }

    public Gen5Script playSe(int se) { return op(PLAY_SE).u16(se); }

    /** Opens a menu; the chosen entry's value goes to resultVar. Arguments as the vanilla mart menu. */
    public Gen5Script menu(int resultVar) { return op(MENU).u8(0x1F).u8(1).u16(0).u8(1).u16(resultVar); }

    public Gen5Script menuEntry(int textId, int value) { return op(MENU_ENTRY).u16(textId).u16(0xFFFF).u16(value); }

    public Gen5Script menuShow() { return op(MENU_SHOW); }

    /** Opens the mart with list index kind + 6 (see asm/qol/gen5/src/catalog_clerk.s). */
    public Gen5Script mart(int kind, int resultVar) { return op(MART).u16(kind).u16(resultVar); }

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

    /** The code with every jump resolved. It can be placed at any offset. */
    public byte[] build() {
        byte[] data = out.toByteArray();
        for (Map.Entry<Integer, String> f : fixups.entrySet()) {
            int pos = f.getKey();
            ScriptFile.writeS32(data, pos, ScriptFile.relativeOperand(pos, offsetOf(f.getValue())));
        }
        return data;
    }
}
