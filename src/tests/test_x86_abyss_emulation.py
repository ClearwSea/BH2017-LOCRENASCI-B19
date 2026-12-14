"""Instruction-level regression for the historical x86 Abyss damage selector."""
import os
from pathlib import Path
import struct
import subprocess
import unittest

from packager import x86_abyss
from packager.x86_story import _story_object
try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32
    from unicorn.x86_const import UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_EFLAGS, UC_X86_REG_XMM0
except ImportError:
    Uc = None


@unittest.skipUnless(Uc and os.environ.get('BH3_TEST_ZIG'), 'Unicorn and BH3_TEST_ZIG required')
class AbyssDamageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = subprocess.run([os.environ['BH3_TEST_ZIG'], 'cc', '-target', 'x86-freestanding-none',
            '-c', str(Path(x86_abyss.__file__).with_name('x86_abyss_hooks.S')), '-o', '-'],
            check=True, stdout=subprocess.PIPE).stdout
        cls.code, cls.labels = _story_object(raw)

    def run_damage(self, attacker, mode, values):
        u = Uc(UC_ARCH_X86, UC_MODE_32)
        for addr in (0x3651000, 0x3652000, 0x971000, 0x4000000):
            u.mem_map(addr, 0x1000 if addr != 0x4000000 else 0x10000)
        u.mem_write(0x36527b0, self.code)
        u.mem_write(0x3651984, struct.pack('<I', mode))
        obj, sp = 0x4001000, 0x4008000
        u.mem_write(obj + 8, struct.pack('<4f', *values))
        u.mem_write(obj + 0x6a, struct.pack('<H', attacker))
        u.reg_write(UC_X86_REG_ESI, obj)
        u.reg_write(UC_X86_REG_ESP, sp)
        u.reg_write(UC_X86_REG_EFLAGS, 0x246)
        u.reg_write(UC_X86_REG_XMM0, 0x123456789abcdef)
        u.emu_start(0x36527b0 + self.labels['damage_selector'], 0x971fed, count=500)
        self.assertEqual((u.reg_read(UC_X86_REG_ESI), u.reg_read(UC_X86_REG_ESP),
                          u.reg_read(UC_X86_REG_EFLAGS), u.reg_read(UC_X86_REG_XMM0)),
                         (obj, sp, 0x246, 0x123456789abcdef))
        self.assertEqual(struct.unpack('<I', u.mem_read(obj + 0xcc, 4))[0], 2)
        return struct.unpack('<4f', u.mem_read(obj + 8, 16))

    def test_only_avatar_attacks_with_multiplier_enabled_are_scaled(self):
        values = (1.0, 2.5, 0.0, -3.0)
        self.assertEqual(self.run_damage(3, 20, values), (20.0, 50.0, 0.0, -3.0))
        self.assertEqual(self.run_damage(3, 1, values), values)
        self.assertEqual(self.run_damage(2, 20, values), values)
