"""Replay the final packet branch of method 73003 from a signed B19 APK.

Requires Unicorn. Use the original register/stack layout at the branch entry.
Unity class lookup and the nullable bool constructor are the only stubs.
"""
import hashlib
import sys
from pathlib import Path
from zipfile import ZipFile

from unicorn import Uc, UC_ARCH_ARM, UC_ARCH_X86, UC_MODE_ARM, UC_MODE_32, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R7, UC_ARM_REG_SP
from unicorn.x86_const import UC_X86_REG_EAX, UC_X86_REG_EBP, UC_X86_REG_EBX, UC_X86_REG_EIP, UC_X86_REG_ESI, UC_X86_REG_ESP

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from packager import fast_mode


def check(path):
    with ZipFile(path) as apk:
        names = [n for n in apk.namelist() if n.endswith('/libil2cpp.so')]
        assert len(names) == 1
        arm = names[0] == 'lib/armeabi-v7a/libil2cpp.so'
        data = apk.read(names[0])
    assert hashlib.sha256(data).hexdigest() == (fast_mode.ARM if arm else fast_mode.X86)
    u = Uc(UC_ARCH_ARM, UC_MODE_ARM) if arm else Uc(UC_ARCH_X86, UC_MODE_32)
    stack, module, level, meta, request, network = range(0x4200000, 0x4206000, 0x1000)
    u.mem_map(0, 0x4400000)
    u.mem_write(0x400000, data[0x400000:0x3200000])
    if arm:
        pc, sp, result = UC_ARM_REG_PC, UC_ARM_REG_SP, UC_ARM_REG_R0
        start, stop = 0x128ed50, 0x128edf0
        stubs = {0x1d41440: module, 0x42e020: 0, 0x42e02c: 0, 0x1cea9b8: 0}
    else:
        pc, sp, result = UC_X86_REG_EIP, UC_X86_REG_ESP, UC_X86_REG_EAX
        start, stop = 0x1157737, 0x11577c9
        stubs = {0x1b39363: module, 0x42d420: 0, 0x42d430: 0, 0x1aee9c4: 0}

    def read(addr):
        return int.from_bytes(u.mem_read(addr, 4), 'little')

    def write(addr, value):
        u.mem_write(addr, value.to_bytes(4, 'little'))

    def hook(vm, addr, size, context):
        if addr not in stubs:
            return
        top = vm.reg_read(sp)
        if addr in (0x1cea9b8, 0x1aee9c4):
            dest, value = ((vm.reg_read(result), vm.reg_read(UC_ARM_REG_R1))
                           if arm else (read(top+4), read(top+8)))
            assert value in (0, 1)
            vm.mem_write(dest, bytes([1, value]))
        vm.reg_write(result, stubs[addr])
        if not arm:
            vm.reg_write(sp, top+4)
        vm.reg_write(pc, vm.reg_read(UC_ARM_REG_LR) if arm else read(top))

    u.hook_add(UC_HOOK_CODE, hook)
    for kind in range(32):
        for on in (0, 1):
            u.reg_write(sp, stack)
            write(level + (0x78 if arm else 0x70), meta)
            write(meta+0x20, kind)
            write(module+0x4c, on)
            write(request+0x18, 0)
            if arm:
                u.reg_write(UC_ARM_REG_R7, request)
                write(stack+8, network)
                write(stack+0x24, level)
            else:
                u.reg_write(UC_X86_REG_EBX, 0x33e39d8)
                u.reg_write(UC_X86_REG_ESI, request)
                u.reg_write(UC_X86_REG_EBP, stack+128)
                write(stack+136, network)
                write(stack+140, level)
            u.emu_start(start, stop, count=500)
            assert u.reg_read(pc) == stop and u.reg_read(sp) == stack
            args = ((u.reg_read(result), u.reg_read(UC_ARM_REG_R1))
                    if arm else (read(stack), read(stack+4)))
            assert args == (network, request)
            assert read(request+0x18) == (257 if on and kind in (1, 7) else 0)
    print(names[0], '64 send paths PASS')


if __name__ == '__main__':
    if len(sys.argv) < 2 or not __debug__:
        raise SystemExit('check_fast_mode_native.py APK [APK ...] without -O')
    for name in sys.argv[1:]:
        check(name)
