/* ARM V0.3.0 training entry: execute the original update, then consume the
 * mailbox request at most once per 16 frames. Calls use the i386 IL2CPP ABI. */
.intel_syntax noprefix
.text
.equ BASE, X86_BASE
.macro game_call va
    .byte 0xe8
    .long \va - BASE - (. - training_start) - 4
.endm
.global training_start
training_start:
    push ebp
    mov ebp, esp
    push ebx
    and esp, -16
    sub esp, 16
    mov eax, [ebp + 8]
    mov [esp], eax
    mov eax, [ebp + 12]
    mov [esp + 4], eax
    game_call 0x7a19db          /* BaseMonoCanvas.Update */
    mov dword ptr [esp], 0
    game_call 0x22b6e3d         /* Time.frameCount */
    test eax, 15
    jnz .Ldone
    call 1f
1:  pop ecx
    .set .Lpath_disp, .Lpath - 1b
    lea ecx, [ecx + .Lpath_disp]
    mov ebx, -100              /* AT_FDCWD */
    xor edx, edx
    mov eax, 301               /* i386 unlinkat */
    int 0x80
    test eax, eax
    jnz .Ldone
    mov dword ptr [esp], 0
    mov dword ptr [esp + 4], 10998
    mov dword ptr [esp + 8], 0
    game_call 0x1432a39        /* UINavigator.GoToNewbieSchoolLevelDetail */
.Ldone:
    mov ebx, [ebp - 4]
    mov esp, ebp
    pop ebp
    ret
.Lpath: .asciz "./gm-mailbox/battle-open"

