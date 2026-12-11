package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  Gen3QolScripts.java - scripts for the Gen 3 bonus picker and the      --*/
/*--  catalog clerk.                                                        --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import java.util.List;
import java.util.function.Function;

/**
 * Builds the event scripts and menu data for the bonus Pokemon picker and the
 * $1 catalog clerk. Menus use the QoL list menu (asm/qol/gen3, feature
 * script_list_menu), whose list format is:
 *
 * <pre>
 *   struct QolList     { const QolListItem *items; u16 count; u16 unused; }
 *   struct QolListItem { const u8 *label; u16 id; u16 unused; }
 * </pre>
 *
 * Text is passed through the handler's encoder: "\\xFE" is a new line, "\\xFB"
 * a new box, "\\v01" the player's name and "\\v02" STR_VAR_1.
 */
public final class Gen3QolScripts {

    /** Value of VAR_0x800B while the catalog mart is open (see the catalog_prices patch). */
    public static final int CATALOG_MAGIC = 0xCA7A;
    public static final int LIST_CANCEL = 0xFFFF;
    public static final int PICK_COUNT = 9;

    private Gen3QolScripts() {
    }

    public static class PickerType {
        public final String label;
        public final List<Integer> species; // internal species IDs

        public PickerType(String label, List<Integer> species) {
            this.label = label;
            this.species = species;
        }
    }

    /** Where a pick's script returns to: a script offset to continue at, or a spliced 5-byte command. */
    public static class PickExit {
        final int continueAt;
        final byte[] replayed;

        private PickExit(int continueAt, byte[] replayed) {
            this.continueAt = continueAt;
            this.replayed = replayed;
        }

        public static PickExit continueAt(int romOffset) {
            return new PickExit(romOffset, null);
        }

        public static PickExit replay(byte[] command) {
            return new PickExit(-1, command.clone());
        }
    }

    public static String pickLabel(int pick) {
        return "pick" + pick;
    }

    /**
     * @param speciesNames ROM offset of the species name table (11 bytes per name)
     * @param levels       level of each pick, index 0 = starter pick
     * @param exits        one per pick; null for a pick that isn't hooked
     */
    public static Gen3Script buildPicker(List<PickerType> types, int speciesNames, int nameLength, int[] levels,
                                         PickExit[] exits, int showList, Function<String, byte[]> encode) {
        Gen3Script s = new Gen3Script();
        final int species = Gen3Script.VAR_0x8007;

        // ---- one entry per pick ----
        for (int pick = 0; pick < PICK_COUNT; pick++) {
            if (exits[pick] == null) {
                continue;
            }
            String skip = "pick" + pick + "_done";
            s.label(pickLabel(pick));
            s.msgbox("text_intro" + pick, Gen3Script.MSGBOX_DEFAULT);
            s.call("choose");
            s.gotoIfEq(species, 0, skip);
            s.givemon(species, levels[pick]);
            s.call("report");
            s.label(skip);
            if (exits[pick].replayed != null) {
                s.bytes(exits[pick].replayed);
                s.ret();
            } else {
                s.gotoAbs(exits[pick].continueAt);
            }
        }

        // ---- choose: VAR_0x8007 = species, or 0 if the player skips ----
        s.label("choose");
        s.message("text_which_type").waitmessage();
        s.showList("list_types", showList);
        s.gotoIfEq(Gen3Script.VAR_RESULT, LIST_CANCEL, "ask_skip");
        for (int t = 0; t < types.size(); t++) {
            s.gotoIfEq(Gen3Script.VAR_RESULT, t, "type" + t);
        }
        s.gotoLabel("choose");
        for (int t = 0; t < types.size(); t++) {
            s.label("type" + t);
            s.showListPointerOnly("list_type" + t);
            s.gotoLabel("choose_species");
        }
        s.label("choose_species");
        s.message("text_which_mon").waitmessage();
        s.showListAgain(showList);
        s.gotoIfEq(Gen3Script.VAR_RESULT, LIST_CANCEL, "choose");
        s.copyvar(species, Gen3Script.VAR_RESULT);
        s.bufferSpeciesName(0, species);
        s.msgbox("text_confirm", Gen3Script.MSGBOX_YESNO);
        s.gotoIfNe(Gen3Script.VAR_RESULT, 1, "choose_species");
        s.ret();
        s.label("ask_skip");
        s.msgbox("text_skip", Gen3Script.MSGBOX_YESNO);
        s.gotoIfNe(Gen3Script.VAR_RESULT, 1, "choose");
        s.setvar(species, 0);
        s.ret();

        // ---- report the givemon result ----
        s.label("report");
        s.bufferSpeciesName(0, species);
        s.gotoIfEq(Gen3Script.VAR_RESULT, Gen3Script.MON_GIVEN_TO_PC, "report_pc");
        s.gotoIfEq(Gen3Script.VAR_RESULT, Gen3Script.MON_CANT_GIVE, "report_full");
        s.msgbox("text_received", Gen3Script.MSGBOX_DEFAULT);
        s.ret();
        s.label("report_pc");
        s.msgbox("text_sent_to_pc", Gen3Script.MSGBOX_DEFAULT);
        s.ret();
        s.label("report_full");
        s.msgbox("text_no_room", Gen3Script.MSGBOX_DEFAULT);
        s.ret();

        // ---- text ----
        for (int pick = 0; pick < PICK_COUNT; pick++) {
            if (exits[pick] != null) {
                String intro = pick == 0 ? "You may also choose a bonus\\xFEPOKéMON to start with!"
                        : "As a reward, you may choose\\xFEa bonus POKéMON!";
                s.text("text_intro" + pick, encode.apply(intro + "\\xFBIt will join you at Lv. " + levels[pick] + "."));
            }
        }
        s.text("text_which_type", encode.apply("Which type of POKéMON?"));
        s.text("text_which_mon", encode.apply("Which POKéMON would you like?"));
        s.text("text_confirm", encode.apply("Take \\v02?"));
        s.text("text_skip", encode.apply("Skip the bonus POKéMON?"));
        s.text("text_received", encode.apply("\\v01 received \\v02!"));
        s.text("text_sent_to_pc", encode.apply("\\v01 received \\v02!\\xFB\\v02 was sent to the PC."));
        s.text("text_no_room", encode.apply("There’s no room for more POKéMON,\\xFEso \\v02 couldn’t be received."));
        for (int t = 0; t < types.size(); t++) {
            s.text("label_type" + t, encode.apply(types.get(t).label));
        }

        // ---- lists ----
        s.align(4);
        s.label("list_types").ptr("items_types").u16(types.size()).u16(0);
        s.label("items_types");
        for (int t = 0; t < types.size(); t++) {
            s.ptr("label_type" + t).u16(t).u16(0);
        }
        for (int t = 0; t < types.size(); t++) {
            List<Integer> list = types.get(t).species;
            s.label("list_type" + t).ptr("items_type" + t).u16(list.size()).u16(0);
            s.label("items_type" + t);
            for (int sp : list) {
                s.ptrAbs(speciesNames + sp * nameLength).u16(sp).u16(0);
            }
        }
        return s;
    }

    public static class CatalogSection {
        public final String label;
        public final List<Integer> items;

        public CatalogSection(String label, List<Integer> items) {
            this.label = label;
            this.items = items;
        }
    }

    /** The catalog clerk's script starts at label "clerk". */
    public static Gen3Script buildCatalog(List<CatalogSection> sections, int showList, Function<String, byte[]> encode) {
        Gen3Script s = new Gen3Script();
        s.label("clerk");
        s.lock().faceplayer();
        s.message("text_welcome").waitmessage();
        s.label("menu");
        s.showList("list_sections", showList);
        s.gotoIfEq(Gen3Script.VAR_RESULT, LIST_CANCEL, "bye");
        for (int i = 0; i < sections.size(); i++) {
            s.gotoIfEq(Gen3Script.VAR_RESULT, i, "section" + i);
        }
        s.gotoLabel("bye");
        for (int i = 0; i < sections.size(); i++) {
            s.label("section" + i);
            s.message("text_serve").waitmessage();
            s.setvar(Gen3Script.VAR_0x800B, CATALOG_MAGIC);
            s.pokemart("mart" + i);
            s.setvar(Gen3Script.VAR_0x800B, 0);
            s.message("text_more").waitmessage();
            s.gotoLabel("menu");
        }
        s.label("bye");
        s.msgbox("text_bye", Gen3Script.MSGBOX_DEFAULT);
        s.release().end();

        s.text("text_welcome", encode.apply("Welcome to the CATALOG counter!\\xFEEverything here is just $1."));
        s.text("text_serve", encode.apply("Please take your time."));
        s.text("text_more", encode.apply("Would you like to see another\\xFEsection?"));
        s.text("text_bye", encode.apply("Please come again!"));
        for (int i = 0; i < sections.size(); i++) {
            s.text("label_section" + i, encode.apply(sections.get(i).label));
        }
        s.align(4);
        s.label("list_sections").ptr("items_sections").u16(sections.size()).u16(0);
        s.label("items_sections");
        for (int i = 0; i < sections.size(); i++) {
            s.ptr("label_section" + i).u16(i).u16(0);
        }
        for (int i = 0; i < sections.size(); i++) {
            s.label("mart" + i);
            for (int item : sections.get(i).items) {
                s.u16(item);
            }
            s.u16(0);
        }
        return s;
    }
}
