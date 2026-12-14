"""Verified, incremental x86 equipment-native ports."""
import hashlib
from pathlib import Path
import struct
import subprocess

from .x86_story import _story_object

NORMAL_FILE = 0x35DCA00
NORMAL_VA = 0x3652A00
NORMAL_BEFORE = bytes.fromhex('f30f11442404')
SITE = 0xA3B2B0
BEFORE = bytes.fromhex('c7042400000000')
STORE_SITES = (0x96EBC6, 0x96ED55, 0x96ED99, 0x96F148)
STORE_BEFORE = bytes.fromhex('d99f84000000')
POST_SITE = 0x8D51B1
POST_BEFORE = bytes.fromhex('5589e55357')
PRE_SITE = 0x8D59B5
PRE_BEFORE = bytes.fromhex('894424108b442428')
APPLY_SITE = 0x8D59E1
APPLY_BEFORE = bytes.fromhex('84c00f84b0000000')
CTOR_SITE = 0x1092FD6
CTOR_BEFORE = bytes.fromhex('66c740240101')
SIZE_RECORD = 0x2B5C0AC
SIZE_BEFORE = struct.pack('<4I', 0xd0, 0xffffffff, 0, 0)
RATIO_SITES = ((0x96ff79, 'ratio_first', bytes.fromhex('f30f5c442428f30f59842448010000f30f59842444010000f30f11442424')),
               (0x970738, 'ratio_second', bytes.fromhex('f30f5c442428f30f598424e4000000f30f598424e0000000f30f11442424')))


def apply(native, zig):
    """Install the base-health cap argument bridge after the existing UI layer."""
    path = Path(native)
    data = path.read_bytes()
    if data[:7] != b'\x7fELF\x01\x01\x01' or struct.unpack_from('<H', data, 18)[0] != 3:
        raise ValueError('Expected x86 ELF32 native library')
    if struct.unpack_from('<I', data, 0x33f84b4)[0] != SIZE_RECORD:
        raise ValueError('x86 AttackData type-size registration differs')
    if data[SITE:SITE + len(BEFORE)] != BEFORE:
        raise ValueError('x86 health-cap call preimage differs')
    for site in STORE_SITES:
        if data[site:site + len(STORE_BEFORE)] != STORE_BEFORE:
            raise ValueError(f'x86 health-cap store preimage differs at {site:#x}')
    if data[CTOR_SITE:CTOR_SITE + len(CTOR_BEFORE)] != CTOR_BEFORE or data[SIZE_RECORD:SIZE_RECORD + len(SIZE_BEFORE)] != SIZE_BEFORE:
        raise ValueError('x86 AttackData constructor or type size differs')
    for site, _, before in RATIO_SITES:
        if data[site:site + len(before)] != before:
            raise ValueError(f'x86 damage ratio preimage differs at {site:#x}')
    for site, before in ((POST_SITE, POST_BEFORE), (PRE_SITE, PRE_BEFORE), (APPLY_SITE, APPLY_BEFORE)):
        if data[site:site + len(before)] != before:
            raise ValueError(f'x86 restricted event preimage differs at {site:#x}')
    if data[NORMAL_FILE:NORMAL_FILE + len(NORMAL_BEFORE)] != NORMAL_BEFORE:
        raise ValueError('x86 original damage-cap hook differs')
    phoff, = struct.unpack_from('<I', data, 28)
    count, = struct.unpack_from('<H', data, 44)
    headers = [struct.unpack_from('<8I', data, phoff + i * 32) for i in range(count)]
    segment = phoff + (count - 1) * 32
    kind, offset, address, phys, size, memsize, flags, alignment = headers[-1]
    if (kind != 1 or flags != 5 or alignment != 0x1000 or address != phys
            or size != memsize or offset + size != len(data)
            or phoff + count * 32 > len(data)):
        raise ValueError('x86 final executable segment differs')
    if any(row[0] == 1 and row[2] + row[5] > address for row in headers[:-1]):
        raise ValueError('x86 final executable segment is not last in memory')
    start = (size + 15) & ~15
    source = Path(__file__).with_name('x86_equip_hooks.S')
    obj = subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none',
                          '-DX86_BASE=' + hex(address + start), '-c', str(source), '-o', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    code, labels = _story_object(obj)
    if labels.get('equip_start') != 0 or labels.get('health_cap') != 0:
        raise ValueError('Unexpected x86 health-cap object labels')
    if 'health_store' not in labels or 'restricted_ctor' not in labels:
        raise ValueError('Missing x86 health-cap store hook')
    end = start + len(code)
    patched = bytearray(data)
    patched.extend(bytes(start - size))
    patched.extend(code)
    patched[SITE:SITE + len(BEFORE)] = b'\xe9' + struct.pack('<i', address + start - SITE - 5) + b'\x90\x90'
    if 'normal_cap' not in labels:
        raise ValueError('Missing x86 damage-cap hook')
    patched[NORMAL_FILE:NORMAL_FILE + 6] = b'\xe9' + struct.pack('<i', address + start + labels['normal_cap'] - NORMAL_VA - 5) + b'\x90'
    for site, label, before in ((POST_SITE, 'restricted_post', POST_BEFORE), (PRE_SITE, 'restricted_pre', PRE_BEFORE), (APPLY_SITE, 'restricted_apply', APPLY_BEFORE)):
        if label not in labels:
            raise ValueError('Missing x86 restricted event hook')
        patched[site:site + len(before)] = b'\xe9' + struct.pack('<i', address + start + labels[label] - site - 5) + b'\x90' * (len(before) - 5)
    patched[CTOR_SITE:CTOR_SITE + len(CTOR_BEFORE)] = (b'\xe9' + struct.pack('<i', address + start + labels['restricted_ctor'] - CTOR_SITE - 5) + b'\x90')
    struct.pack_into('<I', patched, SIZE_RECORD, 0xd8)
    for site, label, _ in RATIO_SITES:
        if label not in labels:
            raise ValueError('Missing x86 damage ratio hook')
        patched[site:site + 6] = b'\xe9' + struct.pack('<i', address + start + labels[label] - site - 5) + b'\x90'
    for site in STORE_SITES:
        patched[site:site + len(STORE_BEFORE)] = (b'\xe8' + struct.pack('<i', address + start + labels['health_store'] - site - 5) + b'\x90')
    struct.pack_into('<II', patched, segment + 16, end, end)
    path.write_bytes(patched)
    return {'native_sha256': hashlib.sha256(patched).hexdigest(),
            'native_bytes': len(patched), 'base_health_cap': 'patched; runtime acceptance pending',
            'restricted_damage_taken': 'patched; runtime acceptance pending', 'extra_normal_cap': 'patched; runtime acceptance pending', 'equipment_port': 'partial'}






