"""Preserve the B19 eight-slot dialog queue and original canvas lifecycle."""
from pathlib import Path
import struct
import subprocess
import tempfile

from .core import BuildError
from .x86_story import _story_object

SHOW = 0xc91c68
RETURN = 0xcc744d


def apply(data, zig):
    if (not data.startswith(bytes.fromhex('5589e5535756'), SHOW) or
            not data.startswith(bytes.fromhex('8d65f45e5f5b5dc3'), RETURN)):
        raise BuildError('Unexpected original dialog or canvas method')
    table, = struct.unpack_from('<I', data, 28)
    stride, count = struct.unpack_from('<HH', data, 42)
    headers = [struct.unpack_from('<8I', data, table + stride*i) for i in range(count)]
    kind, off, va, _, size, mem, flags, _ = headers[-1]
    if (kind, flags) != (1, 5) or size != mem or off+size != len(data):
        raise BuildError('Unexpected x86 dialog segment')
    rw, = [i for i, h in enumerate(headers) if h[:3] == (1, 0x3373000, 0x3373000) and h[6] == 6]
    start = headers[rw][2] + headers[rw][5]
    if start != 0x365198c or start+128 > min(h[2] for h in headers if h[0] == 1 and h[2] >= start):
        raise BuildError('Unexpected B19 dialog queue layout')
    base = va+size
    with tempfile.TemporaryDirectory() as scratch:
        obj = Path(scratch) / 'dialog.o'
        subprocess.run([str(zig), 'cc', '-target', 'x86-freestanding-none',
                        '-DDIALOG_VA='+str(base), '-DDIALOG_QUEUE='+str(start),
                        '-c', str(Path(__file__).with_suffix('.S')), '-o', str(obj)], check=True)
        code, labels = _story_object(obj.read_bytes())
    out = bytearray(data)
    for site, name, length in ((SHOW, 'dialog_start', 6), (RETURN, 'replay', 8)):
        out[site:site+length] = struct.pack('<Bi', 0xe9, base+labels[name]-site-5) + b'\x90'*(length-5)
    struct.pack_into('<I', out, table+rw*stride+20, headers[rw][5]+128)
    struct.pack_into('<II', out, table+(count-1)*stride+16, size+len(code), size+len(code))
    out.extend(code)
    return bytes(out)
