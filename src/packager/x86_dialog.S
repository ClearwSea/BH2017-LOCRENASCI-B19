/* UI-thread-only deferral for GeneralDialogContext before SceneCanvas exists. */
.intel_syntax noprefix
.text
.global dialog_start, replay
.macro invoke addr
 .byte 0xe8
 .long \addr - DIALOG_VA - (. - dialog_start) - 4
.endm
.macro queue_address
 call 1f
1: pop esi
 .set delta\@, DIALOG_QUEUE - DIALOG_VA - (1b - dialog_start)
 add esi, offset delta\@
.endm
/* Only retire collected managers. Compact live rows in FIFO order before
 * enqueue so a hole left by another manager cannot reorder a live queue. */
.macro sweep
 queue_address
 mov edi,esi
 lea eax,[esi+128]
 mov [esp+24],eax
1:
 mov eax,[esi]
 test eax,eax
 jz 4f
 mov [esp],eax
 invoke 0x2953ec0
 test eax,eax
 jnz 2f
 mov eax,[esi]
 mov [esp],eax
 mov dword ptr [esi],0
 invoke 0x2953ef0
 mov eax,[esi+4]
 mov [esp],eax
 mov dword ptr [esi+4],0
 invoke 0x2953ef0
 jmp 4f
2:
 cmp edi,esi
 je 3f
 movdqu xmm0,[esi]
 movdqu [edi],xmm0
 mov dword ptr [esi],0
 mov dword ptr [esi+4],0
3:
 add edi,16
4:
 add esi,16
 cmp esi,[esp+24]
 jb 1b
.endm
dialog_start:
 push ebp
 mov ebp,esp
 push ebx
 push edi
 push esi
 mov ebx,[ebp+8]
 test ebx,ebx
 jz original
 cmp dword ptr [ebx+0x50],0
 jne original
 mov edi,[ebp+12]
 test edi,edi
 jz original
 and esp,-16
 sub esp,32
 mov [esp],edi
 invoke 0x29544a0
 test eax,eax
 jz original
 mov [esp],eax
 invoke 0x2953030
 test eax,eax
 jz original
 mov esi,eax
 call 1f
1: pop edi
 .set name_delta, dialog_name - 1b
 add edi, offset name_delta
 mov ecx,21
 cld
 repe cmpsb
 jne original
 sweep
 queue_address
 mov edi,8
find_slot:
 cmp dword ptr [esi],0
 je found
 add esi,16
 dec edi
 jnz find_slot
 jmp original
found:
 mov [esp],ebx
 mov dword ptr [esp+4],0
 invoke 0x2953e90 /* weak manager, no resurrection */
 test eax,eax
 jz original
 mov edi,eax
 mov eax,[ebp+12]
 mov [esp],eax
 mov dword ptr [esp+4],0
 invoke 0x2953e60
 test eax,eax
 jnz commit
 mov [esp],edi
 invoke 0x2953ef0
 jmp original
commit:
 mov [esi+4],eax
 mov eax,[ebp+16]
 mov [esi+8],eax
 mov eax,[ebp+20]
 mov [esi+12],eax
 mov [esi],edi
 lea esp,[ebp-12]
 pop esi
 pop edi
 pop ebx
 pop ebp
 ret
original:
 lea esp,[ebp-12]
 .byte 0xe9
 .long 0xc91c6e - DIALOG_VA - (. - dialog_start) - 4
dialog_name: .asciz "GeneralDialogContext"

/* Enter only on the normal SetMainCanvas return. Clear the slot before the
 * callback, retain the context and weak manager handles until the original ShowDialog returns. */
replay:
 mov ebx,[ebp+8]
 cmp dword ptr [ebx+0x50],0
 je finish
 and esp,-16
 sub esp,32
 queue_address
 mov edi,8
next:
 mov eax,[esi]
 test eax,eax
 jz advance
 mov [esp],eax
 invoke 0x2953ec0
 test eax,eax
 jz stale
 cmp eax,ebx
 jne advance
 mov eax,[esi+4]
 mov [esp],eax
 invoke 0x2953ec0
 mov [esp+4],eax
 mov [esp],ebx
 mov eax,[esi+8]
 mov [esp+8],eax
 mov eax,[esi+12]
 mov [esp+12],eax
 jmp detach
stale:
 mov dword ptr [esp+4],0
detach:
 mov eax,[esi]
 mov [esp+16],eax
 mov eax,[esi+4]
 mov [esp+20],eax
 mov dword ptr [esi],0
 mov dword ptr [esi+4],0
 cmp dword ptr [esp+4],0
 je release
 invoke 0xc91c68
release:
 mov eax,[esp+16]
 mov [esp],eax
 invoke 0x2953ef0
 mov eax,[esp+20]
 mov [esp],eax
 invoke 0x2953ef0
advance:
 add esi,16
 dec edi
 jnz next
finish:
 lea esp,[ebp-12]
 pop esi
 pop edi
 pop ebx
 pop ebp
 ret
