"""Community x86 parity with the B19 cabin, cooking, face and shield layers."""
from pathlib import Path
import struct
import subprocess
import tempfile

from .core import BuildError
from .x86_story import _story_object

SITES = (
    (0x7fcb98, '8b83085bf9ff', 'weapon_empty'),
    (0x7fd284, '8b83085bf9ff', 'stigmata_empty'),
    (0x968e5d, 'e84890a400', 'cook_gold'),
    (0xe21e97, 'e80e005900', 'cook_gold'),
    (0xe21e65, 'e8e1616200', 'cook_icon'),
    (0x108fe80, '89f08d65f4', 'face_cache'),
    (0x68b526, 'f30f11462c', 'defend_cap'),
)


def apply(data, zig):
    buf = bytearray(data)
    ph = struct.unpack_from('<I', buf, 28)[0]
    stride, count = struct.unpack_from('<HH', buf, 42)
    header = ph + stride * (count - 1)
    kind, off, va, pa, size, mem, flags, align = struct.unpack_from('<8I', buf, header)
    if (kind, flags, align) != (1, 5, 4096) or size != mem or off + size != len(buf) or va != pa:
        raise BuildError('Unexpected x86 cabin segment')
    if (not buf.startswith(b'Server19_MaxShieldValue\0', 0x35dc6be) or
            not buf.startswith(bytes.fromhex('5589e553565783e4f083ec10'), 0x35dc240)):
        raise BuildError('Incompatible x86 marker lookup')
    for site, expected, _ in SITES:
        if not buf.startswith(bytes.fromhex(expected), site):
            raise BuildError('x86 cabin preimage mismatch at ' + hex(site))
    base = va + size
    with tempfile.TemporaryDirectory() as tmp:
        obj = Path(tmp) / 'cabin.o'
        subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none', '-DCABIN_VA=' + str(base),
                        '-c', str(Path(__file__).with_suffix('.S')), '-o', str(obj)], check=True)
        code, symbols = _story_object(obj.read_bytes())
    if symbols['cabin_start'] != 0:
        raise BuildError('Unexpected x86 cabin object layout')
    for site, expected, label in SITES:
        opcode = 0xe8 if label.startswith('cook_') else 0xe9
        struct.pack_into('<Bi', buf, site, opcode, base + symbols[label] - site - 5)
        if len(expected) == 12:
            buf[site + 5] = 0x90
    struct.pack_into('<II', buf, header + 16, size + len(code), size + len(code))
    return bytes(buf) + code
