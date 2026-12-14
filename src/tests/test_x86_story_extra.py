"""Exercise Extra chapter entry and widget continuation using i386 instructions."""
import os
from pathlib import Path
import struct
import unittest
from packager import x86_story_extra as extra
try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_EAX as EAX, UC_X86_REG_EIP as EIP, UC_X86_REG_ESP as ESP, UC_X86_REG_EDI as EDI, UC_X86_REG_EBP as EBP, UC_X86_REG_ESI as ESI, UC_X86_REG_EFLAGS as EFLAGS
except ImportError:
    Uc = None

LIB = os.environ.get('BH19_X86_STORY_TEST_LIBRARY')

@unittest.skipUnless(Uc and LIB, 'requires Unicorn and BH19_X86_STORY_TEST_LIBRARY')
class ExtraStoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = Path(LIB).read_bytes()
        cls.data = extra.apply(cls.original, os.environ['BH3_TEST_ZIG'])
        phoff, = struct.unpack_from('<I', cls.data, 28)
        count, = struct.unpack_from('<H', cls.data, 44)
        _, cls.offset, cls.va, _, cls.size, _, _, _ = struct.unpack_from('<8I', cls.data, phoff + (count-1)*32)

    def machine(self):
        u = Uc(UC_ARCH_X86, UC_MODE_32)
        for addr, size in ((0x12d6000, 0x1000), (0x12dc000, 0x2000), (0x9f2000, 0x1000),
                           (0x42d000, 0x1000), (0x465000, 0x1000), (0x148b000, 0x1000), (0xb33000, 0x2000), (0xfe1000, 0x2000), (0x3651000, 0x1000), (0x3652000, 0x1000), (0xe6b000, 0x1000), (0xe6d000, 0x3000), (0xe66000, 0x1000), (0x4000000, 0x10000),
                           (self.va, (self.size + 0xfff) & ~0xfff)):
            u.mem_map(addr, size)
        u.mem_write(self.va, self.data[self.offset:self.offset+self.size])
        u.mem_write(0x3652000, self.data[0x35dc000:0x35dd000])
        for addr in (0x12dd000, 0x12dc000, 0x9f2000, 0x12d6000, 0x42d000, 0xe6b000, 0xe6d000, 0xe6e000, 0xe66000, 0x465000, 0x148b000, 0xb33000, 0xb34000, 0xfe1000, 0xfe2000):
            u.mem_write(addr, self.data[addr:addr+0x1000])
        return u

    def run_entry(self, chapter, registration, chapter_id, challenge):
        u = self.machine(); stack = 0x4008000; end = 0x4002000
        u.mem_write(stack, struct.pack('<4I', end, 0x4003000, chapter, 0))
        u.reg_write(ESP, stack)
        calls = []
        def hook(uc, addr, _size, _):
            if addr in (0x9f25d9, 0x12dcaa8, 0x12d668f):
                calls.append(addr)
                uc.reg_write(EAX, {0x9f25d9: chapter_id, 0x12dcaa8: registration,
                                   0x12d668f: challenge}[addr])
                sp = uc.reg_read(ESP)
                uc.reg_write(EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0]); uc.reg_write(ESP, sp+4)
            elif addr == 0x42d4d0:
                calls.append('error'); uc.emu_stop()
        u.hook_add(UC_HOOK_CODE, hook)
        u.emu_start(0x12dd146, end, count=200)
        return u.reg_read(EAX), calls

    def test_entry_unregistered_visible_registered_respects_challenge(self):
        for registered, cid, challenge, expected in ((0, 100, 100, 1), (1,100,100,0), (1,100,101,1)):
            result, calls = self.run_entry(0x4004000, registered, cid, challenge)
            self.assertEqual(result, expected)
            self.assertEqual(calls[-1], 0x12d668f if registered else 0x9f25d9)
        _, calls = self.run_entry(0, 0, 0, 0)
        self.assertEqual(calls, ['error'])

    def test_widget_registration_and_canvas_null_check(self):
        for registration in (0, 0x4005000):
            for canvas in (0, 0x4006000):
                u = self.machine(); sp, obj = 0x4008000, 0x4003000
                u.mem_write(obj + 0x28, struct.pack('<I', canvas))
                u.reg_write(ESP, sp); u.reg_write(EDI, obj)
                def hook(uc, addr, _size, _):
                    if addr == 0xe66daf:
                        stack = uc.reg_read(ESP)
                        self.assertEqual(struct.unpack('<I', uc.mem_read(stack + 4, 4))[0], obj)
                        uc.reg_write(EAX, registration)
                        uc.reg_write(EIP, struct.unpack('<I', uc.mem_read(stack, 4))[0])
                        uc.reg_write(ESP, stack + 4)
                u.hook_add(UC_HOOK_CODE, hook)
                u.emu_start(0xe6dfbf, 0xe6dfc4, count=100)
                self.assertEqual(struct.unpack('<I', u.mem_read(sp + 0x1c, 4))[0], bool(registration))
                self.assertEqual(u.reg_read(EAX), canvas)
                self.assertEqual(bool(u.reg_read(EFLAGS) & 0x40), not bool(canvas))

    def test_null_modes_skip_only_optional_processing(self):
        for site, target, fallthrough in ((0xe6b842,0xe6b870,0xe6b848),
                (0xe6da29,0xe6da3f,0xe6da2f), (0xe6df3e,0xe6df50,0xe6df40),
                (0xe6e17e,0xe6e190,0xe6e180)):
            for zero, expected in ((True,target),(False,fallthrough)):
                u = self.machine(); u.reg_write(EFLAGS, 0x242 if zero else 0x202)
                seen=[]
                def hook(uc, addr, _size, _):
                    if addr != site:
                        seen.append(addr); uc.emu_stop()
                u.hook_add(UC_HOOK_CODE, hook)
                u.emu_start(site, 0, count=4)
                self.assertEqual(seen, [expected])


    def test_voice_retry_success_busy_and_exhaustion(self):
        for results, expected in [([2,1],[3,1,1,1]), ([2,2,2],[3,4,5,5]), ([1],[1,1,1,1]), ([],[2]*4)]:
            u=self.machine()
            pending=list(results)
            if not results:
                u.mem_write(0x3651980,struct.pack('<I',2))
            for target in (0x29549a0,0x44c3cb,0x43d186):
                u.mem_map(target & ~4095,4096)
                u.mem_write(target,b'\xc3')
            def emulate(uc,pc,size,unused):
                uc.reg_write(EAX,pending.pop(0) if pc==0x43d186 else 1)
            for target in (0x29549a0,0x44c3cb,0x43d186):
                u.hook_add(UC_HOOK_CODE,emulate,begin=target,end=target)
            for prefix,state in zip(('Dialog','Extra_Dialog','Weekly_Dialog','Dialog'),expected):
                name='VO_'+prefix+'_test'
                stack,text=0x4008000,0x400a000
                u.mem_write(text+8,struct.pack('<I',len(name))+name.encode('utf-16le'))
                u.mem_write(stack+8,struct.pack('<I',text))
                u.reg_write(ESP,stack)
                u.emu_start(0x148b117,0x148b11d,count=600)
                self.assertEqual(u.reg_read(EIP),0x148b11d)
                self.assertEqual(struct.unpack('<I',u.mem_read(0x3651980,4))[0],state)
            self.assertFalse(pending)

    def test_extra_voice_bank_routes_to_existing_loader(self):
        for name, dest in (("VO_Extra_Dialog_1",0x365261e), ("VO_Weekly_Dialog_1",0x3652604),
                           ("Music",0x36526aa), ("VO_Extra_DialogX1",0x3652604)):
            u=self.machine(); stack,text=0x4008000,0x400a000
            u.mem_write(text+8,struct.pack('<I',len(name)))
            u.mem_write(text+12,name.encode('utf-16le'))
            u.reg_write(ESP,stack);u.reg_write(ESI,text+12)
            u.emu_start(0x36525fa,dest,count=200)
            self.assertEqual(u.reg_read(ESP),stack)
            self.assertEqual(u.reg_read(ESI),text+12)

    def test_capture_only_real_dialogue_ids(self):
        for name, playing, expected in (("VO_Dialog_1",123,123), ("VO_Weekly_Dialog_1",456,456),
                ("VO_Extra_Dialog_1",789,789), ("Music_1",999,42), ("VO_Extra_Dialog_1",0,42)):
            u=self.machine(); stack, frame, text = 0x4008000,0x4009000,0x400a000
            u.mem_write(frame+12,struct.pack('<I',text)); u.mem_write(text+8,struct.pack('<I',len(name)))
            u.mem_write(text+12,name.encode('utf-16le'))
            u.mem_write(0x3651988,struct.pack('<I',42)); u.reg_write(ESP,stack);u.reg_write(EBP,frame)
            u.reg_write(EAX,playing);u.reg_write(ESI,0x12345678)
            end=0x148b2af if playing else 0x148b29a
            u.emu_start(0x148b294,end,count=400)
            self.assertEqual(struct.unpack('<I',u.mem_read(0x3651988,4))[0],expected)
            self.assertEqual((u.reg_read(EAX),u.reg_read(ESI),u.reg_read(ESP)),(playing,playing,stack))

    def test_all_dialog_lifecycles_stop_only_the_recorded_id(self):
        for site,cont in ((0xfe2537,0xfe253c),(0xb33fa8,0xb33fae),(0xb33c76,0xb33c7c),
                (0xb3477d,0xb34784),(0xb34453,0xb34459),(0xb331fc,0xb33201),(0xfe17aa,0xfe17b0)):
            for playing in (0, 12345):
                u=self.machine(); stack=0x4008000;u.reg_write(ESP,stack)
                u.mem_write(0x3651988,struct.pack('<I',playing)); calls=[]
                def hook(uc,addr,_size,_):
                    if addr==0x465820:
                        sp=uc.reg_read(ESP)
                        calls.append(struct.unpack('<III',uc.mem_read(sp+4,12)))
                        self.assertEqual(struct.unpack('<I',uc.mem_read(0x3651988,4))[0],0)
                        uc.reg_write(EIP,struct.unpack('<I',uc.mem_read(sp,4))[0]);uc.reg_write(ESP,sp+4)
                u.hook_add(UC_HOOK_CODE,hook);u.emu_start(site,cont,count=500)
                self.assertEqual(calls,[(0,playing,0)] if playing else [])
                self.assertEqual(struct.unpack('<I',u.mem_read(0x3651988,4))[0],0)

    def test_voice_capture_and_stop_survive_relocation(self):
        delta=0x10000000; u=Uc(UC_ARCH_X86,UC_MODE_32)
        for addr,size in ((self.va,(self.size+0xfff)&~0xfff),(0x148b000,0x1000),
                          (0xb33000,0x1000),(0x465000,0x1000),(0x3651000,0x1000)):
            u.mem_map(addr+delta,size)
        u.mem_map(0x4000000,0x10000)
        u.mem_write(self.va+delta,self.data[self.offset:self.offset+self.size])
        for addr in (0x148b000,0xb33000,0x465000):u.mem_write(addr+delta,self.data[addr:addr+0x1000])
        stack,frame,text=0x4008000,0x4009000,0x400a000;name='VO_Extra_Dialog_1'
        u.mem_write(frame+12,struct.pack('<I',text));u.mem_write(text+8,struct.pack('<I',len(name)))
        u.mem_write(text+12,name.encode('utf-16le'))
        u.reg_write(ESP,stack);u.reg_write(EBP,frame);u.reg_write(EAX,555)
        u.emu_start(0x148b294+delta,0x148b2af+delta,count=400)
        self.assertEqual(struct.unpack('<I',u.mem_read(0x3651988+delta,4))[0],555)
        calls=[]
        def hook(uc,addr,_size,_):
            if addr==0x465820+delta:
                sp=uc.reg_read(ESP);calls.append(struct.unpack('<III',uc.mem_read(sp+4,12)))
                uc.reg_write(EIP,struct.unpack('<I',uc.mem_read(sp,4))[0]);uc.reg_write(ESP,sp+4)
        u.hook_add(UC_HOOK_CODE,hook);u.emu_start(0xb33fa8+delta,0xb33fae+delta,count=500)
        self.assertEqual(calls,[(0,555,0)])
        self.assertEqual(struct.unpack('<I',u.mem_read(0x3651988+delta,4))[0],0)

    def test_rejects_changed_preimage(self):
        bad = bytearray(self.original); bad[0xe6e04f] ^= 1
        with self.assertRaisesRegex(ValueError, 'preimage'):
            extra.apply(bytes(bad), os.environ['BH3_TEST_ZIG'])

