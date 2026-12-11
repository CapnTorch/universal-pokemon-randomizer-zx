/*
 * Platinum $1 catalog clerk: engine part.
 *
 * Built by build_gen4.py into the QoL region of the ITCM extension. Two hooks:
 *
 * 1. Script command 0x148 (PokeMartSpecialties) is repointed in the script
 *    command table to Qol_ScrCmd_PokeMartSpecialties. Mart IDs below
 *    QOL_CATALOG_BASE behave exactly like the original command. IDs from
 *    QOL_CATALOG_BASE open catalog section (id - QOL_CATALOG_BASE) and mark the
 *    catalog as open; QOL_CATALOG_CLOSE marks it closed and returns at once. The
 *    clerk's script runs "PokeMartSpecialties QOL_CATALOG_CLOSE" right after the
 *    mart, so the catalog is open only while its own mart screen is.
 *
 * 2. Item_LoadParam starts with a jump to Qol_Item_LoadParam, which is the
 *    original function plus: while the catalog is open, every price is 1. The
 *    mart charges 1, and the Bag's sell screen (which reads the same price)
 *    pays 1 / 2 = 0, so catalog items can't be resold for profit.
 *
 * The randomizer fills Qol_CatalogLists / Qol_CatalogItems with the stock.
 * Struct offsets were read from the ROM's own code (see build_gen4.py).
 */

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int s32;
typedef int BOOL;

#define FALSE 0
#define TRUE 1

#define QOL_CATALOG_BASE 0x3F00
#define QOL_CATALOG_CLOSE 0x3FFF
#define QOL_CATALOG_MAX_SECTIONS 8
#define QOL_CATALOG_MAX_ITEMS 384 /* u16 entries, including each section's end marker */

#define ITEM_PARAM_PRICE 0
#define MART_TYPE_NORMAL 0

/* ScriptContext: task at +0x74, fieldSystem at +0x80 (ScrCmd_PokeMartSpecialties) */
#define CTX_TASK(ctx) (*(void **)((u8 *)(ctx) + 0x74))
#define CTX_FIELD_SYSTEM(ctx) (*(void **)((u8 *)(ctx) + 0x80))

/* Mart IDs of the Veilstone Department Store, which count toward the shopping record. */
#define IS_VEILSTONE_STORE(id) (((id) >= 8 && (id) <= 13) || (id) == 19)

u16 ScriptContext_ReadHalfWord(void *ctx);
u16 FieldSystem_TryGetVar(void *fieldSystem, u16 varID);
void Shop_Start(void *task, void *fieldSystem, const u16 *shopItems, u8 martType, BOOL incBuyCount);
void *Item_Load(u16 item, u32 type, u32 heapID);
s32 Item_Get(void *itemData, u32 param);
void Heap_FreeExplicit(u32 heapID, void *ptr);
extern const u16 *const PokeMartSpecialties[];

/* All data lives in .data so it is part of the image copied to ITCM. */
__attribute__((section(".data"))) u8 Qol_CatalogOpen = 0;
__attribute__((section(".data"))) u16 Qol_CatalogCount = 0;
__attribute__((section(".data"))) const u16 *Qol_CatalogLists[QOL_CATALOG_MAX_SECTIONS] = { 0 };
__attribute__((section(".data"))) u16 Qol_CatalogItems[QOL_CATALOG_MAX_ITEMS] = { 0 };

BOOL Qol_ScrCmd_PokeMartSpecialties(void *ctx)
{
    void *fieldSystem = CTX_FIELD_SYSTEM(ctx);
    u16 martID = FieldSystem_TryGetVar(fieldSystem, ScriptContext_ReadHalfWord(ctx));

    if (martID >= QOL_CATALOG_BASE) {
        u16 section = martID - QOL_CATALOG_BASE;

        if (martID == QOL_CATALOG_CLOSE || section >= Qol_CatalogCount) {
            Qol_CatalogOpen = FALSE;
            return FALSE; /* no shop: keep running the script */
        }
        Qol_CatalogOpen = TRUE;
        Shop_Start(CTX_TASK(ctx), fieldSystem, Qol_CatalogLists[section], MART_TYPE_NORMAL, FALSE);
        return TRUE;
    }

    Qol_CatalogOpen = FALSE;
    Shop_Start(CTX_TASK(ctx), fieldSystem, PokeMartSpecialties[martID], MART_TYPE_NORMAL, IS_VEILSTONE_STORE(martID));
    return TRUE;
}

s32 Qol_Item_LoadParam(u16 item, u32 param, u32 heapID)
{
    void *itemData = Item_Load(item, 0, heapID);
    s32 val = Item_Get(itemData, param);
    Heap_FreeExplicit(heapID, itemData);

    if (param == ITEM_PARAM_PRICE && Qol_CatalogOpen) {
        val = 1;
    }
    return val;
}
