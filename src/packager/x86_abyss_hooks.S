/* Final-floor behavior from the ARM 1.9 offline port. */
.intel_syntax noprefix
.text
.equ BASE, 0x36527b0
.macro game_call va
    .byte 0xe8
    .long \va - BASE - (. - abyss_start) - 4
.endm
.macro game_jump va
    .byte 0xe9
    .long \va - BASE - (. - abyss_start) - 4
.endm
.macro image_address reg, va
    call 1f
1:  pop \reg
    .set .Ldisp\@, \va - BASE - (1b - abyss_start)
    lea \reg, [\reg + .Ldisp\@]
.endm

.global abyss_start, prepare_progress, continue_or_exit, keep_prepare, damage_selector
abyss_start:
/* Clamp only the three preparation lookups. The ranking still reads 33. */
prepare_progress:
    sub esp, 12
    mov eax, [esp + 16]
    mov [esp], eax
    game_call 0x9aaa22          /* EndlessModule.CurrentFinishProgress */
    add esp, 12
    cmp eax, 33
    jb .Lprogress_return
    mov eax, 32
.Lprogress_return:
    ret

/* The result screen leaves battle at 33. Prepare can still restart floor 33. */
continue_or_exit:
    push ebp
    mov ebp, esp
    push ebx
    push edi
    push esi
    and esp, -16
    sub esp, 16
    /* Reuse the metadata and Singleton<EndlessModule> initialization
       sequence from x86 EndlessPreparePageContext.SetupInfoPanel. */
    image_address ebx, 0x33e39d8
    cmp byte ptr [ebx + 0x1fa64a], 0
    jne .Lmetadata_ready
    mov eax, [ebx - 0x5afa0]
    mov eax, [eax]
    mov [esp], eax
    game_call 0x42d420
    mov byte ptr [ebx + 0x1fa64a], 1
.Lmetadata_ready:
    mov eax, [ebx - 0x608e8]
    mov eax, [eax]
    test byte ptr [eax + 0xb1], 1
    jz .Lclass_ready
    cmp dword ptr [eax + 0x60], 0
    jne .Lclass_ready
    mov [esp], eax
    game_call 0x42d430
.Lclass_ready:
    mov eax, [ebx - 0x608e4]
    mov eax, [eax]
    mov [esp + 4], eax
    mov dword ptr [esp], 0
    game_call 0x1b39363
    test eax, eax
    jz .Lcontinue
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    game_call 0x9aaa22
    cmp eax, 33
    jb .Lcontinue
    lea esp, [ebp - 12]
    pop esi
    pop edi
    pop ebx
    pop ebp
    game_jump 0x9aac9d          /* EndlessFloorEndPageContext.Exit */
.Lcontinue:
    /* Restore the stack as it was after the overwritten original prologue. */
    lea esp, [ebp - 12]
    game_jump 0x9aae70

/* Run after the original button state logic. Keep only Prepare visible. */
keep_prepare:
    mov eax, [ebp + 8]
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    game_call 0x776993          /* BaseContext.view */
    test eax, eax
    jz .Lmain_return
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    game_call 0x22589ce         /* GameObject.transform */
    test eax, eax
    jz .Lmain_return
    mov esi, eax
    image_address eax, BASE + (.Lprepare_path - abyss_start)
    mov [esp], eax
    game_call 0x29549a0         /* il2cpp_string_new */
    mov [esp], esi
    mov [esp + 4], eax
    mov dword ptr [esp + 8], 0
    game_call 0x22bad90         /* Transform.Find */
    test eax, eax
    jz .Lmain_return
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    game_call 0x224c33e         /* Component.gameObject */
    test eax, eax
    jz .Lmain_return
    mov [esp], eax
    mov dword ptr [esp + 4], 1
    mov dword ptr [esp + 8], 0
    game_call 0x2258bc3         /* GameObject.SetActive */
.Lmain_return:
    lea esp, [ebp - 12]
    pop esi
    pop edi
    pop ebx
    pop ebp
    ret
.Lprepare_path:
    .asciz "ActionBtns/Prepare"

/* Match ARM: scale four final channels for avatar attackers only. */
damage_selector:
    pushfd
    cmp word ptr [esi + 0x6a], 3
    jne .Ldamage_return
    pushad
    sub esp, 20
    movdqu [esp + 4], xmm0
    image_address edi, 0x3651984
    mov eax, [edi]
    test eax, eax
    jne .Lmode_ready
    mov dword ptr [edi], 20
    mov eax, 295               /* i386 openat(AT_FDCWD, path, O_RDONLY) */
    mov ebx, -100
    image_address ecx, BASE + (.Ldamage_path - abyss_start)
    xor edx, edx
    xor esi, esi
    int 0x80
    test eax, eax
    js .Lmode_cached
    mov ebx, eax
    mov eax, 3                 /* read(fd, &mode, 4) */
    mov ecx, esp
    mov edx, 4
    int 0x80
    mov edx, eax
    mov eax, 6                 /* close(fd) */
    int 0x80
    cmp edx, 4
    jne .Lmode_cached
    cmp dword ptr [esp], 1
    jne .Lmode_cached
    mov dword ptr [edi], 1
.Lmode_cached:
    mov eax, [edi]
.Lmode_ready:
    cmp eax, 1
    je .Ldamage_restore
    mov esi, [esp + 24]         /* ESI as saved by pushad */
    lea ecx, [esi + 8]
    mov ebx, 4
.Ldamage_channel:
    mov eax, [ecx]
    test eax, eax
    jle .Ldamage_next
    cmp eax, 0x7f800000
    jae .Ldamage_next
    cmp eax, 0x7d4ccccb
    ja .Ldamage_limit
    movd xmm0, eax
    mov dword ptr [esp], 0x41a00000
    mulss xmm0, [esp]
    movss [ecx], xmm0
    jmp .Ldamage_next
.Ldamage_limit:
    mov dword ptr [ecx], 0x7f7fffff
.Ldamage_next:
    add ecx, 4
    dec ebx
    jne .Ldamage_channel
.Ldamage_restore:
    movdqu xmm0, [esp + 4]
    add esp, 20
    popad
.Ldamage_return:
    popfd
    mov dword ptr [esi + 0xcc], 2
    game_jump 0x971fed
.Ldamage_path:
    .asciz "./damage-mode.bin"
