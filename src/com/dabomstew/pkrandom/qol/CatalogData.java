package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  CatalogData.java - generation-independent item lists for the          --*/
/*--                     "$1 Catalog Clerk" tweak.                          --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import com.dabomstew.pkrandom.pokemon.ItemList;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.IntPredicate;

/**
 * The catalog clerk's stock, in four sections: TMs, Berries, held items, and
 * stat and PP items (vitamins, PP Up/Max, Elixirs). Balls, medicine and key
 * items aren't sold. Only items the handler's getAllowedItems() allows are
 * used, which already leaves out HMs and unused placeholder items.
 */
public class CatalogData {

    public static final int CATALOG_PRICE = 1;

    public static final String TMS = "TMs";
    public static final String BERRIES = "BERRIES";
    public static final String HELD_ITEMS = "HELD ITEMS";
    public static final String STAT_AND_PP_ITEMS = "VITAMINS & PP";

    public static class Section {
        public final String label;
        public final List<Integer> items;

        Section(String label, List<Integer> items) {
            this.label = label;
            this.items = Collections.unmodifiableList(items);
        }
    }

    private final List<Section> sections = new ArrayList<>();

    /**
     * @param allowed     the handler's getAllowedItems()
     * @param isBerry     true for Berries
     * @param isHeldItem  true for items whose purpose is to be held (they have a hold effect)
     * @param statAndPp   the vitamins, PP Up/Max and Elixirs of this generation, in menu order
     */
    public CatalogData(ItemList allowed, IntPredicate isBerry, IntPredicate isHeldItem, int[] statAndPp) {
        List<Integer> tms = new ArrayList<>(), berries = new ArrayList<>(), held = new ArrayList<>();
        for (int i = 1; i <= allowed.getHighestIndex(); i++) {
            if (!allowed.isAllowed(i)) {
                continue;
            }
            if (allowed.isTM(i)) {
                tms.add(i);
            } else if (isBerry.test(i)) {
                berries.add(i);
            } else if (isHeldItem.test(i)) {
                held.add(i);
            }
        }
        List<Integer> stats = new ArrayList<>();
        for (int i : statAndPp) {
            if (i <= allowed.getHighestIndex() && allowed.isAllowed(i) && !held.contains(i)) {
                stats.add(i);
            }
        }
        add(TMS, tms);
        add(BERRIES, berries);
        add(HELD_ITEMS, held);
        add(STAT_AND_PP_ITEMS, stats);
    }

    private void add(String label, List<Integer> items) {
        if (!items.isEmpty()) {
            sections.add(new Section(label, items));
        }
    }

    public List<Section> getSections() {
        return Collections.unmodifiableList(sections);
    }
}
