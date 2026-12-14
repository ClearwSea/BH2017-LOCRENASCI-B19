import os
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from packager import x86_ui, x86_ui_reward as reward

class RewardDialogTests(unittest.TestCase):
    def test_rejects_wrong_image(self):
        with self.assertRaisesRegex(ValueError, 'Unsupported'):
            reward.apply(b'not a native image')

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6'), 'batch-six library not supplied')
    def test_audited_image_and_branches(self):
        source = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        result = reward.apply(source)
        for site, empty in reward.SITES:
            self.assertEqual(result[site], 0xe9)
            address = site + 5 + struct.unpack_from('<i', result, site + 1)[0]
            offset = reward.FILE_OFFSET + address - reward.VA
            self.assertEqual(result[offset:offset + 2], bytes.fromhex('85f6'))
            for branch_offset in (2, 13, 23):
                self.assertEqual(result[offset + branch_offset:offset + branch_offset + 2], b'\x0f\x84')
                self.assertEqual(address + branch_offset + 6 + struct.unpack_from('<i', result, offset + branch_offset + 2)[0], empty)
            self.assertEqual(result[offset + 29:offset + 36], reward.BEFORE)
            self.assertEqual(address + 41 + struct.unpack_from('<i', result, offset + 37)[0], site + 7)
        changed = bytearray(result)
        for site, _ in reward.SITES:
            changed[site:site + 7] = source[site:site + 7]
        phoff, = struct.unpack_from('<I', source, 28)
        changed[phoff + 7 * 32 + 16:phoff + 7 * 32 + 24] = source[phoff + 7 * 32 + 16:phoff + 7 * 32 + 24]
        start = reward.FILE_OFFSET + reward.START
        changed[start:start + 123] = source[start:start + 123]
        self.assertEqual(changed, source)

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6') and os.environ.get('BH3_ZIG'), 'batch-six library or compiler not supplied')
    def test_entry_writes_and_reports_open_layers(self):
        source = Path(os.environ['BH3_X86_BATCH6']).read_bytes()
        with tempfile.TemporaryDirectory(dir=os.environ.get('BH3_X86_TEST_DIR')) as work:
            target = Path(work) / 'libil2cpp.so'
            target.write_bytes(source)
            report = x86_ui.apply(target, os.environ['BH3_ZIG'])
            self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(), report['native_sha256'])
            self.assertEqual(report['gallery'], 'patched; runtime acceptance pending')
            self.assertEqual(report['supply_posters'], 'patched; runtime acceptance pending')

    @unittest.skipUnless(os.environ.get('BH3_X86_BATCH6'), 'batch-six library not supplied')
    def test_execution_empty_nonempty_and_null(self):
        try:
            from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
            from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_ECX, UC_X86_REG_ESI, UC_X86_REG_ESP
        except ImportError:
            self.skipTest('unicorn not available')
        result = reward.apply(Path(os.environ['BH3_X86_BATCH6']).read_bytes())
        for index, (site, empty) in enumerate(reward.SITES):
            for dialog, item_list, count in ((0, 0, 0), (0x71000000, 0, 0),
                                             (0x71000000, 0x71000100, 0),
                                             (0x71000000, 0x71000100, 3)):
                with self.subTest(site=hex(site), dialog=dialog, item_list=item_list, count=count):
                    u = Uc(UC_ARCH_X86, UC_MODE_32)
                    u.mem_map(site & ~0xfff, 0x1000)
                    u.mem_write(site, result[site:site + 7])
                    u.mem_map(reward.VA, 0x1000)
                    u.mem_write(reward.VA, result[reward.FILE_OFFSET:reward.FILE_OFFSET + 0x1000])
                    u.mem_map(0x70000000, 0x1000)
                    u.mem_map(0x71000000, 0x1000)
                    u.mem_write(0x71000030, struct.pack('<I', item_list))
                    u.mem_write(0x7100010c, struct.pack('<I', count))
                    u.reg_write(UC_X86_REG_ESI, dialog)
                    u.reg_write(UC_X86_REG_EAX, 0x12345678)
                    u.reg_write(UC_X86_REG_ECX, 0x87654321)
                    u.reg_write(UC_X86_REG_ESP, 0x70000800)
                    destination = site + 7 if count else empty
                    seen = []
                    def stop(uc, address, size, user):
                        if address == destination:
                            seen.append(address)
                            uc.emu_stop()
                    u.hook_add(UC_HOOK_CODE, stop)
                    u.emu_start(site, 0, count=30)
                    self.assertEqual(seen, [destination])
                    self.assertEqual(u.reg_read(UC_X86_REG_EAX), 0x12345678)
                    self.assertEqual(u.reg_read(UC_X86_REG_ESI), dialog)
                    if count:
                        self.assertEqual(bytes(u.mem_read(0x70000800, 8)), struct.pack('<II', 0x12345678, dialog))

if __name__ == '__main__': unittest.main()
