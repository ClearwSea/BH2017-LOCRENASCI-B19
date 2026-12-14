"""Restore ordinary Extra chapter entry and map controls on i386."""
import struct
from pathlib import Path
import subprocess
from .x86_story import _story_object


def _branch(op, site, target):
    return op + struct.pack('<i', target - site - len(op) - 4)


def apply(data, zig):
    """Patch verified i386 story sites and append position-independent helpers."""
    if data[:6] != b'\x7fELF\x01\x01' or data[18:20] != b'\x03\x00':
        raise ValueError('Extra-story layer requires i386 ELF')
    phoff, = struct.unpack_from('<I', data, 28)
    stride, count = struct.unpack_from('<HH', data, 42)
    if stride != 32 or not count or phoff + count * stride > len(data):
        raise ValueError('Invalid Extra-story ELF headers')
    ph = phoff + (count - 1) * stride
    kind, off, va, physical, size, mem, flags, align = struct.unpack_from('<8I', data, ph)
    if (kind, flags, align) != (1, 5, 4096) or size != mem or off + size != len(data):
        raise ValueError('Extra-story layer requires final executable segment')
    checks = {
        0x35dc62a: '31c0ba02000000f00fb1167573',
        0x35dc69f: '83f8017506c70601000000',
        0x12dd196: '89c785f67420',
        0xe6b842: '0f84e4020000',
        0xe6da29: '0f844a050000',
        0xe6df3e: '7439', 0xe6e17e: '7439',
        0xe6dfbf: '8b472885c0',
        0xe6e04f: 'c744240401000000', 0xe6e0ec: 'c744240401000000',
        0x35dc5fa: '837efc110f8ca6000000',
        0x148b294: '89c685f67515',
        0xfe2537: '5589e55356', 0xb33fa8: '5589e5535756',
        0xb33c76: '5589e5535756', 0xb3477d: '5589e55383e4f0',
        0xb34453: '5589e5535756', 0xb331fc: '5589e55356',
        0xfe17aa: '5589e5535756',
    }
    for site, before in checks.items():
        if data[site:site + len(bytes.fromhex(before))] != bytes.fromhex(before):
            raise ValueError(f'Extra-story instruction preimage differs at {site:#x}')
    out = bytearray(data)
    base = va + size
    # ShortStoryExModule.ShowExEntry: valid chapter without registered short
    # story returns true. Preserve the independent null chapter error path.
    entry = bytearray.fromhex('89c785f6')
    entry += b'\x75\x0a'  # non-null: continue with original comparison
    entry += bytes.fromhex('b801000000')
    entry += _branch(b'\xe9', base + len(entry), 0x12dd1b4)
    entry += _branch(b'\xe9', base + len(entry), 0x12dd19c)
    out[0x12dd196:0x12dd19c] = _branch(b'\xe9', 0x12dd196, base) + b'\x90'
    # Resolve chapter registration once in the existing frame. The two
    # optional challenge buttons use the saved boolean at [esp+0x1c].
    pos = base + len(entry)
    widget = bytearray.fromhex('893c24')  # this = EDI
    widget += _branch(b'\xe8', pos + len(widget), 0xe66daf)
    widget += bytes.fromhex('85c00f95c00fb6c08944241c8b472885c0')
    widget += _branch(b'\xe9', pos + len(widget), 0xe6dfc4)
    out[0xe6dfbf:0xe6dfc4] = _branch(b'\xe9', 0xe6dfbf, pos)
    for site in (0xe6e04f, 0xe6e0ec):
        out[site:site+8] = bytes.fromhex('8b44241c89442404')
    # Missing short-story data skips only challenge team clearing, then
    # continues normal map setup. Null TeamProvider remains an error.
    out[0xe6b842:0xe6b848] = _branch(b'\x0f\x84', 0xe6b842, 0xe6b870)
    # Inactive challenge widgets use mode zero when data is absent.
    out[0xe6da29:0xe6da2f] = _branch(b'\x0f\x84', 0xe6da29, 0xe6da3f)
    out[0xe6df3e:0xe6df40] = b'\x74\x10'
    out[0xe6e17e:0xe6e180] = b'\x74\x10'
    voice_base = base + len(entry) + len(widget)
    source = Path(__file__).with_name('x86_story_extra_hooks.S')
    raw = subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none',
                          '-DEXTRA_BASE=' + hex(voice_base), '-c', str(source), '-o', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    voice, labels = _story_object(raw)
    if labels.get('voice_start') != 0:
        raise ValueError('Unexpected story voice helper')
    rw = [phoff + i * stride for i in range(count)
          if struct.unpack_from('<8I', data, phoff + i * stride)[:3] == (1, 0x3373000, 0x3373000)]
    if len(rw) != 1 or struct.unpack_from('<I', data, rw[0] + 20)[0] != 0x2de988:
        raise ValueError('Story playing-ID state slot differs')
    struct.pack_into('<I', out, rw[0] + 20, 0x2de98c)
    sites = ((0x35dc62a, 0x365262a, 'bank_enter', 13),
             (0x35dc69f, 0x365269f, 'bank_result', 11),
             (0x35dc5fa, 0x36525fa, 'extra_prefix', 10),
             (0x148b294, 0x148b294, 'capture', 6),
             (0xfe2537, 0xfe2537, 'stop_skip', 5),
             (0xb33fa8, 0xb33fa8, 'stop_chat', 6),
             (0xb33c76, 0xb33c76, 'stop_dialog', 6),
             (0xb3477d, 0xb3477d, 'stop_plot', 7),
             (0xb34453, 0xb34453, 'stop_quit', 6),
             (0xb331fc, 0xb331fc, 'stop_destroy', 5),
             (0xfe17aa, 0xfe17aa, 'stop_die', 6))
    for offset, site, label, length in sites:
        out[offset:offset+length] = _branch(b'\xe9', site, voice_base + labels[label]) + b'\x90' * (length-5)
    out.extend(entry + widget + voice)
    struct.pack_into('<II', out, ph + 16, size + len(entry) + len(widget) + len(voice), size + len(entry) + len(widget) + len(voice))
    return bytes(out)
