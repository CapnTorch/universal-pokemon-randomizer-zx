package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen4Script.java - small assembler for Gen 4 field scripts.            --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.io.ByteArrayOutputStream;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * Builds Platinum field script code with named labels. Jumps and calls are
 * relative (target minus the end of the 4-byte operand), so the code can be
 * placed anywhere in a script file. Opcode numbers are checked against the
 * pokeplatinum decomp's command table by asm/qol/gen4/build_gen4.py
 * (SCRIPT_OPCODES there must match the constants here).
 */
public class Gen4Script {

    public static final int NOOP = 0x00;
    /** Repointed by the bonus picker patch: GiveMonOrPC species, level, resultVar. */
    public static final int QOL_GIVE_MON_OR_PC = 0x04;
    /** Repointed by the bonus picker patch: PickerQuery list, index, resultVar. */
    public static final int QOL_PICKER_QUERY = 0x05;
    public static final int END = 0x02;
    public static final int COMPARE_VAR_TO_VALUE = 0x11;
    public static final int GOTO = 0x16;
    public static final int CALL = 0x1A;
    public static final int RETURN = 0x1B;
    public static final int GOTO_IF = 0x1C;
    public static final int ADD_VAR = 0x26;
    public static final int SET_VAR_FROM_VALUE = 0x28;
    public static final int SET_VAR_FROM_VAR = 0x29;
    public static final int MESSAGE = 0x2C;
    public static final int WAIT_BUTTON = 0x31;
    public static final int CLOSE_MESSAGE = 0x34;
    public static final int CLOSE_MESSAGE_WITHOUT_ERASING = 0x35;
    public static final int SHOW_YES_NO_MENU = 0x3E;
    public static final int INIT_LOCAL_TEXT_LIST_MENU = 0x45;
    public static final int ADD_LIST_MENU_ENTRY = 0x46;
    public static final int SHOW_LIST_MENU = 0x47;
    public static final int PLAY_SE = 0x49;
    public static final int PLAY_FANFARE = 0x4E;
    public static final int WAIT_FANFARE = 0x4F;
    public static final int LOCK_ALL = 0x60;
    public static final int RELEASE_ALL = 0x61;
    public static final int FACE_PLAYER = 0x68;
    public static final int BUFFER_PLAYER_NAME = 0xCD;
    public static final int BUFFER_SPECIES_NAME_FROM_VAR = 0xDA;
    public static final int POKE_MART_SPECIALTIES = 0x148;
    public static final int BUFFER_TYPE_NAME = 0x2FD;

    public static final int VAR_RESULT = 0x800C;
    /** ShowYesNoMenu result for "Yes". */
    public static final int MENU_YES = 0;
    public static final int COND_EQ = 1;
    public static final int COND_NE = 5;
    /** What a list menu stores when the player presses B. */
    public static final int MENU_CANCEL = 0xFFFE;
    public static final int SE_CONFIRM = 0x5DC;
    public static final int NO_ALT_TEXT = 0xFF;

    private final ByteArrayOutputStream out = new ByteArrayOutputStream();
    private final Map<String, Integer> labels = new HashMap<>();
    private final Map<Integer, String> fixups = new LinkedHashMap<>();

    public Gen4Script label(String name) {
        if (labels.put(name, out.size()) != null) {
            throw new IllegalArgumentException("duplicate label " + name);
        }
        return this;
    }

    public Gen4Script u8(int v) {
        out.write(v);
        return this;
    }

    public Gen4Script u16(int v) {
        out.write(v);
        out.write(v >> 8);
        return this;
    }

    private Gen4Script op(int opcode) {
        return u16(opcode);
    }

    private Gen4Script rel(String label) {
        fixups.put(out.size(), label);
        out.write(0);
        out.write(0);
        out.write(0);
        out.write(0);
        return this;
    }

    public Gen4Script end() { return op(END); }

    public Gen4Script ret() { return op(RETURN); }

    public Gen4Script gotoLabel(String label) { return op(GOTO).rel(label); }

    public Gen4Script call(String label) { return op(CALL).rel(label); }

    public Gen4Script compare(int var, int value) { return op(COMPARE_VAR_TO_VALUE).u16(var).u16(value); }

    public Gen4Script gotoIf(int condition, String label) { return op(GOTO_IF).u8(condition).rel(label); }

    public Gen4Script gotoIfEq(int var, int value, String label) { return compare(var, value).gotoIf(COND_EQ, label); }

    public Gen4Script gotoIfNe(int var, int value, String label) { return compare(var, value).gotoIf(COND_NE, label); }

    public Gen4Script setVar(int var, int value) { return op(SET_VAR_FROM_VALUE).u16(var).u16(value); }

    /** Message from the map's text bank (IDs up to 255). */
    public Gen4Script message(int messageId) {
        if (messageId < 0 || messageId > 0xFF) {
            throw new IllegalArgumentException("message ID " + messageId + " does not fit in a byte");
        }
        return op(MESSAGE).u8(messageId);
    }

    public Gen4Script waitButton() { return op(WAIT_BUTTON); }

    public Gen4Script closeMessage() { return op(CLOSE_MESSAGE); }

    public Gen4Script closeMessageWithoutErasing() { return op(CLOSE_MESSAGE_WITHOUT_ERASING); }

    /** List menu whose entries are messages of the map's text bank; the choice goes to var. */
    public Gen4Script initLocalTextListMenu(int x, int y, int cursor, int var, boolean canExitWithB) {
        return op(INIT_LOCAL_TEXT_LIST_MENU).u8(x).u8(y).u8(cursor).u8(canExitWithB ? 1 : 0).u16(var);
    }

    public Gen4Script addListMenuEntry(int messageId, int index) {
        return op(ADD_LIST_MENU_ENTRY).u16(messageId).u16(NO_ALT_TEXT).u16(index);
    }

    public Gen4Script showListMenu() { return op(SHOW_LIST_MENU); }

    public Gen4Script playSe(int se) { return op(PLAY_SE).u16(se); }

    public Gen4Script lockAll() { return op(LOCK_ALL); }

    public Gen4Script releaseAll() { return op(RELEASE_ALL); }

    public Gen4Script facePlayer() { return op(FACE_PLAYER); }

    public Gen4Script pokeMartSpecialties(int martId) { return op(POKE_MART_SPECIALTIES).u16(martId); }

    /** Raw bytes, for commands moved here from the script being hooked. */
    public Gen4Script raw(byte[] code) {
        out.write(code, 0, code.length);
        return this;
    }

    public Gen4Script noop() { return op(NOOP); }

    /** var += valueOrVar (a value below 0x4000, or a var). */
    public Gen4Script addVar(int var, int valueOrVar) { return op(ADD_VAR).u16(var).u16(valueOrVar); }

    public Gen4Script setVarFromVar(int var, int sourceVar) { return op(SET_VAR_FROM_VAR).u16(var).u16(sourceVar); }

    public Gen4Script showYesNoMenu(int var) { return op(SHOW_YES_NO_MENU).u16(var); }

    public Gen4Script playFanfare(int seq) { return op(PLAY_FANFARE).u16(seq); }

    public Gen4Script waitFanfare() { return op(WAIT_FANFARE); }

    public Gen4Script bufferPlayerName(int slot) { return op(BUFFER_PLAYER_NAME).u8(slot); }

    public Gen4Script bufferSpeciesNameFromVar(int slot, int speciesVar) {
        return op(BUFFER_SPECIES_NAME_FROM_VAR).u8(slot).u16(speciesVar).u16(0).u8(0);
    }

    public Gen4Script bufferTypeName(int slot, int typeVar) { return op(BUFFER_TYPE_NAME).u8(slot).u16(typeVar); }

    /** Needs the bonus picker patch. resultVar: 0 party, 1 PC, 2 no room. */
    public Gen4Script giveMonOrPC(int speciesVar, int level, int resultVar) {
        return op(QOL_GIVE_MON_OR_PC).u16(speciesVar).u16(level).u16(resultVar);
    }

    /** Needs the bonus picker patch. resultVar gets the entry, or 0xFFFF past the end. */
    public Gen4Script pickerQuery(int list, int index, int resultVar) {
        return op(QOL_PICKER_QUERY).u16(list).u16(index).u16(resultVar);
    }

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
