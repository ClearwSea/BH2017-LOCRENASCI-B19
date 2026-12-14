/* Preserve caller state and provide the reviewed base-health cap argument. */
.intel_syntax noprefix
.text
.equ BASE, X86_BASE
.macro game_call va
    .byte 0xe8
    .long \va - BASE - (. - equip_start) - 4
.endm
.macro game_jump va
    .byte 0xe9
    .long \va - BASE - (. - equip_start) - 4
.endm
.global equip_start, health_cap
 equip_start:
 health_cap:
    mov dword ptr [esp], 0       /* displaced original instruction */
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
    test esi, esi               /* only SwitchType == MaxHP */
    jnz .Ldone
    mov eax, [ebp + 8]          /* saved original EBP */
    mov eax, [eax + 0x10]       /* ActorAbility */
    mov [esp + 20], eax
    mov [esp], eax
    call 1f
1:  pop edx
    .set .Lkey_disp, .Lkey - 1b
    lea edx, [edx + .Lkey_disp]
    mov [esp + 4], edx
    mov dword ptr [esp + 8], 1   /* source and override markers */
    game_call 0x3652240
    test eax, eax
    jz .Ldone
    mov [esp + 4], eax
    mov eax, [esp + 20]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    game_call 0xa2d8a9
    fstp dword ptr [esp + 16]
    mov eax, [ebp + 12]         /* saved ESP = entry ESP - 4 */
    mov edx, [esp + 16]
    mov [eax + 0x1c], edx       /* original [ESP + 0x18] */
.Ldone:
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
    game_jump 0xa3b2b7
.Lkey: .asciz "Server19_BaseMaxHealthClamp"


/* Four compiled paths store the same selected basis. Only the reviewed caller
 * supplies the seventh cap argument; all other callers keep original behavior. */
.global health_store
health_store:
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
    fstp dword ptr [esp + 16]
    mov eax, [ebp + 8]          /* callee's frame */
    call 2f
2:  pop edx
    .set .Lcaller_delta, 0xa3b2bc - BASE - (2b - equip_start)
    lea edx, [edx + .Lcaller_delta]
    cmp [eax + 4], edx
    jne .Lstore_restore
    movss xmm0, [eax + 0x20]    /* caller's seventh argument */
    xorps xmm1, xmm1
    ucomiss xmm0, xmm1
    jbe .Lstore_restore
    movss xmm1, [esp + 16]
    ucomiss xmm1, xmm0
    jbe .Lstore_restore
    movss [esp + 16], xmm0
.Lstore_restore:
    fxrstor [esp + 32]
    fstp st(0)
    fld dword ptr [esp + 16]
    mov esp, ebp
    popad
    popfd
    fstp dword ptr [edi + 0x84]
    ret

/* Extend AttackData with the same zero-initialized two-word state as ARM. */
.global restricted_ctor
restricted_ctor:
    mov dword ptr [eax + 0xd0], 0
    mov dword ptr [eax + 0xd4], 0
    mov word ptr [eax + 0x24], 0x101
    game_jump 0x1092fdc

/* Damage ratio: ARM keeps the original path without the restricted marker;
 * with it, defer the two factors, include the accumulated ratio and clamp. */
.macro restricted_ratio label, factor1, factor2, original, continuation
.global \label
\label:
    pushfd
    push eax
    sub esp, 16
    movdqu [esp], xmm1
    subss xmm0, [esp + 0x40]      /* original [esp + 0x28] */
    cmp dword ptr [esi + 0xd4], 0
    jne 3f
    movdqu xmm1, [esp]
    add esp, 16
    pop eax
    popfd
    game_jump \original
3:
    movss xmm1, [esp + \factor1 + 24]
    mulss xmm1, [esp + \factor2 + 24]
    mulss xmm1, [esi + 0xd0]
    call 4f
4:  pop eax
    .set .Lratio_delta\@, .Lratio_bounds - 4b
    lea eax, [eax + .Lratio_delta\@]
    ucomiss xmm1, [eax]
    jp 5f
    jae 5f
    movss xmm1, [eax]
5:  ucomiss xmm1, [eax + 4]
    jp 6f
    jbe 6f
    movss xmm1, [eax + 4]
6:  mulss xmm0, xmm1
    movss [esp + 0x3c], xmm0      /* original [esp + 0x24] */
    movdqu xmm1, [esp]
    add esp, 16
    pop eax
    popfd
    game_jump \continuation
.endm
restricted_ratio ratio_first, 0x148, 0x144, 0x96ff7f, 0x96ff97
restricted_ratio ratio_second, 0xe4, 0xe0, 0x97073e, 0x970756
.Lratio_bounds: .long 0x3e19999a, 0x3f800000

/* The restricted variant performs its work in OnBeingHit; skip the legacy
 * post-hit handler only when that source marker exists. */
.global restricted_post
restricted_post:
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
    mov eax, [ebp + 12]         /* saved ESP is entry ESP - 4 */
    mov eax, [eax + 8]          /* mixin argument */
    mov eax, [eax + 0x10]
    mov [esp], eax
    call 7f
7:  pop edx
    .set .Lrestricted_key_delta, .Lrestricted_key - 7b
    lea edx, [edx + .Lrestricted_key_delta]
    mov [esp + 4], edx
    mov dword ptr [esp + 8], 1
    game_call 0x3652240
    test eax, eax
    jz .Lpost_original
    mov dword ptr [ebp + 28], 0 /* return false */
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
    ret
.Lpost_original:
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
    push ebp
    mov ebp, esp
    push ebx
    push edi
    game_jump 0x8d51b6
.Lrestricted_key: .asciz "Server19_RestrictedDamageTaken"

/* Record the predicate's original context in unused stack slot +0x3c, and
 * supply the owner context for the non-2 restricted marker mode. */
.global restricted_pre
restricted_pre:
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
    mov ecx, [ebp + 12]
    mov dword ptr [ecx + 0x40], 0
    mov eax, [ebp + 8]
    mov eax, [eax + 8]
    mov eax, [eax + 0x10]
    mov [esp + 20], eax
    mov [esp], eax
    call 8f
8:  pop edx
    .set .Lpre_key_delta, .Lrestricted_key - 8b
    lea edx, [edx + .Lpre_key_delta]
    mov [esp + 4], edx
    mov dword ptr [esp + 8], 1
    game_call 0x3652240
    test eax, eax
    jz .Lpre_restore
    mov [esp + 4], eax
    mov eax, [esp + 20]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    game_call 0xa2d8a9
    fstp dword ptr [esp + 16]
    mov ecx, [ebp + 12]
    mov eax, [ebp + 28]
    or eax, 1
    mov [ecx + 0x40], eax
    cmp dword ptr [esp + 16], 0x40000000
    je .Lpre_restore
    mov eax, [ebp + 8]
    mov eax, [eax + 8]
    mov eax, [eax + 8]
    mov [ebp + 28], eax
.Lpre_restore:
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
    mov [esp + 0x10], eax
    mov eax, [esp + 0x28]
    game_jump 0x8d59bd

/* The reviewed predicate succeeded. For a marked ability, accumulate the
 * restricted factor on AttackData, run optional original actions, and return
 * false so the old post-hit calculation does not run a second time. */
.global restricted_apply
restricted_apply:
    test al, al
    jz .Lapply_false
    test dword ptr [esp + 0x3c], 1
    jz .Lapply_original
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 592
    fxsave [esp + 64]
    mov esi, [ebp + 0]          /* event argument */
    mov edi, [ebp + 8]
    mov edi, [edi + 8]          /* mixin argument */
    mov ebx, [edi + 0x24]       /* configuration */
    test ebx, ebx
    jz .Lapply_error
    cmp byte ptr [ebx + 0x26], 0
    je .Lapply_actions
    mov eax, [edi + 0x10]
    mov [esp], eax
    mov eax, [ebx + 0x18]
    mov [esp + 4], eax
    mov dword ptr [esp + 8], 0
    game_call 0xa0ebac
    fstp dword ptr [esp + 32]
    mov eax, [esi + 0x2c]
    test eax, eax
    jz .Lapply_error
    movss xmm0, [esp + 32]
    call 9f
9:  pop edx
    .set .Lone_delta, .Lratio_bounds + 4 - 9b
    lea edx, [edx + .Lone_delta]
    addss xmm0, [edx]
    cmp dword ptr [eax + 0xd4], 0
    je 10f
    mulss xmm0, [eax + 0xd0]
10: movss [eax + 0xd0], xmm0
    mov dword ptr [eax + 0xd4], 1
.Lapply_actions:
    mov eax, [ebx + 0x30]
    test eax, eax
    jz .Lapply_done
    mov edx, [ebp + 12]
    add edx, 4                  /* original ESP */
    mov ecx, [edx]
    mov [esp], ecx
    mov [esp + 4], eax
    mov ecx, [edx + 8]
    mov [esp + 8], ecx
    mov ecx, [edx + 0xc]
    mov [esp + 0xc], ecx
    mov ecx, [edx + 0x3c]
    and ecx, -2
    mov [esp + 0x10], ecx
    mov ecx, [edx + 0x14]
    mov [esp + 0x14], ecx
    mov dword ptr [esp + 0x18], 0
    game_call 0xa0e93a
.Lapply_done:
    fxrstor [esp + 64]
    mov esp, ebp
    popad
    popfd
.Lapply_false:
    xor eax, eax
    game_jump 0x8d5a9b
.Lapply_original:
    game_jump 0x8d59e9
.Lapply_error:
    fxrstor [esp + 64]
    mov esp, ebp
    popad
    popfd
    game_jump 0x8d5aa6

/* Later ARM semantics ignore non-positive and unordered cap values. */
.global normal_cap
normal_cap:
    movss [esp + 4], xmm0
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 544
    fxsave [esp + 32]
    mov eax, [esi + 0x10]
    mov [esp + 20], eax
    mov [esp], eax
    call 11f
11: pop edx
    .set .Lnormal_key_delta, .Lnormal_key - 11b
    lea edx, [edx + .Lnormal_key_delta]
    mov [esp + 4], edx
    mov dword ptr [esp + 8], 1
    game_call 0x3652240
    test eax, eax
    jz .Lnormal_done
    mov [esp + 4], eax
    mov eax, [esp + 20]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    game_call 0xa2d8a9
    fstp dword ptr [esp + 24]
    xorps xmm1, xmm1
    movss xmm0, [esp + 24]
    ucomiss xmm0, xmm1
    jbe .Lnormal_done
    mov ecx, [ebp + 12]
    movss xmm0, [ecx + 8]
    ucomiss xmm0, [esp + 24]
    jbe .Lnormal_done
    mov eax, [esp + 24]
    mov [ecx + 8], eax
.Lnormal_done:
    fxrstor [esp + 32]
    mov esp, ebp
    popad
    popfd
    game_jump 0x8d1d5d
.Lnormal_key: .asciz "Server19_ExtraNormalDamageMax"
