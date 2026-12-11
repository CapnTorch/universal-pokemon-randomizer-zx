/*
 * Platinum bonus Pokemon picker: engine part.
 *
 * Built by build_gen4.py into the QoL region of the ITCM extension. Two script
 * commands the game never uses are repointed in the script command table:
 *
 *   0x004 Qol_ScrCmd_GiveMonOrPC  species(var), level(var), result(var pointer)
 *         Like GivePokemon, but a full party sends the Pokemon to the PC.
 *         result: 0 = party, 1 = PC, 2 = no room anywhere.
 *
 *   0x005 Qol_ScrCmd_PickerQuery  list(var), index(var), result(var pointer)
 *         list QOL_PICKER_TYPES: the index-th type ID in the type menu.
 *         list t < Qol_PickerTypeCount: the index-th species of type menu entry t.
 *         result is QOL_PICKER_END past the end of the list.
 *
 * The picker menus are field scripts the randomizer writes (Gen4QolScripts);
 * they loop over PickerQuery to fill list menus, so the species lists live here
 * once instead of in every map's script file. The randomizer fills the tables.
 * Struct offsets were read from the ROM's own ScrCmd_GivePokemon.
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int BOOL;

#define FALSE 0
#define TRUE 1

#define QOL_PICKER_TYPES 0xFF
#define QOL_PICKER_END 0xFFFF
#define QOL_PICKER_MAX_TYPES 18
#define QOL_PICKER_MAX_SPECIES 640

#define GIVE_PARTY 0
#define GIVE_PC 1
#define GIVE_NO_ROOM 2

/* Values ScrCmd_GivePokemon / Pokemon_GiveMonFromScript use. */
#define HEAP_ID_FIELD2 11
#define TERRAIN_MAX 24
#define INIT_IVS_RANDOM 32
#define OTID_NOT_SET 0
#define ITEM_POKE_BALL 4
#define MON_DATA_HELD_ITEM 6

/* ScriptContext: fieldSystem at +0x80. FieldSystem: saveData at +0x0C, location at +0x1C.
   Location: mapHeaderID (u32) at +0. */
#define CTX_FIELD_SYSTEM(ctx) (*(void **)((u8 *)(ctx) + 0x80))
#define FS_SAVE_DATA(fs) (*(void **)((u8 *)(fs) + 0x0C))
#define FS_MAP_HEADER_ID(fs) (**(u32 **)((u8 *)(fs) + 0x1C))

u16 ScriptContext_ReadHalfWord(void *ctx);
u16 FieldSystem_TryGetVar(void *fieldSystem, u16 varID);
u16 *FieldSystem_GetVarPointer(void *fieldSystem, u16 varID);
u32 MapHeader_GetMapLabelTextID(u32 headerID);
void *SaveData_GetTrainerInfo(void *saveData);
void *SaveData_GetParty(void *saveData);
void *SaveData_GetPCBoxes(void *saveData);
void *Pokemon_New(u32 heapID);
void Pokemon_Init(void *mon);
void Pokemon_InitWith(void *mon, int species, int level, int ivs, BOOL usePersonality, u32 personality,
                      int otIdSource, u32 otId);
void Pokemon_SetCatchData(void *mon, void *trainerInfo, int ball, int metLocation, int metTerrain, u32 heapID);
void Pokemon_SetValue(void *mon, int param, const void *value);
void *Pokemon_GetBoxPokemon(void *mon);
BOOL Party_AddPokemon(void *party, void *mon);
BOOL PCBoxes_TryStoreBoxMon(void *pcBoxes, void *boxMon);
void SaveData_UpdateCatchRecords(void *saveData, void *mon);
void Heap_Free(void *ptr);

/* All data lives in .data so it is part of the image copied to ITCM. */
__attribute__((section(".data"))) u16 Qol_PickerTypeCount = 0;
__attribute__((section(".data"))) u16 Qol_PickerTypes[QOL_PICKER_MAX_TYPES] = { 0 };
/* Species of type entry t: Qol_PickerSpecies[Qol_PickerStarts[t] .. Qol_PickerStarts[t + 1]). */
__attribute__((section(".data"))) u16 Qol_PickerStarts[QOL_PICKER_MAX_TYPES + 1] = { 0 };
__attribute__((section(".data"))) u16 Qol_PickerSpecies[QOL_PICKER_MAX_SPECIES] = { 0 };

static u16 GetVarArg(void *ctx)
{
    return FieldSystem_TryGetVar(CTX_FIELD_SYSTEM(ctx), ScriptContext_ReadHalfWord(ctx));
}

static u16 *GetVarPointerArg(void *ctx)
{
    return FieldSystem_GetVarPointer(CTX_FIELD_SYSTEM(ctx), ScriptContext_ReadHalfWord(ctx));
}

BOOL Qol_ScrCmd_GiveMonOrPC(void *ctx)
{
    void *fieldSystem = CTX_FIELD_SYSTEM(ctx);
    void *saveData = FS_SAVE_DATA(fieldSystem);
    u16 species = GetVarArg(ctx);
    u16 level = GetVarArg(ctx);
    u16 *result = GetVarPointerArg(ctx);
    int metLocation = MapHeader_GetMapLabelTextID(FS_MAP_HEADER_ID(fieldSystem));
    u32 noItem = 0;
    void *mon = Pokemon_New(HEAP_ID_FIELD2);

    /* The same Pokemon Pokemon_GiveMonFromScript makes. */
    Pokemon_Init(mon);
    Pokemon_InitWith(mon, species, (u8)level, INIT_IVS_RANDOM, FALSE, 0, OTID_NOT_SET, 0);
    Pokemon_SetCatchData(mon, SaveData_GetTrainerInfo(saveData), ITEM_POKE_BALL, metLocation, TERRAIN_MAX,
                         HEAP_ID_FIELD2);
    Pokemon_SetValue(mon, MON_DATA_HELD_ITEM, &noItem);

    if (Party_AddPokemon(SaveData_GetParty(saveData), mon)) {
        *result = GIVE_PARTY;
    } else if (PCBoxes_TryStoreBoxMon(SaveData_GetPCBoxes(saveData), Pokemon_GetBoxPokemon(mon))) {
        *result = GIVE_PC;
    } else {
        *result = GIVE_NO_ROOM;
    }
    if (*result != GIVE_NO_ROOM) {
        SaveData_UpdateCatchRecords(saveData, mon);
    }
    Heap_Free(mon);
    return FALSE;
}

BOOL Qol_ScrCmd_PickerQuery(void *ctx)
{
    u16 list = GetVarArg(ctx);
    u16 index = GetVarArg(ctx);
    u16 *result = GetVarPointerArg(ctx);
    u16 value = QOL_PICKER_END;

    if (list == QOL_PICKER_TYPES) {
        if (index < Qol_PickerTypeCount) {
            value = Qol_PickerTypes[index];
        }
    } else if (list < Qol_PickerTypeCount) {
        u16 start = Qol_PickerStarts[list];
        if (index < Qol_PickerStarts[list + 1] - start) {
            value = Qol_PickerSpecies[start + index];
        }
    }
    *result = value;
    return FALSE;
}
