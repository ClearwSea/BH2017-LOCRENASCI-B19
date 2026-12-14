import os
from pathlib import Path
import struct
import unittest
from packager import x86_ui_gallery as gallery, x86_ui_reward as reward

class GalleryTests(unittest.TestCase):
    def test_rejects_wrong_image(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            gallery.apply(b'bad')

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6'), 'batch-six library not supplied')
    def test_gallery_calls_cached_item_icon(self):
        try:
            from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
            from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_ESI, UC_X86_REG_ESP
        except ImportError:
            self.skipTest('unicorn not available')
        image = gallery.apply(reward.apply(Path(os.environ['BH3_X86_BATCH6']).read_bytes()))
        for item, getter in ((0,0), (0x71000100,0), (0x71000100,0x72000000)):
            with self.subTest(item=item, getter=getter):
                u = Uc(UC_ARCH_X86, UC_MODE_32)
                u.mem_map(gallery.SITE & ~0xfff, 0x2000)
                u.mem_write(gallery.SITE, image[gallery.SITE:gallery.SITE + 6])
                u.mem_write(gallery.DUMMY, b'\xb8' + struct.pack('<I', item) + b'\xc3')
                u.mem_map(reward.VA, 0x1000)
                u.mem_write(reward.VA, image[reward.FILE_OFFSET:reward.FILE_OFFSET + 0x1000])
                u.mem_map(0x70000000, 0x1000)
                u.mem_map(0x71000000, 0x1000)
                u.mem_map(0x72000000, 0x1000)
                u.mem_write(0x72000000, bytes.fromhex('b878563412c3'))
                u.mem_write(0x71000100, struct.pack('<I', 0x71000200))
                u.mem_write(0x71000248, struct.pack('<I', 0x71000300))
                u.mem_write(0x71000338, struct.pack('<II', getter, 0x456789ab))
                u.mem_write(0x70000800, struct.pack('<III', 0x72000010, 0x71000080, 0))
                u.reg_write(UC_X86_REG_ESP, 0x70000800)
                for reg, value in ((UC_X86_REG_EBX, 0x11111111), (UC_X86_REG_EDI, 0x22222222), (UC_X86_REG_ESI, 0x33333333)):
                    u.reg_write(reg, value)
                calls = []
                def check(uc, address, size, user):
                    if address == gallery.DUMMY:
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        self.assertEqual(bytes(uc.mem_read(sp + 4, 8)), struct.pack('<II', 0x71000080, 0))
                    if address == 0x72000000:
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        calls.append(bytes(uc.mem_read(sp + 4, 8)))
                    if address == 0x72000010:
                        uc.emu_stop()
                u.hook_add(UC_HOOK_CODE, check)
                u.emu_start(gallery.SITE, 0, count=100)
                self.assertEqual(u.reg_read(UC_X86_REG_EAX), 0x12345678 if getter else 0)
                self.assertEqual(calls, [struct.pack('<II', item, 0x456789ab)] if getter else [])
                for reg, value in ((UC_X86_REG_EBX, 0x11111111), (UC_X86_REG_EDI, 0x22222222), (UC_X86_REG_ESI, 0x33333333)):
                    self.assertEqual(u.reg_read(reg), value)

if __name__ == '__main__': unittest.main()
