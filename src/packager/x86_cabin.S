/* B19 i386. All internal calls use the image slide of the original library. */
.intel_syntax noprefix
.text
.global cabin_start, weapon_empty, stigmata_empty, cook_gold, cook_icon, face_cache, defend_cap
cabin_start:
.macro invoke dest
    .byte 0xe8
    .long \dest - CABIN_VA - (. - cabin_start) - 4
.endm
.macro resume dest
    .byte 0xe9
    .long \dest - CABIN_VA - (. - cabin_start) - 4
.endm
.macro reset_preview next, done
    /* The client already stored GetFilterList* in this+0x9c and read its count. */
    cmp dword ptr [esi + 0x84], 4
    jne 1f
    mov eax, [esi + 0x9c]
    test eax, eax
    jz 1f
    cmp dword ptr [eax + 12], 0
    jne 1f
    mov dword ptr [esi + 0x98], 0
    mov [esp], esi
    mov dword ptr [esp+4], 0
    invoke 0x7f8b9c
    resume \done
1:  mov eax, [ebx - 0x6a4f8]
    resume \next
.endm
weapon_empty:
    reset_preview 0x7fcb9e, 0x7fccc8
stigmata_empty:
    reset_preview 0x7fd28a, 0x7fd3b4

/* Both cooking screens use the same player S-coin source as the cabin preview. */
cook_gold:
    push ebp
    mov ebp, esp
    push ebx
    and esp, -16
    sub esp, 16
    call 1f
1:  pop ebx
    .set got_delta, 0x33e39d8 - CABIN_VA - (1b - cabin_start)
    add ebx, offset got_delta
    mov eax, [ebx - 0x62c74]
    mov eax, [eax]
    mov [esp], eax
    invoke 0x42d420
    mov eax, [ebx - 0x6a15c]
    mov eax, [eax]
    test byte ptr [eax+0xb1], 1
    jz 2f
    cmp dword ptr [eax+0x60], 0
    jne 2f
    mov [esp], eax
    invoke 0x42d430
2:  mov eax, [ebx - 0x69fe8]
    mov eax, [eax]
    mov [esp+4], eax
    mov dword ptr [esp], 0
    invoke 0x1b39363
    test eax, eax
    jz 3f
    mov [esp], eax
    mov dword ptr [esp+4], 0
    invoke 0x11fd807
    test eax, eax
    jz 3f
    mov eax, [eax+0x28]
3:  mov ebx, [ebp-4]
    leave
    ret
cook_icon:
    push ebp
    mov ebp, esp
    and esp, -16
    sub esp, 16
    call 1f
1:  pop eax
    .set icon_delta, coin_path - 1b
    add eax, offset icon_delta
    mov [esp], eax
    invoke 0x29549a0
    leave
    ret
coin_path: .asciz "SpriteOutput/GeneralIcon/IconSC"

/* FetchMatInfoProvider returns ESI, with the realignment frame still active.
 * GetFaceMatInfo uses a 20-byte hidden result and pops its result pointer. */
face_cache:
    test esi, esi
    jz 2f
    mov edi, [esi+0x14]
    test edi, edi
    jz 2f
    mov edi, [edi+12]
    xor ebx, ebx
    sub esp, 48
1:  cmp ebx, edi
    jae 3f
    lea eax, [esp+16]
    mov [esp], eax
    mov [esp+4], esi
    mov [esp+8], ebx
    mov dword ptr [esp+12], 0
    invoke 0x10900cc
    sub esp, 4
    inc ebx
    jmp 1b
3:  add esp, 48
2:  mov eax, esi
    lea esp, [ebp-12]
    resume 0x108fe85

/* The legacy GlobalMainShield hook writes +0x28. DefendWithShield has its
 * own two fields and must clamp before computing the initial ratio. */
defend_cap:
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 560
    fxsave [esp+48]
    movss [esp+32], xmm0
    mov eax, [esi+0x10]
    mov [esp], eax
    call 1f
1:  pop eax
    .set key_delta, 0x36526be - CABIN_VA - (1b - cabin_start)
    add eax, offset key_delta
    mov [esp+4], eax
    mov dword ptr [esp+8], 1
    invoke 0x3652240
    test eax, eax
    jz 2f
    mov [esp+4], eax
    mov eax, [esi+0x10]
    mov [esp], eax
    mov dword ptr [esp+8], 0
    invoke 0xa2d8a9
    fstp dword ptr [esp+12]
    mov eax, [esp+32]
    mov [esp+4], eax
    mov dword ptr [esp], 0
    mov dword ptr [esp+8], 0
    mov dword ptr [esp+16], 0
    invoke 0x2280626
    fstp dword ptr [esp+32]
2:  fxrstor [esp+48]
    movss xmm0, [esp+32]
    mov esp, ebp
    popad
    movss [esi+0x2c], xmm0
    resume 0x68b52b
