import os
from pathlib import Path
import struct
import subprocess
import unittest
from packager import x86_training as t
from packager.x86_story import _story_object
try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE, UC_HOOK_INTR
    from unicorn.x86_const import UC_X86_REG_EAX as EAX, UC_X86_REG_EBX as EBX, UC_X86_REG_ECX as ECX, UC_X86_REG_EDX as EDX, UC_X86_REG_ESP as ESP, UC_X86_REG_EBP as EBP
except ImportError:
    Uc = None

@unittest.skipUnless(Uc and os.environ.get('BH3_TEST_ZIG'), 'Unicorn and BH3_TEST_ZIG required')
class TrainingHookTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = 0x365f1c0
        raw = subprocess.run([os.environ['BH3_TEST_ZIG'], 'cc', '-target', 'x86-freestanding-none', '-DX86_BASE=' + hex(cls.base), '-c', str(Path(t.__file__).with_name('x86_training_hooks.S')), '-o', '-'], stdout=subprocess.PIPE, check=True).stdout
        cls.code, _ = _story_object(raw)

    def run_hook(self, frame, result):
        u = Uc(UC_ARCH_X86, UC_MODE_32)
        for addr, size in ((0x700000, 0x300000), (0x1400000, 0x100000), (0x22b6000, 0x1000), (0x365f000, 0x1000), (0x7000000, 0x10000)):
            u.mem_map(addr, size)
        u.mem_write(self.base, self.code)
        for addr in (0x7a19db, 0x22b6e3d, 0x1432a39):
            u.mem_write(addr, b'\xc3')
        sp = 0x7008000
        u.mem_write(sp, struct.pack('<III', 0x7001000, 0x1234, 0x5678))
        u.reg_write(ESP, sp); u.reg_write(EBP, 0x456789ab); u.reg_write(EBX, 0x87654321)
        calls = []
        def code(uc, address, size, _):
            if address in (0x7a19db, 0x22b6e3d, 0x1432a39):
                args = struct.unpack('<IIII', uc.mem_read(uc.reg_read(ESP), 16))
                calls.append((address, args[1:]))
                uc.reg_write(EAX, frame if address == 0x22b6e3d else 0)
        def intr(uc, number, _):
            self.assertEqual((number, uc.reg_read(EAX), uc.reg_read(EBX), uc.reg_read(EDX)), (0x80, 301, 0xffffff9c, 0))
            self.assertEqual(bytes(uc.mem_read(uc.reg_read(ECX), 25)), b'./gm-mailbox/battle-open\0')
            calls.append(('unlinkat', ()))
            uc.reg_write(EAX, result & 0xffffffff)
        u.hook_add(UC_HOOK_CODE, code); u.hook_add(UC_HOOK_INTR, intr)
        u.emu_start(self.base, 0x7001000, count=1000)
        self.assertEqual((u.reg_read(EBX), u.reg_read(EBP), u.reg_read(ESP)), (0x87654321, 0x456789ab, sp + 4))
        self.assertEqual(calls[0][1][:2], (0x1234, 0x5678))
        return calls

    def test_frame_throttle(self):
        self.assertEqual(len(self.run_hook(1, 0)), 2)
    def test_missing_mailbox(self):
        self.assertEqual([x[0] for x in self.run_hook(16, -2)], [0x7a19db, 0x22b6e3d, 'unlinkat'])
    def test_open(self):
        calls = self.run_hook(16, 0)
        self.assertEqual([x[0] for x in calls], [0x7a19db, 0x22b6e3d, 'unlinkat', 0x1432a39])
        self.assertEqual(calls[-1][1], (0, 10998, 0))


class TrainingApplyTest(unittest.TestCase):
    def test_checked_append_and_reject_preimage(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        with TemporaryDirectory() as folder:
            native = Path(folder) / 'lib.so'
            data = bytearray(t.SITE + 0x1000)
            data[:6] = b'\x7fELF\x01\x01'
            struct.pack_into('<H', data, 18, 3)
            struct.pack_into('<I', data, 28, 0x40)
            struct.pack_into('<HH', data, 42, 32, 1)
            struct.pack_into('<8I', data, 0x40, 1, len(data) - 0x1000, 0x3000000, 0x3000000, 0x1000, 0x1000, 5, 0x1000)
            data[t.SITE:t.SITE + 5] = t.BEFORE
            native.write_bytes(data)
            with patch.object(t.subprocess, 'run') as run, patch.object(t, '_story_object', return_value=(b'\xc3', {'training_start': 0})):
                report = t.apply(native, 'zig')
            output = native.read_bytes()
            self.assertEqual(output[-1:], b'\xc3')
            self.assertEqual(struct.unpack_from('<II', output, 0x50), (0x1001, 0x1001))
            self.assertEqual(report['native_bytes'], len(output))
            self.assertEqual(t.SITE + 5 + struct.unpack_from('<i', output, t.SITE + 1)[0], 0x3001000)
            with self.assertRaises(ValueError):
                t.apply(native, 'zig')
            self.assertEqual(native.read_bytes(), output)
