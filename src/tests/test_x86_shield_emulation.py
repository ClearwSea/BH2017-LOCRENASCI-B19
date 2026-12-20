"""Execute the ordinary-shield predicate from a built x86 image with Unicorn."""
import os
from pathlib import Path
import struct
import unittest

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EIP, UC_X86_REG_ESP
except ImportError:
    Uc = None

LIBRARY = os.environ.get('BH19_X86_EQUIP_TEST_LIBRARY')


@unittest.skipUnless(Uc and LIBRARY, 'requires Unicorn and BH19_X86_EQUIP_TEST_LIBRARY')
class OrdinaryShieldMachineTests(unittest.TestCase):
    def execute(self, marker=True, monster=True, state=None, null_actor=False, delta=0, second=False):
        data = Path(LIBRARY).read_bytes()
        phoff, = struct.unpack_from('<I', data, 28)
        count, = struct.unpack_from('<H', data, 44)
        _, off, va, _, size, _, _, _ = struct.unpack_from('<8I', data, phoff + (count - 1) * 32)
        u = Uc(UC_ARCH_X86, UC_MODE_32)
        for addr, length in ((0xa44000 + delta, 0x1000), (0x2953000 + delta, 0x2000),
                             (va + delta, (size + 4095) & ~4095), (0x4000000, 0x10000)):
            u.mem_map(addr, length)
        u.mem_write(0xa445f0 + delta, data[0xa445f0:0xa445f6])
        u.mem_write(va + delta, data[off:off + size])
        stack, param, string, actor, manager = 0x4008000, 0x4009000, 0x4009100, 0x4009200, 0x4009300
        lst, array, ability, mixins, mixin = 0x4009400, 0x4009500, 0x4009600, 0x4009700, 0x4009800
        def word(addr, value):
            u.mem_write(addr, struct.pack('<I', value))
        for addr, value in ((stack, 0x400b000), (stack + 8, param), (stack + 20, 0 if null_actor else actor),
                            (param + 8, string), (string + 8, 27 if marker else 0),
                            (actor + 44, manager), (manager + (20 if second else 16), lst), (lst + 8, array),
                            (lst + 12, int(state is not None)), (array + 12, 1), (array + 16, ability),
                            (ability + 8, mixins), (mixins + 12, 1), (mixins + 16, mixin),
                            (mixin + 8, actor), (mixin + 92, state or 0)):
            word(addr, value)
        u.mem_write(string + 12, 'BH3Issue24OrdinaryShieldOff'.encode('utf-16le'))
        u.mem_write(0x400a000, b'MonsterActor\0' if monster else b'OtherActor\0')
        u.mem_write(0x400a100, b'MoleMole\0')
        u.mem_write(0x400a200, b'AbilityShieldMixin\0')
        u.reg_write(UC_X86_REG_ESP, stack)
        def hook(uc, addr, length, _):
            target = addr - delta
            if target not in (0x29544a0, 0x2953030, 0x2953060, 0x2953090):
                return
            sp = uc.reg_read(UC_X86_REG_ESP)
            arg = struct.unpack('<I', uc.mem_read(sp + 4, 4))[0]
            if target == 0x29544a0:
                result = 0x400aa00 if arg == actor else 0x400aa10
            elif target == 0x2953030:
                result = 0x400a000 if arg == 0x400aa00 else 0x400a200
            elif target == 0x2953060:
                result = 0x400a100
            else:
                result = 0
            uc.reg_write(UC_X86_REG_EAX, result)
            uc.reg_write(UC_X86_REG_EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0])
            uc.reg_write(UC_X86_REG_ESP, sp + 4)
        u.hook_add(UC_HOOK_CODE, hook)
        end = (0xa445f6 + delta) if not marker else 0x400b000
        u.emu_start(0xa445f0 + delta, end, count=3000)
        self.assertEqual(u.reg_read(UC_X86_REG_EIP), end)
        return u.reg_read(UC_X86_REG_EAX)

    def test_predicate(self):
        for delta in (0, 0x10000000):
            for state, expected in ((None, 1), (0, 0), (1, 1), (2, 1), (3, 0)):
                for second in (False, True):
                    with self.subTest(delta=delta, state=state, second=second):
                        self.assertEqual(self.execute(state=state, delta=delta, second=second), expected)
            self.assertEqual(self.execute(monster=False, delta=delta), 0)
            self.assertEqual(self.execute(null_actor=True, delta=delta), 0)
            self.execute(marker=False, delta=delta)
