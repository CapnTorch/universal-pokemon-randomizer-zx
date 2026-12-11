package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen5QolScripts.java - QoL scripts for Black/White.                    --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.util.ArrayList;
import java.util.List;

/**
 * Scripts for the Gen 5 QoL features.
 *
 * Catalog clerk: the mart opens list index kind + 6. The randomizer points the
 * mart at copies of the game's 26 lists with the catalog sections added after
 * them, so section i is shop kind CATALOG_FIRST_KIND + i (asm/qol/gen5/src/catalog_clerk.s).
 *
 * Bonus picker: a subroutine appended to the hooked map's script file, as in
 * Platinum (Gen4QolScripts.buildPicker). The lists come from the PickerQuery
 * command (asm/qol/gen5/src/bonus_picker.s); the gift is the game's own
 * GivePokemon, or its "give to PC" command when the party is full.
 */
public final class Gen5QolScripts {

    /** The game has 26 lists; regular kinds 0-19 use lists 6-25. */
    public static final int VANILLA_LISTS = 26;
    public static final int CATALOG_FIRST_KIND = VANILLA_LISTS - 6;
    /** Sections the patch has room for (MAX_SECTIONS in catalog_clerk.s). */
    public static final int CATALOG_MAX_SECTIONS = 6;

    /** Work vars; the shared mart script uses the same ones and clears them. */
    static final int VAR_CHOICE = 0x8020;
    static final int VAR_RESULT = 0x8021;
    static final int MENU_QUIT = 0xFF;

    private static final String NEWLINE = "\\xFFFE";
    /** Wait for a button, then clear the box (the vanilla texts' page break). */
    private static final String PAGE = "\\xF000\\xBE01\\x0000";
    private static final String PLAYER_0 = "\\xF000\\x0100\\x0001\\x0000";
    private static final String TYPE_0 = "\\xF000\\x0103\\x0001\\x0000";
    private static final String SPECIES_0 = "\\xF000\\x0101\\x0001\\x0000";
    private static final String SPECIES_1 = "\\xF000\\x0101\\x0001\\x0001";

    // ---- Bonus Pokemon picker ----

    /** PickerQuery list number for the type menu (see bonus_picker.s). */
    public static final int PICKER_TYPES = 0xFF;
    public static final int PICKER_END = 0xFFFF;
    /** Species per menu page; a menu holds 32 entries and shows 6 at a time, scrolling. */
    public static final int PICKER_PAGE = 26;
    /** Menu value of "More...": next page, or back to the first page from the last one. */
    static final int PICKER_MORE = 0xFD;
    /** The "received a Pokemon" fanfare the starter and fossil gift scripts play. */
    public static final int SEQ_RECEIVE_POKEMON = 0x518;

    // Scratch vars: temporary vars none of the hooked script files use (checked by check_gen5_rom.py).
    static final int VAR_PICK_TYPE = 0x802A;   // chosen type menu entry
    static final int VAR_PICK_START = 0x802B;  // first species index of the page
    static final int VAR_PICK_I = 0x802C;      // loop counter; later the chosen species
    static final int VAR_PICK_TMP = 0x802D;
    static final int VAR_PICK_RESULT = 0x802E; // menu and gift results

    private Gen5QolScripts() {
    }

    /**
     * @param sectionLabels names of the catalog sections, in list order
     * @param firstMessageId ID the first added text will get in the zone's text bank
     */
    public static Gen4QolScripts.ScriptWithTexts buildCatalogClerk(List<String> sectionLabels, int firstMessageId) {
        if (sectionLabels.isEmpty() || sectionLabels.size() > CATALOG_MAX_SECTIONS) {
            throw new IllegalArgumentException("catalog needs 1 to " + CATALOG_MAX_SECTIONS + " sections");
        }
        List<String> texts = new ArrayList<>();
        int welcome = firstMessageId + add(texts, "This is the catalog counter!" + NEWLINE
                + "Everything here costs just 1.");
        int more = firstMessageId + add(texts, "Would you like to see another" + NEWLINE + "section?");
        int bye = firstMessageId + add(texts, "Please come again!");
        int quit = firstMessageId + add(texts, "No thanks!");
        int firstLabel = firstMessageId + texts.size();
        texts.addAll(sectionLabels);

        Gen5Script s = new Gen5Script();
        s.lockAll().playSe(Gen5Script.SE_TALK).facePlayer();
        s.message(welcome);
        s.label("menu");
        s.menu(VAR_CHOICE);
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.menuEntry(firstLabel + i, i);
        }
        s.menuEntry(quit, MENU_QUIT);
        s.menuShow();
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.jumpIfEq(VAR_CHOICE, i, "section" + i);
        }
        s.jump("bye"); // No thanks, or B
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.label("section" + i);
            s.closeMessage();
            s.mart(CATALOG_FIRST_KIND + i, VAR_RESULT);
            s.message(more);
            s.jump("menu");
        }
        s.label("bye");
        s.message(bye).waitButton().closeMessage();
        s.setVar(VAR_CHOICE, 0).setVar(VAR_RESULT, 0);
        s.releaseEvent().unlockAll().end();
        return new Gen4QolScripts.ScriptWithTexts(s.build(), texts);
    }

    /**
     * The picker as a subroutine for one hook: the commands the hook replaced,
     * then the menus, then Return. The hook site gets a Call to it.
     *
     * @param movedCommands the hooked script's commands that the Call overwrites
     * @param pick 0 for the starter pick, 1..8 after that badge
     * @param queryOpcode the opcode the patch gave PickerQuery
     */
    public static Gen4QolScripts.ScriptWithTexts buildPicker(byte[] movedCommands, int pick, int level,
                                                             int firstMessageId, int queryOpcode) {
        List<String> texts = new ArrayList<>();
        String intro = pick == 0 ? "You may also choose a bonus" + NEWLINE + "Pok\u00e9mon to start with!"
                : "As a reward, you may choose" + NEWLINE + "a bonus Pok\u00e9mon!";
        int tIntro = firstMessageId + add(texts, intro + PAGE + "It will join you at Lv. " + level + ".");
        int tType = firstMessageId + add(texts, "Which type of Pok\u00e9mon?");
        int tMon = firstMessageId + add(texts, "Which Pok\u00e9mon would you like?");
        int tTypeEntry = firstMessageId + add(texts, TYPE_0);
        int tMonEntry = firstMessageId + add(texts, SPECIES_0);
        int tMore = firstMessageId + add(texts, "More...");
        int tConfirm = firstMessageId + add(texts, "Take " + SPECIES_1 + "?");
        int tSkip = firstMessageId + add(texts, "Skip the bonus Pok\u00e9mon?");
        int tReceived = firstMessageId + add(texts, PLAYER_0 + " received" + NEWLINE + SPECIES_1 + "!");
        int tPc = firstMessageId + add(texts, SPECIES_1 + " was sent to the PC.");
        int tNoRoom = firstMessageId + add(texts, "There's no room for more Pok\u00e9mon," + NEWLINE
                + "so " + SPECIES_1 + " couldn't be received.");

        final int r = VAR_PICK_RESULT;
        Gen5Script s = new Gen5Script();
        s.raw(movedCommands);
        s.message(tIntro).waitButton();

        // Type menu, filled from the patch's type table.
        s.label("types");
        s.message(tType);
        s.menu(r);
        s.setVar(VAR_PICK_I, 0);
        s.label("types_loop");
        s.pickerQuery(queryOpcode, PICKER_TYPES, VAR_PICK_I, VAR_PICK_TMP);
        s.jumpIfEq(VAR_PICK_TMP, PICKER_END, "types_show");
        s.bufferTypeName(0, VAR_PICK_TMP);
        s.menuEntry(tTypeEntry, VAR_PICK_I);
        s.addVar(VAR_PICK_I, 1);
        s.jump("types_loop");
        s.label("types_show");
        s.menuShow();
        s.jumpIfEq(r, Gen5Script.MENU_CANCEL, "ask_skip");
        s.copyVar(VAR_PICK_TYPE, r);
        s.setVar(VAR_PICK_START, 0);

        // Species menu: one page of the chosen type.
        s.label("mons");
        s.message(tMon);
        s.menu(r);
        s.setVar(VAR_PICK_I, 0);
        s.label("mons_loop");
        s.jumpIfEq(VAR_PICK_I, PICKER_PAGE, "mons_more");
        s.copyVar(VAR_PICK_TMP, VAR_PICK_START).addVar(VAR_PICK_TMP, VAR_PICK_I);
        s.pickerQuery(queryOpcode, VAR_PICK_TYPE, VAR_PICK_TMP, VAR_PICK_TMP);
        s.jumpIfEq(VAR_PICK_TMP, PICKER_END, "mons_last_page");
        s.bufferSpeciesName(0, VAR_PICK_TMP);
        s.menuEntry(tMonEntry, VAR_PICK_I);
        s.addVar(VAR_PICK_I, 1);
        s.jump("mons_loop");
        s.label("mons_more"); // a full page: offer the next one if there is one
        s.copyVar(VAR_PICK_TMP, VAR_PICK_START).addVar(VAR_PICK_TMP, PICKER_PAGE);
        s.pickerQuery(queryOpcode, VAR_PICK_TYPE, VAR_PICK_TMP, VAR_PICK_TMP);
        s.jumpIfNe(VAR_PICK_TMP, PICKER_END, "mons_add_more");
        s.label("mons_last_page"); // the list ended: wrap around if it had more than one page
        s.jumpIfEq(VAR_PICK_START, 0, "mons_show");
        s.label("mons_add_more");
        s.menuEntry(tMore, PICKER_MORE);
        s.label("mons_show");
        s.menuShow();
        s.jumpIfEq(r, Gen5Script.MENU_CANCEL, "types");
        s.jumpIfEq(r, PICKER_MORE, "next_page");
        s.copyVar(VAR_PICK_TMP, VAR_PICK_START).addVar(VAR_PICK_TMP, r);
        s.pickerQuery(queryOpcode, VAR_PICK_TYPE, VAR_PICK_TMP, VAR_PICK_I);
        s.bufferSpeciesName(1, VAR_PICK_I);
        s.message(tConfirm);
        s.yesNo(r);
        s.jumpIfNe(r, Gen5Script.YES, "mons");

        // Give it: party, else PC. VAR_PICK_TMP remembers which.
        s.setVar(VAR_PICK_TMP, 0);
        s.givePokemon(r, VAR_PICK_I, level);
        s.jumpIfNe(r, 0, "received");
        s.setVar(VAR_PICK_TMP, 1);
        s.givePokemonToPc(r, VAR_PICK_I, level);
        s.jumpIfEq(r, 0, "no_room");
        s.label("received");
        s.bufferPlayerName(0);
        s.bufferSpeciesName(1, VAR_PICK_I);
        s.playFanfare(SEQ_RECEIVE_POKEMON);
        s.message(tReceived);
        s.waitFanfare();
        s.waitButton();
        s.jumpIfEq(VAR_PICK_TMP, 0, "done");
        s.message(tPc).waitButton();
        s.jump("done");

        s.label("next_page");
        s.addVar(VAR_PICK_START, PICKER_PAGE);
        s.copyVar(VAR_PICK_TMP, VAR_PICK_START);
        s.pickerQuery(queryOpcode, VAR_PICK_TYPE, VAR_PICK_TMP, VAR_PICK_TMP);
        s.jumpIfNe(VAR_PICK_TMP, PICKER_END, "mons");
        s.setVar(VAR_PICK_START, 0);
        s.jump("mons");

        s.label("no_room");
        s.message(tNoRoom).waitButton();
        s.jump("done");

        s.label("ask_skip");
        s.message(tSkip);
        s.yesNo(r);
        s.jumpIfNe(r, Gen5Script.YES, "types");

        s.label("done");
        s.closeMessage();
        s.ret();
        return new Gen4QolScripts.ScriptWithTexts(s.build(), texts);
    }

    /**
     * What goes over the hooked commands: "Call target", then Nops (0x0000, no
     * arguments) to fill the replaced length exactly, so the script continues
     * with the next command.
     *
     * @param at offset of the hooked commands in the script file
     * @param target offset of the picker subroutine in the same file
     */
    public static byte[] buildHookCall(int at, int target, int replacedLength) {
        if (replacedLength < 6 || replacedLength % 2 != 0) {
            throw new IllegalArgumentException("a hook must replace an even number of bytes, at least 6");
        }
        byte[] out = new byte[replacedLength]; // zero-filled: 0x0000 is Nop
        ScriptFile.writeU16(out, 0, Gen5Script.CALL);
        ScriptFile.writeS32(out, 2, ScriptFile.relativeOperand(at + 2, target));
        return out;
    }

    private static int add(List<String> texts, String text) {
        texts.add(text);
        return texts.size() - 1;
    }
}
