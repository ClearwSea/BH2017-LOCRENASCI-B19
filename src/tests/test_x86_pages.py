import os
from pathlib import Path
import struct
import unittest

from packager import x86_pages as pages


class PagesTest(unittest.TestCase):
    def test_rejects_wrong_image(self):
        with self.assertRaisesRegex(ValueError, 'ELF32'):
            pages.apply(b'wrong', None)

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6') and os.environ.get('BH3_TEST_ZIG'), 'batch-six image and compiler required')
    def test_profile_and_disabled_handlers_execute(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESI, UC_X86_REG_ESP
        original = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        result = pages.apply(original, os.environ['BH3_TEST_ZIG'])
        phoff, = struct.unpack_from('<I', original, 28)
        count, = struct.unpack_from('<H', original, 44)
        h = phoff + (count - 1) * 32
        _, offset, va, _, size, _, _, _ = struct.unpack_from('<8I', original, h)
        hook = va + size
        self.assertEqual(pages._PROFILE_SITE + 5 + struct.unpack_from('<i', result, pages._PROFILE_SITE + 1)[0], hook)
        self.assertEqual(struct.unpack_from('<II', result, h + 16), (size + len(result) - len(original),) * 2)
        for base in (0, 0x10000000):
            with self.subTest(base=base):
                u = Uc(UC_ARCH_X86, UC_MODE_32)
                mapped = set()
                def put(address, contents):
                    for page in range(address & ~0xfff, (address + len(contents) + 4095) & ~0xfff, 4096):
                        if page not in mapped:
                            u.mem_map(page, 0x1000)
                            mapped.add(page)
                    u.mem_write(address, contents)
                put(base + pages._PROFILE_SITE, result[pages._PROFILE_SITE:pages._PROFILE_SITE + 11])
                put(base + hook, result[len(original):])
                put(base + pages._SETUP_PLAYER, b'\xc3')
                u.mem_map(0x70000000, 0x1000)
                u.reg_write(UC_X86_REG_ESI, 0x12345678)
                u.reg_write(UC_X86_REG_ESP, 0x70000800)
                calls = []
                def observe(uc, address, size, _):
                    if address == base + pages._SETUP_PLAYER:
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        calls.append(struct.unpack('<II', uc.mem_read(sp + 4, 8)))
                        uc.reg_write(UC_X86_REG_EAX, 0x87654321)
                    if address == base + pages._PROFILE_SITE + 11:
                        uc.emu_stop()
                u.hook_add(UC_HOOK_CODE, observe)
                u.emu_start(base + pages._PROFILE_SITE, 0, count=40)
                self.assertEqual(calls, [(0x12345678, 0)])
                self.assertEqual(bytes(u.mem_read(0x70000800, 8)), struct.pack('<II', 0x12345678, 0))
                self.assertEqual(u.reg_read(UC_X86_REG_ESI), 0x12345678)
                for site in pages._DISABLED:
                    self.assertEqual(result[site], 0xc3)
                    self.assertEqual(result[site + 1:site + 6], original[site + 1:site + 6])

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6') and os.environ.get('BH3_TEST_ZIG'), 'batch-six image and compiler required')
    def test_weather_random_ranges_and_callback(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ESP, UC_X86_REG_EIP
        original = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        result = pages.apply(original, os.environ['BH3_TEST_ZIG'])
        for base in (0, 0x10000000):
            for weather, temp in ((5, -7), (3, 22)):
                with self.subTest(base=base, weather=weather):
                    u = Uc(UC_ARCH_X86, UC_MODE_32)
                    mapped = set()
                    def put(addr, data):
                        for page in range(addr & ~4095, (addr + len(data) + 4095) & ~4095, 4096):
                            if page not in mapped:
                                u.mem_map(page, 4096); mapped.add(page)
                        u.mem_write(addr, data)
                    ph, = struct.unpack_from('<I', original, 28)
                    count, = struct.unpack_from('<H', original, 44)
                    _, _, va, _, size, _, _, _ = struct.unpack_from('<8I', original, ph + (count - 1) * 32)
                    put(base + va + size, result[len(original):])
                    put(base + pages._WEATHER, result[pages._WEATHER:pages._WEATHER + 6])
                    put(0x70000000, bytes(0x1000)); put(0x71000000, bytes(0x1000))
                    for slot, p, val in ((0x33b3778,0x71000010,0x11),(0x33b3760,0x71000014,0x22),(0x33b2e28,0x71000018,0x33),(0x33aa868,0x7100001c,0x44)):
                        put(base + slot, struct.pack('<I', p)); u.mem_write(p, struct.pack('<I', val))
                    apis = (0x42d420,0x42d4b0,0x145662e,0x2293bed,0x15fa153)
                    for api in apis: put(base + api, bytes([195]))
                    # Execute the original indirect PLT instructions, mocking
                    # only their resolved destinations, not the GOT lookup.
                    targets = {}
                    for api in (0x42d420, 0x42d4b0):
                        raw = original[api:api+6]
                        self.assertEqual(raw[:2],bytes([255,163]))
                        put(base+api,raw)
                        dest = 0x71000000 + (api & 0xfff)
                        targets[dest] = api
                        put(dest,bytes([195]))
                        disp, = struct.unpack_from('<I',raw,2)
                        put(base+0x33e39d8+disp,struct.pack('<I',dest))
                    sp=0x70000800
                    u.mem_write(sp, struct.pack('<III',0x70000010,0x1111,0x2222)); u.reg_write(UC_X86_REG_ESP, sp)
                    seen=[]; ranges=[]
                    def check(uc, address, size, _):
                        if address == 0x70000010: uc.emu_stop(); return
                        api = address - base
                        if api in (0x42d420,0x42d4b0): return
                        api = targets.get(address,api)
                        if api not in apis: return
                        stack=uc.reg_read(UC_X86_REG_ESP)
                        ret,a,b,c=struct.unpack('<IIII',uc.mem_read(stack,16))
                        seen.append((api,a,b,c))
                        value=0
                        if api==0x42d4b0:
                            self.assertEqual(a,0x33); value=0x71000100
                        elif api==0x2293bed:
                            ranges.append((a,b,c)); value=weather if len(ranges)==1 else temp
                        elif api==0x15fa153:
                            self.assertEqual((a,b,c),(0x2222,0x71000100,0x44))
                            self.assertEqual(struct.unpack('<fI',uc.mem_read(b+8,8)),(float(temp),weather))
                        uc.reg_write(UC_X86_REG_EAX,value & 0xffffffff)
                        uc.reg_write(UC_X86_REG_ESP,stack+4); uc.reg_write(UC_X86_REG_EIP,ret)
                    u.hook_add(UC_HOOK_CODE,check)
                    u.emu_start(base+pages._WEATHER, 0, count=200)
                    self.assertEqual(ranges,[(1,8,0),(((-10)&0xffffffff) if weather==5 else 5,1 if weather==5 else 31,0)])
                    self.assertEqual([x[0] for x in seen], [0x42d420,0x42d420,0x42d4b0,0x145662e,0x2293bed,0x2293bed,0x15fa153])

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6') and os.environ.get('BH3_TEST_ZIG'), 'batch-six image and compiler required')
    def test_missing_signin_items_and_sprite_paths(self):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
        from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESI, UC_X86_REG_ESP
        original = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        result = pages.apply(original, os.environ['BH3_TEST_ZIG'])
        ph, = struct.unpack_from('<I', original, 28)
        count, = struct.unpack_from('<H', original, 44)
        _, _, va, _, size, _, _, _ = struct.unpack_from('<8I', original, ph + (count - 1) * 32)
        for base in (0, 0x10000000):
            for site, offset in pages._ITEM_BRANCHES:
                for item in (0, 0x71000200):
                    with self.subTest(base=base, slot=offset, item=item):
                        u = Uc(UC_ARCH_X86, UC_MODE_32)
                        u.mem_map(base+(site & ~4095), 4096)
                        u.mem_write(base+site, result[site:site+8])
                        begin=(base+va+size)&~4095
                        u.mem_map(begin, ((base+va+size+len(result)-len(original)+4095)&~4095)-begin)
                        u.mem_write(base+va+size, result[len(original):])
                        u.mem_map(0x71000000,4096)
                        u.mem_write(0x71000100+offset,struct.pack('<I',123+offset))
                        u.reg_write(UC_X86_REG_EAX,item);u.reg_write(UC_X86_REG_ECX,0x71000100)
                        u.reg_write(UC_X86_REG_ESI,0x71000000)
                        expected = site + (7 if offset==0x60 else 8) if item else 0xfae5b9
                        seen=[]
                        def stop(uc, addr, size, _):
                            if addr==base+expected: seen.append(addr);uc.emu_stop()
                        u.hook_add(UC_HOOK_CODE,stop)
                        u.emu_start(base+site,0,count=40)
                        self.assertEqual(seen,[base+expected])
                        if item and offset==0x60:self.assertEqual(u.reg_read(UC_X86_REG_ECX),123+offset)
                        if not item:self.assertEqual(struct.unpack('<I',u.mem_read(0x7100001c,4))[0],123+offset)
            for image,path,expected in ((0x71000200,0x71000300,0x1486ce4),(0x71000200,0,0x21e2d7d),(0,0,None)):
                with self.subTest(base=base,image=image,path=path):
                    u=Uc(UC_ARCH_X86,UC_MODE_32); mapped=set()
                    def put(addr, data):
                        for p in range(addr&~4095,(addr+len(data)+4095)&~4095,4096):
                            if p not in mapped:u.mem_map(p,4096);mapped.add(p)
                        u.mem_write(addr,data)
                    put(base+va+size,result[len(original):]);put(base+pages._SPRITE_CALL,result[pages._SPRITE_CALL:pages._SPRITE_CALL+5])
                    for api in (0x1486ce4,0x21e2d7d):put(base+api,b'\xc3')
                    put(0x70000000,bytes(4096));u.mem_write(0x70000800,struct.pack('<IIII',0,image,path,0));u.reg_write(UC_X86_REG_ESP,0x70000800)
                    calls=[]
                    def check(uc,addr,size,_):
                        if addr==base+pages._SPRITE_CALL+5:uc.emu_stop();return
                        if addr-base in (0x1486ce4,0x21e2d7d):
                            sp=uc.reg_read(UC_X86_REG_ESP);args=struct.unpack('<IIII',uc.mem_read(sp,16));calls.append((addr-base,args[1:]))
                    u.hook_add(UC_HOOK_CODE,check);u.emu_start(base+pages._SPRITE_CALL,0,count=100)
                    self.assertEqual([c[0] for c in calls], [] if expected is None else [expected])
                    if expected==0x21e2d7d:self.assertEqual(calls[0][1],(image,0,0))
                    if expected==0x1486ce4:self.assertEqual(calls[0][1],(0,image,path))


if __name__ == '__main__':
    unittest.main()
