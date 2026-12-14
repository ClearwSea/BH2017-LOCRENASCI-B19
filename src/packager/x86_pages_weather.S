/* The same random weather and original Action<WeatherInfo> callback as ARM. */
.intel_syntax noprefix
.text
.equ BASE, X86_BASE
.macro game_call va
    .byte 0xe8
    .long \va - BASE - (. - weather_start) - 4
.endm
.global weather_start
weather_start:
    push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    and esp, -16
    sub esp, 32
    mov edi, [ebp + 12]
    call 1f
1:  pop ebx
    .byte 0x81, 0xeb
    /* Runtime PLT entries index the GOT via EBX, including null handling. */
    .long BASE + (1b - weather_start) - 0x33e39d8
    test edi, edi
    jz .Lnull
    mov eax, [ebx - 0x33e39d8 + 0x33b3778]
    mov eax, [eax]
    mov [esp], eax
    game_call 0x42d420
    mov eax, [ebx - 0x33e39d8 + 0x33b3760]
    mov eax, [eax]
    mov [esp], eax
    game_call 0x42d420
    mov eax, [ebx - 0x33e39d8 + 0x33b2e28]
    mov eax, [eax]
    mov [esp], eax
    game_call 0x42d4b0
    mov esi, eax
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    game_call 0x145662e
    mov dword ptr [esp], 1
    mov dword ptr [esp + 4], 8
    mov dword ptr [esp + 8], 0
    game_call 0x2293bed
    mov [esi + 12], eax
    cmp eax, 5
    je .Lsnow
    mov dword ptr [esp], 5
    mov dword ptr [esp + 4], 31
    jmp .Ltemperature
.Lsnow:
    mov dword ptr [esp], -10
    mov dword ptr [esp + 4], 1
.Ltemperature:
    mov dword ptr [esp + 8], 0
    game_call 0x2293bed
    cvtsi2ss xmm0, eax
    movss [esi + 8], xmm0
    mov eax, [ebx - 0x33e39d8 + 0x33aa868]
    mov eax, [eax]
    mov [esp + 8], eax
    mov [esp + 4], esi
    mov [esp], edi
    game_call 0x15fa153
    lea esp, [ebp - 12]
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret
.Lnull:
    game_call 0x42d4d0
    ud2
