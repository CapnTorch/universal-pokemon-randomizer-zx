/*
 * Platinum HMs usable from the bag: engine part.
 *
 * Built by build_gen4.py into the QoL region of the ITCM extension. If no party
 * Pokemon knows an HM move but the HM itself is in the bag, the game acts as if
 * the first Pokemon that isn't an Egg knew it. Badge checks are untouched (the
 * field scripts and the party menu check badges on their own). Three hooks:
 *
 * 1. Party_HasMonWithMove starts with a jump to Qol_Party_HasMonWithMove: the
 *    overworld's Surf prompt and the waterfall check use it.
 * 2. Script command 0x09A (FindPartySlotWithMove) is repointed: the Cut, Rock
 *    Smash, Strength, Rock Climb, Surf and Waterfall field scripts use it.
 * 3. GetContextMenuEntriesForPartyMon (party menu) starts with a jump to
 *    Qol_GetContextMenuEntriesForPartyMon: the original, plus FLY and DEFOG for
 *    every Pokemon while HM02 / HM05 are in the bag (if it has room: a Pokemon
 *    shows at most 4 field moves). Choosing them runs the game's own checks.
 *
 * Struct offsets were read from the ROM's own code (the functions replaced here).
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int BOOL;

#define FALSE 0
#define TRUE 1

#define MAX_PARTY_SIZE 6
#define PARTY_SLOT_NONE 0xFF
#define MAX_FIELD_MOVES 4  /* PARTY_MENU_STR_MOVE0..3 */
#define NO_FIELD_MOVE 0xFF /* GetFieldMoveIndex: not a field move */

#define MON_DATA_MOVE1 54
#define MON_DATA_IS_EGG 76

#define ITEM_HM01 420
#define ITEM_HM08 427
#define MOVE_FLY 19
#define MOVE_DEFOG 432

/* Menu entry values (PartyMenu actions) the original builder writes. */
#define ENTRY_SUMMARY 1
#define ENTRY_SWITCH 0
#define ENTRY_ITEM 2
#define ENTRY_MAIL 5
#define ENTRY_CANCEL 9

/* Bag: the TM/HM pocket follows 165 item and 50 key item slots (4 bytes each). */
#define BAG_TMHM_POCKET 0x35C
#define TMHM_POCKET_SIZE 100

/* ScriptContext: fieldSystem at +0x80. FieldSystem: saveData at +0x0C. */
#define CTX_FIELD_SYSTEM(ctx) (*(void **)((u8 *)(ctx) + 0x80))
#define FS_SAVE_DATA(fs) (*(void **)((u8 *)(fs) + 0x0C))

/* PartyMenuApplication: partyMenu at +0x5A4 (party at +0x00, fieldSystem at +0x1C),
   currPartySlot (u8) at +0xB29, partyMembers[] of 0x2C bytes with heldItem (u16) at
   +0x710 and isEgg (u8) at +0x714. */
#define APP_PARTY_MENU(app) (*(u8 **)((u8 *)(app) + 0x5A4))
#define APP_PARTY(app) (*(void **)(APP_PARTY_MENU(app) + 0x00))
#define APP_FIELD_SYSTEM(app) (*(void **)(APP_PARTY_MENU(app) + 0x1C))
#define APP_SLOT(app) (*((u8 *)(app) + 0xB29))
#define APP_MEMBER(app, slot) ((u8 *)(app) + 0x2C * (slot))
#define APP_MEMBER_HELD_ITEM(app, slot) (*(u16 *)(APP_MEMBER(app, slot) + 0x710))
#define APP_MEMBER_IS_EGG(app, slot) (*(APP_MEMBER(app, slot) + 0x714))

typedef struct {
    u16 item;
    u16 quantity;
} BagItem;

u16 ScriptContext_ReadHalfWord(void *ctx);
u16 FieldSystem_TryGetVar(void *fieldSystem, u16 varID);
u16 *FieldSystem_GetVarPointer(void *fieldSystem, u16 varID);
void *SaveData_Ptr(void);
void *SaveData_GetBag(void *saveData);
void *SaveData_GetParty(void *saveData);
int Party_GetCurrentCount(const void *party);
void *Party_GetPokemonBySlotIndex(const void *party, int slot);
u32 Pokemon_GetValue(void *mon, int param, void *dest);
u16 Item_MoveForTMHM(u16 item);
u8 Item_IsHMMove(u16 move);
BOOL Item_IsMail(u16 item);
BOOL FieldSystem_IsInBattleTowerSalon(void *fieldSystem);
u8 GetFieldMoveIndex(u16 moveID);
void PartyMenu_SetKnownFieldMove(void *app, u16 move, u8 menuEntry);

/* Is the HM that teaches this move in the bag? */
static BOOL HMInBag(u16 move)
{
    const BagItem *pocket;
    int i;

    if (!Item_IsHMMove(move)) {
        return FALSE;
    }
    pocket = (const BagItem *)((u8 *)SaveData_GetBag(SaveData_Ptr()) + BAG_TMHM_POCKET);
    for (i = 0; i < TMHM_POCKET_SIZE; i++) {
        u16 item = pocket[i].item;
        if (item >= ITEM_HM01 && item <= ITEM_HM08 && pocket[i].quantity != 0 && Item_MoveForTMHM(item) == move) {
            return TRUE;
        }
    }
    return FALSE;
}

static BOOL KnowsMove(void *mon, u16 move)
{
    int i;
    for (i = 0; i < 4; i++) {
        if (Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, 0) == move) {
            return TRUE;
        }
    }
    return FALSE;
}

/* The first slot (not an Egg) whose Pokemon knows the move, or with the HM in the
   bag the first slot that isn't an Egg; else PARTY_SLOT_NONE. */
static int FindSlot(void *party, u16 move)
{
    int count = Party_GetCurrentCount(party);
    int i, firstMon = PARTY_SLOT_NONE;

    for (i = 0; i < count; i++) {
        void *mon = Party_GetPokemonBySlotIndex(party, i);
        if (Pokemon_GetValue(mon, MON_DATA_IS_EGG, 0)) {
            continue;
        }
        if (KnowsMove(mon, move)) {
            return i;
        }
        if (firstMon == PARTY_SLOT_NONE) {
            firstMon = i;
        }
    }
    return HMInBag(move) ? firstMon : PARTY_SLOT_NONE;
}

int Qol_Party_HasMonWithMove(void *party, u16 move)
{
    return FindSlot(party, move);
}

BOOL Qol_ScrCmd_FindPartySlotWithMove(void *ctx)
{
    void *fieldSystem = CTX_FIELD_SYSTEM(ctx);
    u16 *dest = FieldSystem_GetVarPointer(fieldSystem, ScriptContext_ReadHalfWord(ctx));
    u16 move = FieldSystem_TryGetVar(fieldSystem, ScriptContext_ReadHalfWord(ctx));
    int slot = FindSlot(SaveData_GetParty(FS_SAVE_DATA(fieldSystem)), move);

    *dest = slot == PARTY_SLOT_NONE ? MAX_PARTY_SIZE : slot; /* the script's "none" is 6 */
    return FALSE;
}

static u8 AddFieldMove(void *app, u8 *entries, u8 count, u8 *fieldMoves, u16 move)
{
    entries[count] = GetFieldMoveIndex(move);
    PartyMenu_SetKnownFieldMove(app, move, *fieldMoves);
    (*fieldMoves)++;
    return count + 1;
}

u8 Qol_GetContextMenuEntriesForPartyMon(void *app, u8 *entries)
{
    static const u16 menuHMs[] = { MOVE_FLY, MOVE_DEFOG };
    u8 slot = APP_SLOT(app);
    void *mon = Party_GetPokemonBySlotIndex(APP_PARTY(app), slot);
    u8 count = 0, fieldMoves = 0;
    int i;

    entries[count++] = ENTRY_SUMMARY;
    if (!FieldSystem_IsInBattleTowerSalon(APP_FIELD_SYSTEM(app))) {
        if (!APP_MEMBER_IS_EGG(app, slot)) {
            for (i = 0; i < 4; i++) {
                u16 move = (u16)Pokemon_GetValue(mon, MON_DATA_MOVE1 + i, 0);
                if (move == 0) {
                    break;
                }
                if (GetFieldMoveIndex(move) != NO_FIELD_MOVE) {
                    count = AddFieldMove(app, entries, count, &fieldMoves, move);
                }
            }
            /* QoL: menu-only HMs the Pokemon doesn't know, while the HM is in the bag. */
            for (i = 0; i < (int)(sizeof(menuHMs) / sizeof(menuHMs[0])); i++) {
                if (fieldMoves < MAX_FIELD_MOVES && !KnowsMove(mon, menuHMs[i]) && HMInBag(menuHMs[i])) {
                    count = AddFieldMove(app, entries, count, &fieldMoves, menuHMs[i]);
                }
            }
            entries[count++] = ENTRY_SWITCH;
            entries[count++] = Item_IsMail(APP_MEMBER_HELD_ITEM(app, slot)) == TRUE ? ENTRY_MAIL : ENTRY_ITEM;
        } else {
            entries[count++] = ENTRY_SWITCH;
        }
    }
    entries[count++] = ENTRY_CANCEL;
    return count;
}
