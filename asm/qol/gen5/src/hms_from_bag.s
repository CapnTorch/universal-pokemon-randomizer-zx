@ HMs usable from the bag for Pokemon White (U). See ../NOTES.md, "White HMs from the bag".
@
@ If no party Pokemon knows an HM move but that HM is in the bag, the game acts
@ as if the first Pokemon that isn't an Egg knew it (its name and cut-in are
@ shown). Every field move check of the overworld goes through one of these:
@
@ 1. Script command 0x116 (FindPartySlotWithMove result, move), repointed in
@    overlay 10's command table: the Cut tree, Strength boulder, Surf,
@    Waterfall and Dive scripts (shared scripts 10000-10011).
@ 2. The overlay 21 party search the field calls before starting the Surf
@    script (water + A) and before climbing a waterfall while surfing; its
@    two BLs go to Qol_FindPartySlotWithMove, which has the same contract
@    (game data, move) -> slot, or 6 for none.
@
@ Which move each HM teaches comes from Qol_HmMoves (the randomizer writes the
@ ROM's HM moves there). The bag is scanned directly (TM/HM pocket), so no heap
@ is needed. Any badge checks are the game's own and unchanged.
@ Not covered: Fly from the party menu (its entries are tied to move slots).

    .syntax unified
    .thumb
    .text

    .equ HM_COUNT, 6
    .equ ITEM_HM01, 420
    .equ PARTY_SIZE_NONE, 6
    .equ GAMEDATA_BAG, 0x190                @ *(gameData + 0x190): the bag
    .equ GAMEDATA_PARTY, 0x194              @ *(gameData + 0x194): the party
    .equ BAG_TMHM_POCKET, 0x624             @ 109 slots of {u16 item, u16 count}
    .equ TMHM_POCKET_SIZE, 109
    .equ MON_DATA_MOVE1, 54
    .equ MON_DATA_IS_EGG, 76

    .equ PARTY_COUNT, 0x0201AA34            @ (party) -> count
    .equ PARTY_GET, 0x0201AB44              @ (party, slot) -> mon
    .equ GET_MON_DATA, 0x02017E38           @ (mon, param, 0) -> value
    .equ SCRIPT_GAMEDATA, 0x0215A604        @ (ctx) -> game data
    .equ SCRIPT_GET_VAR_OR_VALUE, 0x02159B30
    .equ SCRIPT_GET_VAR_POINTER, 0x02159B08

@ (mon, move) -> 1 if mon is not an Egg and knows move
    .thumb_func
KnowsMove:
    push    {r4, r5, r6, lr}
    movs    r4, r0
    movs    r5, r1
    movs    r1, #MON_DATA_IS_EGG
    movs    r2, #0
    ldr     r3, =(GET_MON_DATA + 1)
    blx     r3
    cmp     r0, #0
    bne     2f
    movs    r6, #MON_DATA_MOVE1
1:  movs    r0, r4
    movs    r1, r6
    movs    r2, #0
    ldr     r3, =(GET_MON_DATA + 1)
    blx     r3
    cmp     r0, r5
    beq     3f
    adds    r6, r6, #1
    cmp     r6, #(MON_DATA_MOVE1 + 4)
    blo     1b
2:  movs    r0, #0
    pop     {r4, r5, r6, pc}
3:  movs    r0, #1
    pop     {r4, r5, r6, pc}

@ (bag, move) -> 1 if move is an HM move and that HM is in the TM/HM pocket
    .thumb_func
HmInBag:
    push    {r4, lr}
    ldr     r2, =Qol_HmMoves
    movs    r3, #0
1:  lsls    r4, r3, #1
    ldrh    r4, [r2, r4]
    cmp     r4, r1
    beq     2f
    adds    r3, r3, #1
    cmp     r3, #HM_COUNT
    blo     1b
    b       8f
2:  ldr     r4, =ITEM_HM01
    adds    r4, r4, r3                  @ the HM's item ID
    ldr     r2, =BAG_TMHM_POCKET
    adds    r0, r0, r2
    movs    r3, #TMHM_POCKET_SIZE
3:  ldrh    r2, [r0]
    cmp     r2, r4
    bne     4f
    ldrh    r2, [r0, #2]
    cmp     r2, #0
    bne     9f
4:  adds    r0, r0, #4
    subs    r3, r3, #1
    bne     3b
8:  movs    r0, #0
    pop     {r4, pc}
9:  movs    r0, #1
    pop     {r4, pc}

@ (gameData, move) -> party slot, or 6: the first Pokemon that knows move; else,
@ if that HM is in the bag, the first Pokemon that isn't an Egg.
    .global Qol_FindPartySlotWithMove
    .thumb_func
Qol_FindPartySlotWithMove:
    push    {r4, r5, r6, r7, lr}
    movs    r7, r1                      @ move
    ldr     r1, =GAMEDATA_BAG
    ldr     r6, [r0, r1]                @ bag
    adds    r1, r1, #4
    ldr     r4, [r0, r1]                @ party
    movs    r5, #0
1:  movs    r0, r4
    ldr     r3, =(PARTY_COUNT + 1)
    blx     r3
    cmp     r5, r0
    bge     2f
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(PARTY_GET + 1)
    blx     r3
    movs    r1, r7
    bl      KnowsMove
    cmp     r0, #0
    bne     9f
    adds    r5, r5, #1
    b       1b
2:  movs    r0, r6
    movs    r1, r7
    bl      HmInBag
    cmp     r0, #0
    beq     8f
    movs    r5, #0
3:  movs    r0, r4
    ldr     r3, =(PARTY_COUNT + 1)
    blx     r3
    cmp     r5, r0
    bge     8f
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(PARTY_GET + 1)
    blx     r3
    movs    r1, #MON_DATA_IS_EGG
    movs    r2, #0
    ldr     r3, =(GET_MON_DATA + 1)
    blx     r3
    cmp     r0, #0
    beq     9f
    adds    r5, r5, #1
    b       3b
8:  movs    r5, #PARTY_SIZE_NONE
9:  movs    r0, r5
    pop     {r4, r5, r6, r7, pc}

@ Script command 0x116 FindPartySlotWithMove result(var), move(var or value),
@ read in the same order as the game's handler.
    .global Qol_ScrCmd_FindPartySlotWithMove
    .thumb_func
Qol_ScrCmd_FindPartySlotWithMove:
    push    {r4, r5, r6, r7, lr}
    movs    r4, r0                      @ vm
    movs    r5, r1                      @ ctx
    movs    r0, r5
    ldr     r3, =(SCRIPT_GAMEDATA + 1)
    blx     r3
    movs    r6, r0                      @ game data
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(SCRIPT_GET_VAR_POINTER + 1)
    blx     r3
    movs    r7, r0                      @ result pointer
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(SCRIPT_GET_VAR_OR_VALUE + 1)
    blx     r3
    movs    r1, r0                      @ move
    movs    r0, r6
    bl      Qol_FindPartySlotWithMove
    strh    r0, [r7]
    movs    r0, #0
    pop     {r4, r5, r6, r7, pc}
    .pool

    .data
    .balign 2
    .global Qol_HmMoves
Qol_HmMoves:                            @ u16 move taught by HM01..HM06
    .space  2 * HM_COUNT
