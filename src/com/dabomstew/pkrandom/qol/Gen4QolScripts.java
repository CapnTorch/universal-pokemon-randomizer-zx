package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen4QolScripts.java - scripts for the Gen 4 catalog clerk.            --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.util.ArrayList;
import java.util.List;

/**
 * The Platinum catalog clerk's script and texts. The engine side is
 * asm/qol/gen4/src/catalog_clerk.c: "PokeMartSpecialties CATALOG_BASE + i" opens
 * section i at a price of 1, and "PokeMartSpecialties CATALOG_CLOSE" ends the
 * $1 prices again.
 *
 * Texts use the randomizer's Gen 4 text escapes: "\\n" is a new line, and the
 * yen sign is the game's money symbol.
 */
public final class Gen4QolScripts {

    public static final int CATALOG_BASE = 0x3F00;
    public static final int CATALOG_CLOSE = 0x3FFF;
    public static final int CATALOG_MAX_SECTIONS = 8;

    private Gen4QolScripts() {
    }

    /** A script plus the texts it needs appended to the map's text bank, in order. */
    public static class ScriptWithTexts {
        public final byte[] code;
        public final List<String> texts;

        ScriptWithTexts(byte[] code, List<String> texts) {
            this.code = code;
            this.texts = texts;
        }
    }

    /**
     * @param sectionLabels names of the catalog sections, in list order
     * @param firstMessageId ID the first added text will get in the map's text bank
     */
    public static ScriptWithTexts buildCatalogClerk(List<String> sectionLabels, int firstMessageId) {
        if (sectionLabels.isEmpty() || sectionLabels.size() > CATALOG_MAX_SECTIONS) {
            throw new IllegalArgumentException("catalog needs 1 to " + CATALOG_MAX_SECTIONS + " sections");
        }
        List<String> texts = new ArrayList<>();
        int welcome = firstMessageId + add(texts, "This is the catalog counter!\\nEverything here is just ¥1.");
        int more = firstMessageId + add(texts, "Would you like to see another\\nsection?");
        int bye = firstMessageId + add(texts, "Please come again!");
        int firstLabel = firstMessageId + texts.size();
        texts.addAll(sectionLabels);

        Gen4Script s = new Gen4Script();
        s.playSe(Gen4Script.SE_CONFIRM).lockAll().facePlayer();
        s.message(welcome);
        s.label("menu");
        s.initLocalTextListMenu(1, 1, 0, Gen4Script.VAR_RESULT, true);
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.addListMenuEntry(firstLabel + i, i);
        }
        s.showListMenu();
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.gotoIfEq(Gen4Script.VAR_RESULT, i, "section" + i);
        }
        s.gotoLabel("bye");
        for (int i = 0; i < sectionLabels.size(); i++) {
            s.label("section" + i);
            s.closeMessageWithoutErasing();
            s.pokeMartSpecialties(CATALOG_BASE + i);
            s.pokeMartSpecialties(CATALOG_CLOSE); // back to normal prices
            s.message(more);
            s.gotoLabel("menu");
        }
        s.label("bye");
        s.message(bye).waitButton().closeMessage();
        s.releaseAll().end();
        return new ScriptWithTexts(s.build(), texts);
    }

    // ---- Bonus Pokemon picker ----

    /** PickerQuery list number for the type menu (see bonus_picker.c). */
    public static final int PICKER_TYPES = 0xFF;
    public static final int PICKER_END = 0xFFFF;
    /** Species per list page; the menu holds 28 entries, one is "More...". */
    public static final int PICKER_PAGE = 26;
    /** List entry for "More...": next page, or back to the first page from the last one. */
    static final int PICKER_MORE = 0xFD;
    /** SEQ_FANFA4, the "received a Pokemon" jingle (checked by build_gen4.py). */
    public static final int SEQ_FANFA4 = 1158;

    // Scratch vars (temporary vars the hooked scripts don't use after the hook).
    static final int VAR_TYPE = 0x8008;    // chosen type menu entry
    static final int VAR_START = 0x8009;   // first species index of the page
    static final int VAR_I = 0x800A;       // loop counter; later the chosen species
    static final int VAR_TMP = 0x800B;

    private static final String SLOT0 = "\\v0101\\z0000\\z0000";
    private static final String SPECIES = "\\v0101\\z0001\\z0000";
    private static final String PLAYER = "\\v0103\\z0000\\z0000";

    /**
     * The picker as a subroutine for one hook: the commands the hook replaced,
     * then the menus, then Return. The hook site gets a Call to it.
     *
     * @param movedCommands the hooked script's commands that the Call overwrites
     * @param pick 0 for the starter pick, 1..8 after that badge
     */
    public static ScriptWithTexts buildPicker(byte[] movedCommands, int pick, int level, int firstMessageId) {
        List<String> texts = new ArrayList<>();
        String intro = pick == 0 ? "You may also choose a bonus\\nPokémon to start with!"
                : "As a reward, you may choose\\na bonus Pokémon!";
        int tIntro = firstMessageId + add(texts, intro + "\\pIt will join you at Lv. " + level + ".\\p");
        int tType = firstMessageId + add(texts, "Which type of Pokémon?");
        int tMon = firstMessageId + add(texts, "Which Pokémon would you like?");
        int tEntry = firstMessageId + add(texts, SLOT0);
        int tMore = firstMessageId + add(texts, "More...");
        int tConfirm = firstMessageId + add(texts, "Take " + SPECIES + "?");
        int tSkip = firstMessageId + add(texts, "Skip the bonus Pokémon?");
        int tReceived = firstMessageId + add(texts, PLAYER + " received\\n" + SPECIES + "!\\p");
        int tPc = firstMessageId + add(texts, SPECIES + " was sent to the PC.\\p");
        int tNoRoom = firstMessageId + add(texts, "There’s no room for more Pokémon,\\nso "
                + SPECIES + " couldn’t be received.\\p");

        final int r = Gen4Script.VAR_RESULT;
        Gen4Script s = new Gen4Script();
        s.raw(movedCommands);
        s.message(tIntro);

        // Type menu, filled from the patch's type table.
        s.label("types");
        s.message(tType);
        s.initLocalTextListMenu(1, 1, 0, r, true);
        s.setVar(VAR_I, 0);
        s.label("types_loop");
        s.pickerQuery(PICKER_TYPES, VAR_I, VAR_TMP);
        s.gotoIfEq(VAR_TMP, PICKER_END, "types_show");
        s.bufferTypeName(0, VAR_TMP);
        s.addListMenuEntry(tEntry, VAR_I);
        s.addVar(VAR_I, 1);
        s.gotoLabel("types_loop");
        s.label("types_show");
        s.showListMenu();
        s.gotoIfEq(r, Gen4Script.MENU_CANCEL, "ask_skip");
        s.setVarFromVar(VAR_TYPE, r);
        s.setVar(VAR_START, 0);

        // Species menu: one page of the chosen type.
        s.label("mons");
        s.message(tMon);
        s.initLocalTextListMenu(1, 1, 0, r, true);
        s.setVar(VAR_I, 0);
        s.label("mons_loop");
        s.gotoIfEq(VAR_I, PICKER_PAGE, "mons_more");
        s.setVarFromVar(VAR_TMP, VAR_START).addVar(VAR_TMP, VAR_I);
        s.pickerQuery(VAR_TYPE, VAR_TMP, VAR_TMP);
        s.gotoIfEq(VAR_TMP, PICKER_END, "mons_last_page");
        s.bufferSpeciesNameFromVar(0, VAR_TMP);
        s.addListMenuEntry(tEntry, VAR_I);
        s.addVar(VAR_I, 1);
        s.gotoLabel("mons_loop");
        s.label("mons_more"); // a full page: offer the next one if there is one
        s.setVarFromVar(VAR_TMP, VAR_START).addVar(VAR_TMP, PICKER_PAGE);
        s.pickerQuery(VAR_TYPE, VAR_TMP, VAR_TMP);
        s.gotoIfNe(VAR_TMP, PICKER_END, "mons_add_more");
        s.label("mons_last_page"); // the list ended: wrap around if it had more than one page
        s.gotoIfEq(VAR_START, 0, "mons_show");
        s.label("mons_add_more");
        s.addListMenuEntry(tMore, PICKER_MORE);
        s.label("mons_show");
        s.showListMenu();
        s.gotoIfEq(r, Gen4Script.MENU_CANCEL, "types");
        s.gotoIfEq(r, PICKER_MORE, "next_page");
        s.setVarFromVar(VAR_TMP, VAR_START).addVar(VAR_TMP, r);
        s.pickerQuery(VAR_TYPE, VAR_TMP, VAR_I);
        s.bufferSpeciesNameFromVar(1, VAR_I);
        s.message(tConfirm);
        s.showYesNoMenu(r);
        s.gotoIfNe(r, Gen4Script.MENU_YES, "mons");

        // Give it: party, else PC.
        s.giveMonOrPC(VAR_I, level, r);
        s.gotoIfEq(r, 2, "no_room");
        s.bufferPlayerName(0);
        s.playFanfare(SEQ_FANFA4);
        s.message(tReceived);
        s.waitFanfare();
        s.gotoIfNe(r, 1, "done");
        s.message(tPc);
        s.gotoLabel("done");

        s.label("next_page");
        s.addVar(VAR_START, PICKER_PAGE);
        s.setVarFromVar(VAR_TMP, VAR_START);
        s.pickerQuery(VAR_TYPE, VAR_TMP, VAR_TMP);
        s.gotoIfNe(VAR_TMP, PICKER_END, "mons");
        s.setVar(VAR_START, 0);
        s.gotoLabel("mons");

        s.label("no_room");
        s.message(tNoRoom);
        s.gotoLabel("done");

        s.label("ask_skip");
        s.message(tSkip);
        s.showYesNoMenu(r);
        s.gotoIfNe(r, Gen4Script.MENU_YES, "types");

        s.label("done");
        s.closeMessage();
        s.ret();
        return new ScriptWithTexts(s.build(), texts);
    }

    /**
     * What goes over the hooked commands: "Call target", then Noops to fill the
     * replaced length exactly, so the script continues with the next command.
     *
     * @param at absolute offset of the hooked commands in the script file
     * @param target absolute offset of the picker subroutine in the same file
     */
    public static byte[] buildHookCall(int at, int target, int replacedLength) {
        if (replacedLength < 6 || replacedLength % 2 != 0) {
            throw new IllegalArgumentException("a hook must replace an even number of bytes, at least 6");
        }
        byte[] out = new byte[replacedLength]; // zero-filled: 0x0000 is Noop
        ScriptFile.writeU16(out, 0, Gen4Script.CALL);
        ScriptFile.writeS32(out, 2, ScriptFile.relativeOperand(at + 2, target));
        return out;
    }

    private static int add(List<String> texts, String text) {
        texts.add(text);
        return texts.size() - 1;
    }
}
