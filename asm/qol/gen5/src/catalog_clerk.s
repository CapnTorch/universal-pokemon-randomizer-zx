@ $1 catalog clerk for Pokemon White (U). See ../NOTES.md, "White catalog design".
@
@ The mart builds its item list from a table of list pointers and a table of
@ counts (index = shop kind + 6 for regular kinds). The randomizer copies the
@ game's 26 entries into Qol_ShopLists / Qol_ShopCounts, adds one entry per
@ catalog section after them, and points the mart code's two literals at these
@ copies. Catalog section k is opened with shop kind 20 + k (index 26 + k).
@
@ Qol_ShopPrice replaces the mart's call to the price discount function
@ (0x0201102C, "price = price * rate / 100"). The caller keeps index * 4 at
@ [sp, #4]; BL does not move sp, so the stub reads it directly.

    .syntax unified
    .thumb
    .text

    .equ VANILLA_LISTS, 26
    .equ MAX_SECTIONS, 6
    .equ MAX_ITEMS, 600
    .equ PRICE_DISCOUNT, 0x0201102C

    .global Qol_ShopPrice
    .thumb_func
Qol_ShopPrice:
    ldr     r1, [sp, #4]                @ list index * 4
    cmp     r1, #(VANILLA_LISTS * 4)
    bhs     1f
    ldr     r1, =(PRICE_DISCOUNT + 1)   @ vanilla list: keep the game's price
    bx      r1                          @ tail call; lr still points at the mart code
1:  movs    r0, #1                      @ catalog list: everything costs 1
    bx      lr
    .pool

    .data
    .balign 4
    .global Qol_ShopLists
Qol_ShopLists:                          @ u16 *[VANILLA_LISTS + MAX_SECTIONS]
    .space  4 * (VANILLA_LISTS + MAX_SECTIONS)
    .global Qol_ShopCounts
Qol_ShopCounts:                         @ u8 [VANILLA_LISTS + MAX_SECTIONS]
    .space  VANILLA_LISTS + MAX_SECTIONS
    .balign 2
    .global Qol_CatalogItems
Qol_CatalogItems:                       @ u16 item IDs of all sections, back to back
    .space  2 * MAX_ITEMS
