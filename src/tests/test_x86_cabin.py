"""Execute the installed B19 i386 control paths at two image slides."""
import os
from pathlib import Path
import struct
import unittest

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_ESP as ESP, UC_X86_REG_EAX as EAX,
        UC_X86_REG_ESI as ESI, UC_X86_REG_EBX as EBX, UC_X86_REG_EBP as EBP,
        UC_X86_REG_XMM0 as XMM0, UC_X86_REG_EIP as EIP)
except ImportError:
    Uc = None

LIB = os.environ.get('BH19_X86_EQUIP_TEST_LIBRARY')
STACK, OBJ, LIST = 0x4008000, 0x4001000, 0x4001800


@unittest.skipUnless(Uc and LIB, 'requires Unicorn and an integrated x86 test image')
class CabinTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = Path(LIB).read_bytes()

    def machine(self, slide):
        u = self.u = Uc(UC_ARCH_X86, UC_MODE_32)
        self.slide = slide
        u.mem_map(0x4000000, 0x10000)
        u.mem_map(slide, 0x3800000)
        ph, = struct.unpack_from('<I', self.data, 28)
        n, = struct.unpack_from('<H', self.data, 44)
        _, off, va, _, size, _, _, _ = struct.unpack_from('<8I', self.data, ph+(n-1)*32)
        for index in range(n):
            kind, off, va, _, size, _, flags, _ = struct.unpack_from("<8I", self.data, ph+index*32)
            if kind == 1 and flags == 5 and va >= 0x3652000:
                u.mem_write(slide+va, self.data[off:off+size])
        for p in (0x7fcb98, 0x7fd284, 0x108fe80, 0x68b526, 0xe21e65, 0xe21e97, 0x968e5d):
            u.mem_write(slide+p, self.data[p:p+16])
        for reg, val in [(ESP, STACK), (EBP, STACK+0x50), (ESI, OBJ), (EBX, slide+0x33e39d8)]:
            u.reg_write(reg, val)
        self.calls = []
        self.result = {}
        def hook(uc, pc, size, data):
            addr = pc-slide
            if addr not in self.result:
                return
            self.calls.append(addr)
            args = uc.reg_read(ESP)+4
            if addr == 0x10900cc:
                self.assertEqual(self.word(args+4), OBJ)
                self.assertEqual(self.word(args+8), self.calls.count(addr)-1)
            if addr == 0x29549a0:
                self.assertEqual(bytes(uc.mem_read(self.word(args),32)), b'SpriteOutput/GeneralIcon/IconSC\0')
            if addr == 0x3652240:
                self.assertEqual(bytes(uc.mem_read(self.word(args+4),24)), b'Server19_MaxShieldValue\0')
            if addr == 0x2280626:
                self.assertEqual(bytes(uc.mem_read(args+4,12)), struct.pack('<fff',90,0,40))
            uc.reg_write(EAX, self.result[addr])
        u.hook_add(UC_HOOK_CODE, hook)
        return u

    def word(self, at, value=None):
        if value is not None:
            self.u.mem_write(at, struct.pack('<I', value))
        return struct.unpack('<I', self.u.mem_read(at,4))[0]

    def stub(self, addr, result=0, code=b'\xc3'):
        self.result[addr]=result
        self.u.mem_write(self.slide+addr,code)

    def run_to(self,start,end):
        self.u.emu_start(self.slide+start,self.slide+end,count=500)
        self.assertEqual(self.u.reg_read(EIP),self.slide+end)

    def test_empty_preview_only(self):
        for slide in (0,0x10000000):
            for pc, end in ((0x7fcb98,0x7fccc8),(0x7fd284,0x7fd3b4)):
                for tab,count in ((4,0),(4,2),(1,0)):
                    u=self.machine(slide)
                    self.word(OBJ+0x84,tab)
                    self.word(OBJ+0x98,77)
                    self.word(OBJ+0x9c,LIST)
                    self.word(LIST+12,count)
                    self.stub(0x7f8b9c)
                    reset = tab==4 and count==0
                    self.run_to(pc,end if reset else pc+6)
                    self.assertEqual(self.word(OBJ+0x98),0 if reset else 77)
                    self.assertEqual(len(self.calls),int(reset))
                    self.assertEqual(u.reg_read(ESP),STACK)

    def test_face_material_cache(self):
        for slide in (0,0x10000000):
            for length in (0,1,6):
                u=self.machine(slide)
                self.word(OBJ+0x14,LIST)
                self.word(LIST+12,length)
                self.stub(0x10900cc,code=b'\xc2\x04\x00')
                self.run_to(0x108fe80,0x108fe85)
                self.assertEqual(len(self.calls),length)
                self.assertEqual(u.reg_read(EAX),OBJ)
                self.assertEqual(u.reg_read(ESP),STACK+0x50-12)

    def test_gold_and_icon(self):
        for slide in (0,0x10000000):
            for pc in (0x968e5d,0xe21e97,0xe21e65):
                u=self.machine(slide)
                for diff in (0x62c74,0x6a15c,0x69fe8):
                    self.word(slide+0x33e39d8-diff,LIST)
                self.word(LIST,OBJ)
                self.word(OBJ+0x28,12345)
                for fn in (0x42d420,0x42d430,0x1b39363,0x11fd807,0x29549a0):
                    self.stub(fn,OBJ)
                self.run_to(pc,pc+5)
                self.assertEqual(u.reg_read(EAX),OBJ if pc==0xe21e65 else 12345)
                self.assertEqual(u.reg_read(ESP),STACK)
                self.assertEqual(u.reg_read(EBX),slide+0x33e39d8)

    def test_defend_cap_both_fields(self):
        for slide in (0,0x10000000):
            for present in (False,True):
                u=self.machine(slide)
                self.stub(0x3652240,LIST if present else 0)
                self.word(OBJ+0x10,LIST)
                self.u.mem_write(LIST,struct.pack('<f',40))
                for fn in (0xa2d8a9,0x2280626):
                    self.stub(fn,code=b'\xd9\x05'+struct.pack('<I',LIST)+b'\xc3')
                u.reg_write(XMM0,struct.unpack('<I',struct.pack('<f',90))[0])
                self.run_to(0x68b526,0x68b530)
                self.assertEqual(bytes(u.mem_read(OBJ+0x2c,8)),struct.pack('<f',40 if present else 90)*2)
                self.assertEqual(u.reg_read(ESP),STACK)

