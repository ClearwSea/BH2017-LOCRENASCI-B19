"""Exercise the B19 A32 ordinary-shield handler from a built game library."""
import hashlib
import os
from pathlib import Path
import struct
import unittest

try:
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
    from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP
except ImportError:
    Uc = None

LIBRARY = os.environ.get('BH19_ARM_SHIELD_TEST_LIBRARY')


@unittest.skipUnless(Uc and LIBRARY, 'requires Unicorn and BH19_ARM_SHIELD_TEST_LIBRARY')
class ArmOrdinaryShieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from packager.fast_mode import ARM
        code = Path(LIBRARY).read_bytes()
        if hashlib.sha256(code).hexdigest() != ARM or code[18:20] != b'\x28\x00':
            raise ValueError('Expected the current B19 ARM32 game library')
        cls.entry = 0xad4544
        cls.stub = code[cls.entry:cls.entry + 12]
        cls.target = cls.entry + 12 + struct.unpack_from('<i', cls.stub, 8)[0]
        offset, = struct.unpack_from('<I', code, 28)
        stride, count = struct.unpack_from('<HH', code, 42)
        for index in range(count):
            kind, start, address, _, size, _, flags, _ = struct.unpack_from('<8I', code, offset + index * stride)
            if kind == 1 and flags & 1 and address <= cls.target <= address + size - 0x530:
                pos = start + cls.target - address
                cls.handler = code[pos:pos + 0x530]
                break
        else:
            raise ValueError('Ordinary shield handler is not executable')

    def execute(self, delta, state=None, monster=True, target=True, marker=True, second=False):
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        entry, handler = self.entry + delta, self.target + delta
        base = 0x9000000
        for addr in {entry, handler, 0x2c3c000 + delta, 0x2c3d000 + delta}:
            cpu.mem_map(addr & ~4095, 4096)
        cpu.mem_map(base, 0x10000)
        cpu.mem_write(entry, self.stub)
        cpu.mem_write(handler, self.handler)
        stack, end = base + 0x8000, base + 0x9000
        config, key, actor, manager, group, arr, unit, mixins, shield = [base + i * 256 for i in range(1, 10)]
        actor_type, shield_type = base + 0xa00, base + 0xb00
        for pos, value in ((stack, actor if target else 0), (config + 8, key), (key + 8, 27),
                           (actor + 44, manager), (manager + (20 if second else 16), group),
                           (group + 8, arr), (group + 12, int(state is not None)), (arr + 12, 1),
                           (arr + 16, unit), (unit + 8, mixins), (mixins + 12, 1),
                           (mixins + 16, shield), (shield + 8, actor), (shield + 92, state or 0)):
            cpu.mem_write(pos, struct.pack('<I', value))
        label = 'BH3Issue24OrdinaryShieldOff' if marker else 'BH3Issue24OrdinaryShieldOn!'
        cpu.mem_write(key + 12, label.encode('utf-16le'))
        cpu.mem_write(base + 0xc00, b'MonsterActor\0' if monster else b'AvatarActor\0')
        cpu.mem_write(base + 0xd00, b'AbilityShieldMixin\0')
        cpu.mem_write(base + 0xe00, b'MoleMole\0')

        # Only the four IL2CPP reflection calls are supplied by the harness.
        def reflect(uc, addr, size, ctx):
            call = addr - delta
            arg = uc.reg_read(UC_ARM_REG_R0)
            if call == 0x2c3d478:
                result = {actor: actor_type, shield: shield_type}[arg]
            elif call == 0x2c3cc68:
                result = {actor_type: base + 0xc00, shield_type: base + 0xd00}[arg]
            elif call == 0x2c3cc6c:
                result = base + 0xe00
            elif call == 0x2c3cc70:
                result = 0
            else:
                return
            uc.reg_write(UC_ARM_REG_R0, result)
            uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

        cpu.hook_add(UC_HOOK_CODE, reflect)
        cpu.reg_write(UC_ARM_REG_R1, config)
        cpu.reg_write(UC_ARM_REG_LR, end)
        cpu.reg_write(UC_ARM_REG_SP, stack)
        stop = end if marker else entry + 12
        cpu.emu_start(entry, stop, count=3000)
        self.assertEqual(cpu.reg_read(UC_ARM_REG_PC), stop)
        if marker:
            self.assertEqual(cpu.reg_read(UC_ARM_REG_SP), stack)
        return cpu.reg_read(UC_ARM_REG_R0)

    def test_ordinary_shield(self):
        for delta in (0, 0x10000000):
            for state, expected in ((None, 1), (0, 0), (1, 1), (2, 1), (3, 0)):
                for second in (False, True):
                    with self.subTest(delta=delta, state=state, second=second):
                        self.assertEqual(self.execute(delta, state, second=second), expected)
            self.assertEqual(self.execute(delta, monster=False), 0)
            self.assertEqual(self.execute(delta, target=False), 0)
            self.execute(delta, marker=False)
