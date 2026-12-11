package com.dabomstew.pkrandom.qol;

/*----------------------------------------------------------------------------*/
/*--  PhysicalSpecialSplit.java - modern (Gen 4+) move categories for the   --*/
/*--                              Gen 3 move set.                           --*/
/*--                                                                        --*/
/*--  The custom code written here is licensed under the terms of the GPL   --*/
/*--  (see MiscTweak.java for the full notice).                             --*/
/*----------------------------------------------------------------------------*/

import com.dabomstew.pkrandom.constants.GBConstants;
import com.dabomstew.pkrandom.constants.Moves;
import com.dabomstew.pkrandom.pokemon.MoveCategory;
import com.dabomstew.pkrandom.pokemon.Type;

import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

/**
 * Before Gen 4 a damaging move's category came from its type. Since Gen 4 each
 * move has its own category. For moves 1-354 the modern category matches the
 * old type rule, except for the moves listed below.
 *
 * Call {@link #categoryFor} with the move's <b>vanilla</b> Gen 3 type (at ROM
 * load time). The category then belongs to the move ID and stays the same if
 * types are later updated or randomized, as in Gen 4+.
 */
public final class PhysicalSpecialSplit {

    /** Byte values written to the unused byte +9 of each Gen 3 move entry. */
    public static final int ROM_PHYSICAL = 0, ROM_SPECIAL = 1, ROM_STATUS = 2;
    public static final int GEN3_MOVE_CATEGORY_OFFSET = 9;

    /** Damaging moves of old "special" types that are physical since Gen 4. */
    static final Set<Integer> PHYSICAL_EXCEPTIONS = setOf(
            // Fire
            Moves.firePunch, Moves.flameWheel, Moves.sacredFire, Moves.blazeKick,
            // Water
            Moves.waterfall, Moves.clamp, Moves.crabhammer, Moves.dive,
            // Grass
            Moves.vineWhip, Moves.razorLeaf, Moves.needleArm, Moves.leafBlade, Moves.bulletSeed,
            // Electric
            Moves.thunderPunch, Moves.spark, Moves.voltTackle,
            // Ice
            Moves.icePunch, Moves.iceBall, Moves.icicleSpear,
            // Dragon
            Moves.outrage, Moves.dragonClaw,
            // Dark (every damaging Gen 3 Dark move is physical)
            Moves.bite, Moves.thief, Moves.feintAttack, Moves.pursuit, Moves.crunch, Moves.beatUp,
            Moves.knockOff);

    /** Damaging moves of old "physical" types that are special since Gen 4. */
    static final Set<Integer> SPECIAL_EXCEPTIONS = setOf(
            // Normal
            Moves.razorWind, Moves.sonicBoom, Moves.hyperBeam, Moves.swift, Moves.triAttack, Moves.snore,
            Moves.hiddenPower, Moves.uproar, Moves.spitUp, Moves.hyperVoice, Moves.weatherBall,
            // Flying
            Moves.gust, Moves.aeroblast, Moves.airCutter,
            // Poison
            Moves.acid, Moves.smog, Moves.sludge, Moves.sludgeBomb,
            // Ground
            Moves.mudSlap, Moves.mudShot,
            // Rock
            Moves.ancientPower,
            // Bug
            Moves.signalBeam, Moves.silverWind,
            // Ghost
            Moves.nightShade, Moves.shadowBall,
            // Steel
            Moves.doomDesire);

    private PhysicalSpecialSplit() {
    }

    /**
     * @param moveId          Gen 3 move number
     * @param vanillaType     the move's type as stored in the unmodified ROM
     * @param loadedCategory  the category the handler worked out at load (STATUS for status moves)
     */
    public static MoveCategory categoryFor(int moveId, Type vanillaType, MoveCategory loadedCategory) {
        if (loadedCategory == MoveCategory.STATUS) {
            return MoveCategory.STATUS;
        }
        if (PHYSICAL_EXCEPTIONS.contains(moveId)) {
            return MoveCategory.PHYSICAL;
        }
        if (SPECIAL_EXCEPTIONS.contains(moveId)) {
            return MoveCategory.SPECIAL;
        }
        return GBConstants.physicalTypes.contains(vanillaType) ? MoveCategory.PHYSICAL : MoveCategory.SPECIAL;
    }

    public static int toRomValue(MoveCategory category) {
        switch (category) {
            case PHYSICAL:
                return ROM_PHYSICAL;
            case SPECIAL:
                return ROM_SPECIAL;
            default:
                return ROM_STATUS;
        }
    }

    private static Set<Integer> setOf(Integer... ids) {
        Set<Integer> s = new HashSet<>(Arrays.asList(ids));
        if (s.size() != ids.length) {
            throw new IllegalStateException("Duplicate move in split table");
        }
        return Collections.unmodifiableSet(s);
    }
}
