package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  BonusPickerData.java - generation-independent data for the in-game    --*/
/*--                         "Bonus Pokemon Picker" tweak.                  --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import com.dabomstew.pkrandom.pokemon.Pokemon;
import com.dabomstew.pkrandom.pokemon.Trainer;
import com.dabomstew.pkrandom.pokemon.TrainerPokemon;
import com.dabomstew.pkrandom.pokemon.Type;

import java.util.*;

/**
 * Works out what the bonus picker offers and at which levels. This class holds
 * no ROM-specific code, so each generation's handler only has to turn the
 * result into scripts and menus.
 */
public class BonusPickerData {

    public static final int STARTER_PICK_LEVEL = 5;
    public static final int GYM_COUNT = 8;

    /** Types in menu order, each with its basic-stage species sorted by dex number. */
    private final LinkedHashMap<Type, List<Pokemon>> speciesByType;

    /** Index 0 = starter pick, 1..8 = pick after badge n. */
    private final int[] pickLevels;

    public BonusPickerData(List<Pokemon> pokemon, List<Trainer> trainers, int generation) {
        this.speciesByType = buildSpeciesByType(pokemon, generation);
        this.pickLevels = buildPickLevels(trainers);
    }

    public Map<Type, List<Pokemon>> getSpeciesByType() {
        return Collections.unmodifiableMap(speciesByType);
    }

    /** @param pick 0 for the starter pick, 1..8 for the pick after that badge. */
    public int getPickLevel(int pick) {
        return pickLevels[pick];
    }

    /**
     * A species is offered when nothing evolves into it (a "first stage" mon).
     * Species that never evolve count too, and a dual-type species is listed
     * under both of its types. Types with no species are left out.
     */
    static LinkedHashMap<Type, List<Pokemon>> buildSpeciesByType(List<Pokemon> pokemon, int generation) {
        LinkedHashMap<Type, List<Pokemon>> result = new LinkedHashMap<>();
        for (Type t : Type.getAllTypes(generation)) {
            result.put(t, new ArrayList<>());
        }
        for (Pokemon pk : pokemon) {
            // getPokemon() lists have a null at index 0; alternate formes are not offered.
            if (pk == null || pk.baseForme != null || !pk.evolutionsTo.isEmpty()) {
                continue;
            }
            addTo(result, pk.primaryType, pk);
            if (pk.secondaryType != null && pk.secondaryType != pk.primaryType) {
                addTo(result, pk.secondaryType, pk);
            }
        }
        result.values().removeIf(List::isEmpty);
        for (List<Pokemon> list : result.values()) {
            list.sort(Comparator.comparingInt(p -> p.number));
        }
        return result;
    }

    private static void addTo(Map<Type, List<Pokemon>> map, Type type, Pokemon pk) {
        List<Pokemon> list = map.get(type);
        if (list != null) { // ignore types that do not exist in this generation
            list.add(pk);
        }
    }

    /**
     * Level after badge n = highest level in the gym leader's first fight. Rematch
     * and alternate teams share the tag; the lowest trainer index is the first fight.
     */
    static int[] buildPickLevels(List<Trainer> trainers) {
        int[] levels = new int[GYM_COUNT + 1];
        levels[0] = STARTER_PICK_LEVEL;
        for (int gym = 1; gym <= GYM_COUNT; gym++) {
            String tag = "GYM" + gym + "-LEADER";
            Trainer first = null;
            for (Trainer tr : trainers) {
                if (tag.equals(tr.tag) && (first == null || tr.index < first.index)) {
                    first = tr;
                }
            }
            int ace = 0;
            if (first != null) {
                for (TrainerPokemon tp : first.pokemon) {
                    ace = Math.max(ace, tp.level);
                }
            }
            // Fall back to the previous pick's level if a leader is missing or untagged.
            levels[gym] = ace > 0 ? ace : levels[gym - 1];
        }
        return levels;
    }

    /**
     * Splits a list into pages of at most pageSize entries, for menus that can
     * only show a few options at once (Gen 3 multichoice boxes).
     */
    public static <T> List<List<T>> paginate(List<T> items, int pageSize) {
        if (pageSize < 1) {
            throw new IllegalArgumentException("pageSize must be positive");
        }
        List<List<T>> pages = new ArrayList<>();
        for (int i = 0; i < items.size(); i += pageSize) {
            pages.add(new ArrayList<>(items.subList(i, Math.min(items.size(), i + pageSize))));
        }
        return pages;
    }
}
