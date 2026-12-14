/* Equipment-only caps from the later source. Marker lookup is shared with
 * the x86 shield cap and accepts the same per-ability overrides. */
.intel_syntax noprefix
.text
.equ BASE, 0x3652a00

.macro game_call va
    .byte 0xe8
    .long \va - BASE - (. - stigmata_start) - 4
.endm
.macro game_jump va
    .byte 0xe9
    .long \va - BASE - (. - stigmata_start) - 4
.endm
.macro address reg, label
    call 1f
1:  pop \reg
    .set .Ldisp\@, \label - 1b
    lea \reg, [\reg + .Ldisp\@]
.endm
.macro save_context
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
.endm
.macro restore_context
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
.endm
.macro load_cap ability, label, skip
    mov [esp + 20], \ability
    mov [esp], \ability
    address edx, \label
    mov [esp + 4], edx
    mov dword ptr [esp + 8], 1
    game_call 0x3652240         /* Shared ActorAbility marker lookup. */
    test eax, eax
    jz \skip
    mov [esp + 4], eax
    mov eax, [esp + 20]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    game_call 0xa2d8a9          /* ActorAbility.GetFloatParam */
    fstp dword ptr [esp + 24]
.endm

.global stigmata_start, extra_normal_cap, hp_basis_cap
stigmata_start:
/* Store the physical extra-damage argument, capped before hit dispatch. */
extra_normal_cap:
    movss [esp + 4], xmm0
    save_context
    mov eax, [esi + 0x10]
    load_cap eax, .Lextra_key, .Lextra_done
    mov ecx, [ebp + 12]        /* pushad's saved ESP includes pushfd. */
    movss xmm0, [ecx + 8]
    ucomiss xmm0, [esp + 24]
    jbe .Lextra_done
    mov eax, [esp + 24]
    mov [ecx + 8], eax
.Lextra_done:
    restore_context
    game_jump 0x8d1d5d

/* SwitchType zero uses the attacker's MaxHP as the attack-value basis. */
hp_basis_cap:
    test eax, eax
    jnz .Lhp_nonnull
    game_jump 0xa3b3ba
.Lhp_nonnull:
    cmp dword ptr [esp + 0x14], 0
    jne .Lhp_continue
    mov ecx, [ebp + 0x10]
    save_context
    load_cap ecx, .Lhp_key, .Lhp_done
    mov eax, [ebp + 28]
    movss xmm0, [eax + 0x84]
    ucomiss xmm0, [esp + 24]
    jbe .Lhp_done
    mov ecx, [esp + 24]
    mov [eax + 0x84], ecx
.Lhp_done:
    restore_context
.Lhp_continue:
    test eax, eax
    game_jump 0xa3b2c4
.Lextra_key:
    .asciz "Server19_ExtraNormalDamageMax"
.Lhp_key:
    .asciz "Server19_MaxHpValue"
