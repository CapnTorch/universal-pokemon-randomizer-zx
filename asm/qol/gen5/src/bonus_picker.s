@ Bonus Pokemon picker for Pokemon White (U): engine part. See ../NOTES.md,
@ "White bonus picker design".
@
@ One script command the game never uses (opcode 0x89, a NULL entry in the
@ command table) is pointed at Qol_ScrCmd_PickerQuery:
@
@   0x89 PickerQuery list(var or value), index(var or value), result(var)
@        list 0xFF: the index-th type ID of the type menu.
@        list t < Qol_PickerTypeCount: the index-th species of type menu entry t.
@        result is 0xFFFF past the end of the list.
@
@ The menus and the gift itself are field scripts the randomizer writes
@ (Gen5QolScripts.buildPicker); they use the game's own GivePokemon and its
@ "give to PC" command. The randomizer fills the tables below.
@
@ Handlers are called as (vm, ctx) and return 0 to carry on. The argument
@ readers are the ones the game's own handlers call (overlay 10, loaded
@ whenever a field script runs).

    .syntax unified
    .thumb
    .text

    .equ PICKER_TYPES, 0xFF
    .equ PICKER_END, 0xFFFF
    .equ MAX_TYPES, 18
    .equ MAX_SPECIES, 700
    .equ SCRIPT_GET_VAR_OR_VALUE, 0x02159B30   @ (vm, ctx) -> u16
    .equ SCRIPT_GET_VAR_POINTER, 0x02159B08    @ (vm, ctx) -> u16 *

    .global Qol_ScrCmd_PickerQuery
    .thumb_func
Qol_ScrCmd_PickerQuery:
    push    {r4, r5, r6, r7, lr}
    movs    r4, r0                      @ vm
    movs    r5, r1                      @ ctx
    ldr     r3, =(SCRIPT_GET_VAR_OR_VALUE + 1)
    blx     r3
    movs    r6, r0                      @ list
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(SCRIPT_GET_VAR_OR_VALUE + 1)
    blx     r3
    movs    r7, r0                      @ index
    movs    r0, r4
    movs    r1, r5
    ldr     r3, =(SCRIPT_GET_VAR_POINTER + 1)
    blx     r3                          @ r0 = result pointer

    ldr     r2, =PICKER_END             @ r2 = value
    ldr     r3, =Qol_PickerTypeCount
    ldrh    r3, [r3]                    @ r3 = type count
    cmp     r6, #PICKER_TYPES
    bne     1f
    cmp     r7, r3                      @ type menu entry
    bhs     9f
    ldr     r1, =Qol_PickerTypes
    lsls    r7, r7, #1
    ldrh    r2, [r1, r7]
    b       9f
1:  cmp     r6, r3                      @ species list of type entry `list`
    bhs     9f
    ldr     r1, =Qol_PickerStarts
    lsls    r6, r6, #1
    ldrh    r4, [r1, r6]                @ start
    adds    r6, r6, #2
    ldrh    r5, [r1, r6]                @ end
    subs    r5, r5, r4                  @ length
    cmp     r7, r5
    bhs     9f
    adds    r4, r4, r7
    lsls    r4, r4, #1
    ldr     r1, =Qol_PickerSpecies
    ldrh    r2, [r1, r4]
9:  strh    r2, [r0]
    movs    r0, #0
    pop     {r4, r5, r6, r7, pc}
    .pool

    .data
    .balign 2
    .global Qol_PickerTypeCount
Qol_PickerTypeCount:                    @ u16
    .space  2
    .global Qol_PickerTypes
Qol_PickerTypes:                        @ u16 type IDs, in menu order
    .space  2 * MAX_TYPES
    .global Qol_PickerStarts
Qol_PickerStarts:                       @ u16: species of entry t are [starts[t], starts[t + 1])
    .space  2 * (MAX_TYPES + 1)
    .global Qol_PickerSpecies
Qol_PickerSpecies:                      @ u16 species IDs of all entries, back to back
    .space  2 * MAX_SPECIES
