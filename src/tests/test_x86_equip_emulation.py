"""Optional instruction-level checks; set BH19_X86_EQUIP_TEST_LIBRARY and install Unicorn."""
import os
from pathlib import Path
import struct
import unittest

try:
    from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_CODE
    from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX,
        UC_X86_REG_ECX, UC_X86_REG_EDI, UC_X86_REG_EDX, UC_X86_REG_EFLAGS,
        UC_X86_REG_ESI, UC_X86_REG_ESP, UC_X86_REG_XMM0, UC_X86_REG_XMM1, UC_X86_REG_EIP)
except ImportError:
    Uc = None

LIBRARY = os.environ.get('BH19_X86_EQUIP_TEST_LIBRARY')


@unittest.skipUnless(Uc and LIBRARY, 'requires Unicorn and BH19_X86_EQUIP_TEST_LIBRARY')
class EquipmentMachineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = Path(LIBRARY).read_bytes()

    def machine(self, site, delta):
        u = Uc(UC_ARCH_X86, UC_MODE_32)
        phoff, = struct.unpack_from('<I', self.data, 28)
        count, = struct.unpack_from('<H', self.data, 44)
        _, offset, address, _, size, _, _, _ = struct.unpack_from('<8I', self.data, phoff + (count - 1) * 32)
        for location, length in (((site + delta) & ~0xfff, 0x2000),
                                 (0x3652000 + delta, 0x1000),
                                 (address + delta, (size + 0xfff) & ~0xfff),
                                 (0x4000000, 0x10000)):
            u.mem_map(location, length)
        u.mem_write(address + delta, self.data[offset:offset + size])
        u.mem_write(site + delta, self.data[site:site + 7])
        return u

    def test_call_parameter_and_registers(self):
        for delta in (0, 0x10000000):
            for switch, present in ((0, True), (0, False), (1, True)):
                u = self.machine(0xa3b2b0, delta)
                u.mem_map(0xa2d000 + delta, 0x1000)
                stack, frame, ability = 0x4008000, 0x4009000, 0x400a000
                u.mem_write(frame + 0x10, struct.pack('<I', ability))
                u.mem_write(0x400a100, struct.pack('<f', 15000.0))
                u.mem_write(0xa2d8a9 + delta, b'\xd9\x05' + struct.pack('<I', 0x400a100) + b'\xc3')
                regs = {UC_X86_REG_ESP: stack, UC_X86_REG_EBP: frame, UC_X86_REG_ESI: switch,
                        UC_X86_REG_EAX: 0x12345678, UC_X86_REG_EBX: 0x87654321,
                        UC_X86_REG_ECX: 0x12349876, UC_X86_REG_EDX: 0xabcddcba,
                        UC_X86_REG_EDI: 0x11223344, UC_X86_REG_EFLAGS: 0x246,
                        UC_X86_REG_XMM0: 0x123456789abcdef, UC_X86_REG_XMM1: 0x9988776655443322}
                for reg, value in regs.items(): u.reg_write(reg, value)
                calls = []
                def hook(uc, address, size, user):
                    if address == 0x3652240 + delta:
                        calls.append('marker')
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        arg, key, mode = struct.unpack('<III', uc.mem_read(sp + 4, 12))
                        self.assertEqual((arg, mode), (ability, 1))
                        self.assertEqual(bytes(uc.mem_read(key, 28)).split(b'\0')[0], b'Server19_BaseMaxHealthClamp')
                        uc.reg_write(UC_X86_REG_EAX, 0x400a200 if present else 0)
                        uc.reg_write(UC_X86_REG_EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0])
                        uc.reg_write(UC_X86_REG_ESP, sp + 4)
                    elif address == 0xa2d8a9 + delta:
                        calls.append('value')
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        self.assertEqual(struct.unpack('<III', uc.mem_read(sp + 4, 12)), (ability, 0x400a200, 0))
                u.hook_add(UC_HOOK_CODE, hook)
                u.emu_start(0xa3b2b0 + delta, 0xa3b2b7 + delta, count=500)
                self.assertEqual(struct.unpack('<f', u.mem_read(stack + 0x18, 4))[0], 15000.0 if not switch and present else 0)
                self.assertEqual(calls, ['marker', 'value'] if not switch and present else ['marker'] if not switch else [])
                for reg, value in regs.items(): self.assertEqual(u.reg_read(reg), value)

    def test_four_store_paths_and_callers(self):
        for delta in (0, 0x10000000):
            for site in (0x96ebc6, 0x96ed55, 0x96ed99, 0x96f148):
                for value, cap, caller, expected in ((20000., 15000., True, 15000.),
                        (5000., 15000., True, 5000.), (20000., 0., True, 20000.),
                        (20000., 15000., False, 20000.)):
                    u = self.machine(site, delta)
                    frame, stack, obj, runner = 0x4009000, 0x4008000, 0x400a000, 0x400b000
                    u.mem_write(frame + 4, struct.pack('<I', (0xa3b2bc if caller else 0xa3b2cc) + delta))
                    u.mem_write(frame + 0x20, struct.pack('<f', cap))
                    u.mem_write(0x400a100, struct.pack('<f', value))
                    u.mem_write(runner, b'\xd9\x05' + struct.pack('<I', 0x400a100) + b'\xe9' + struct.pack('<i', site + delta - runner - 11))
                    regs = {UC_X86_REG_ESP: stack, UC_X86_REG_EBP: frame, UC_X86_REG_EDI: obj,
                            UC_X86_REG_EAX: 0x12345678, UC_X86_REG_EBX: 0x87654321,
                            UC_X86_REG_ECX: 0x12349876, UC_X86_REG_EDX: 0xabcddcba,
                            UC_X86_REG_ESI: 0x11223344, UC_X86_REG_EFLAGS: 0x246,
                            UC_X86_REG_XMM0: 0x123456789abcdef, UC_X86_REG_XMM1: 0x9988776655443322}
                    for reg, val in regs.items(): u.reg_write(reg, val)
                    u.emu_start(runner, site + delta + 6, count=500)
                    self.assertEqual(struct.unpack('<f', u.mem_read(obj + 0x84, 4))[0], expected)
                    for reg, val in regs.items(): self.assertEqual(u.reg_read(reg), val)

    def test_attack_data_initialization(self):
        self.assertEqual(struct.unpack_from('<4I', self.data, 0x2b5c0ac), (0xd8, 0xffffffff, 0, 0))
        for delta in (0, 0x10000000):
            site, obj, stack = 0x1092fd6, 0x400a000, 0x4008000
            u = self.machine(site, delta)
            u.mem_write(obj + 0x24, b'\xff' * 2)
            u.mem_write(obj + 0xd0, b'\xff' * 8)
            u.reg_write(UC_X86_REG_EAX, obj); u.reg_write(UC_X86_REG_ESP, stack); u.reg_write(UC_X86_REG_EFLAGS, 0x246)
            u.emu_start(site + delta, site + delta + 6, count=100)
            self.assertEqual(bytes(u.mem_read(obj + 0x24, 2)), b'\x01\x01')
            self.assertEqual(bytes(u.mem_read(obj + 0xd0, 8)), bytes(8))
            self.assertEqual((u.reg_read(UC_X86_REG_EAX), u.reg_read(UC_X86_REG_ESP), u.reg_read(UC_X86_REG_EFLAGS)), (obj, stack, 0x246))

    def test_restricted_ratio_paths(self):
        bits = lambda value: struct.unpack('<I', struct.pack('<f', value))[0]
        for delta in (0, 0x10000000):
            for site, a, b in ((0x96ff79, 0x148, 0x144), (0x970738, 0xe4, 0xe0)):
                for enabled, f1, f2, ratio, expected in ((0, .5, .4, .5, .16),
                        (1, .5, .4, .5, .12), (1, 1.2, 1.3, 1., .8), (1, .8, .9, .7, .4032)):
                    u = self.machine(site, delta)
                    u.mem_write(site + delta, self.data[site:site + 30])
                    stack, obj = 0x4008000, 0x400a000
                    for off, val in ((0x28, .2), (a, f1), (b, f2)):
                        u.mem_write(stack + off, struct.pack('<f', val))
                    u.mem_write(obj + 0xd0, struct.pack('<fI', ratio, enabled))
                    regs = {UC_X86_REG_ESP: stack, UC_X86_REG_ESI: obj,
                            UC_X86_REG_EAX: 0x12345678, UC_X86_REG_EFLAGS: 0x246,
                            UC_X86_REG_XMM1: 0x9988776655443322}
                    for reg, val in regs.items(): u.reg_write(reg, val)
                    u.reg_write(UC_X86_REG_XMM0, bits(1.))
                    u.emu_start(site + delta, site + delta + 30, count=300)
                    self.assertAlmostEqual(struct.unpack('<f', u.mem_read(stack + 0x24, 4))[0], expected, places=6)
                    for reg, val in regs.items(): self.assertEqual(u.reg_read(reg), val)

    def test_restricted_pre_event_modes(self):
        for delta in (0, 0x10000000):
            for mode in (0, 1, 2):
                site, stack, frame, mixin, ability = 0x8d59b5, 0x4008000, 0x4009000, 0x400a000, 0x400a200
                u = self.machine(site, delta); u.mem_map(0xa2d000 + delta, 0x1000)
                u.mem_write(frame + 8, struct.pack('<I', mixin)); u.mem_write(mixin + 8, struct.pack('<II', 0x400a500, 0x11111111))
                u.mem_write(mixin + 0x10, struct.pack('<I', ability)); u.mem_write(stack + 0x28, struct.pack('<I', 0xabcdef12))
                u.mem_write(0x400a100, struct.pack('<f', float(mode))); u.mem_write(0xa2d8a9 + delta, b'\xd9\x05' + struct.pack('<I', 0x400a100) + b'\xc3')
                for reg, value in ((UC_X86_REG_ESP, stack), (UC_X86_REG_EBP, frame), (UC_X86_REG_EAX, 0x400a600), (UC_X86_REG_EFLAGS, 0x246)):
                    u.reg_write(reg, value)
                def hook(uc, address, size, user):
                    if address == 0x3652240 + delta:
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        arg, key, flags = struct.unpack('<III', uc.mem_read(sp + 4, 12))
                        self.assertEqual((arg, flags), (ability, 1))
                        self.assertEqual(bytes(uc.mem_read(key, 31)).split(b'\0')[0], b'Server19_RestrictedDamageTaken')
                        uc.reg_write(UC_X86_REG_EAX, 0x400a400 if mode else 0)
                        uc.reg_write(UC_X86_REG_EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0]); uc.reg_write(UC_X86_REG_ESP, sp + 4)
                u.hook_add(UC_HOOK_CODE, hook); u.emu_start(site + delta, 0x8d59bd + delta, count=600)
                self.assertEqual(struct.unpack('<I', u.mem_read(stack + 0x10, 4))[0], 0x400a500 if mode == 1 else 0x400a600)
                self.assertEqual(struct.unpack('<I', u.mem_read(stack + 0x3c, 4))[0], 0x400a601 if mode else 0)
                self.assertEqual((u.reg_read(UC_X86_REG_EAX), u.reg_read(UC_X86_REG_ESP), u.reg_read(UC_X86_REG_EFLAGS)), (0xabcdef12, stack, 0x246))

    def test_restricted_apply_event(self):
        for delta in (0, 0x10000000):
            for predicate, marked, enabled, previous, actions in ((0, 1, 1, 0, 1), (1, 0, 1, 0, 1),
                    (1, 1, 0, 0, 0), (1, 1, 1, 0, 0), (1, 1, 1, 1, 1)):
                site, stack, frame = 0x8d59e1, 0x4008000, 0x4009000
                mixin, ability, config, event, attack = 0x400a000, 0x400a200, 0x400a400, 0x400a600, 0x400a800
                u = self.machine(site, delta); u.mem_map(0xa0e000 + delta, 0x1000)
                u.mem_write(frame + 8, struct.pack('<I', mixin)); u.mem_write(mixin + 0x10, struct.pack('<I', ability)); u.mem_write(mixin + 0x24, struct.pack('<I', config)); u.mem_write(event + 0x2c, struct.pack('<I', attack))
                u.mem_write(config + 0x18, struct.pack('<I', 0x400aa00));u.mem_write(config + 0x26, bytes([enabled]));u.mem_write(config + 0x30, struct.pack('<I', 0x400ab00 if actions else 0))
                u.mem_write(attack + 0xd0, struct.pack('<fI', .5, previous));u.mem_write(stack + 0x3c, struct.pack('<I', 0x400ac01 if marked else 0))
                for offset, value in ((0,0x400ad00),(4,0x400ae00),(8,0x400af00),(12,0x400b100),(20,event)):
                    u.mem_write(stack + offset, struct.pack('<I', value))
                u.mem_write(0x400a100, struct.pack('<f', -.2));u.mem_write(0xa0ebac + delta, b'\xd9\x05' + struct.pack('<I', 0x400a100) + b'\xc3');u.mem_write(0xa0e93a + delta, b'\xc3')
                for reg, value in ((UC_X86_REG_ESP,stack),(UC_X86_REG_EBP,frame),(UC_X86_REG_EDI,event),(UC_X86_REG_EAX,predicate),(UC_X86_REG_EBX,0x87654321),(UC_X86_REG_XMM1,0x123456789)):
                    u.reg_write(reg,value)
                calls=[]
                def hook(uc,address,size,user):
                    if address==0xa0ebac+delta:
                        sp=uc.reg_read(UC_X86_REG_ESP);self.assertEqual(struct.unpack('<III',uc.mem_read(sp+4,12)),(ability,0x400aa00,0));calls.append('float')
                    elif address==0xa0e93a+delta:
                        sp=uc.reg_read(UC_X86_REG_ESP);self.assertEqual(struct.unpack('<7I',uc.mem_read(sp+4,28)),(0x400ad00,0x400ab00,0x400af00,0x400b100,0x400ac00,event,0));calls.append('actions')
                u.hook_add(UC_HOOK_CODE,hook)
                end=0x8d5a9b if not predicate or marked else 0x8d59e9
                u.emu_start(site+delta,end+delta,count=1000)
                active=predicate and marked
                self.assertEqual(calls, (['float'] if active and enabled else []) + (['actions'] if active and actions else []))
                factor,flag=struct.unpack('<fI',u.mem_read(attack+0xd0,8))
                self.assertAlmostEqual(factor,(.4 if previous else .8) if active and enabled else .5,places=6)
                self.assertEqual(flag,1 if active and enabled else previous)
                self.assertEqual((u.reg_read(UC_X86_REG_ESP),u.reg_read(UC_X86_REG_EBX),u.reg_read(UC_X86_REG_XMM1)),(stack,0x87654321,0x123456789))
                if active or not predicate:self.assertEqual(u.reg_read(UC_X86_REG_EAX),0)

    def test_restricted_post_hit_guard(self):
        for delta in (0, 0x10000000):
            for present in (False, True):
                site, stack, mixin, ability = 0x8d51b1, 0x4008000, 0x400a000, 0x400a200
                u = self.machine(site, delta)
                u.mem_write(stack, struct.pack('<II', 0x400b000, mixin));u.mem_write(mixin + 0x10, struct.pack('<I', ability))
                regs = {UC_X86_REG_ESP: stack, UC_X86_REG_EBP: 0x4009000, UC_X86_REG_EAX: 0x12345678,
                        UC_X86_REG_EBX: 0x87654321, UC_X86_REG_EDI: 0x11223344, UC_X86_REG_EFLAGS: 0x246, UC_X86_REG_XMM0: 0x123456789abcdef}
                for reg, value in regs.items(): u.reg_write(reg, value)
                calls = []
                def hook(uc, address, size, user):
                    if address == 0x3652240 + delta:
                        sp = uc.reg_read(UC_X86_REG_ESP);arg, key, mode = struct.unpack('<III', uc.mem_read(sp + 4, 12))
                        self.assertEqual((arg, mode), (ability, 1));self.assertEqual(bytes(uc.mem_read(key, 31)).split(b'\0')[0], b'Server19_RestrictedDamageTaken')
                        calls.append('marker');uc.reg_write(UC_X86_REG_EAX, 0x400a400 if present else 0)
                        uc.reg_write(UC_X86_REG_EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0]);uc.reg_write(UC_X86_REG_ESP, sp + 4)
                u.hook_add(UC_HOOK_CODE, hook);u.emu_start(site + delta, 0x400b000 if present else 0x8d51b6 + delta, count=500)
                self.assertEqual(calls, ['marker']);self.assertEqual(u.reg_read(UC_X86_REG_EAX), 0 if present else regs[UC_X86_REG_EAX])
                self.assertEqual(u.reg_read(UC_X86_REG_ESP), stack + 4 if present else stack - 12)
                self.assertEqual(u.reg_read(UC_X86_REG_EBP), regs[UC_X86_REG_EBP] if present else stack - 4)
                for reg in (UC_X86_REG_EBX, UC_X86_REG_EDI, UC_X86_REG_EFLAGS, UC_X86_REG_XMM0): self.assertEqual(u.reg_read(reg), regs[reg])

    def test_extra_normal_damage_cap_positive_only(self):
        bits = lambda value: struct.unpack('<I', struct.pack('<f', value))[0]
        for delta in (0, 0x10000000):
            for cap, present, expected in ((12000., True, 12000.), (20000., True, 18000.),
                                           (0., True, 18000.), (-1., True, 18000.), (12000., False, 18000.)):
                site, stack, mixin, ability = 0x3652a00, 0x4008000, 0x400a000, 0x400a200
                u = Uc(UC_ARCH_X86, UC_MODE_32)
                phoff, = struct.unpack_from('<I', self.data, 28);count, = struct.unpack_from('<H', self.data, 44)
                _, offset, address, _, size, _, _, _ = struct.unpack_from('<8I', self.data, phoff + (count - 1) * 32)
                for addr, length in ((0x3652000 + delta, 0x1000), (address + delta, (size + 0xfff) & ~0xfff),
                                     (0xa2d000 + delta, 0x1000), (0x4000000, 0x10000)):
                    u.mem_map(addr, length)
                u.mem_write(0x3652000 + delta, self.data[0x35dc000:0x35dd000]);u.mem_write(address + delta, self.data[offset:offset + size])
                u.mem_write(mixin + 0x10, struct.pack('<I', ability));u.mem_write(0x400a100, struct.pack('<f', cap))
                u.mem_write(0xa2d8a9 + delta, b'\xd9\x05' + struct.pack('<I', 0x400a100) + b'\xc3')
                regs={UC_X86_REG_ESP:stack,UC_X86_REG_ESI:mixin,UC_X86_REG_EAX:0x12345678,
                      UC_X86_REG_EFLAGS:0x246,UC_X86_REG_XMM0:bits(18000.),UC_X86_REG_XMM1:0x123456789}
                for reg,val in regs.items():u.reg_write(reg,val)
                def hook(uc, addr, size, user):
                    if addr==0x3652240+delta:
                        sp=uc.reg_read(UC_X86_REG_ESP);arg,key,mode=struct.unpack('<III',uc.mem_read(sp+4,12))
                        self.assertEqual((arg,mode),(ability,1));self.assertEqual(bytes(uc.mem_read(key,30)).split(b'\0')[0],b'Server19_ExtraNormalDamageMax')
                        uc.reg_write(UC_X86_REG_EAX,0x400a400 if present else 0)
                        uc.reg_write(UC_X86_REG_EIP,struct.unpack('<I',uc.mem_read(sp,4))[0]);uc.reg_write(UC_X86_REG_ESP,sp+4)
                u.hook_add(UC_HOOK_CODE,hook);u.emu_start(site+delta,0x8d1d5d+delta,count=500)
                self.assertEqual(struct.unpack('<f',u.mem_read(stack+4,4))[0],expected)
                for reg,val in regs.items():self.assertEqual(u.reg_read(reg),val)

    def test_restricted_null_configuration_and_attack_use_original_error_path(self):
        for delta in (0, 0x10000000):
            for missing in ('config', 'attack'):
                site, stack, frame = 0x8d59e1, 0x4008000, 0x4009000
                mixin, ability, config, event = 0x400a000, 0x400a200, 0x400a400, 0x400a600
                u = self.machine(site, delta);u.mem_map(0xa0e000 + delta, 0x1000)
                u.mem_write(frame+8,struct.pack('<I',mixin));u.mem_write(mixin+0x10,struct.pack('<I',ability))
                u.mem_write(mixin+0x24,struct.pack('<I',0 if missing=='config' else config));u.mem_write(event+0x2c,bytes(4))
                u.mem_write(config+0x18,struct.pack('<I',0x400aa00));u.mem_write(config+0x26,b'\x01')
                u.mem_write(stack+0x3c,struct.pack('<I',0x400ac01));u.mem_write(0x400a100,struct.pack('<f',-.2))
                u.mem_write(0xa0ebac+delta,b'\xd9\x05'+struct.pack('<I',0x400a100)+b'\xc3')
                for reg,val in ((UC_X86_REG_ESP,stack),(UC_X86_REG_EBP,frame),(UC_X86_REG_EDI,event),(UC_X86_REG_EAX,1)):
                    u.reg_write(reg,val)
                u.emu_start(site+delta,0x8d5aa6+delta,count=700)
                self.assertEqual((u.reg_read(UC_X86_REG_ESP),u.reg_read(UC_X86_REG_EBP)),(stack,frame))

    def test_health_marker_uses_real_lookup_helper(self):
        for delta in (0, 0x10000000):
            for source, override in ((True, False), (False, True), (False, False)):
                u=self.machine(0xa3b2b0,delta)
                for addr in (0xa2d000,0x2954000,0x185e000,0x3374000):u.mem_map(addr+delta,0x1000)
                u.mem_write(0x3652000+delta,self.data[0x35dc000:0x35dd000])
                stack,frame,ability,config,dictionary,overrides=0x4008000,0x4009000,0x400a000,0x400a200,0x400a400,0x400a600
                for addr,value in ((frame+0x10,ability),(ability+0x60,config),(ability+0x64,overrides),(config+0x18,dictionary),(0x33745d0+delta,0x400a800),(0x400a800,0xabcdef00)):
                    u.mem_write(addr,struct.pack('<I',value))
                u.mem_write(0x400a100,struct.pack('<f',15000.))
                for addr in (0x29549a0,0xa2d838,0x185e605):u.mem_write(addr+delta,b'\xc3')
                u.mem_write(0xa2d8a9+delta,b'\xd9\x05'+struct.pack('<I',0x400a100)+b'\xc3')
                for reg,value in ((UC_X86_REG_ESP,stack),(UC_X86_REG_EBP,frame),(UC_X86_REG_ESI,0)):
                    u.reg_write(reg,value)
                calls=[]
                def hook(uc,addr,size,user):
                    off=addr-delta;sp=uc.reg_read(UC_X86_REG_ESP)
                    if off==0x29549a0:
                        key=struct.unpack('<I',uc.mem_read(sp+4,4))[0];self.assertEqual(bytes(uc.mem_read(key,28)).split(b'\0')[0],b'Server19_BaseMaxHealthClamp');uc.reg_write(UC_X86_REG_EAX,key);calls.append('string')
                    elif off==0xa2d838:uc.reg_write(UC_X86_REG_EAX,int(override));calls.append('hasparam')
                    elif off==0x185e605:
                        self.assertEqual(struct.unpack('<I',uc.mem_read(sp+4,4))[0],dictionary);uc.reg_write(UC_X86_REG_EAX,int(source));calls.append('source')
                    elif off==0xa2d8a9:calls.append('value')
                u.hook_add(UC_HOOK_CODE,hook);u.emu_start(0xa3b2b0+delta,0xa3b2b7+delta,count=1200)
                self.assertEqual(struct.unpack('<f',u.mem_read(stack+0x18,4))[0],15000. if source or override else 0.)
                self.assertEqual(calls, ['string', 'hasparam'] + ([] if override else ['source']) + (['value'] if source or override else []))

    def test_legacy_max_hp_value_cap(self):
        # The later base-health bridge and the historical MaxHpValue cap are
        # separate hooks; exercise the latter using the final linked image.
        for delta in (0, 0x10000000):
            for switch, present, cap, expected in ((0, True, 12000., 12000.),
                    (0, True, 20000., 18000.), (0, False, 12000., 18000.),
                    (1, True, 12000., 18000.)):
                site, stack, frame, ability, attack = 0xa3b2bc, 0x4008000, 0x4009000, 0x400a000, 0x400a200
                u = self.machine(site, delta)
                u.mem_map(0xa2d000 + delta, 0x1000)
                u.mem_write(0x3652000 + delta, self.data[0x35dc000:0x35dd000])
                u.mem_write(site + delta, self.data[site:site + 8])
                u.mem_write(frame + 0x10, struct.pack('<I', ability))
                u.mem_write(stack + 0x14, struct.pack('<I', switch))
                u.mem_write(attack + 0x84, struct.pack('<f', 18000.))
                u.mem_write(0x400a400, struct.pack('<f', cap))
                u.mem_write(0xa2d8a9 + delta, b'\xd9\x05' + struct.pack('<I', 0x400a400) + b'\xc3')
                for reg, value in ((UC_X86_REG_ESP, stack), (UC_X86_REG_EBP, frame), (UC_X86_REG_EAX, attack)):
                    u.reg_write(reg, value)
                calls = []
                def hook(uc, address, size, user):
                    if address == 0x3652240 + delta:
                        sp = uc.reg_read(UC_X86_REG_ESP)
                        arg, key, mode = struct.unpack('<III', uc.mem_read(sp + 4, 12))
                        self.assertEqual((arg, mode), (ability, 1))
                        self.assertEqual(bytes(uc.mem_read(key, 21)).split(b'\0')[0], b'Server19_MaxHpValue')
                        calls.append('marker')
                        uc.reg_write(UC_X86_REG_EAX, 0x400a600 if present else 0)
                        uc.reg_write(UC_X86_REG_EIP, struct.unpack('<I', uc.mem_read(sp, 4))[0])
                        uc.reg_write(UC_X86_REG_ESP, sp + 4)
                u.hook_add(UC_HOOK_CODE, hook)
                u.emu_start(site + delta, 0xa3b2c4 + delta, count=500)
                self.assertEqual(struct.unpack('<f', u.mem_read(attack + 0x84, 4))[0], expected)
                self.assertEqual(calls, [] if switch else ['marker'])
