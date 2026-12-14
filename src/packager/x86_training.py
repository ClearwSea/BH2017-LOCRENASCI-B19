"""Port the V0.3.0 training mailbox entry to the verified i386 client."""
import hashlib
from pathlib import Path
import struct
import subprocess

from .x86_story import _story_object

SITE = 0xf0f1dc
BASE_UPDATE = 0x7a19db
BEFORE = b'\xe8' + struct.pack('<i', BASE_UPDATE - SITE - 5)


def apply(native, zig):
    """Append the training hook after the UI/equipment layers, then redirect Update.

    The battle's SP and dummy controls are implemented by shared battle-lab.lua;
    this hook opens its stage using the same mailbox protocol as the ARM build.
    """
    path = Path(native)
    data = path.read_bytes()
    if data[:6] != b'\x7fELF\x01\x01' or data[18:20] != b'\x03\x00':
        raise ValueError('Training requires an ELF32 i386 native library')
    if data[SITE:SITE + 5] != BEFORE:
        raise ValueError('Training Update call preimage differs')
    phoff, = struct.unpack_from('<I', data, 28)
    stride, count = struct.unpack_from('<HH', data, 42)
    if stride != 32 or not count or phoff + count * stride > len(data):
        raise ValueError('Training ELF program headers differ')
    header = phoff + (count - 1) * stride
    kind, offset, address, physical, size, memory, flags, alignment = struct.unpack_from('<8I', data, header)
    if (kind, flags, alignment) != (1, 5, 4096) or size != memory or offset + size != len(data):
        raise ValueError('Training requires a final executable load segment')
    start = address + size
    source = Path(__file__).with_name('x86_training_hooks.S')
    raw = subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none',
                          '-DX86_BASE=' + hex(start), '-c', str(source), '-o', '-'],
                         check=True, stdout=subprocess.PIPE).stdout
    code, labels = _story_object(raw)
    if labels.get('training_start') != 0 or not code:
        raise ValueError('Unexpected training hook object')
    patched = bytearray(data)
    patched[SITE:SITE + 5] = b'\xe8' + struct.pack('<i', start - SITE - 5)
    patched.extend(code)
    struct.pack_into('<II', patched, header + 16, size + len(code), size + len(code))
    path.write_bytes(patched)
    return {'native_sha256': hashlib.sha256(patched).hexdigest(),
            'native_bytes': len(patched), 'entry': 'patched; runtime acceptance pending',
            'sp_and_dummy': 'shared battle-lab.lua; runtime acceptance pending'}
