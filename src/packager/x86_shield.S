/* B19, 32-bit IL2CPP. Only handle the ordinary-shield predicate. */
.intel_syntax noprefix
.text
.globl shield_start
.macro invoke target
    .byte 0xe8
    .long \target - SHIELD_VA - (. - shield_start) - 4
.endm
.macro compare label, length, fail
    test eax, eax
    jz \fail
    mov esi, eax
    .byte 0x8d,0xbb
    .long \label - 1b
    mov ecx, \length
    repe cmpsb
    jne \fail
.endm
shield_start:
    push ebp
    mov ebp, esp
    push ebx
    push edi
    push esi
    sub esp, 44
    call 1f
1:  pop ebx
    mov eax, [ebp + 12]
    test eax,eax
    jz .Lold
    mov eax, [eax+8]
    test eax,eax
    jz .Lold
    cmp dword ptr [eax+8],27
    jne .Lold
    add eax,12
    compare .Lkey,54,.Lold
    mov eax,[ebp+24]
    test eax,eax
    jz .Lfalse
    mov [esp],eax
    invoke 0x29544a0
.Lclass:
    test eax,eax
    jz .Lfalse
    mov [esp],eax
    invoke 0x2953030
    compare .Lmonster,13,.Lparent
    invoke 0x2953060
    compare .Lns,9,.Lparent
    jmp .Lactor
.Lparent:
    invoke 0x2953090
    jmp .Lclass
.Lactor:
    mov eax,[ebp+24]
    mov eax,[eax+44]
    test eax,eax
    jz .Lfalse
    mov [ebp-16],eax
    mov dword ptr [ebp-20],16
.Llist:
    mov eax,[ebp-16]
    mov ecx,[ebp-20]
    mov edx,[eax+ecx]
    test edx,edx
    jz .Lnextlist
    mov ecx,[edx+12]
    test ecx,ecx
    js .Lfalse
    jz .Lnextlist
    mov edx,[edx+8]
    test edx,edx
    jz .Lfalse
    cmp ecx,[edx+12]
    ja .Lfalse
    lea eax,[edx+16]
    mov [ebp-24],eax
    lea eax,[eax+ecx*4]
    mov [ebp-28],eax
.Lability:
    mov eax,[ebp-24]
    cmp eax,[ebp-28]
    jae .Lnextlist
    add dword ptr [ebp-24],4
    mov eax,[eax]
    test eax,eax
    jz .Lability
    mov eax,[eax+8]
    test eax,eax
    jz .Lability
    mov ecx,[eax+12]
    add eax,16
    mov [ebp-32],eax
    lea edx,[eax+ecx*4]
    mov [ebp-36],edx
.Lmixin:
    mov eax,[ebp-32]
    cmp eax,[ebp-36]
    jae .Lability
    add dword ptr [ebp-32],4
    mov eax,[eax]
    test eax,eax
    jz .Lmixin
    mov edx,[ebp+24]
    cmp [eax+8],edx
    jne .Lmixin
    mov [ebp-40],eax
    mov [esp],eax
    invoke 0x29544a0
    mov [esp],eax
    invoke 0x2953030
    compare .Lshield,19,.Lmixin
    mov eax,[ebp-40]
    mov ecx,[eax+92]
    cmp ecx,1
    je .Lmixin
    cmp ecx,2
    je .Lmixin
    jmp .Lfalse
.Lnextlist:
    cmp dword ptr [ebp-20],20
    je .Ltrue
    mov dword ptr [ebp-20],20
    jmp .Llist
.Ltrue:
    mov eax,1
    jmp .Ldone
.Lfalse:
    xor eax,eax
.Ldone:
    add esp,44
    pop esi
    pop edi
    pop ebx
    pop ebp
    ret
.Lold:
    add esp,44
    /* The saved frame is the stock six-byte prologue. */
    .byte 0xe9
    .long 0xa445f6 - SHIELD_VA - (. - shield_start) - 4
.Lmonster: .asciz "MonsterActor"
.Lns: .asciz "MoleMole"
.Lshield: .asciz "AbilityShieldMixin"
.Lkey:
.byte 66,0,72,0,51,0,73,0,115,0,115,0,117,0,101,0,50,0,52,0,79,0,114,0,100,0,105,0,110,0,97,0,114,0,121,0,83,0,104,0,105,0,101,0,108,0,100,0,79,0,102,0,102,0

