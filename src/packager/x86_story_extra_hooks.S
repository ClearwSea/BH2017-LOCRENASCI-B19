.intel_syntax noprefix
.text
.equ BASE, EXTRA_BASE
.equ STATE, 0x3651988
.macro jump_abs target
 .byte 0xe9
 .long \target - BASE - (. - voice_start) - 4
.endm
.macro call_abs target
 .byte 0xe8
 .long \target - BASE - (. - voice_start) - 4
.endm
.macro addr reg, target
 call 1f
1: pop \reg
 .set .Ldisp\@, \target - BASE - (1b - voice_start)
 lea \reg, [\reg + .Ldisp\@]
.endm
.macro local_addr reg, label
 call 1f
1: pop \reg
 .set .Ldisp\@, \label - 1b
 lea \reg, [\reg + .Ldisp\@]
.endm
.global voice_start, extra_prefix, capture, stop_skip, stop_chat, stop_dialog, stop_plot, stop_quit, stop_destroy, stop_die
voice_start:
.global bank_enter, bank_result
/* Entered after the legacy Dialog_ comparison with ESI pointing at chars.
   Its FXSAVE frame remains intact; successful Extra comparison enters the
   existing bank loader, otherwise resume the original Weekly comparison. */
extra_prefix:
 cmp dword ptr [esi-4], 16
 jl .Lweekly
 push esi
 local_addr edi, .Lextra
 mov ecx, 16
 repe cmpsw
 pop esi
 je .Lload
.Lweekly:
 cmp dword ptr [esi-4], 17
 jl .Lold_return
 jump_abs 0x3652604
.Lload:
 jump_abs 0x365261e
.Lold_return:
 jump_abs 0x36526aa

/* PostEvent has just returned the actual Wwise ID in EAX. */
capture:
 pushfd
 pushad
 test eax,eax
 jz .Lcapture_done
 mov esi,[ebp+12]
 test esi,esi
 jz .Lcapture_done
 mov edx,[esi+8]
 add esi,12
 cld
 cmp edx,10
 jl .Lcapture_done
 push esi
 local_addr edi,.Ldialog
 mov ecx,10
 repe cmpsw
 pop esi
 je .Lremember
 cmp edx,17
 jl .Ltry_extra
 push esi
 local_addr edi,.Lweekly_text
 mov ecx,17
 repe cmpsw
 pop esi
 je .Lremember
.Ltry_extra:
 cmp edx,16
 jl .Lcapture_done
 local_addr edi,.Lextra
 mov ecx,16
 repe cmpsw
 jne .Lcapture_done
.Lremember:
 addr edx,STATE
 mov [edx],eax
.Lcapture_done:
 popad
 popfd
 mov esi,eax
 test esi,esi
 jz .Lpost_failed
 jump_abs 0x148b2af
.Lpost_failed:
 jump_abs 0x148b29a

/* Each wrapper preserves the original argument registers, flags and floating
   point state, stops only the latest matching ID, then runs the real prologue. */
.macro lifecycle name, prologue, cont
\name:
 pushfd
 pushad
 mov ebp,esp
 and esp,-16
 sub esp,560
 fxsave [esp+48]
 addr edi,STATE
 mov eax,[edi]
 test eax,eax
 jz 1f
 mov dword ptr [edi],0
 mov dword ptr [esp],0
 mov [esp+4],eax
 mov dword ptr [esp+8],0
 call_abs 0x465820
1:
 fxrstor [esp+48]
 mov esp,ebp
 popad
 popfd
 \prologue
 jump_abs \cont
.endm
.macro p3
 push ebp
 mov ebp,esp
 push ebx
 push esi
.endm
.macro p4
 push ebp
 mov ebp,esp
 push ebx
 push edi
 push esi
.endm
.macro p2
 push ebp
 mov ebp,esp
 push ebx
 and esp,-16
.endm
lifecycle stop_skip,p3,0xfe253c
lifecycle stop_chat,p4,0xb33fae
lifecycle stop_dialog,p4,0xb33c7c
lifecycle stop_plot,p2,0xb34784
lifecycle stop_quit,p4,0xb34459
lifecycle stop_destroy,p3,0xb33201
lifecycle stop_die,p4,0xfe17b0
.Ldialog: .short 'V','O','_','D','i','a','l','o','g','_'
.Lweekly_text: .short 'V','O','_','W','e','e','k','l','y','_','D','i','a','l','o','g','_'
.Lextra: .short 'V','O','_','E','x','t','r','a','_','D','i','a','l','o','g','_'

/* ESI points at the original aligned bank word. 0 fresh, 1 ready, 2 busy,
 * 3/4 retry, 5 exhausted. Keep the next failure state in the private frame
 * between the bank ID (32) and FXSAVE (48). No polling on the audio thread. */
bank_enter:
 mov eax,[esi]
 test eax,eax
 jz .Lfirst_try
 cmp eax,3
 jb .Lskip_bank
 cmp eax,4
 ja .Lskip_bank
 lea ecx,[eax+1]
 jmp .Lclaim_bank
.Lfirst_try:
 mov ecx,3
.Lclaim_bank:
 mov edx,2
 lock cmpxchg [esi],edx
 jne .Lskip_bank
 mov [esp+36],ecx
 jump_abs 0x3652637
bank_result:
 cmp eax,1
 je .Lpublish_bank
 mov eax,[esp+36]
.Lpublish_bank:
 mov [esi],eax
.Lskip_bank:
 jump_abs 0x36526aa
