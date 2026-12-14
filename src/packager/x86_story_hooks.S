/* x86 IL2CPP compatibility hooks. All original calls are relative to this image. */
.intel_syntax noprefix
.text
.equ BASE, 0x3652240
.equ VOICE_STATE, 0x3651980

.macro original_call address
    .byte 0xe8
    .long \address - BASE - (. - story_start) - 4
.endm
.macro original_jump address
    .byte 0xe9
    .long \address - BASE - (. - story_start) - 4
.endm
.macro address reg, label
    call 1f
1:  pop \reg
    .set .Ldisp\@, \label - 1b
    lea \reg, [\reg + .Ldisp\@]
.endm
.macro image_address reg, va
    call 1f
1:  pop \reg
    .set .Ldisp\@, \va - BASE - (1b - story_start)
    lea \reg, [\reg + .Ldisp\@]
.endm
.macro save_context
    pushfd
    pushad
    mov ebp, esp
    and esp, -16
    sub esp, 560
    fxsave [esp + 48]
.endm
.macro restore_context
    mov esp, ebp
    popad
    popfd
.endm

.global story_start, shield_clamp, lock_core, lock_added, story_voice
story_start:

/* (ActorAbility*, char const*, include_overrides) -> managed key or NULL.
 * HasParam also initializes the original closed Dictionary MethodInfo.
 */
lookup_marker:
    push ebp
    mov ebp, esp
    push ebx
    push esi
    push edi
    and esp, -16
    sub esp, 16
    mov esi, [ebp + 8]
    test esi, esi
    jz .Lmarker_absent
    cmp dword ptr [esi + 0x64], 0
    je .Lmarker_absent
    mov eax, [ebp + 12]
    mov [esp], eax
    original_call 0x29549a0          /* il2cpp_string_new */
    mov edi, eax
    test edi, edi
    jz .Lmarker_absent
    mov [esp], esi
    mov [esp + 4], edi
    mov dword ptr [esp + 8], 0
    original_call 0xa2d838           /* ActorAbility.HasParam */
    test al, al
    jz .Lcheck_source
    cmp dword ptr [ebp + 16], 0
    jne .Lmarker_present
.Lcheck_source:
    mov eax, [esi + 0x60]
    test eax, eax
    jz .Lmarker_absent
    mov eax, [eax + 0x18]
    test eax, eax
    jz .Lmarker_absent
    image_address ecx, 0x33745d0
    mov ecx, [ecx]
    mov ecx, [ecx]
    mov [esp], eax
    mov [esp + 4], edi
    mov [esp + 8], ecx
    original_call 0x185e605          /* Dictionary<string,object>.ContainsKey */
    test al, al
    jz .Lmarker_absent
.Lmarker_present:
    mov eax, edi
    jmp .Lmarker_return
.Lmarker_absent:
    xor eax, eax
.Lmarker_return:
    lea esp, [ebp - 12]
    pop edi
    pop esi
    pop ebx
    pop ebp
    ret

shield_clamp:
    save_context
    movss [esp + 32], xmm0
    mov eax, [esi + 0x10]
    mov [esp], eax
    address eax, .Lshield_key
    mov [esp + 4], eax
    mov dword ptr [esp + 8], 1
    call lookup_marker
    test eax, eax
    jz .Lshield_done
    mov [esp + 4], eax
    mov eax, [esi + 0x10]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    original_call 0xa2d8a9           /* ActorAbility.GetFloatParam */
    fstp dword ptr [esp + 12]
    mov eax, [esp + 32]
    mov [esp + 4], eax
    mov dword ptr [esp], 0
    mov dword ptr [esp + 8], 0
    mov dword ptr [esp + 16], 0
    original_call 0x2280626          /* Mathf.Clamp(value, 0, cap) */
    fstp dword ptr [esp + 32]
.Lshield_done:
    fxrstor [esp + 48]
    movss xmm0, [esp + 32]
    restore_context
    movss [esi + 0x28], xmm0
    original_jump 0x8b8266

/* Store speed in the ability's original override map. */
.macro set_speed
    mov eax, [edi + 0x10]
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    original_call 0xa2dc5f           /* ActorAbility.CheckOverrideMapForWrite */
    address eax, .Lspeed_key
    mov [esp], eax
    original_call 0x29549a0
    mov [esp + 4], eax
    mov eax, [edi + 0x10]
    mov [esp], eax
    mov eax, [esp + 40]
    mov [esp + 8], eax
    mov dword ptr [esp + 12], 0
    original_call 0xa2d9d6           /* ActorAbility.SetFloatParam */
.endm
.macro lookup_acceleration
    mov eax, [edi + 0x10]
    mov [esp], eax
    address eax, .Lacceleration_key
    mov [esp + 4], eax
    mov dword ptr [esp + 8], 0
    call lookup_marker
.endm

lock_core:
    save_context
    mov eax, [ebp + 80]              /* Original [esp + 0x2c] animator speed. */
    mov [esp + 32], eax
    lookup_acceleration
    test eax, eax
    jz .Llock_original
    movss xmm1, [esp + 32]
    xorps xmm0, xmm0
    ucomiss xmm1, xmm0
    jne .Llock_reset
    jp .Llock_reset
    cmp byte ptr [esi + 8], 0
    je .Llock_reset
    mov [esp + 4], eax
    mov eax, [edi + 0x10]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    original_call 0xa2d8a9
    fstp dword ptr [esp + 36]
    mov dword ptr [esp], 0
    mov dword ptr [esp + 4], 0
    original_call 0x22b6b6f         /* Time.deltaTime */
    fstp dword ptr [esp + 44]
    mov eax, [edi + 0x34]
    mov [esp], eax
    mov dword ptr [esp + 4], 0
    original_call 0x788d11          /* Animator entity TimeScale */
    fstp dword ptr [esp + 40]
    movss xmm0, [esp + 36]
    mulss xmm0, [esp + 44]
    mulss xmm0, [esp + 40]
    movss [esp + 36], xmm0
    address eax, .Lspeed_key
    mov [esp], eax
    original_call 0x29549a0
    mov [esp + 4], eax
    mov eax, [edi + 0x10]
    mov [esp], eax
    mov dword ptr [esp + 8], 0
    original_call 0xa2d8a9
    fstp dword ptr [esp + 40]
    movss xmm0, [esp + 40]
    addss xmm0, [esp + 36]
    mov eax, [edi + 0x24]
    mov eax, [eax + 0x1c]            /* DefaultSpeed */
    mov [esp + 4], eax
    movss [esp + 8], xmm0
    mov dword ptr [esp], 0
    mov dword ptr [esp + 12], 0
    original_call 0x227ff99         /* Mathf.Min */
    fstp dword ptr [esp + 40]
    mov eax, [esp + 40]
    mov [esp + 32], eax
    jmp .Llock_set
.Llock_reset:
    mov dword ptr [esp + 40], 0
.Llock_set:
    set_speed
    fxrstor [esp + 48]
    movss xmm1, [esp + 32]
    xorps xmm0, xmm0
    restore_context
    original_jump 0x8cf672
.Llock_original:
    fxrstor [esp + 48]
    restore_context
    movss xmm1, [esp + 0x2c]
    xorps xmm0, xmm0
    original_jump 0x8cf654

lock_added:
    save_context
    mov edi, [ebp + 40]             /* Original first stack argument. */
    test edi, edi
    jz .Ladded_original
    lookup_acceleration
    test eax, eax
    jz .Ladded_original
    mov dword ptr [esp + 40], 0
    set_speed
.Ladded_original:
    fxrstor [esp + 48]
    restore_context
    push ebp
    mov ebp, esp
    push ebx
    push esi
    original_jump 0x8cf1fa

story_voice:
    save_context
    mov esi, [ebp + 44]             /* WwiseAudioManager.Post event name. */
    test esi, esi
    jz .Lvoice_original
    mov ecx, [esi + 8]
    cmp ecx, 10
    jl .Lvoice_original
    add esi, 12
    cld
    push esi
    address edi, .Ldialog_prefix
    mov ecx, 10
    repe cmpsw
    pop esi
    je .Lvoice_load
    cmp dword ptr [esi - 4], 17
    jl .Lvoice_original
    address edi, .Lweekly_prefix
    mov ecx, 17
    repe cmpsw
    jne .Lvoice_original
.Lvoice_load:
    image_address esi, VOICE_STATE
    xor eax, eax
    mov edx, 2
    lock cmpxchg dword ptr [esi], edx
    jne .Lvoice_original
    address eax, .Lbank_path
    mov [esp], eax
    original_call 0x29549a0
    mov [esp + 4], eax
    mov dword ptr [esp], 0
    mov dword ptr [esp + 8], 0
    original_call 0x44c3cb         /* AkSoundEngine.AddBasePath */
    address eax, .Lbank_name
    mov [esp], eax
    original_call 0x29549a0
    mov [esp + 4], eax
    mov dword ptr [esp], 0
    mov dword ptr [esp + 8], -1
    lea eax, [esp + 32]
    mov [esp + 12], eax
    mov dword ptr [esp + 16], 0
    original_call 0x43d186         /* AkSoundEngine.LoadBank */
    cmp eax, 1
    jne .Lvoice_original
    mov dword ptr [esi], 1
.Lvoice_original:
    fxrstor [esp + 48]
    restore_context
    push ebp
    mov ebp, esp
    push ebx
    push edi
    push esi
    original_jump 0x148b11d

.Lshield_key:       .asciz "Server19_MaxShieldValue"
.Lacceleration_key: .asciz "Server19_DefaultAcceleration"
.Lspeed_key:        .asciz "Server19_LockForwardCurrentSpeed"
.Lbank_path:        .asciz "/data/data/com.miHoYo.enterprise.NGHSoI/files/data/bh3-server19-audio/"
.Lbank_name:        .asciz "server19_story_voice.bnk"
.Ldialog_prefix:
    .short 'V','O','_','D','i','a','l','o','g','_'
.Lweekly_prefix:
    .short 'V','O','_','W','e','e','k','l','y','_','D','i','a','l','o','g','_'
