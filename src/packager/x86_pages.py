"""Port audited offline profile and feedback page behavior to i386."""
import struct
import subprocess
from pathlib import Path
from .x86_story import _story_object

_DISABLED = (0xcc1f28, 0x12143cb, 0x12148bf, 0x1214f06)
_ENTRY = bytes.fromhex('5589e5535756')
_PROFILE_SITE = 0x120a3f1
_PROFILE_BEFORE = bytes.fromhex('893424c744240400000000')
_SETUP_PLAYER = 0x120a6e6
_WEATHER = 0x147a98e
_ITEM_BRANCHES = ((0xfae315, 0x30), (0xfae3b9, 0x3c),
                  (0xfae45d, 0x48), (0xfae501, 0x54), (0xfae599, 0x60))
_SPRITE_CALL = 0xfad7b2
_ICON_NULL = 0xfad8cc


def _jump(op, source, target):
    return op + struct.pack('<i', target - source - 5)


def apply(data: bytes, zig) -> bytes:
    """Append a profile refresh hook; preserve all other program headers.

    The caller owns whole-image identity validation.
    """
    if data[:7] != b'\x7fELF\x01\x01\x01' or data[18:20] != b'\x03\0':
        raise ValueError('Expected ELF32 i386 page input')
    if data[_PROFILE_SITE:_PROFILE_SITE + len(_PROFILE_BEFORE)] != _PROFILE_BEFORE:
        raise ValueError('x86 profile return preimage differs')
    for site in _DISABLED:
        if data[site:site + len(_ENTRY)] != _ENTRY:
            raise ValueError(f'x86 page entry preimage differs at {site:#x}')
    if data[_WEATHER:_WEATHER + len(_ENTRY)] != _ENTRY:
        raise ValueError('x86 weather entry preimage differs')
    for site, count_offset in _ITEM_BRANCHES:
        expected = (b'\x85\xc0\x74\x23\x8b\x49\x60' if count_offset == 0x60 else
                    b'\x85\xc0\x0f\x84' + struct.pack('<i', 0xfae5c0 - site - 8))
        if data[site:site + len(expected)] != expected:
            raise ValueError(f'x86 sign-in item preimage differs at {site:#x}')
    if data[_SPRITE_CALL:_SPRITE_CALL + 5] != _jump(b'\xe8', _SPRITE_CALL, 0x1486ce4):
        raise ValueError('x86 sign-in sprite call differs')
    if data[_ICON_NULL:_ICON_NULL + 6] != b'\x0f\x84' + struct.pack('<i', 0xfae099 - _ICON_NULL - 6):
        raise ValueError('x86 sign-in icon null branch differs')
    phoff, = struct.unpack_from('<I', data, 28)
    stride, count = struct.unpack_from('<HH', data, 42)
    if stride != 32 or not count or phoff + count * stride > len(data):
        raise ValueError('x86 page ELF headers differ')
    header = phoff + (count - 1) * stride
    kind, offset, va, phys, size, mem, flags, align = struct.unpack_from('<8I', data, header)
    if (kind, flags, align) != (1, 5, 4096) or va != phys or size != mem or offset + size != len(data):
        raise ValueError('x86 page hook requires the final executable segment')
    address = va + size
    # ESI is the preserved page object and the enclosing frame's outgoing
    # argument area is aligned. Match the original nullable MethodInfo ABI.
    code = bytearray(_PROFILE_BEFORE)
    code += _jump(b'\xe8', address + len(code), _SETUP_PLAYER)
    code += _PROFILE_BEFORE
    code += _jump(b'\xe9', address + len(code), _PROFILE_SITE + len(_PROFILE_BEFORE))
    weather_address = address + len(code)
    source = Path(__file__).with_name('x86_pages_weather.S')
    obj = subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none',
                          '-DX86_BASE=' + hex(weather_address), '-c', str(source), '-o', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    weather, labels = _story_object(obj)
    if not weather or labels.get('weather_start') != 0:
        raise ValueError('Unexpected x86 weather hook object')
    code += weather
    item_hooks = []
    for site, count_offset in _ITEM_BRANCHES:
        start = address + len(code)
        item_hooks.append(start)
        block = bytearray(b'\x85\xc0')
        # Continue the original non-null branch, including the final slot's
        # displaced load. A missing item still preserves its real quantity.
        block += b'\x0f\x84' + struct.pack('<i', 5 if count_offset != 0x60 else 8)
        if count_offset == 0x60:
            block += bytes.fromhex('8b4960')
            resume = site + 7
        else:
            resume = site + 8
        block += _jump(b'\xe9', start + len(block), resume)
        block += bytes((0x8b, 0x49, count_offset, 0x89, 0x4e, 0x1c))
        block += _jump(b'\xe9', start + len(block), 0xfae5b9)
        code += block
    sprite = address + len(code)
    # Null paths go through Image.set_sprite(image, null, null); null images
    # return. Non-null paths retain the original SafeSetSprite call.
    block = bytearray.fromhex('837c240c00')
    block += b'\x0f\x85' + struct.pack('<i', 0x1486ce4 - (sprite + len(block) + 6))
    block += bytes.fromhex('8b44240885c074') + b'\x28'
    block += bytes.fromhex('5589e583e4f083ec108b450c890424c744240400000000c744240800000000')
    block += _jump(b'\xe8', sprite + len(block), 0x21e2d7d)
    block += bytes.fromhex('89ec5dc3c3')
    code += block
    result = bytearray(data)
    for site in _DISABLED:
        result[site] = 0xc3
    result[_PROFILE_SITE:_PROFILE_SITE + len(_PROFILE_BEFORE)] = (
        _jump(b'\xe9', _PROFILE_SITE, address) + b'\x90' * (len(_PROFILE_BEFORE) - 5))
    result[_WEATHER:_WEATHER + len(_ENTRY)] = _jump(b'\xe9', _WEATHER, weather_address) + b'\x90'
    for (site, count_offset), hook in zip(_ITEM_BRANCHES, item_hooks):
        length = 7 if count_offset == 0x60 else 8
        result[site:site + length] = _jump(b'\xe9', site, hook) + b'\x90' * (length - 5)
    result[_SPRITE_CALL:_SPRITE_CALL + 5] = _jump(b'\xe8', _SPRITE_CALL, sprite)
    result[_ICON_NULL:_ICON_NULL + 6] = b'\x0f\x84' + struct.pack('<i', 0xfad973 - _ICON_NULL - 6)
    result.extend(code)
    struct.pack_into('<II', result, header + 16, size + len(code), size + len(code))
    return bytes(result)
