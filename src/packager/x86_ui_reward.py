"""Suppress empty achievement dialogs on the audited x86 batch-six image."""
import hashlib
import struct

INPUT_SHA256 = 'd505b2b68d0faab9a9288c116aa381fef0d1f9f2ddd69a8ee78ca8f66ae9b90a'
OUTPUT_SHA256 = '2a150d0c17f9249c9b656b7a7c2d7a3caa8210ab4ff0f04a5da34f2240115059'
SITES = ((0xa1d4a4, 0xa1d4c0), (0x9e904c, 0x9e9068), (0x9e8dbf, 0x9e8ddb))
BEFORE = bytes.fromhex('89742404890424')
FILE_OFFSET, VA, START = 0x35dc000, 0x3652000, 0xb50

def _branch(op, here, target):
    return op + struct.pack('<i', target - here - len(op) - 4)

def apply(data):
    if hashlib.sha256(data).hexdigest() != INPUT_SHA256:
        raise ValueError('Unsupported x86 reward-dialog input')
    phoff, = struct.unpack_from('<I', data, 28)
    segment = phoff + 7 * 32
    if struct.unpack_from('<8I', data, segment) != (1, FILE_OFFSET, VA, VA, 0xb4a, 0xb4a, 5, 0x1000):
        raise ValueError('x86 reward-dialog executable segment differs')
    result = bytearray(data)
    cursor = START
    for site, empty in SITES:
        if data[site:site + len(BEFORE)] != BEFORE:
            raise ValueError(f'x86 reward-dialog preimage differs at {site:#x}')
        target = VA + cursor
        # ESI is the dialog, EAX the UI manager. ECX is caller-saved.
        code = bytes.fromhex('85f6')
        code += _branch(b'\x0f\x84', target + len(code), empty)
        code += bytes.fromhex('8b4e3085c9')
        code += _branch(b'\x0f\x84', target + len(code), empty)
        code += bytes.fromhex('83790c00')
        code += _branch(b'\x0f\x84', target + len(code), empty)
        code += BEFORE
        code += _branch(b'\xe9', target + len(code), site + len(BEFORE))
        if cursor + len(code) > 0x1000 or any(data[FILE_OFFSET + cursor:FILE_OFFSET + cursor + len(code)]):
            raise ValueError('x86 reward-dialog code slot differs')
        result[FILE_OFFSET + cursor:FILE_OFFSET + cursor + len(code)] = code
        result[site:site + len(BEFORE)] = _branch(b'\xe9', site, target) + b'\x90\x90'
        cursor += len(code)
    struct.pack_into('<II', result, segment + 16, cursor, cursor)
    if hashlib.sha256(result).hexdigest() != OUTPUT_SHA256:
        raise ValueError('x86 reward-dialog output differs')
    return bytes(result)
