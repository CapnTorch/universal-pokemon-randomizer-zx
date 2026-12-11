package com.dabomstew.pkrandom.qol;

import com.dabomstew.pkrandom.constants.Moves;
import com.dabomstew.pkrandom.pokemon.*;
import com.dabomstew.pkrandom.newnds.NARCArchive;
import com.dabomstew.pkrandom.newnds.NDSRom;

import java.util.*;

/**
 * Dependency-free tests for the quality-of-life tweak helpers. The project has
 * no build file or test framework, so this is a plain main method.
 *
 * <pre>
 *   java ...QolSelfTest                          unit tests only
 *   java ...QolSelfTest ROM.nds NARC_PATH        also round-trips every script file
 *        (Platinum: fielddata/script/scr_seq.narc   Black/White: a/0/5/7)
 * </pre>
 */
public class QolSelfTest {

    private static int failures = 0;

    public static void main(String[] args) throws Exception {
        pickerListsBasicStagesByEachType();
        pickerLevelsUseFirstLeaderFight();
        paginateSplitsEvenly();
        catalogSellsOnlyTmsBerriesHeldAndStatItems();
        scriptFileRoundTripsAndAppends();
        splitCategoriesMatchGen4();
        gen3PatchesTargetReservedRegion();
        modernLearnsetsUseOnlyGen3Moves();
        gen3ScriptAssemblerResolvesLabels();
        gen3PickerAndCatalogScripts();
        gen3ScriptDataCoversEveryRevision();
        gen4PatchFitsItsSlotAndChecksTheRom();
        gen4ScriptAssemblerUsesRelativeJumps();
        gen4CatalogClerkScript();
        gen4BonusPickerScript();
        gen5CatalogPatchChecksTheRom();
        gen5CatalogClerkScript();
        gen5TextFilesCanGrow();
        gen5PickerPatchChecksTheRom();
        gen5PickerScript();
        gen5HmsPatchChecksTheRom();
        if (args.length >= 2) {
            scriptNarcRoundTrip(args[0], args[1]);
        }
        System.out.println(failures == 0 ? "ALL PASSED" : failures + " FAILURE(S)");
        System.exit(failures == 0 ? 0 : 1);
    }

    // ---- BonusPickerData ----

    private static Pokemon mon(int num, String name, Type t1, Type t2) {
        Pokemon p = new Pokemon();
        p.number = num;
        p.name = name;
        p.primaryType = t1;
        p.secondaryType = t2;
        return p;
    }

    private static void evolve(Pokemon from, Pokemon to) {
        Evolution e = new Evolution(from, to, true, EvolutionType.LEVEL, 16);
        from.evolutionsFrom.add(e);
        to.evolutionsTo.add(e);
    }

    static void pickerListsBasicStagesByEachType() {
        Pokemon charmander = mon(4, "CHARMANDER", Type.FIRE, null);
        Pokemon charmeleon = mon(5, "CHARMELEON", Type.FIRE, null);
        evolve(charmander, charmeleon);
        Pokemon tauros = mon(128, "TAUROS", Type.NORMAL, null);
        Pokemon ponyta = mon(77, "PONYTA", Type.FIRE, null);
        Pokemon geodude = mon(74, "GEODUDE", Type.ROCK, Type.GROUND);
        Pokemon formeOfTauros = mon(128, "TAUROS-ALT", Type.FAIRY, null);
        formeOfTauros.baseForme = tauros;

        List<Pokemon> all = Arrays.asList(null, charmander, charmeleon, tauros, ponyta, geodude, formeOfTauros);
        Map<Type, List<Pokemon>> byType = BonusPickerData.buildSpeciesByType(all, 3);

        check(byType.get(Type.FIRE).equals(Arrays.asList(charmander, ponyta)), "Fire = Charmander, Ponyta in dex order");
        check(byType.get(Type.NORMAL).equals(Collections.singletonList(tauros)), "non-evolving species included");
        check(byType.get(Type.ROCK).contains(geodude) && byType.get(Type.GROUND).contains(geodude), "dual type listed twice");
        check(!byType.containsKey(Type.FAIRY), "no Fairy type in Gen 3 and alt formes skipped");
        check(!byType.containsKey(Type.WATER), "empty types dropped");
    }

    private static Trainer leader(int index, String tag, int... levels) {
        Trainer t = new Trainer();
        t.index = index;
        t.tag = tag;
        for (int lv : levels) {
            TrainerPokemon tp = new TrainerPokemon();
            tp.level = lv;
            t.pokemon.add(tp);
        }
        return t;
    }

    static void pickerLevelsUseFirstLeaderFight() {
        List<Trainer> trainers = Arrays.asList(
                leader(0x302, "GYM1-LEADER", 40, 42), // rematch, higher index
                leader(0x109, "GYM1-LEADER", 12, 15), // Roxanne's first fight: Nosepass Lv15
                leader(0x10A, "GYM2-LEADER", 16, 19),
                leader(0x50, "GYM2", 30)); // gym trainer, not the leader
        int[] lv = BonusPickerData.buildPickLevels(trainers);
        check(lv[0] == 5, "starter pick is Lv5");
        check(lv[1] == 15, "gym 1 uses first fight ace (15), got " + lv[1]);
        check(lv[2] == 19, "gym 2 ace 19, got " + lv[2]);
        check(lv[3] == 19, "missing leader falls back to previous level, got " + lv[3]);
    }

    static void paginateSplitsEvenly() {
        List<List<Integer>> pages = BonusPickerData.paginate(Arrays.asList(1, 2, 3, 4, 5, 6, 7), 3);
        check(pages.size() == 3 && pages.get(2).equals(Collections.singletonList(7)), "paginate 7 by 3");
    }

    // ---- CatalogData ----

    static void catalogSellsOnlyTmsBerriesHeldAndStatItems() {
        ItemList items = new ItemList(30);
        items.banRange(1, 2);      // "key items" 1-2
        items.banSingles(20);      // "HM" 20
        items.tmRange(15, 5);      // TMs 15-19
        // 3-5 balls/medicine (sold nowhere), 6-8 berries, 9-10 held items, 11-12 stat/PP items
        CatalogData cat = new CatalogData(items, i -> i >= 6 && i <= 8, i -> i == 9 || i == 10 || i == 25,
                new int[]{11, 12, 2});
        List<CatalogData.Section> secs = cat.getSections();
        check(secs.size() == 4, "four sections");
        check(secs.get(0).label.equals(CatalogData.TMS) && secs.get(0).items.equals(Arrays.asList(15, 16, 17, 18, 19)),
                "TMs section");
        check(secs.get(1).items.equals(Arrays.asList(6, 7, 8)), "Berries section");
        check(secs.get(2).items.equals(Arrays.asList(9, 10, 25)), "held items section");
        check(secs.get(3).items.equals(Arrays.asList(11, 12)), "stat/PP section skips banned item 2");
        for (CatalogData.Section sec : secs) {
            check(!sec.items.contains(3) && !sec.items.contains(20), "no balls/medicine/HMs in " + sec.label);
        }
    }

    // ---- PhysicalSpecialSplit ----

    static void splitCategoriesMatchGen4() {
        // id, vanilla Gen 3 type, expected modern category
        Object[][] cases = {
                {Moves.firePunch, Type.FIRE, MoveCategory.PHYSICAL},
                {Moves.flamethrower, Type.FIRE, MoveCategory.SPECIAL},
                {Moves.crunch, Type.DARK, MoveCategory.PHYSICAL},
                {Moves.shadowBall, Type.GHOST, MoveCategory.SPECIAL},
                {Moves.shadowPunch, Type.GHOST, MoveCategory.PHYSICAL},
                {Moves.sludgeBomb, Type.POISON, MoveCategory.SPECIAL},
                {Moves.hyperBeam, Type.NORMAL, MoveCategory.SPECIAL},
                {Moves.bodySlam, Type.NORMAL, MoveCategory.PHYSICAL},
                {Moves.waterfall, Type.WATER, MoveCategory.PHYSICAL},
                {Moves.surf, Type.WATER, MoveCategory.SPECIAL},
                {Moves.dragonClaw, Type.DRAGON, MoveCategory.PHYSICAL},
                {Moves.earthquake, Type.GROUND, MoveCategory.PHYSICAL},
        };
        for (Object[] c : cases) {
            MoveCategory got = PhysicalSpecialSplit.categoryFor((Integer) c[0], (Type) c[1], MoveCategory.PHYSICAL);
            check(got == c[2], "move " + c[0] + " should be " + c[2] + ", got " + got);
        }
        check(PhysicalSpecialSplit.categoryFor(Moves.growl, Type.NORMAL, MoveCategory.STATUS) == MoveCategory.STATUS,
                "status moves stay status");
        check(PhysicalSpecialSplit.toRomValue(MoveCategory.SPECIAL) == 1, "special -> ROM byte 1");
    }

    // ---- QolPatch ----

    /** Gen 3 engine patches: name, slot in the reserved region, hooks (Emerald, FR/LG). */
    private static final Object[][] GEN3_PATCHES = {
            {"physical_special_split", 0x000000, 3, 3},
            {"expanded_bag_pockets", 0x010000, 6, 8},
            {"hms_from_bag", 0x020000, 3, 3},
            {"script_list_menu", 0x030000, 0, 0},
            {"catalog_prices", 0x040000, 1, 1},
    };

    static void gen3PatchesTargetReservedRegion() throws Exception {
        for (String g : new String[]{"em", "fr10", "fr11", "lg10", "lg11"}) {
            List<int[]> hooks = new ArrayList<>();
            for (Object[] patch : GEN3_PATCHES) {
                String name = "qol/" + patch[0] + "_" + g;
                int base = QolPatch.GEN3_REGION_START + (Integer) patch[1];
                int hookCount = (Integer) (g.equals("em") ? patch[2] : patch[3]);
                List<QolPatch.Record> recs = QolPatch.parseRecords(
                        com.dabomstew.pkrandom.FileFunctions.getPatchBytes(name));
                check(recs.size() == 1 + hookCount, name + ": code + " + hookCount + " hooks");
                check(recs.get(0).offset == base, name + ": code at its own slot");
                check(recs.get(0).length > 0 && recs.get(0).length <= 0x10000, name + ": code fits its 64 KB slot");
                for (int i = 1; i < recs.size(); i++) {
                    QolPatch.Record r = recs.get(i);
                    check(r.offset < 0x800000 && r.length <= 18, name + ": hook is a short stub in code");
                    for (int[] other : hooks) {
                        check(r.offset + r.length <= other[0] || other[0] + other[1] <= r.offset,
                                name + ": hook at 0x" + Integer.toHexString(r.offset) + " overlaps another patch");
                    }
                    hooks.add(new int[]{r.offset, r.length});
                }
                byte[] blankRom = new byte[0x1000000];
                Arrays.fill(blankRom, (byte) 0xFF);
                check(QolPatch.checkFreeSpace(blankRom, recs, QolPatch.GEN3_REGION_START) == null, name + ": fits free ROM");
                blankRom[base] = 0;
                check(QolPatch.checkFreeSpace(blankRom, recs, QolPatch.GEN3_REGION_START) != null, name + ": used space refused");
                check(QolPatch.checkFreeSpace(new byte[0x800000], recs, QolPatch.GEN3_REGION_START) != null,
                        name + ": too-small ROM refused");
            }
        }
    }


    // ---- Gen 3 scripts ----

    private static int u16(byte[] d, int o) {
        return (d[o] & 0xFF) | ((d[o + 1] & 0xFF) << 8);
    }

    private static int u32(byte[] d, int o) {
        return u16(d, o) | (u16(d, o + 2) << 16);
    }

    static void gen3ScriptAssemblerResolvesLabels() {
        Gen3Script s = new Gen3Script();
        s.label("start").gotoLabel("end").showList("list", 0x08F30001).label("end").end();
        s.align(4).label("list").u32(0);
        byte[] d = s.build(0x900000);
        check(d[0] == 0x05 && u32(d, 1) == 0x08900000 + s.offsetOf("end"), "goto resolves to a GBA address");
        int listAddr = 0x08900000 + s.offsetOf("list");
        check(d[5] == 0x16 && u16(d, 6) == 0x8004 && u16(d, 8) == (listAddr & 0xFFFF), "setvar 0x8004 = low half");
        check(d[10] == 0x16 && u16(d, 11) == 0x8005 && u16(d, 13) == (listAddr >>> 16), "setvar 0x8005 = high half");
        check(d[15] == 0x23 && u32(d, 16) == 0x08F30001 && d[20] == 0x27, "callnative + waitstate");
        check(s.offsetOf("list") % 4 == 0, "lists are word aligned");
    }

    static void gen3PickerAndCatalogScripts() {
        java.util.function.Function<String, byte[]> enc = t -> new byte[]{1, 2, 3};
        List<Gen3QolScripts.PickerType> types = Arrays.asList(
                new Gen3QolScripts.PickerType("FIRE", Arrays.asList(4, 37)),
                new Gen3QolScripts.PickerType("WATER", Collections.singletonList(7)));
        Gen3QolScripts.PickExit[] exits = new Gen3QolScripts.PickExit[Gen3QolScripts.PICK_COUNT];
        exits[0] = Gen3QolScripts.PickExit.continueAt(0x1F9E17);
        exits[5] = Gen3QolScripts.PickExit.replay(new byte[]{0x67, 1, 2, 3, 8});
        int[] levels = {5, 15, 18, 22, 26, 29, 33, 42, 46};
        Gen3Script s = Gen3QolScripts.buildPicker(types, 0x3185C8, 11, levels, exits, 0x08F30001, enc);
        byte[] d = s.build(0x900000);
        check(s.hasLabel("pick0") && s.hasLabel("pick5") && !s.hasLabel("pick1"), "only hooked picks get a script");
        // pick 5 ends with the replayed command and return
        int p5 = s.offsetOf("pick5_done");
        check(d[p5] == 0x67 && d[p5 + 4] == 8 && d[p5 + 5] == 0x03, "splice replays the command then returns");
        int p0 = s.offsetOf("pick0_done");
        check(d[p0] == 0x05 && u32(d, p0 + 1) == 0x081F9E17, "repoint continues at the original script");
        // givemon in pick 5 uses VAR 0x8007 and level 29
        int give = s.offsetOf("pick5") + 8 + 5 + 11; // after msgbox, call, compare + goto_if
        check(d[give] == 0x79 && u16(d, give + 1) == 0x8007 && d[give + 3] == 29, "givemon var 0x8007 at the pick level");
        int fire = s.offsetOf("items_type0");
        check(u32(d, fire) == 0x08000000 + 0x3185C8 + 4 * 11 && u16(d, fire + 4) == 4, "species label points at its name");
        int list = s.offsetOf("list_type0");
        check(u32(d, list) == 0x08900000 + fire && u16(d, list + 4) == 2, "species list header");

        List<Gen3QolScripts.CatalogSection> secs = Arrays.asList(
                new Gen3QolScripts.CatalogSection("TMs", Arrays.asList(289, 290)),
                new Gen3QolScripts.CatalogSection("BERRIES", Collections.singletonList(133)));
        Gen3Script c = Gen3QolScripts.buildCatalog(secs, 0x08F30001, enc);
        byte[] cd = c.build(0x910000);
        int m0 = c.offsetOf("mart0");
        check(u16(cd, m0) == 289 && u16(cd, m0 + 2) == 290 && u16(cd, m0 + 4) == 0, "mart list is 0-terminated");
        int sec0 = c.offsetOf("section0");
        // message+waitmessage (6), setvar 0x800B magic (5), pokemart (5), setvar 0x800B 0 (5)
        check(cd[sec0 + 6] == 0x16 && u16(cd, sec0 + 7) == 0x800B && u16(cd, sec0 + 9) == Gen3QolScripts.CATALOG_MAGIC,
                "catalog prices switched on for the mart");
        check(cd[sec0 + 11] == (byte) 0x86 && u32(cd, sec0 + 12) == 0x08910000 + m0, "pokemart uses the section list");
        check(cd[sec0 + 16] == 0x16 && u16(cd, sec0 + 19) == 0, "catalog prices switched off afterwards");
    }

    static void gen3ScriptDataCoversEveryRevision() throws Exception {
        for (String g : new String[]{"em", "fr10", "fr11", "lg10", "lg11"}) {
            String text = com.dabomstew.pkrandom.FileFunctions.getPatchText("qol/gen3_script_data_" + g + ".txt");
            Set<Integer> picks = new TreeSet<>();
            int marts = 0;
            for (String line : text.split("\\R")) {
                String[] p = line.replaceAll("#.*", "").trim().split("\\s+");
                if (p[0].equals("pick")) {
                    picks.add(Integer.parseInt(p[1]));
                    check(p[2].equals("repoint") ? p.length == 7 : p[2].equals("splice") && p.length == 5,
                            g + ": pick line format");
                } else if (p[0].equals("mart")) {
                    marts++;
                    check(p.length == 7 || p.length == 11, g + ": mart line format");
                }
            }
            check(picks.size() == Gen3QolScripts.PICK_COUNT, g + ": starter + 8 gym picks");
            check(marts >= 10, g + ": Poke Marts found");
        }
    }

    // ---- ModernLearnsets ----

    static void modernLearnsetsUseOnlyGen3Moves() throws Exception {
        Map<Integer, List<MoveLearnt>> vanilla = new TreeMap<>();
        for (int dex = 1; dex <= 386; dex++) {
            MoveLearnt ml = new MoveLearnt();
            ml.level = 1;
            ml.move = Moves.tackle;
            vanilla.put(dex, new ArrayList<>(Collections.singletonList(ml)));
        }
        Map<Integer, List<MoveLearnt>> modern = ModernLearnsets.load().apply(vanilla, 354);
        check(modern.size() == 386, "all 386 species converted");
        for (Map.Entry<Integer, List<MoveLearnt>> e : modern.entrySet()) {
            Set<Integer> seen = new HashSet<>();
            int prevLevel = 0;
            for (MoveLearnt ml : e.getValue()) {
                check(ml.move >= 1 && ml.move <= 354, "dex " + e.getKey() + ": move " + ml.move + " exists in Gen 3");
                check(seen.add(ml.move), "dex " + e.getKey() + ": no duplicate " + ml.move);
                check(ml.level >= prevLevel && ml.level <= 100, "dex " + e.getKey() + ": levels ascending");
                prevLevel = ml.level;
            }
            check(e.getValue().get(0).level == 1, "dex " + e.getKey() + ": first move at level 1");
        }
        // Charmander: Fire Fang (Lv 25 in HGSS) becomes Flame Wheel
        check(learnsAt(modern, 4, Moves.flameWheel) == 25, "Charmander learns Flame Wheel at 25");
        // Absol: Night Slash becomes Crunch, and Crunch isn't listed twice
        check(learnsAt(modern, 359, Moves.crunch) > 0, "Absol gets Crunch");
        // Sneasel: Ice Shard becomes Powder Snow (early Ice STAB)
        check(learnsAt(modern, 215, Moves.powderSnow) > 0, "Sneasel gets Powder Snow");
        // no HM moves are added as substitutes
        check(learnsAt(modern, 147, Moves.waterfall) < 0, "Dratini doesn't get Waterfall from Aqua Tail");
    }

    private static int learnsAt(Map<Integer, List<MoveLearnt>> sets, int dex, int move) {
        for (MoveLearnt ml : sets.get(dex)) {
            if (ml.move == move) return ml.level;
        }
        return -1;
    }

    // ---- ScriptFile ----

    private static byte[] sampleScriptFile() {
        // 2 scripts: header 2*4 + 2 = 10 bytes, then body "AA BB" + "CC DD"
        byte[] d = new byte[14];
        ScriptFile.writeS32(d, 0, 10 - 4);  // script 1 at 10
        ScriptFile.writeS32(d, 4, 12 - 8);  // script 2 at 12
        ScriptFile.writeU16(d, 8, ScriptFile.TERMINATOR);
        d[10] = (byte) 0xAA; d[11] = (byte) 0xBB; d[12] = (byte) 0xCC; d[13] = (byte) 0xDD;
        return d;
    }

    static void scriptFileRoundTripsAndAppends() {
        byte[] orig = sampleScriptFile();
        check(Arrays.equals(new ScriptFile(orig).toBytes(), orig), "unmodified round-trip identical");

        ScriptFile sf = new ScriptFile(orig);
        int at = sf.appendCode(new byte[]{1, 2, 3});
        check(at == 14, "appendCode starts right after the old end, got " + at);
        check(sf.getScriptOffset(1) == 10, "appendCode keeps existing offsets");
        check(sf.toBytes().length == 17, "appendCode adds exactly the code bytes");

        ScriptFile sf2 = new ScriptFile(orig);
        int id = sf2.addScript(new byte[]{9});
        byte[] out = sf2.toBytes();
        check(id == 3, "new script ID 3");
        ScriptFile re = new ScriptFile(out);
        check(re.getScriptCount() == 3, "re-parsed 3 scripts");
        check(out[re.getScriptOffset(1)] == (byte) 0xAA && out[re.getScriptOffset(2)] == (byte) 0xCC
                && out[re.getScriptOffset(3)] == 9, "all scripts still point at their code after header grows");
    }

    static void scriptNarcRoundTrip(String romPath, String narcPath) throws Exception {
        NDSRom rom = new NDSRom(romPath);
        NARCArchive narc = new NARCArchive(rom.getFile(narcPath));
        int tested = 0, skipped = 0;
        for (int i = 0; i < narc.files.size(); i++) {
            byte[] f = narc.files.get(i);
            ScriptFile sf;
            try {
                sf = new ScriptFile(f);
            } catch (IllegalArgumentException notAScript) {
                skipped++; // some entries are level-script tables or other data
                continue;
            }
            tested++;
            check(Arrays.equals(sf.toBytes(), f), "NARC file " + i + " round-trips");
        }
        System.out.println(rom.getCode() + " " + narcPath + ": " + tested + " script files checked, "
                + skipped + " non-script files skipped");
    }

    // ---- Gen 4 ----

    /** Start of the QoL area inside the ITCM extension (QOL_REGION_OFFSET in build_gen4.py). */
    private static final int GEN4_QOL_OFFSET = 0x200;

    /** Gen 4 patches: name, hook count, exports. */
    private static final Object[][] GEN4_PATCHES = {
            {"qol/catalog_clerk_pl11", 2,
                    new String[]{"Qol_CatalogOpen", "Qol_CatalogCount", "Qol_CatalogLists", "Qol_CatalogItems"}},
            {"qol/bonus_picker_pl11", 2,
                    new String[]{"Qol_PickerTypeCount", "Qol_PickerTypes", "Qol_PickerStarts", "Qol_PickerSpecies"}},
            {"qol/hms_from_bag_pl11", 3, new String[0]},
    };

    static void gen4PatchFitsItsSlotAndChecksTheRom() throws Exception {
        List<int[]> spans = new ArrayList<>(); // regions and hooks of all patches: none may overlap
        for (Object[] g : GEN4_PATCHES) {
            QolPatch.Gen4Patch p = QolPatch.readGen4((String) g[0]);
            gen4Patch((String) g[0], p, (Integer) g[1], (String[]) g[2]);
            spans.add(new int[]{p.regionOffset, p.regionOffset + p.regionSize});
            for (int h = 0; h < p.hookOffsets.size(); h++) {
                spans.add(new int[]{p.hookOffsets.get(h), p.hookOffsets.get(h) + p.hookExpected.get(h).length});
            }
        }
        for (int i = 0; i < spans.size(); i++) {
            for (int j = 0; j < i; j++) {
                check(spans.get(i)[1] <= spans.get(j)[0] || spans.get(j)[1] <= spans.get(i)[0],
                        "Gen 4 patches overlap at 0x" + Integer.toHexString(spans.get(i)[0]));
            }
        }
    }

    private static void gen4Patch(String name, QolPatch.Gen4Patch p, int hookCount, String[] exports) throws Exception {
        check(p.regionOffset >= p.extensionStart + GEN4_QOL_OFFSET, name + ": code after the upstream extension area");
        check(p.regionOffset + p.regionSize <= p.extensionStart + p.extensionSize, name + ": code inside the extension it asks for");
        check(p.extensionSize <= 0x8000 - 0x660, name + ": extension fits in ITCM");
        check(p.hookOffsets.size() == hookCount, name + ": " + hookCount + " hooks");
        List<QolPatch.Record> recs = QolPatch.parseRecords(com.dabomstew.pkrandom.FileFunctions.getPatchBytes(name));
        check(recs.size() == 1 + p.hookOffsets.size(), name + ": IPS has code + hooks");
        check(recs.get(0).offset == p.regionOffset && recs.get(0).length == p.regionSize, name + ": IPS code = region");
        for (int i = 1; i < recs.size(); i++) {
            QolPatch.Record r = recs.get(i);
            check(r.offset == p.hookOffsets.get(i - 1) && r.length == p.hookExpected.get(i - 1).length,
                    name + ": hook " + i + " replaces exactly the bytes it checks");
            check(r.offset + r.length <= p.extensionStart, name + ": hook is in the original ARM9");
            for (int j = 1; j < i; j++) {
                QolPatch.Record o = recs.get(j);
                check(r.offset + r.length <= o.offset || o.offset + o.length <= r.offset, name + ": hooks overlap");
            }
        }
        for (String export : exports) {
            int ram = p.export(export);
            check(ram >= p.regionRam && ram < p.regionRam + p.regionSize, name + ": " + export + " inside the region");
        }

        // A synthetic ARM9 holding just the bytes the patch checks.
        byte[] arm9 = new byte[p.extensionStart + p.extensionSize + 0x100];
        for (int h = 0; h < p.hookOffsets.size(); h++) {
            System.arraycopy(p.hookExpected.get(h), 0, arm9, p.hookOffsets.get(h), p.hookExpected.get(h).length);
        }
        check(refuses(arm9.clone(), name, p.extensionStart + 4, p.extensionSize), name + ": extension elsewhere refused");
        check(refuses(arm9.clone(), name, p.extensionStart, p.extensionSize - 1), name + ": small extension refused");
        byte[] used = arm9.clone();
        used[p.regionOffset + 5] = 1;
        check(refuses(used, name, p.extensionStart, p.extensionSize), name + ": used region refused");
        byte[] changed = arm9.clone();
        changed[p.hookOffsets.get(1) + 3] ^= 1;
        check(refuses(changed, name, p.extensionStart, p.extensionSize), name + ": unexpected code refused");
        byte[] ok = arm9.clone();
        QolPatch.applyGen4(ok, name, p.extensionStart, p.extensionSize);
        check(!Arrays.equals(ok, arm9), name + ": applies to a matching ARM9");
    }

    private static boolean refuses(byte[] arm9, String name, int extStart, int extSize) throws Exception {
        try {
            QolPatch.applyGen4(arm9, name, extStart, extSize);
            return false;
        } catch (com.dabomstew.pkrandom.exceptions.RandomizationException e) {
            return true;
        }
    }

    private static int s32(byte[] d, int o) {
        return u32(d, o);
    }

    static void gen4ScriptAssemblerUsesRelativeJumps() {
        Gen4Script s = new Gen4Script();
        s.label("top").gotoLabel("end").gotoIfEq(Gen4Script.VAR_RESULT, 3, "top").label("end").end();
        byte[] d = s.build();
        check(u16(d, 0) == Gen4Script.GOTO && s32(d, 2) == s.offsetOf("end") - 6, "GoTo is relative to the operand end");
        check(u16(d, 6) == Gen4Script.COMPARE_VAR_TO_VALUE && u16(d, 8) == 0x800C && u16(d, 10) == 3, "CompareVarToValue");
        check(u16(d, 12) == Gen4Script.GOTO_IF && d[14] == Gen4Script.COND_EQ && s32(d, 15) == 0 - 19,
                "GoToIf jumps backwards");
        check(u16(d, 19) == Gen4Script.END && d.length == 21, "End");
    }

    static void gen4CatalogClerkScript() {
        List<String> labels = Arrays.asList("TMs", "Berries", "Held items", "Vitamins & PP");
        Gen4QolScripts.ScriptWithTexts sc = Gen4QolScripts.buildCatalogClerk(labels, 10);
        check(sc.texts.size() == 3 + labels.size() && sc.texts.containsAll(labels), "catalog texts: 3 messages + section names");
        // Decode every reachable command.
        Map<Integer, Integer> operandBytes = new HashMap<>();
        int[][] table = {{0x02, 0}, {0x11, 4}, {0x16, 4}, {0x1C, 5}, {0x2C, 1}, {0x31, 0}, {0x34, 0}, {0x35, 0},
                {0x45, 6}, {0x46, 6}, {0x47, 0}, {0x49, 2}, {0x60, 0}, {0x61, 0}, {0x68, 0}, {0x148, 2}};
        for (int[] t : table) {
            operandBytes.put(t[0], t[1]);
        }
        byte[] d = sc.code;
        Set<Integer> seen = new HashSet<>(), marts = new TreeSet<>(), msgs = new TreeSet<>();
        Deque<Integer> todo = new ArrayDeque<>(Collections.singleton(0));
        boolean known = true;
        while (!todo.isEmpty()) {
            int p = todo.pop();
            while (seen.add(p)) {
                int op = u16(d, p);
                Integer n = operandBytes.get(op);
                if (n == null) {
                    known = false;
                    break;
                }
                if (op == 0x2C) msgs.add(d[p + 2] & 0xFF);
                if (op == 0x46) msgs.add(u16(d, p + 2));
                if (op == 0x148) marts.add(u16(d, p + 2));
                int next = p + 2 + n;
                if (op == 0x16 || op == 0x1C) todo.push(next + s32(d, next - 4));
                if (op == 0x02 || op == 0x16) break;
                p = next;
            }
        }
        check(known, "catalog script uses only known commands");
        check(marts.equals(new TreeSet<>(Arrays.asList(0x3F00, 0x3F01, 0x3F02, 0x3F03, 0x3FFF))),
                "catalog script opens sections 0-3 and closes the catalog");
        check(msgs.equals(new TreeSet<>(Arrays.asList(10, 11, 12, 13, 14, 15, 16))), "catalog script uses texts 10-16");
    }

    // ---- Gen 5 (White U) ----

    static void gen5CatalogPatchChecksTheRom() throws Exception {
        String name = "qol/catalog_clerk_wu";
        QolPatch.Gen4Patch p = QolPatch.readGen4(name);
        check(p.regionOffset >= p.extensionStart + 0x200, name + ": code after the upstream extension area");
        check(p.regionOffset + p.regionSize <= p.extensionStart + p.extensionSize, name + ": code inside its extension");
        check(p.extensionSize <= 0x8000 - 0x820, name + ": extension fits in ITCM");
        check(p.hookOffsets.isEmpty() && p.overlayPatches.size() == 3, name + ": no ARM9 hooks, 3 overlay patches");
        int lists = p.export("Qol_ShopLists"), counts = p.export("Qol_ShopCounts"), items = p.export("Qol_CatalogItems");
        check((counts - lists) / 4 == Gen5QolScripts.VANILLA_LISTS + Gen5QolScripts.CATALOG_MAX_SECTIONS,
                name + ": list table holds the game's lists plus every section");
        check(p.export("Vanilla_ShopListCount") == Gen5QolScripts.VANILLA_LISTS, name + ": 26 vanilla lists");
        check(items > counts && items < p.regionRam + p.regionSize, name + ": item area inside the region");
        List<QolPatch.Record> recs = QolPatch.parseRecords(com.dabomstew.pkrandom.FileFunctions.getPatchBytes(name));
        check(recs.size() == 1 && recs.get(0).offset == p.regionOffset, name + ": IPS is the region only");

        // A synthetic overlay 21 holding just the bytes the patch checks.
        int size = 0;
        for (QolPatch.OverlayPatch op : p.overlayPatches) {
            check(op.overlay == 21, name + ": patches overlay 21");
            size = Math.max(size, op.offset + op.expected.length);
        }
        byte[] ovl = new byte[size + 16];
        for (QolPatch.OverlayPatch op : p.overlayPatches) {
            System.arraycopy(op.expected, 0, ovl, op.offset, op.expected.length);
        }
        byte[] wrong = ovl.clone();
        wrong[p.overlayPatches.get(2).offset] ^= 1;
        boolean refused;
        try {
            QolPatch.applyOverlayPatches(p, name, n -> wrong);
            refused = false;
        } catch (com.dabomstew.pkrandom.exceptions.RandomizationException e) {
            refused = true;
        }
        check(refused && wrong[p.overlayPatches.get(0).offset] == p.overlayPatches.get(0).expected[0],
                name + ": unexpected overlay code refused, nothing changed");
        Map<Integer, byte[]> out = QolPatch.applyOverlayPatches(p, name, n -> ovl.clone());
        for (QolPatch.OverlayPatch op : p.overlayPatches) {
            check(Arrays.equals(Arrays.copyOfRange(out.get(21), op.offset, op.offset + op.replacement.length),
                    op.replacement), name + ": overlay patch at 0x" + Integer.toHexString(op.offset) + " applied");
        }
    }

    static void gen5CatalogClerkScript() {
        List<String> labels = Arrays.asList("TMs", "Berries", "Held items", "Vitamins & PP");
        Gen4QolScripts.ScriptWithTexts sc = Gen5QolScripts.buildCatalogClerk(labels, 10);
        check(sc.texts.size() == 4 + labels.size() && sc.texts.containsAll(labels), "Gen 5 catalog texts: 4 messages + section names");
        Map<Integer, Integer> operandBytes = new HashMap<>();
        int[][] table = {{0x02, 0}, {0x19, 4}, {0x1E, 4}, {0x1F, 5}, {0x28, 4}, {0x2E, 0}, {0x2F, 0}, {0x30, 0},
                {0x32, 0}, {0x3D, 8}, {0x3E, 0}, {0x74, 0}, {0xA6, 2}, {0xAF, 6}, {0xB0, 0}, {0xB2, 7}, {0x149, 4}};
        for (int[] t : table) {
            operandBytes.put(t[0], t[1]);
        }
        byte[] d = sc.code;
        Set<Integer> seen = new HashSet<>(), marts = new TreeSet<>(), msgs = new TreeSet<>();
        Deque<Integer> todo = new ArrayDeque<>(Collections.singleton(0));
        boolean known = true;
        while (!todo.isEmpty()) {
            int p = todo.pop();
            while (seen.add(p)) {
                int op = u16(d, p);
                Integer n = operandBytes.get(op);
                if (n == null) {
                    known = false;
                    break;
                }
                if (op == 0x3D) msgs.add(u16(d, p + 4));
                if (op == 0xAF) msgs.add(u16(d, p + 2));
                if (op == 0x149) marts.add(u16(d, p + 2));
                int next = p + 2 + n;
                if (op == 0x1E || op == 0x1F) todo.push(next + s32(d, next - 4));
                if (op == 0x02 || op == 0x1E) break;
                p = next;
            }
        }
        check(known, "Gen 5 catalog script uses only known commands");
        check(u16(d, 0) == 0x2E && u16(d, d.length - 2) == 0x02, "Gen 5 catalog script: LockAll ... End");
        check(marts.equals(new TreeSet<>(Arrays.asList(20, 21, 22, 23))), "Gen 5 catalog script opens kinds 20-23");
        check(msgs.equals(new TreeSet<>(Arrays.asList(10, 11, 12, 13, 14, 15, 16, 17))), "Gen 5 catalog script uses texts 10-17");
    }

    static void gen5PickerPatchChecksTheRom() throws Exception {
        String name = "qol/bonus_picker_wu";
        QolPatch.Gen4Patch p = QolPatch.readGen4(name);
        QolPatch.Gen4Patch catalog = QolPatch.readGen4("qol/catalog_clerk_wu");
        check(p.regionOffset >= catalog.regionOffset + 0x600, name + ": region after the catalog's slot");
        check(p.regionOffset + p.regionSize <= p.extensionStart + p.extensionSize, name + ": code inside its extension");
        check(p.extensionSize <= 0x8000 - 0x820, name + ": extension fits in ITCM");
        check(p.hookOffsets.isEmpty() && p.overlayPatches.size() == 1, name + ": no ARM9 hooks, 1 overlay patch");
        QolPatch.OverlayPatch op = p.overlayPatches.get(0);
        int opcode = p.export("Picker_Opcode");
        check(op.overlay == 10 && op.expected.length == 12, name + ": patches 3 entries of overlay 10's command table");
        check(readInt(op.expected, 4) == 0 && readInt(op.expected, 0) != 0 && readInt(op.expected, 8) != 0,
                name + ": the replaced entry is NULL between two real handlers");
        check(readInt(op.replacement, 4) == p.export("Qol_ScrCmd_PickerQuery")
                        && (p.export("Qol_ScrCmd_PickerQuery") & 1) == 1
                        && Arrays.equals(Arrays.copyOf(op.expected, 4), Arrays.copyOf(op.replacement, 4))
                        && Arrays.equals(Arrays.copyOfRange(op.expected, 8, 12), Arrays.copyOfRange(op.replacement, 8, 12)),
                name + ": entry points at the Thumb handler, neighbours unchanged");
        check(opcode == 0x89, name + ": PickerQuery is opcode 0x89");
        int types = p.export("Qol_PickerTypes"), starts = p.export("Qol_PickerStarts");
        int species = p.export("Qol_PickerSpecies");
        check((starts - types) / 2 >= 17 && (p.regionRam + p.regionSize - species) / 2 >= 600,
                name + ": room for 17 types and 600 entries");
    }

    static void gen5PickerScript() {
        byte[] moved = QolPatch.hexBytes("3400140000003600");
        Gen4QolScripts.ScriptWithTexts sc = Gen5QolScripts.buildPicker(moved, 1, 23, 30, 0x89);
        Map<Integer, Integer> operandBytes = new HashMap<>();
        int[][] table = {{0x00, 0}, {0x05, 0}, {0x19, 4}, {0x1E, 4}, {0x1F, 5}, {0x26, 4}, {0x28, 4}, {0x29, 4},
                {0x32, 0}, {0x34, 4}, {0x36, 0}, {0x3D, 8}, {0x3E, 0}, {0x47, 2}, {0x4C, 1}, {0x56, 3}, {0x57, 3},
                {0x89, 6}, {0xA9, 2}, {0xAA, 0}, {0xAF, 6}, {0xB0, 0}, {0xB2, 7}, {0x10C, 8}, {0x122, 8}};
        for (int[] t : table) {
            operandBytes.put(t[0], t[1]);
        }
        byte[] d = sc.code;
        Set<Integer> seen = new HashSet<>(), msgs = new TreeSet<>(), ops = new TreeSet<>(), levels = new TreeSet<>();
        Deque<Integer> todo = new ArrayDeque<>(Collections.singleton(0));
        boolean known = true, returns = false, ends = false;
        while (!todo.isEmpty()) {
            int p = todo.pop();
            while (p < d.length && seen.add(p)) {
                int op = u16(d, p);
                Integer n = operandBytes.get(op);
                if (n == null) {
                    known = false;
                    break;
                }
                ops.add(op);
                if (op == 0x3D) msgs.add(u16(d, p + 4));
                if (op == 0xAF) msgs.add(u16(d, p + 2));
                if (op == 0x10C || op == 0x122) levels.add(u16(d, p + 8));
                int next = p + 2 + n;
                if (op == 0x1E || op == 0x1F) todo.push(next + s32(d, next - 4));
                if (op == 0x05) returns = true;
                if (op == 0x02) ends = true;
                if (op == 0x05 || op == 0x02 || op == 0x1E) break;
                p = next;
            }
        }
        check(known, "Gen 5 picker script uses only known commands");
        check(Arrays.equals(Arrays.copyOf(d, moved.length), moved), "Gen 5 picker starts with the moved commands");
        check(returns && !ends && u16(d, d.length - 2) == 0x05, "Gen 5 picker always returns to the hooked script");
        check(ops.contains(0x89) && ops.contains(0x10C) && ops.contains(0x122), "Gen 5 picker queries, gives, falls back to the PC");
        check(levels.equals(Collections.singleton(23)), "Gen 5 picker gives at the pick's level");
        Set<Integer> expected = new TreeSet<>();
        for (int i = 0; i < sc.texts.size(); i++) {
            expected.add(30 + i);
        }
        check(msgs.equals(expected), "Gen 5 picker uses exactly its " + sc.texts.size() + " new texts");

        byte[] hook = Gen5QolScripts.buildHookCall(100, 400, 10);
        check(hook.length == 10 && u16(hook, 0) == 0x04 && 106 + s32(hook, 2) == 400
                        && u16(hook, 6) == 0 && u16(hook, 8) == 0,
                "Gen 5 hook: Call to the picker, then Nops");
        boolean odd;
        try {
            Gen5QolScripts.buildHookCall(0, 100, 7);
            odd = false;
        } catch (IllegalArgumentException e) {
            odd = true;
        }
        check(odd, "Gen 5 hook refuses a length Nops can't fill");
    }

    static void gen5HmsPatchChecksTheRom() throws Exception {
        String name = "qol/hms_from_bag_wu";
        QolPatch.Gen4Patch p = QolPatch.readGen4(name);
        check(p.regionOffset + p.regionSize <= p.extensionStart + p.extensionSize, name + ": code inside its extension");
        check(p.extensionSize <= 0x8000 - 0x820, name + ": extension fits in ITCM");
        check(p.hookOffsets.isEmpty() && p.overlayPatches.size() == 3, name + ": no ARM9 hooks, 3 overlay patches");
        check(p.export("Hm_Count") == 6 && p.export("Item_HM01") == 420, name + ": HM01-HM06 are items 420-425");
        int find = p.export("Qol_FindPartySlotWithMove"), cmd = p.export("Qol_ScrCmd_FindPartySlotWithMove");
        check((find & 1) == 1 && (cmd & 1) == 1, name + ": Thumb entry points");
        int bls = 0;
        for (QolPatch.OverlayPatch op : p.overlayPatches) {
            if (op.overlay == 10) {
                check(readInt(op.expected, 0) == 0x0215BB15 && readInt(op.replacement, 0) == cmd,
                        name + ": command 0x116 entry: the game's handler -> ours");
            } else {
                int at = 0x02187F20 + op.offset;
                check(op.overlay == 21 && thumbBlTarget(at, op.expected) == 0x0218B650
                        && thumbBlTarget(at, op.replacement) == (find & ~1),
                        name + ": BL at 0x" + Integer.toHexString(at) + " from the party search to ours");
                bls++;
            }
        }
        check(bls == 2, name + ": both field party searches redirected");

        // The three White patches use separate parts of the extension.
        String[] names = {"qol/catalog_clerk_wu", "qol/bonus_picker_wu", name};
        for (int i = 0; i < names.length; i++) {
            for (int j = i + 1; j < names.length; j++) {
                QolPatch.Gen4Patch a = QolPatch.readGen4(names[i]), b = QolPatch.readGen4(names[j]);
                check(a.regionOffset + a.regionSize <= b.regionOffset || b.regionOffset + b.regionSize <= a.regionOffset,
                        names[i] + " and " + names[j] + " do not overlap");
            }
        }
    }

    private static int thumbBlTarget(int at, byte[] b) {
        int hi = (b[0] & 0xFF) | (b[1] & 0xFF) << 8, lo = (b[2] & 0xFF) | (b[3] & 0xFF) << 8;
        int off = ((hi & 0x7FF) << 11) | (lo & 0x7FF);
        if ((off & 0x200000) != 0) {
            off -= 0x400000;
        }
        return at + 4 + 2 * off;
    }

    private static int readInt(byte[] d, int o) {
        return (d[o] & 0xFF) | (d[o + 1] & 0xFF) << 8 | (d[o + 2] & 0xFF) << 16 | (d[o + 3] & 0xFF) << 24;
    }

    /** A one-section Gen 5 text file with the given strings (plain chars, keys by index). */
    private static byte[] gen5TextFile(String... strings) {
        int entries = strings.length, chars = 0;
        for (String s : strings) {
            chars += s.length() + 1;
        }
        int section = 4 + 8 * entries + 2 * chars;
        section += section % 4;
        byte[] d = new byte[0x10 + section];
        d[0] = 1;
        d[2] = (byte) entries;
        writeInt(d, 4, section);
        writeInt(d, 12, 0x10);
        writeInt(d, 0x10, section);
        int pos = 4 + 8 * entries;
        for (int i = 0; i < entries; i++) {
            String s = strings[i] + "￿";
            writeInt(d, 0x10 + 4 + 8 * i, pos);
            d[0x10 + 8 + 8 * i] = (byte) s.length();
            int key = (0x7C89 + 0x2983 * i) & 0xFFFF;
            for (int j = 0; j < s.length(); j++) {
                int c = s.charAt(j) ^ key;
                d[0x10 + pos] = (byte) c;
                d[0x10 + pos + 1] = (byte) (c >> 8);
                pos += 2;
                key = ((key << 3) | (key >>> 13)) & 0xFFFF;
            }
        }
        return d;
    }

    private static void writeInt(byte[] d, int o, int v) {
        for (int i = 0; i < 4; i++) {
            d[o + i] = (byte) (v >> (8 * i));
        }
    }

    static void gen5TextFilesCanGrow() {
        byte[] file = gen5TextFile("Hi", "There");
        check(pptxt.PPTxtHandler.readTexts(file).equals(Arrays.asList("Hi", "There")), "Gen 5 text: test file reads back");
        List<String> more = new ArrayList<>(Arrays.asList("Hi", "There", "New one", "Two"));
        byte[] grown = pptxt.PPTxtHandler.saveEntry(file, more);
        check(u16(grown, 2) == 4, "Gen 5 text: entry count grows");
        check(pptxt.PPTxtHandler.readTexts(grown).equals(Arrays.asList("Hi", "There", "New one", "Two")),
                "Gen 5 text: appended entries read back");
        // The game decrypts entry i starting from key 0x7C89 + 0x2983 * i.
        int so = u32(grown, 12);
        for (int i = 2; i < 4; i++) {
            int first = u16(grown, so + u32(grown, so + 4 + 8 * i)) ^ ((0x7C89 + 0x2983 * i) & 0xFFFF);
            check(first == more.get(i).charAt(0), "Gen 5 text: entry " + i + " uses the game's index-based key");
        }
    }

    static void gen4BonusPickerScript() {
        byte[] moved = {0x5C, 0x01, 0x04, 0x00, 0x60, 0x02, 0x17, 0x00}; // GiveBadge RELIC; IncrementTrainerScore2
        Gen4QolScripts.ScriptWithTexts sc = Gen4QolScripts.buildPicker(moved, 3, 33, 20);
        byte[] d = sc.code;
        check(Arrays.equals(Arrays.copyOf(d, moved.length), moved), "picker starts with the moved commands");
        check(sc.texts.size() == 10 && sc.texts.get(0).contains("Lv. 33."), "picker texts: 10, intro names the level");
        Map<Integer, Integer> operandBytes = new HashMap<>();
        int[][] table = {{0x00, 0}, {0x04, 6}, {0x05, 6}, {0x11, 4}, {0x16, 4}, {0x1B, 0}, {0x1C, 5}, {0x26, 4},
                {0x28, 4}, {0x29, 4}, {0x2C, 1}, {0x34, 0}, {0x3E, 2}, {0x45, 6}, {0x46, 6}, {0x47, 0}, {0x4E, 2},
                {0x4F, 0}, {0xCD, 1}, {0xDA, 6}, {0x15C, 2}, {0x260, 2}, {0x2FD, 3}};
        for (int[] t : table) {
            operandBytes.put(t[0], t[1]);
        }
        Set<Integer> seen = new HashSet<>(), msgs = new TreeSet<>(), ops = new TreeSet<>();
        Deque<Integer> todo = new ArrayDeque<>(Collections.singleton(0));
        boolean known = true, inside = true;
        int returns = 0, menuEntries = 0;
        while (!todo.isEmpty()) {
            int p = todo.pop();
            while (seen.add(p)) {
                if (p < 0 || p + 2 > d.length) {
                    inside = false;
                    break;
                }
                int op = u16(d, p);
                Integer n = operandBytes.get(op);
                if (n == null) {
                    known = false;
                    break;
                }
                ops.add(op);
                if (op == 0x2C) msgs.add(d[p + 2] & 0xFF);
                if (op == 0x46) {
                    msgs.add(u16(d, p + 2));
                    menuEntries++;
                }
                if (op == 0x04) check(u16(d, p + 4) == 33, "picker gives the Pokemon at the pick's level");
                int next = p + 2 + n;
                if (op == 0x16 || op == 0x1C) todo.push(next + s32(d, next - 4));
                if (op == 0x1B) returns++;
                if (op == 0x02 || op == 0x16 || op == 0x1B) break;
                p = next;
            }
        }
        check(known && inside, "picker script uses only known commands and stays inside its code");
        check(!ops.contains(0x02) && returns == 1, "picker always ends in its one Return");
        check(ops.containsAll(Arrays.asList(0x04, 0x05, 0x2FD, 0xDA, 0x3E)), "picker uses give, query, type and species names, yes/no");
        check(msgs.equals(new TreeSet<>(Arrays.asList(20, 21, 22, 23, 24, 25, 26, 27, 28, 29))), "picker uses texts 20-29");
        check(menuEntries == 3, "picker adds type entries, species entries and More...");

        byte[] call = Gen4QolScripts.buildHookCall(100, 500, 10);
        check(call.length == 10 && u16(call, 0) == Gen4Script.CALL && s32(call, 2) == 500 - 106
                && u16(call, 6) == 0 && u16(call, 8) == 0, "hook = Call + Noops");
        boolean refused = false;
        try {
            Gen4QolScripts.buildHookCall(0, 0, 4);
        } catch (IllegalArgumentException e) {
            refused = true;
        }
        check(refused, "hook shorter than a Call refused");
    }

    private static void check(boolean ok, String what) {
        if (!ok) {
            failures++;
            System.out.println("FAIL: " + what);
        }
    }
}
