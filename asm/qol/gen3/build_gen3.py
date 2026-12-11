#!/usr/bin/env python3
"""
Builds the Gen 3 quality-of-life IPS patches without a ROM.

How it works:
  1. Each function to change is copied verbatim from the pret decompilation
     (pokeemerald / pokefirered). A short list of exact text edits is applied,
     and each edit must match exactly once, so a decomp change cannot silently
     produce a wrong patch.
  2. The result is compiled with arm-none-eabi-gcc using the decomp's own
     "modern" ABI flags (-mabi=apcs-gnu). That ABI lays out structs the same
     way as the original compiler, which the layout check below confirms for
     every revision.
  3. Undefined symbols are resolved from the decomp's published .sym file for
     each ROM revision. Functions get bit 0 set (Thumb), and data does not.
     Calls use -mlong-calls, so distance to ROM code doesn't matter.
  4. The code is linked at a fixed free-space address. The first bytes of each
     original function are replaced with a stub that jumps to the new version.
  5. Writes an IPS per revision into src/.../patches/qol/.

Usage:
  python build_gen3.py --tools <dir containing armgcc/ and decomps/> [--feature NAME]

Requirements: Python 3.8+, Arm GNU Toolchain (arm-none-eabi), pret decomp sources
and their `symbols` branches (see DECOMP_COMMITS for the tested versions).
"""

import argparse
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PATCH_OUT = REPO / "src" / "com" / "dabomstew" / "pkrandom" / "patches" / "qol"
BUILD_DIR = HERE / "build"

# Versions these patches were built and reviewed against.
DECOMP_COMMITS = {
    "pokeemerald": "6794a61d4d2d1efdc5a8002bd0fd05ac2a06f516",
    "pokefirered": "ce6406d8c2eaf46d543c8a2606de0c3cb1951982",
    "pokeemerald-sym": "34801648e774770df81fe27968075429778ebe31",
    "pokefirered-sym": "3b401eaf14f193946899eb7c056d5ac02a470126",
}

GAMES = {
    "em":   dict(decomp="pokeemerald", sym="pokeemerald-sym/pokeemerald.sym", family="em", defines=[]),
    "fr10": dict(decomp="pokefirered", sym="pokefirered-sym/pokefirered.sym", family="frlg",
                 defines=["FIRERED", "REVISION=0", "ENGLISH"]),
    "fr11": dict(decomp="pokefirered", sym="pokefirered-sym/pokefirered_rev1.sym", family="frlg",
                 defines=["FIRERED", "REVISION=1", "ENGLISH"]),
    "lg10": dict(decomp="pokefirered", sym="pokefirered-sym/pokeleafgreen.sym", family="frlg",
                 defines=["LEAFGREEN", "REVISION=0", "ENGLISH"]),
    "lg11": dict(decomp="pokefirered", sym="pokefirered-sym/pokeleafgreen_rev1.sym", family="frlg",
                 defines=["LEAFGREEN", "REVISION=1", "ENGLISH"]),
}

CFLAGS = ["-mthumb", "-mthumb-interwork", "-mlong-calls", "-O2", "-mabi=apcs-gnu", "-mtune=arm7tdmi",
          "-march=armv4t", "-fno-toplevel-reorder", "-ffreestanding", "-fno-common", "-g",
          "-DMODERN=1", "-Wno-pointer-to-int-cast", "-Werror=implicit-function-declaration"]

# Struct sizes that must match the ROM: (symbol, C element type, element count expression)
LAYOUT_CHECKS = [
    ("gBattleMoves", "struct BattleMove", "MOVES_COUNT"),
    ("gBattleMons", "struct BattlePokemon", "MAX_BATTLERS_COUNT"),
    ("gProtectStructs", "struct ProtectStruct", "MAX_BATTLERS_COUNT"),
    ("gSpecialStatuses", "struct SpecialStatus", "MAX_BATTLERS_COUNT"),
    ("gDisableStructs", "struct DisableStruct", "MAX_BATTLERS_COUNT"),
    ("gEnigmaBerries", "struct BattleEnigmaBerry", "MAX_BATTLERS_COUNT"),
]
LAYOUT_INCLUDES = ['"global.h"', '"battle.h"', '"pokemon.h"', '"constants/moves.h"']

# ---------------------------------------------------------------------------
# Feature definitions
# ---------------------------------------------------------------------------

# Shared helper for the split: reads the category byte the randomizer writes at
# +9 of each 12-byte gBattleMoves entry (0 physical, 1 special, 2 status). For
# status-category moves the vanilla type rule is kept, so anything unusual
# behaves exactly as before.
SPLIT_HELPER = r"""
#include <stddef.h>
_Static_assert(sizeof(struct BattleMove) == 12, "BattleMove must be 12 bytes as in the ROM");
_Static_assert(offsetof(struct BattleMove, flags) == 8, "category byte must be the first padding byte");
#define QOL_MOVE_CATEGORY_OFFSET 9
static inline bool32 Qol_IsPhysical(u16 move, u8 type)
{
    u8 category = ((const u8 *)&gBattleMoves[move])[QOL_MOVE_CATEGORY_OFFSET];
    if (category == 0)
        return TRUE;
    if (category == 1)
        return FALSE;
    return IS_TYPE_PHYSICAL(type);
}
"""

WEATHER_START = "        // Are effects of weather negated with cloud nine or air lock\n"
WEATHER_END = "    }\n\n    return damage + 2;"

DAMAGE_EDITS = [
    # Type-boosting held items raise the stat the move actually uses.
    ("replace",
     "            if (IS_TYPE_PHYSICAL(type))\n                attack = (attack * (attackerHoldEffectParam + 100)) / 100;",
     "            if (Qol_IsPhysical(move, type))\n                attack = (attack * (attackerHoldEffectParam + 100)) / 100;"),
    # Thick Fat halves whichever attacking stat a Fire/Ice move uses.
    ("replace",
     "    if (defender->ability == ABILITY_THICK_FAT && (type == TYPE_FIRE || type == TYPE_ICE))\n        spAttack /= 2;",
     "    if (defender->ability == ABILITY_THICK_FAT && (type == TYPE_FIRE || type == TYPE_ICE))\n"
     "    {\n        if (Qol_IsPhysical(move, type))\n            attack /= 2;\n        else\n            spAttack /= 2;\n    }"),
    # Choose the damage formula by the move's category instead of its type.
    ("replace", "    if (IS_TYPE_PHYSICAL(type))\n    {",
     "    if (type != TYPE_MYSTERY && Qol_IsPhysical(move, type))\n    {"),
    ("replace", "    if (IS_TYPE_SPECIAL(type))\n    {",
     "    if (type != TYPE_MYSTERY && !Qol_IsPhysical(move, type))\n    {"),
    # Weather and Flash Fire were only applied in the special branch, because
    # Fire and Water moves were always special. Apply them to both categories,
    # so physical Fire/Water moves (Fire Punch, Waterfall...) are affected.
    ("move", WEATHER_START, WEATHER_END, "    return damage + 2;"),
]

DATAHP_EDITS = [
    ("replace", "if (IS_TYPE_PHYSICAL(moveType) && !(gHitMarker",
     "if (Qol_IsPhysical(gCurrentMove, moveType) && !(gHitMarker"),
    ("replace", "else if (!IS_TYPE_PHYSICAL(moveType) && !(gHitMarker",
     "else if (!Qol_IsPhysical(gCurrentMove, moveType) && !(gHitMarker"),
]

ACCURACY_EDITS = [
    ("replace", "ABILITY_HUSTLE && IS_TYPE_PHYSICAL(type)", "ABILITY_HUSTLE && Qol_IsPhysical(move, type)"),
]

ACCURACY_STATICS = """
bool8 JumpIfMoveAffectedByProtect(u16 move);
bool8 AccuracyCalcHelper(u16 move);
void JumpIfMoveFailed(u8 adder, u16 move);
void CheckWonderGuardAndLevitate(void);
extern const struct StatFractions sAccuracyStageRatios[];
"""


# --- Expanded Items pocket -------------------------------------------------
# In SaveBlock1 the PC item storage sits directly before the Items pocket:
#   Emerald  pcItems[50] @0x498, bagPocket_Items[30] @0x560 -> 80 slots
#   FR/LG    pcItems[30] @0x298, bagPocket_Items[42] @0x310 -> 72 slots
# The Items pocket is pointed at pcItems with the combined capacity. The save
# format is unchanged. The PC's Item Storage is turned off (its slots now
# belong to the bag), and items that used to go to the PC go to the bag.

POCKET_HELPER = r"""
#include <stddef.h>
#define QOL_ITEMS_POCKET_COUNT (PC_ITEMS_COUNT + BAG_ITEMS_COUNT)
_Static_assert(offsetof(struct SaveBlock1, bagPocket_Items)
               == offsetof(struct SaveBlock1, pcItems) + PC_ITEMS_COUNT * sizeof(struct ItemSlot),
               "PC item storage must sit directly before the Items pocket");
_Static_assert(QOL_ITEMS_POCKET_COUNT < 256, "pocket capacity is a u8");
"""

POCKET_TEXT = {"sQolText_ItemStorageMoved": "Stored items are now kept in\nthe BAG's ITEMS POCKET."}

# Link snapshots (LoadPlayerBag/SavePlayerBag) only copy the original 30/42 Items
# slots. SavePlayerBag then re-keys every slot of every pocket from the old
# encryption key to the current one. The slots borrowed from the PC were not
# restored from the snapshot, so they are moved to the old key first; the
# re-key then brings them back unchanged.
SAVE_BAG_EDITS = [
    ("replace", "    // save player items.\n",
     "    // QoL expanded pocket: see build_gen3.py.\n"
     "    for (i = 0; i < PC_ITEMS_COUNT; i++)\n"
     "        gSaveBlock1Ptr->pcItems[i].quantity ^= (u16)(gSaveBlock2Ptr->encryptionKey ^ gLastEncryptionKey);\n\n"
     "    // save player items.\n"),
]

# Teachy TV (FR/LG) empties the bag for its demos and restores it afterwards.
# The borrowed PC slots must be saved, emptied and restored too, or demo items
# would be left behind in them.
FR_BACKUP_EDITS = [
    ("replace", "AllocZeroed(sizeof(struct BagSlots));",
     "AllocZeroed(sizeof(struct BagSlots) + sizeof(gSaveBlock1Ptr->pcItems));"),
    ("replace",
     "    memcpy(sBackupPlayerBag->bagPocket_Items, gSaveBlock1Ptr->bagPocket_Items, BAG_ITEMS_COUNT * sizeof(struct ItemSlot));\n",
     "    memcpy(sBackupPlayerBag->bagPocket_Items, gSaveBlock1Ptr->bagPocket_Items, BAG_ITEMS_COUNT * sizeof(struct ItemSlot));\n"
     "    memcpy(QOL_PC_BACKUP, gSaveBlock1Ptr->pcItems, sizeof(gSaveBlock1Ptr->pcItems));\n"),
    ("replace", "    ClearItemSlots(gSaveBlock1Ptr->bagPocket_Items, BAG_ITEMS_COUNT);\n",
     "    ClearItemSlots(gSaveBlock1Ptr->bagPocket_Items, BAG_ITEMS_COUNT);\n"
     "    ClearItemSlots(gSaveBlock1Ptr->pcItems, PC_ITEMS_COUNT);\n"),
]
FR_RESTORE_EDITS = [
    ("replace",
     "    memcpy(gSaveBlock1Ptr->bagPocket_Items, sBackupPlayerBag->bagPocket_Items, BAG_ITEMS_COUNT * sizeof(struct ItemSlot));\n",
     "    memcpy(gSaveBlock1Ptr->bagPocket_Items, sBackupPlayerBag->bagPocket_Items, BAG_ITEMS_COUNT * sizeof(struct ItemSlot));\n"
     "    memcpy(gSaveBlock1Ptr->pcItems, QOL_PC_BACKUP, sizeof(gSaveBlock1Ptr->pcItems));\n"),
]
FR_BACKUP_STATICS = """
extern struct BagSlots *sBackupPlayerBag;
#define QOL_PC_BACKUP ((struct ItemSlot *)(sBackupPlayerBag + 1))
"""

EXPANDED_POCKET_FUNCTIONS = [
    dict(src="src/item.c", name={"em": "SetBagItemsPointers", "frlg": "SetBagPocketsPointers"},
         helper=POCKET_HELPER,
         edits={"em": [("replace",
                        "gBagPockets[ITEMS_POCKET].itemSlots = gSaveBlock1Ptr->bagPocket_Items;\n"
                        "    gBagPockets[ITEMS_POCKET].capacity = BAG_ITEMS_COUNT;",
                        "gBagPockets[ITEMS_POCKET].itemSlots = gSaveBlock1Ptr->pcItems;\n"
                        "    gBagPockets[ITEMS_POCKET].capacity = QOL_ITEMS_POCKET_COUNT;")],
                "frlg": [("replace",
                          "gBagPockets[POCKET_ITEMS - 1].itemSlots = gSaveBlock1Ptr->bagPocket_Items;\n"
                          "    gBagPockets[POCKET_ITEMS - 1].capacity = BAG_ITEMS_COUNT;",
                          "gBagPockets[POCKET_ITEMS - 1].itemSlots = gSaveBlock1Ptr->pcItems;\n"
                          "    gBagPockets[POCKET_ITEMS - 1].capacity = QOL_ITEMS_POCKET_COUNT;")]}),
    # Everything that used to go to the PC (new-game Potion, give-item fallback,
    # the addpcitem script command) goes to the bag.
    dict(src="src/item.c", name="AddPCItem",
         body="bool8 AddPCItem(u16 itemId, u16 count)\n{\n    return AddBagItem(itemId, count);\n}\n"),
    # The PC no longer holds items; the bag check covers them.
    dict(src="src/item.c", name="CheckPCHasItem",
         body="bool8 CheckPCHasItem(u16 itemId, u16 count)\n{\n    return FALSE;\n}\n"),
    dict(src="src/load_save.c", name="SavePlayerBag", edits=SAVE_BAG_EDITS, structs=["LoadedSaveData"],
         statics="extern struct LoadedSaveData gLoadedSaveData;\nextern u32 gLastEncryptionKey;\n"),
    # Bag list buffers: room for the bigger pocket plus the CANCEL entry.
    dict(src="src/item_menu.c", name={"em": "AllocateBagItemListBuffers", "frlg": "TryAllocListMenuBuffers"},
         helper=POCKET_HELPER,
         statics={"em": "extern void *sListBuffer1;\nextern void *sListBuffer2;\n"
                        "#define QOL_LIST_COUNT (max(BAG_TMHM_COUNT, max(BAG_BERRIES_COUNT, QOL_ITEMS_POCKET_COUNT)) + 1)\n",
                  "frlg": "extern struct ListMenuItem *sListMenuItems;\nextern u8 (*sListMenuItemStrings)[19];\n"},
         sym_hints={"em": {}, "frlg": {"sListMenuItems": "sListMenuItemStrings"}},
         body={"em": "void AllocateBagItemListBuffers(void)\n{\n"
                     "    sListBuffer1 = Alloc(QOL_LIST_COUNT * sizeof(struct ListMenuItem));\n"
                     "    sListBuffer2 = Alloc(QOL_LIST_COUNT * (ITEM_NAME_LENGTH + 10));\n}\n"},
         edits={"frlg": [("replace", "sListMenuItems = Alloc((BAG_ITEMS_COUNT + 1)",
                          "sListMenuItems = Alloc((QOL_ITEMS_POCKET_COUNT + 1)"),
                         ("replace", "sListMenuItemStrings = Alloc((BAG_ITEMS_COUNT + 1)",
                          "sListMenuItemStrings = Alloc((QOL_ITEMS_POCKET_COUNT + 1)")]}),
    # PC > Item Storage now shows a message instead (same path as an empty Mailbox).
    dict(src="src/player_pc.c", name={"em": "PlayerPC_ItemStorage", "frlg": "Task_PlayerPcItemStorage"},
         strings=POCKET_TEXT,
         statics={"em": "", "frlg": "void Task_ReturnToTopMenu(u8 taskId);\n"},
         body={"em": "void PlayerPC_ItemStorage(u8 taskId)\n{\n"
                     "    DisplayItemMessageOnField(taskId, sQolText_ItemStorageMoved, ReshowPlayerPC);\n}\n",
               "frlg": "void Task_PlayerPcItemStorage(u8 taskId)\n{\n"
                       "    DisplayItemMessageOnField(taskId, FONT_NORMAL, sQolText_ItemStorageMoved, Task_ReturnToTopMenu);\n}\n"}),
    dict(src="src/item_menu.c", name="BackUpPlayerBag", families=("frlg",), edits=FR_BACKUP_EDITS,
         structs=["BagSlots"], statics=FR_BACKUP_STATICS),
    dict(src="src/item_menu.c", name="RestorePlayerBag", families=("frlg",), edits=FR_RESTORE_EDITS,
         structs=["BagSlots"], statics=FR_BACKUP_STATICS),
]

# --- HMs from the bag ------------------------------------------------------
# Owning the HM (plus the usual badge) is enough to use its field move.
#  * checkpartymove (Cut, Strength, Rock Smash, Surf, Waterfall, Dive scripts):
#    when nobody knows the move but the HM is in the bag, report a party member
#    anyway: preferably one that could learn the HM, otherwise the first non-egg.
#    That Pokemon is shown and named by the field effect.
#  * PartyHasMonWithSurf (walking into water, FR/LG fast water): HM03 counts.
#  * Party menu: FLY and FLASH are offered for any Pokemon when the HM is in the
#    bag. The game's own badge checks and field-move flows are reused. Teaching
#    the HM from the bag still works as before.

HM_ITEM_HELPER = r"""
static const u16 sQolHmForMove[][2] = {
    {MOVE_CUT, ITEM_HM01}, {MOVE_FLY, ITEM_HM02}, {MOVE_SURF, ITEM_HM03}, {MOVE_STRENGTH, ITEM_HM04},
    {MOVE_FLASH, ITEM_HM05}, {MOVE_ROCK_SMASH, ITEM_HM06}, {MOVE_WATERFALL, ITEM_HM07}, {MOVE_DIVE, ITEM_HM08},
};

static void Qol_HmFromBag(u16 move)
{
    u32 i, item = ITEM_NONE;
    s32 chosen = -1;

    for (i = 0; i < ARRAY_COUNT(sQolHmForMove); i++)
    {
        if (sQolHmForMove[i][0] == move)
            item = sQolHmForMove[i][1];
    }
    if (item == ITEM_NONE || !CheckBagHasItem(item, 1))
        return;
    for (i = 0; i < PARTY_SIZE; i++)
    {
        if (GetMonData(&gPlayerParty[i], MON_DATA_SPECIES, NULL) == SPECIES_NONE)
            break;
        if (GetMonData(&gPlayerParty[i], MON_DATA_IS_EGG))
            continue;
        if (CanMonLearnTMHM(&gPlayerParty[i], item - ITEM_TM01))
        {
            chosen = i;
            break;
        }
        if (chosen < 0)
            chosen = i;
    }
    if (chosen >= 0)
    {
        gSpecialVar_Result = chosen;
        gSpecialVar_0x8004 = GetMonData(&gPlayerParty[chosen], MON_DATA_SPECIES, NULL);
    }
}
"""

FIELD_MOVES_HELPER = r"""
static const u16 sQolBagFieldMoves[][3] = {
    {MOVE_FLY, ITEM_HM02, FIELD_MOVE_FLY},
    {MOVE_FLASH, ITEM_HM05, FIELD_MOVE_FLASH},
};

static void Qol_AddBagFieldMoves(struct Pokemon *mon)
{
    u32 k;

    if (GetMonData(mon, MON_DATA_IS_EGG))
        return;
    for (k = 0; k < ARRAY_COUNT(sQolBagFieldMoves); k++)
    {
        // Keep room for SWITCH, ITEM and CANCEL in the 8-entry action list.
        if (sPartyMenuInternal->numActions + 1 + 3 > ARRAY_COUNT(sPartyMenuInternal->actions))
            break;
        if (!MonKnowsMove(mon, sQolBagFieldMoves[k][0]) && CheckBagHasItem(sQolBagFieldMoves[k][1], 1))
            AppendToList(sPartyMenuInternal->actions, &sPartyMenuInternal->numActions,
                         sQolBagFieldMoves[k][2] + QOL_FIELD_MOVES_BASE);
    }
}
"""

HMS_FROM_BAG_FUNCTIONS = [
    dict(src="src/scrcmd.c", name="ScrCmd_checkpartymove", helper=HM_ITEM_HELPER,
         includes=["item.h", "pokemon.h", "constants/items.h", "constants/moves.h"],
         edits={"em": [("replace", "    return FALSE;\n}", "    if (gSpecialVar_Result == PARTY_SIZE)\n"
                        "        Qol_HmFromBag(move);\n    return FALSE;\n}")],
                "frlg": [("replace", "    return FALSE;\n}", "    if (gSpecialVar_Result == PARTY_SIZE)\n"
                          "        Qol_HmFromBag(moveId);\n    return FALSE;\n}")]}),
    dict(src="src/field_player_avatar.c", name="PartyHasMonWithSurf",
         skip_includes=["wild_encounter.h"],  # needs a header generated by the decomp's build
         includes=["item.h", "constants/items.h"],
         edits=[("replace", "                return TRUE;\n        }\n",
                 "                return TRUE;\n        }\n"
                 "        if (CheckBagHasItem(ITEM_HM03, 1))\n            return TRUE;\n")]),
    dict(src="src/party_menu.c", name="SetPartyMonFieldSelectionActions", helper=FIELD_MOVES_HELPER,
         includes=["item.h", "start_menu.h", "constants/items.h", "constants/moves.h"],
         structs=["PartyMenuInternal"],
         enums={"em": [("src/party_menu.c", "MENU_FIELD_MOVES"), ("src/party_menu.c", "FIELD_MOVE_FLY")],
                "frlg": [("src/data/party_menu.h", "CURSOR_OPTION_FIELD_MOVES")]},
         statics={"em": "extern struct PartyMenuInternal *sPartyMenuInternal;\nextern const u16 sFieldMoves[];\n"
                        "#define QOL_FIELD_MOVES_BASE MENU_FIELD_MOVES\n",
                  "frlg": "extern struct PartyMenuInternal *sPartyMenuInternal;\nextern const u16 sFieldMoves[];\n"
                          "#define QOL_FIELD_MOVES_BASE CURSOR_OPTION_FIELD_MOVES\n"},
         edits={"em": [("replace", "\n    if (!InBattlePike())",
                        "\n    Qol_AddBagFieldMoves(&mons[slotId]);\n\n    if (!InBattlePike())")],
                "frlg": [("replace", "    if (GetMonData(&mons[1], MON_DATA_SPECIES) != SPECIES_NONE)",
                          "    Qol_AddBagFieldMoves(&mons[slotId]);\n"
                          "    if (GetMonData(&mons[1], MON_DATA_SPECIES) != SPECIES_NONE)")]}),
]


# --- Script list menu (bonus picker, catalog clerk) ----------------------------
# A scrollable list that randomizer-written scripts open with:
#     setvar 0x8004, <list address & 0xFFFF>
#     setvar 0x8005, <list address >> 16>
#     callnative Qol_ShowList
#     waitstate
# VAR_RESULT is the chosen item's id, or 0xFFFF when B is pressed. The list is
# data the randomizer writes (struct QolList below). Labels are ordinary text.

LIST_MENU_INCLUDES = ["global.h", "main.h", "malloc.h", "task.h", "window.h", "text.h", "list_menu.h", "menu.h",
                      "menu_helpers.h", "script.h", "sound.h", "event_data.h", "constants/songs.h"]

LIST_MENU_HELPER = r"""
#define QOL_LIST_CANCEL 0xFFFF
#define QOL_LIST_MAX_SHOWN 6

struct QolListItem
{
    const u8 *label;
    u16 id;
    u16 unused;
};

struct QolList
{
    const struct QolListItem *items;
    u16 count;
    u16 unused;
};

_Static_assert(sizeof(struct QolListItem) == 8, "QolListItem layout is shared with the randomizer");
_Static_assert(sizeof(struct QolList) == 8, "QolList layout is shared with the randomizer");

struct QolListState
{
    u16 scrollOffset; // read by the scroll arrows every frame
    u16 unused;
    struct ListMenuItem items[];
};

#ifdef QOL_FAMILY_EM
#define QOL_ITEM_LABEL name
#define QOL_ITEM_ID id
#define QOL_ROW_PIXELS 16
#define QOL_WINDOW_BASE_BLOCK 0x64
#define QOL_UP_TEXT_Y 1
#define QOL_LETTER_SPACING 0
#define Qol_DrawWindowBorder(windowId) SetStandardWindowBorderStyle(windowId, FALSE)
#else
#define QOL_ITEM_LABEL label
#define QOL_ITEM_ID index
#define QOL_ROW_PIXELS 14
#define QOL_WINDOW_BASE_BLOCK 0x038
#define QOL_UP_TEXT_Y 0
#define QOL_LETTER_SPACING 1
#define Qol_DrawWindowBorder(windowId) SetStdWindowBorderStyle(windowId, FALSE)
#endif

enum { tListTaskId, tWindowId, tCount, tShown, tArrowTaskId, tLeft, tWidth, tHeight, tState, tStateHi };

static struct QolListState *Qol_ListState(u8 taskId)
{
    return (struct QolListState *)GetWordTaskArg(taskId, tState);
}

static void Qol_ListClose(u8 taskId)
{
    s16 *data = gTasks[taskId].data;
    u8 windowId = data[tWindowId];

    if (data[tShown] < data[tCount])
        RemoveScrollIndicatorArrowPair(data[tArrowTaskId]);
    DestroyListMenuTask(data[tListTaskId], NULL, NULL);
    Free(Qol_ListState(taskId));
    ClearStdWindowAndFrameToTransparent(windowId, TRUE);
    FillWindowPixelBuffer(windowId, PIXEL_FILL(0));
    ClearWindowTilemap(windowId);
    CopyWindowToVram(windowId, COPYWIN_GFX);
    RemoveWindow(windowId);
    DestroyTask(taskId);
    ScriptContext_Enable();
}

static void Qol_ListTask(u8 taskId)
{
    s32 input = ListMenu_ProcessInput(gTasks[taskId].data[tListTaskId]);

    if (input == -1) // nothing chosen yet
        return;
    gSpecialVar_Result = (input == -2) ? QOL_LIST_CANCEL : (u16)input;
    PlaySE(SE_SELECT);
    Qol_ListClose(taskId);
}

static void Qol_ListMoveCursor(s32 itemId, bool8 onInit, struct ListMenu *list)
{
    u8 taskId;

    if (onInit)
        return;
    PlaySE(SE_SELECT);
    taskId = FindTaskIdByFunc(Qol_ListTask);
    if (taskId != TASK_NONE)
        ListMenuGetScrollAndRow(gTasks[taskId].data[tListTaskId], &Qol_ListState(taskId)->scrollOffset, NULL);
}

// Used when the list can't be shown: the script is resumed one frame later,
// after its waitstate has run.
static void Qol_ListResumeScript(u8 taskId)
{
    DestroyTask(taskId);
    ScriptContext_Enable();
}
"""

LIST_MENU_BODY = r"""
void ShowList(void)
{
    const struct QolList *list = (const struct QolList *)(gSpecialVar_0x8004 | ((u32)gSpecialVar_0x8005 << 16));
    struct QolListState *state;
    struct ListMenuTemplate menu = {0};
    struct WindowTemplate window = {0};
    s32 i, width = 0;
    u8 taskId;
    s16 *data;

    state = (list->count == 0) ? NULL
          : AllocZeroed(sizeof(*state) + list->count * sizeof(struct ListMenuItem));
    if (state == NULL)
    {
        gSpecialVar_Result = QOL_LIST_CANCEL;
        CreateTask(Qol_ListResumeScript, 80);
        return;
    }
    for (i = 0; i < list->count; i++)
    {
        s32 itemWidth = GetStringWidth(FONT_NORMAL, list->items[i].label, QOL_LETTER_SPACING);
        state->items[i].QOL_ITEM_LABEL = list->items[i].label;
        state->items[i].QOL_ITEM_ID = list->items[i].id;
        if (itemWidth > width)
            width = itemWidth;
    }

    taskId = CreateTask(Qol_ListTask, 8);
    data = gTasks[taskId].data;
    SetWordTaskArg(taskId, tState, (u32)state);
    data[tCount] = list->count;
    data[tShown] = min(list->count, QOL_LIST_MAX_SHOWN);
    data[tLeft] = 1;
    data[tWidth] = min((width + 9) / 8 + 1, 27);
    data[tHeight] = (data[tShown] * QOL_ROW_PIXELS + 7) / 8;

    window.bg = 0;
    window.tilemapLeft = data[tLeft];
    window.tilemapTop = 1;
    window.width = data[tWidth];
    window.height = data[tHeight];
    window.paletteNum = 15;
    window.baseBlock = QOL_WINDOW_BASE_BLOCK;
    data[tWindowId] = AddWindow(&window);
    Qol_DrawWindowBorder(data[tWindowId]);

    menu.items = state->items;
    menu.moveCursorFunc = Qol_ListMoveCursor;
    menu.itemPrintFunc = NULL;
    menu.totalItems = data[tCount];
    menu.maxShowed = data[tShown];
    menu.windowId = data[tWindowId];
    menu.header_X = 0;
    menu.item_X = 8;
    menu.cursor_X = 0;
    menu.upText_Y = QOL_UP_TEXT_Y;
    menu.cursorPal = 2;
    menu.fillValue = 1;
    menu.cursorShadowPal = 3;
    menu.lettersSpacing = QOL_LETTER_SPACING;
    menu.itemVerticalPadding = 0;
    menu.scrollMultiple = 0;
    menu.fontId = FONT_NORMAL;
    menu.cursorKind = 0;
    data[tListTaskId] = ListMenuInit(&menu, 0, 0);

    if (data[tShown] < data[tCount])
    {
        struct ScrollArrowsTemplate arrows = {0};
        arrows.firstArrowType = SCROLL_ARROW_UP;
        arrows.secondArrowType = SCROLL_ARROW_DOWN;
        arrows.firstX = arrows.secondX = 4 * data[tWidth] + 8 * data[tLeft];
        arrows.firstY = 8;
        arrows.secondY = 8 * data[tHeight] + 10;
        arrows.fullyUpThreshold = 0;
        arrows.fullyDownThreshold = data[tCount] - data[tShown];
        arrows.tileTag = 2000;
        arrows.palTag = 100;
        arrows.palNum = 0;
        data[tArrowTaskId] = AddScrollIndicatorArrowPair(&arrows, &state->scrollOffset);
    }
    PutWindowTilemap(data[tWindowId]);
    CopyWindowToVram(data[tWindowId], COPYWIN_FULL);
}
"""

SCRIPT_LIST_MENU_FUNCTIONS = [
    dict(name="ShowList", hook=False, includes=LIST_MENU_INCLUDES,
         skip_includes=[], helper=LIST_MENU_HELPER, body=LIST_MENU_BODY,
         statics={"em": "", "frlg": '#include "new_menu_helpers.h"\n#include "menu_indicators.h"\n'}),
]

# --- Catalog prices --------------------------------------------------------------
# While the catalog clerk's mart is open, the clerk's script sets VAR_0x800B to
# QOL_CATALOG_MAGIC, and every price reads as 1. Other marts are unaffected.
CATALOG_PRICE_HELPER = r"""
#define QOL_CATALOG_MAGIC 0xCA7A
#define QOL_CATALOG_PRICE 1
"""

CATALOG_PRICE_FUNCTIONS = [
    dict(src="src/item.c", name={"em": "GetItemPrice", "frlg": "ItemId_GetPrice"}, helper=CATALOG_PRICE_HELPER,
         includes=["event_data.h"],
         statics="u16 SanitizeItemId(u16 itemId);\n",
         edits=[("replace", "{\n    return gItems[SanitizeItemId(itemId)].price;",
                 "{\n    if (gSpecialVar_0x800B == QOL_CATALOG_MAGIC)\n        return QOL_CATALOG_PRICE;\n"
                 "    return gItems[SanitizeItemId(itemId)].price;")]),
]

FEATURES = {
    "physical_special_split": dict(
        base=0x08F00000,
        functions=[
            dict(src="src/pokemon.c", name="CalculateBaseDamage", edits=DAMAGE_EDITS, helper=SPLIT_HELPER,
                 defines={"em": ["APPLY_STAT_MOD"], "frlg": ["APPLY_STAT_MOD", "ShouldGetStatBadgeBoost"]},
                 statics={"em": "bool8 ShouldGetStatBadgeBoost(u16 badgeFlag, u8 battler);\n", "frlg": ""},
                 sized_arrays=[("sHoldEffectToType", "const u8", 2)]),
            dict(src="src/battle_script_commands.c", name="Cmd_datahpupdate", edits=DATAHP_EDITS,
                 helper=SPLIT_HELPER),
            dict(src="src/battle_script_commands.c", name="Cmd_accuracycheck", edits=ACCURACY_EDITS,
                 helper=SPLIT_HELPER, structs=["StatFractions"],
                 statics={"em": ACCURACY_STATICS, "frlg": ACCURACY_STATICS}),
        ],
    ),
    # Each feature has its own 64 KB slot so the patches can be combined freely.
    "expanded_bag_pockets": dict(base=0x08F10000, functions=EXPANDED_POCKET_FUNCTIONS),
    "hms_from_bag": dict(base=0x08F20000, functions=HMS_FROM_BAG_FUNCTIONS),
    "script_list_menu": dict(base=0x08F30000, functions=SCRIPT_LIST_MENU_FUNCTIONS, exports=["Qol_ShowList"]),
    "catalog_prices": dict(base=0x08F40000, functions=CATALOG_PRICE_FUNCTIONS),
}

# ---------------------------------------------------------------------------
# Source extraction
# ---------------------------------------------------------------------------


def read_text(path):
    return Path(path).read_text(encoding="utf-8").replace("\r\n", "\n")


def extract_function(src, name):
    m = re.search(r"^(?:static\s+)?[\w\s\*]+?\b" + re.escape(name) + r"\([^;{]*\)\s*\n\{", src, re.M)
    if not m:
        raise SystemExit("function %s not found" % name)
    end = src.index("\n}\n", m.end()) + 3
    return src[m.start():end]


def extract_define(src, name):
    m = re.search(r"^#define " + re.escape(name) + r"\b.*$", src, re.M)
    if not m:
        raise SystemExit("#define %s not found" % name)
    lines, pos = [], m.start()
    for line in src[pos:].split("\n"):
        lines.append(line)
        if not line.rstrip().endswith("\\"):
            break
    return "\n".join(lines) + "\n"


def extract_struct(src, name):
    m = re.search(r"^struct " + re.escape(name) + r"\s*\n\{.*?^\};\n", src, re.M | re.S)
    if not m:
        raise SystemExit("struct %s not found" % name)
    return m.group(0)


def apply_edits(text, edits, where):
    for edit in edits:
        if edit[0] == "replace":
            _, old, new = edit
            n = text.count(old)
            if n != 1:
                raise SystemExit("%s: edit expected 1 match, found %d:\n%s" % (where, n, old))
            text = text.replace(old, new)
        elif edit[0] == "move":
            _, start, end, before = edit
            if text.count(start) != 1:
                raise SystemExit("%s: move start not unique" % where)
            i = text.index(start)
            j = text.index(end, i)
            block = text[i:j]
            text = text[:i] + text[j:]
            if text.count(before) != 1:
                raise SystemExit("%s: move target not unique" % where)
            k = text.index(before)
            text = text[:k] + block + "\n" + text[k:]
        else:
            raise SystemExit("unknown edit " + edit[0])
    return text


def per_family(value, family, default=None):
    """Spec values may be given once or as {family: value}."""
    if isinstance(value, dict):
        return value.get(family, default)
    return default if value is None else value


def fn_name(fn, family):
    return per_family(fn["name"], family)


def extract_enum(src, name):
    m = re.search(r"^enum\s*\w*\s*\{[^}]*\b" + re.escape(name) + r"\b[^}]*\};\n", src, re.M)
    if not m:
        raise SystemExit("enum containing %s not found" % name)
    return m.group(0)


_CHARMAPS = {}


def load_charmap(decomp_dir):
    """Text encoding from the decomp's charmap.txt ('A' = BB style lines)."""
    if decomp_dir not in _CHARMAPS:
        table = {}
        for line in read_text(decomp_dir / "charmap.txt").split("\n"):
            m = re.match(r"^'((?:\\.|[^'\\])+)'\s*=\s*((?:[0-9A-Fa-f]{2}\s*)+)", line)
            if not m:
                continue
            key = m.group(1)
            key = {"\\n": "\n", "\\'": "'", "\\\\": "\\"}.get(key, key)
            if len(key) == 1 and key not in table:
                table[key] = bytes(int(b, 16) for b in m.group(2).split())
        _CHARMAPS[decomp_dir] = table
    return _CHARMAPS[decomp_dir]


def encode_text(decomp_dir, text):
    table = load_charmap(decomp_dir)
    out = bytearray()
    for ch in text:
        if ch not in table:
            raise SystemExit("character %r has no Gen 3 encoding" % ch)
        out += table[ch]
    out.append(0xFF)  # EOS
    return bytes(out)


def generate_source(fn, game, decomp_dir, syms):
    family = game["family"]
    name = fn_name(fn, family)
    src = read_text(decomp_dir / fn["src"]) if fn.get("src") else ""
    # Keep only real headers. Source files also #include data tables from src/data/,
    # which would define a second copy of ROM data inside the patch.
    includes = ""
    for line in src.split("\n"):
        m = re.match(r'#include "(.+)"', line)
        if m and m.group(1) in fn.get("skip_includes", ()):
            continue
        if m and any((d / m.group(1)).exists() for d in
                     (decomp_dir / "include", decomp_dir / "gflib", HERE / "stub_include")):
            includes += line + "\n"
    for extra in fn.get("includes", []):
        includes += '#include "%s"\n' % extra
    out = ["// GENERATED by build_gen3.py from %s (%s). Do not edit.\n" % (fn.get("src") or "new code", name),
           includes]
    for d in per_family(fn.get("defines"), family, []):
        out.append(extract_define(src, d))
    for enum_src, enum_name in per_family(fn.get("enums"), family, []):
        out.append(extract_enum(read_text(decomp_dir / enum_src), enum_name))
    for s in per_family(fn.get("structs"), family, []):
        out.append(extract_struct(src, s))
    out.append(per_family(fn.get("statics"), family, ""))
    for arr, ctype, inner in fn.get("sized_arrays", []):
        size = syms[arr][1]
        out.append("extern %s %s[%d][%d];\n" % (ctype, arr, size // inner, inner))
    for sname, text in fn.get("strings", {}).items():
        data = encode_text(decomp_dir, text)
        out.append("static const u8 %s[] = {%s};  // \"%s\"\n"
                   % (sname, ", ".join("0x%02X" % b for b in data), text.replace("\n", "\\n")))
    out.append(fn.get("helper", ""))
    hand_written = per_family(fn.get("body"), family)
    if hand_written is not None:
        body = hand_written.strip("\n") + "\n"
    else:
        body = extract_function(src, name)
        body = apply_edits(body, per_family(fn.get("edits"), family, []), name)
    # Rename and make global so the linker can find it.
    body = re.sub(r"^static\s+", "", body, count=1)
    if body.count(name + "(") < 1:
        raise SystemExit("%s: function body does not define %s" % (fn.get("src"), name))
    body = body.replace(name + "(", "Qol_" + name + "(", 1)
    out.append(body)
    return "\n".join(out)

# ---------------------------------------------------------------------------
# Toolchain helpers
# ---------------------------------------------------------------------------


class Toolchain:
    def __init__(self, tools):
        bins = list((tools / "armgcc").glob("*/bin"))
        if not bins:
            raise SystemExit("arm-none-eabi toolchain not found under %s" % (tools / "armgcc"))
        self.bin = bins[0]

    def tool(self, name):
        exe = self.bin / ("arm-none-eabi-" + name + (".exe" if os.name == "nt" else ""))
        return str(exe)

    def run(self, name, *args):
        r = subprocess.run([self.tool(name)] + [str(a) for a in args], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit("%s failed:\n%s%s" % (name, r.stdout, r.stderr))
        return r.stdout.replace("\r", "")


def load_syms(path):
    """name -> (address, size). Static names used by more than one file are kept
    in syms.duplicates and must be resolved with a "sym_hints" anchor."""
    syms = SymbolTable()
    for line in read_text(path).split("\n"):
        parts = line.split()
        if len(parts) == 4:
            entry = (int(parts[0], 16), int(parts[2], 16))
            name = parts[3]
            if name in syms and syms[name][0] != entry[0]:
                syms.duplicates.setdefault(name, [syms[name]]).append(entry)
            syms[name] = entry
    return syms


class SymbolTable(dict):
    def __init__(self):
        super().__init__()
        self.duplicates = {}

    def resolve(self, name, hints):
        """Address/size of name. A duplicated name picks the copy nearest its anchor symbol,
        which must be another static from the same source file."""
        if name not in self.duplicates:
            return self[name]
        if name not in hints:
            raise SystemExit("symbol %s is defined %d times; add a sym_hints anchor"
                             % (name, len(self.duplicates[name])))
        anchor = self[hints[name]][0]
        return min(self.duplicates[name], key=lambda e: abs(e[0] - anchor))


def function_names_from_dwarf(tc, obj):
    """Names declared as functions (DW_TAG_subprogram) in the object's debug info."""
    info = tc.run("objdump", "--dwarf=info", obj)
    names, tag = set(), None
    for line in info.split("\n"):
        m = re.search(r"\(DW_TAG_(\w+)\)", line)
        if m:
            tag = m.group(1)
            continue
        m = re.search(r"DW_AT_name\s*:\s*(?:\(.*?\):\s*)?(\S+)\s*$", line)
        if m and tag == "subprogram":
            names.add(m.group(1))
    return names


def compile_c(tc, c_file, obj, decomp_dir, defines, stub_dir):
    args = CFLAGS + ["-iquote", decomp_dir / "include", "-iquote", decomp_dir / "gflib", "-iquote", stub_dir]
    args += ["-D" + d for d in defines]
    tc.run("gcc", "-c", *args, "-o", obj, c_file)


def layout_check(tc, game, decomp_dir, syms, work, stub_dir):
    c = work / "layout_check.c"
    lines = ["#include %s" % i for i in LAYOUT_INCLUDES]
    for sym, ctype, count in LAYOUT_CHECKS:
        lines.append("char sz_%s[sizeof(%s) * (%s)];" % (sym, ctype, count))
    c.write_text("\n".join(lines) + "\n")
    obj = work / "layout_check.o"
    compile_c(tc, c, obj, decomp_dir, game["defines"], stub_dir)
    for line in tc.run("nm", "-S", obj).split("\n"):
        parts = line.split()
        if len(parts) == 4 and parts[3].startswith("sz_"):
            name, compiled = parts[3][3:], int(parts[1], 16)
            rom = syms[name][1]
            if compiled != rom:
                raise SystemExit("LAYOUT MISMATCH %s: compiled %d bytes, ROM has %d" % (name, compiled, rom))
    return [s[0] for s in LAYOUT_CHECKS]

# ---------------------------------------------------------------------------
# Linking, hooks and IPS
# ---------------------------------------------------------------------------


def hook_stub(addr, target):
    """Bytes that jump from a Thumb function start to target (Thumb) without touching r0-r3."""
    out = b""
    if addr % 4 == 2:
        out += struct.pack("<H", 0x46C0)               # nop, so bx pc sits on a word boundary
    out += struct.pack("<HH", 0x4778, 0x46C0)          # bx pc ; nop  -> ARM state at next word
    out += struct.pack("<III", 0xE59FC000,             # ldr ip, [pc, #0]
                       0xE12FFF1C,                     # bx ip
                       target | 1)                     # Thumb target
    return out


def write_ips(path, records):
    out = bytearray(b"PATCH")
    for offset, data in records:
        for i in range(0, len(data), 0xFFFF):
            chunk = data[i:i + 0xFFFF]
            off = offset + i
            if off == 0x454F46 or off > 0xFFFFFF:
                raise SystemExit("IPS offset 0x%X cannot be encoded" % off)
            out += struct.pack(">I", off)[1:] + struct.pack(">H", len(chunk)) + chunk
    out += b"EOF"
    path.write_bytes(bytes(out))


def build(feature_name, game_key, tools, tc):
    feature = FEATURES[feature_name]
    game = GAMES[game_key]
    decomp_dir = tools / "decomps" / game["decomp"]
    syms = load_syms(tools / "decomps" / game["sym"])
    work = BUILD_DIR / feature_name / game_key
    work.mkdir(parents=True, exist_ok=True)
    stub_dir = HERE / "stub_include"

    checked = layout_check(tc, game, decomp_dir, syms, work, stub_dir)

    objs, hooks, hints = [], [], {}
    for fn in feature["functions"]:
        if game["family"] not in fn.get("families", ("em", "frlg")):
            continue
        name = fn_name(fn, game["family"])
        hints.update(per_family(fn.get("sym_hints"), game["family"], {}))
        if fn.get("hook", True):
            orig_addr, orig_size = syms.resolve(name, hints)
            if orig_size < 18:
                raise SystemExit("%s is too small to hook (%d bytes)" % (name, orig_size))
            hooks.append((name, orig_addr))
        c_file = work / ("qol_" + name + ".c")
        c_file.write_text(generate_source(fn, game, decomp_dir, syms))
        obj = work / ("qol_" + name + ".o")
        compile_c(tc, c_file, obj, decomp_dir, game["defines"] + ["QOL_FAMILY_" + game["family"].upper()], stub_dir)
        objs.append(obj)

    # Resolve every undefined symbol from the ROM's symbol table.
    undefined, functions = set(), set()
    for obj in objs:
        for line in tc.run("nm", "-u", obj).split("\n"):
            parts = line.split()
            if parts:
                undefined.add(parts[-1])
        functions |= function_names_from_dwarf(tc, obj)
    sym_lines, resolved = [], []
    for name in sorted(undefined):
        if name not in syms:
            raise SystemExit("%s: symbol %s not in %s" % (game_key, name, game["sym"]))
        addr = syms.resolve(name, hints)[0]
        is_func = name in functions or name.startswith("__") or name in ("memcpy", "memset")
        if is_func:
            addr |= 1
        sym_lines.append("%s = 0x%08X;" % (name, addr))
        resolved.append((name, addr, "func" if is_func else "data"))

    ld = work / "link.ld"
    ld.write_text("""
SECTIONS {
    . = 0x%08X;
    .text : { *(.text*) *(.rodata*) }
    .data : { *(.data*) }
    .bss : { *(.bss*) *(COMMON) }
    /DISCARD/ : { *(.comment) *(.ARM.attributes) *(.note*) }
}
%s
""" % (feature["base"], "\n".join(sym_lines)))
    elf = work / "patch.elf"
    tc.run("gcc", "-nostdlib", "-T", ld, "-o", elf, *objs)

    sections = {}
    for line in tc.run("objdump", "-h", elf).split("\n"):
        parts = line.split()
        if len(parts) >= 4 and parts[1] in (".text", ".data", ".bss"):
            sections[parts[1]] = int(parts[2], 16)
    if sections.get(".data", 0) or sections.get(".bss", 0):
        raise SystemExit("patch code must not use writable globals (.data/.bss)")

    blob_path = work / "patch.bin"
    tc.run("objcopy", "-O", "binary", "-j", ".text", elf, blob_path)
    blob = blob_path.read_bytes()

    elf_syms = {}
    for line in tc.run("nm", elf).split("\n"):
        parts = line.split()
        if len(parts) == 3:
            elf_syms[parts[2]] = int(parts[0], 16)

    records = [(feature["base"] - 0x08000000, blob)]
    manifest = ["feature %s, game %s" % (feature_name, game_key),
                "code at 0x%08X, %d bytes" % (feature["base"], len(blob)),
                "layout checked: " + ", ".join(checked)]
    for name, addr in hooks:
        target = elf_syms["Qol_" + name]
        stub = hook_stub(addr, target)
        records.append((addr - 0x08000000, stub))
        manifest.append("hook %-22s 0x%08X -> 0x%08X (%d byte stub)" % (name, addr, target, len(stub)))
    for name, addr, kind in resolved:
        manifest.append("uses %-4s 0x%08X %s" % (kind, addr, name))
    exports = []
    for name in feature.get("exports", []):
        exports.append("%s=0x%08X" % (name, elf_syms[name] | 1))
        manifest.append("export %s 0x%08X" % (name, elf_syms[name] | 1))

    PATCH_OUT.mkdir(parents=True, exist_ok=True)
    out = PATCH_OUT / ("%s_%s.ips" % (feature_name, game_key))
    write_ips(out, records)
    if exports:
        # Entry points for script code the randomizer writes (callnative targets).
        (PATCH_OUT / ("%s_%s.exports" % (feature_name, game_key))).write_text(
            "# GENERATED by build_gen3.py. Thumb addresses of functions scripts can callnative.\n"
            + "\n".join(exports) + "\n")
    (work / "manifest.txt").write_text("\n".join(manifest) + "\n")
    print("%-24s %-5s %5d bytes code, %d hooks -> %s" % (feature_name, game_key, len(blob), len(hooks),
                                                          out.relative_to(REPO)))


# ---------------------------------------------------------------------------
# Script data for the bonus picker and catalog clerk
# ---------------------------------------------------------------------------
# The randomizer writes these scripts itself (they depend on the randomized
# Pokemon and levels). This table tells it where to attach them, using the
# decomp's script labels and map data. It is written per revision to
# patches/qol/gen3_script_data_<game>.txt; the randomizer checks the ROM bytes
# at every address before changing anything.
#
#   pick <n> repoint <start> <length> <target> <count>
#       Pointers to <target> inside [start, start+length) are pointed at the
#       pick-n script, which then continues at <target>. <count> pointers must
#       be found. Used after the starter and for leaders whose trainerbattle
#       has a "defeated" script.
#   pick <n> splice <address> <opcode>
#       The 5-byte command at <address> (message or call) becomes a call to the
#       pick-n script, which replays the command. Used for Norman, whose battle
#       continues inline.
#   mart <group> <num> <objects> <clerk> <x> <y> [<blocker> <bx> <by> <new bx>]
#       Poke Mart map with <objects> object events; object index <clerk> (0-based)
#       is the clerk at (x, y). The catalog clerk is added at (x, y - 1), behind
#       the same counter. A standing NPC at <bx>, <by> (where the player has to
#       stand to talk to the catalog clerk) moves to <new bx>.

PICK_HOOKS = {
    "em": [
        (0, "repoint", "LittlerootTown_ProfessorBirchsLab", "LittlerootTown_ProfessorBirchsLab_EventScript_GiveStarterEvent",
         "LittlerootTown_ProfessorBirchsLab_EventScript_GoSeeRival"),
        (1, "repoint", "RustboroCity_Gym", "RustboroCity_Gym_EventScript_Roxanne", "RustboroCity_Gym_EventScript_RoxanneDefeated"),
        (2, "repoint", "DewfordTown_Gym", "DewfordTown_Gym_EventScript_Brawly", "DewfordTown_Gym_EventScript_BrawlyDefeated"),
        (3, "repoint", "MauvilleCity_Gym", "MauvilleCity_Gym_EventScript_Wattson", "MauvilleCity_Gym_EventScript_WattsonDefeated"),
        (4, "repoint", "LavaridgeTown_Gym_1F", "LavaridgeTown_Gym_1F_EventScript_Flannery",
         "LavaridgeTown_Gym_1F_EventScript_FlanneryDefeated"),
        # msgbox (8 bytes) + trainerbattle_no_intro (10 bytes), then "message ReceivedBalanceBadge".
        (5, "splice", "PetalburgCity_Gym", "PetalburgCity_Gym_EventScript_NormanBattle", 18),
        (6, "repoint", "FortreeCity_Gym", "FortreeCity_Gym_EventScript_Winona", "FortreeCity_Gym_EventScript_WinonaDefeated"),
        (7, "repoint", "MossdeepCity_Gym", "MossdeepCity_Gym_EventScript_TateAndLiza",
         "MossdeepCity_Gym_EventScript_TateAndLizaDefeated"),
        (8, "repoint", "SootopolisCity_Gym_1F", "SootopolisCity_Gym_1F_EventScript_Juan",
         "SootopolisCity_Gym_1F_EventScript_JuanDefeated"),
    ],
    "frlg": [
        (0, "repoint", "PalletTown_ProfessorOaksLab", "PalletTown_ProfessorOaksLab_EventScript_ChoseStarter",
         "PalletTown_ProfessorOaksLab_EventScript_RivalPicksStarter"),
        (1, "repoint", "PewterCity_Gym", "PewterCity_Gym_EventScript_Brock", "PewterCity_Gym_EventScript_DefeatedBrock"),
        (2, "repoint", "CeruleanCity_Gym", "CeruleanCity_Gym_EventScript_Misty", "CeruleanCity_Gym_EventScript_MistyDefeated"),
        (3, "repoint", "VermilionCity_Gym", "VermilionCity_Gym_EventScript_LtSurge",
         "VermilionCity_Gym_EventScript_DefeatedLtSurge"),
        (4, "repoint", "CeladonCity_Gym", "CeladonCity_Gym_EventScript_Erika", "CeladonCity_Gym_EventScript_DefeatedErika"),
        (5, "repoint", "FuchsiaCity_Gym", "FuchsiaCity_Gym_EventScript_Koga", "FuchsiaCity_Gym_EventScript_DefeatedKoga"),
        (6, "repoint", "SaffronCity_Gym", "SaffronCity_Gym_EventScript_Sabrina", "SaffronCity_Gym_EventScript_DefeatedSabrina"),
        (7, "repoint", "CinnabarIsland_Gym", "CinnabarIsland_Gym_EventScript_Blaine",
         "CinnabarIsland_Gym_EventScript_DefeatedBlaine"),
        (8, "repoint", "ViridianCity_Gym", "ViridianCity_Gym_EventScript_Giovanni",
         "ViridianCity_Gym_EventScript_DefeatedGiovanni"),
    ],
}
GYM_REPOINT_WINDOW = 0x40
MB_COUNTER = 0x80


def label_block(script_text, label):
    """Source text from label:: up to the next label."""
    m = re.search(r"^" + re.escape(label) + r"::\n(.*?)(?=^\w+::)", script_text + "\nEND::\n", re.M | re.S)
    if not m:
        raise SystemExit("script label %s not found" % label)
    return m.group(1)


def pick_lines(game, decomp_dir, syms):
    lines = []
    for pick, kind, map_dir, start, arg in PICK_HOOKS[game["family"]]:
        text = read_text(decomp_dir / "data" / "maps" / map_dir / "scripts.inc")
        start_addr = syms[start][0]
        if kind == "splice":
            block = label_block(text, start).strip().split("\n")
            ops = [l.strip().split()[0] for l in block[:3]]
            if ops != ["msgbox", "trainerbattle_no_intro", "message"]:
                raise SystemExit("%s: unexpected commands %s" % (start, ops))
            lines.append("pick %d splice 0x%08X 0x67" % (pick, start_addr + arg))
            continue
        target_addr = syms[arg][0]
        if pick == 0:
            # Starter: every reference between the start label and the target label.
            if target_addr <= start_addr:
                raise SystemExit("%s must come after %s" % (arg, start))
            length = target_addr - start_addr
            region = text[text.index(start + "::"):text.index(arg + "::")]
        else:
            length = GYM_REPOINT_WINDOW
            region = label_block(text, start)
        count = len(re.findall(r"\b" + re.escape(arg) + r"\b", region))
        if count < 1:
            raise SystemExit("%s: no reference to %s" % (start, arg))
        lines.append("pick %d repoint 0x%08X 0x%X 0x%08X %d" % (pick, start_addr, length, target_addr, count))
    return lines


def tileset_dir(decomp_dir, kind, name):
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name.replace("gTileset_", "")).lower()
    return decomp_dir / "data" / "tilesets" / kind / snake


def metatile_behaviors(decomp_dir, family, kind, name):
    data = (tileset_dir(decomp_dir, kind, name) / "metatile_attributes.bin").read_bytes()
    if family == "em":
        return [struct.unpack_from("<H", data, i)[0] & 0xFF for i in range(0, len(data), 2)]
    return [struct.unpack_from("<I", data, i)[0] & 0x1FF for i in range(0, len(data), 4)]


def mart_lines(game, decomp_dir):
    import json
    family = game["family"]
    primary_count = 512 if family == "em" else 640
    groups = json.loads(read_text(decomp_dir / "data" / "maps" / "map_groups.json"))
    where = {}
    for gi, gname in enumerate(groups["group_order"]):
        for mi, mname in enumerate(groups[gname]):
            where[mname] = (gi, mi)
    layouts = {l["id"]: l for l in json.loads(read_text(decomp_dir / "data" / "layouts" / "layouts.json"))["layouts"]
               if "id" in l}
    lines = []
    for map_dir in sorted((decomp_dir / "data" / "maps").iterdir()):
        if not map_dir.name.endswith("_Mart"):
            continue
        m = json.loads(read_text(map_dir / "map.json"))
        objs = m["object_events"]
        clerks = [i for i, o in enumerate(objs) if o.get("script", "").endswith("_EventScript_Clerk")]
        if m["name"] not in where or len(clerks) != 1:
            continue  # not a regular Poke Mart (e.g. an unused map)
        layout = layouts[m["layout"]]
        width = layout["width"]
        blocks = (decomp_dir / layout["blockdata_filepath"]).read_bytes()
        prim = metatile_behaviors(decomp_dir, family, "primary", layout["primary_tileset"])
        sec = metatile_behaviors(decomp_dir, family, "secondary", layout["secondary_tileset"])

        def tile(x, y):
            v = struct.unpack_from("<H", blocks, 2 * (y * width + x))[0]
            metatile, collision = v & 0x3FF, (v >> 10) & 3
            return collision, (prim[metatile] if metatile < primary_count else sec[metatile - primary_count])

        def occupant(x, y):
            return [i for i, o in enumerate(objs) if o["x"] == x and o["y"] == y]

        ci = clerks[0]
        cx, cy = objs[ci]["x"], objs[ci]["y"]
        nx, ny = cx, cy - 1
        if (objs[ci]["movement_type"] != "MOVEMENT_TYPE_FACE_RIGHT" or tile(nx + 1, ny)[1] != MB_COUNTER
                or tile(nx + 2, ny)[0] != 0 or occupant(nx, ny)):
            raise SystemExit("%s: no room for a catalog clerk above the clerk" % m["name"])
        line = "mart %d %d %d %d %d %d" % (where[m["name"]] + (len(objs), ci, cx, cy))
        blockers = occupant(nx + 2, ny)
        if blockers:
            b = blockers[0]
            if tile(nx + 3, ny)[0] != 0 or occupant(nx + 3, ny):
                raise SystemExit("%s: cannot move the NPC in front of the catalog clerk" % m["name"])
            line += " %d %d %d %d" % (b, nx + 2, ny, nx + 3)
        lines.append(line + "  # " + m["name"])
    return lines


def write_script_data(game_key, tools):
    game = GAMES[game_key]
    decomp_dir = tools / "decomps" / game["decomp"]
    syms = load_syms(tools / "decomps" / game["sym"])
    lines = ["# GENERATED by asm/qol/gen3/build_gen3.py from the pret decomp. Format: see build_gen3.py."]
    lines += pick_lines(game, decomp_dir, syms)
    lines += mart_lines(game, decomp_dir)
    PATCH_OUT.mkdir(parents=True, exist_ok=True)
    out = PATCH_OUT / ("gen3_script_data_%s.txt" % game_key)
    out.write_text("\n".join(lines) + "\n")
    print("%-24s %-5s %d picks, %d marts -> %s" % ("script data", game_key,
          sum(l.startswith("pick") for l in lines), sum(l.startswith("mart") for l in lines), out.relative_to(REPO)))


def check_commits(tools):
    for d, want in DECOMP_COMMITS.items():
        r = subprocess.run(["git", "-C", str(tools / "decomps" / d), "rev-parse", "HEAD"],
                           capture_output=True, text=True)
        have = r.stdout.strip()
        if have != want:
            print("WARNING: %s is at %s, patches were reviewed against %s" % (d, have or "?", want))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tools", required=True, type=Path)
    ap.add_argument("--feature", choices=sorted(FEATURES), action="append")
    ap.add_argument("--game", choices=sorted(GAMES), action="append")
    args = ap.parse_args()
    tc = Toolchain(args.tools)
    check_commits(args.tools)
    for f in args.feature or sorted(FEATURES):
        for g in args.game or list(GAMES):
            build(f, g, args.tools, tc)
    if not args.feature:
        for g in args.game or list(GAMES):
            write_script_data(g, args.tools)


if __name__ == "__main__":
    sys.exit(main())
