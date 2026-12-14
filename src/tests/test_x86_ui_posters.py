import hashlib
import os
from pathlib import Path
import struct
import unittest
from packager import x86_ui_posters as poster, x86_ui_gallery as gallery, x86_ui_reward as reward

class PosterTests(unittest.TestCase):
    def test_rejects_wrong_image(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            poster.apply(b'bad', 'unused', '.')

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6') and os.environ.get('BH3_ZIG'), 'library or compiler not supplied')
    def test_rotation_execution(self):
        try:
            from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
            from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_EBP, UC_X86_REG_ESP, UC_X86_REG_EIP
        except ImportError:
            self.skipTest('unicorn not available')
        original = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        prior = gallery.apply(reward.apply(original))
        image = poster.apply(prior, os.environ['BH3_ZIG'], os.environ.get('BH3_X86_TEST_DIR'))
        h, segments, _, _ = poster._elf(image)
        segment = segments[-1]
        self.assertEqual(segment[0], 1)
        before_region = bytearray(image[:len(prior)])
        before_region[28:32] = prior[28:32]
        before_region[44:46] = prior[44:46]
        before_region[poster.HOOK:poster.HOOK+5] = prior[poster.HOOK:poster.HOOK+5]
        self.assertEqual(before_region, prior)
        self.assertEqual(hashlib.sha256(image).hexdigest(), poster.OUTPUT_SHA256)
        bias = 0x10000000
        apis = [0x29538a0,0x2953900,0x2952c20,0x2952e00,0x2952ff0,0x29547b0,0x2954530,0x2954580,0x29549a0,0x29532a0,0x2954db0,0x224e0d2,0x21dc594,0x21ec3eb,0x22970c0,0x21f4b1f,0x29529f0,0x365b000]
        for key in ['E01','E02','E03','E04','E05','E06','E07','P01','P02','P03','P04','P05','P06','P07','P08','E08','../P01']:
            valid = key not in ('E08', '../P01')
            for old_hit in (False, True):
                with self.subTest(key=key, old_hit=old_hit):
                    u=Uc(UC_ARCH_X86,UC_MODE_32); pages=set()
                    def map_page(address, size=0x1000):
                        start=address & ~0xfff; end=(address+size+4095)&~0xfff
                        for page in range(start,end,4096):
                            if page not in pages: u.mem_map(page,4096); pages.add(page)
                    map_page(poster.HOOK+bias)
                    u.mem_write(poster.HOOK+bias,image[poster.HOOK:poster.HOOK+5])
                    map_page(segment[2]+bias,segment[5])
                    u.mem_write(segment[2]+bias,image[segment[1]:segment[1]+segment[4]])
                    for addr in apis+[0x73000000]:
                        addr=addr+bias if addr!=0x73000000 else addr
                        map_page(addr); u.mem_write(addr,b'\xc3')
                    map_page(0x70000000,0x2000);map_page(0x71000000,0x10000)
                    path=('Server19/Gacha/Rotation/'+key).encode('utf-16le')
                    u.mem_write(0x71001008,struct.pack('<I',len(path)//2)+path)
                    u.mem_write(0x7100300c,struct.pack('<I',128))
                    u.mem_write(0x71004000,struct.pack('<I',1))
                    u.mem_write(0x71004004,struct.pack('<I',1680))
                    u.mem_write(0x71004008,struct.pack('<I',350))
                    u.mem_write(0x7100500c,struct.pack('<I',0x71006000))
                    u.mem_write(0x70000800,struct.pack('<IIII',0x99,0x71001000,1,0x88))
                    u.reg_write(UC_X86_REG_ESP,0x70000800);u.reg_write(UC_X86_REG_EBP,0x71005000)
                    for reg,val in ((UC_X86_REG_EBX,0x1111),(UC_X86_REG_ESI,0x2222),(UC_X86_REG_EDI,0x3333)): u.reg_write(reg,val)
                    calls=[]; filepaths=[]; methods={}; nextmethod=[1]
                    def cstr(addr):
                        out=bytearray()
                        while len(out)<256:
                            c=bytes(u.mem_read(addr+len(out),1))
                            if c==b'\0': return out.decode()
                            out+=c
                        raise AssertionError('unterminated string')
                    def callback(uc,address,size,user):
                        if address==poster.HOOK+bias+5:
                            uc.emu_stop(); return
                        if address==0x73000000:
                            sp=uc.reg_read(UC_X86_REG_ESP)
                            self.assertEqual(struct.unpack('<I',bytes(uc.mem_read(sp+4,4)))[0], 0x71000080)
                            calls.append('create'); ret=0xabcdef01
                        elif address-bias not in apis: return
                        else:
                            api=address-bias; sp=uc.reg_read(UC_X86_REG_ESP)
                            arg=lambda i: struct.unpack('<I',bytes(uc.mem_read(sp+4+i*4,4)))[0]
                            calls.append(api)
                            if api==0x365b000:
                                self.assertEqual([arg(i) for i in range(4)],[0x99,0x71001000,1,0x88]); self.assertEqual(uc.reg_read(UC_X86_REG_EBP),0x71005000)
                                ret=0xf00d if old_hit else 0
                            elif api==0x29538a0: ret=0x71000010
                            elif api==0x2953900:
                                uc.mem_write(arg(1),struct.pack('<I',1));uc.mem_write(0x71000020,struct.pack('<I',0x71000030));ret=0x71000020
                            elif api==0x2952c20: ret=0x71000040
                            elif api==0x2952e00: ret=0x71000050
                            elif api==0x2952ff0:
                                name=cstr(arg(1));ret=nextmethod[0]; nextmethod[0]+=1;methods[ret]=name
                            elif api==0x29547b0:
                                name=methods[arg(0)]; ret={'Exists':0x71000060,'ReadAllBytes':0x71003000,'.ctor':0x71000060,'LoadImage':0x71000060,'get_width':0x71000064,'get_height':0x71000068}[name]
                            elif api==0x2954580: ret={0x71000060:0x71004000,0x71000064:0x71004004,0x71000068:0x71004008}[arg(0)]
                            elif api==0x29549a0: filepaths.append(cstr(arg(0)));ret=0x71000070
                            elif api==0x2954530: ret=0x71000080
                            elif api==0x29532a0: ret=0x71000090
                            elif api==0x2954db0: ret=0x710000a0
                            elif api==0x224e0d2:
                                self.assertEqual(arg(0), 0x71006000); ret=0x710000b0
                            elif api==0x21dc594:
                                self.assertEqual([arg(0), arg(1)], [0x710000b0, 0]); ret=0
                            elif api==0x21ec3eb:
                                self.assertEqual(arg(0), 0x71006000); ret=0x710000c0
                            elif api==0x22970c0:
                                self.assertEqual([arg(0), arg(1), arg(2)], [0x710000c0, 0, 0]); ret=0
                            elif api==0x21f4b1f:
                                self.assertEqual([arg(0), arg(1)], [0x71006000, 1]); ret=0
                            elif api==0x29529f0: ret=0x73000000
                            else: ret=0
                        sp=uc.reg_read(UC_X86_REG_ESP); return_to=struct.unpack('<I',bytes(uc.mem_read(sp,4)))[0]
                        uc.reg_write(UC_X86_REG_EAX,ret);uc.reg_write(UC_X86_REG_ESP,sp+4);uc.reg_write(UC_X86_REG_EIP,return_to)
                    u.hook_add(UC_HOOK_CODE,callback)
                    u.emu_start(poster.HOOK+bias,0,count=100000)
                    self.assertEqual(u.reg_read(UC_X86_REG_EAX),0xf00d if old_hit else (0xabcdef01 if valid else 0))
                    self.assertEqual(filepaths,[] if old_hit or not valid else ['./runtime/supply-posters/'+key+'.png'])
                    for reg,val in ((UC_X86_REG_EBX,0x1111),(UC_X86_REG_ESI,0x2222),(UC_X86_REG_EDI,0x3333)):self.assertEqual(u.reg_read(reg),val)

if __name__ == '__main__': unittest.main()
