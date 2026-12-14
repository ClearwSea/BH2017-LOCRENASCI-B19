"""Use the cached native item object for x86 itempedia icons."""
import hashlib
import struct
from . import x86_ui_reward as reward

INPUT_SHA256 = reward.OUTPUT_SHA256
OUTPUT_SHA256 = 'a0d593c4a578d1e92fc407f4138de2df8504b38ef5d07c0d40932b1b1fea98c3'
SITE = 0xb60761
BEFORE = bytes.fromhex('5589e5535756')
START = 0xbd0
DUMMY = 0xb60fb2


def apply(data):
    if hashlib.sha256(data).hexdigest() != INPUT_SHA256:
        raise ValueError('Unsupported x86 gallery input')
    phoff, = struct.unpack_from('<I', data, 28)
    segment = phoff + 7 * 32
    if struct.unpack_from('<8I', data, segment) != (1, reward.FILE_OFFSET, reward.VA, reward.VA, 0xbcb, 0xbcb, 5, 0x1000):
        raise ValueError('x86 gallery executable segment differs')
    if data[SITE:SITE + len(BEFORE)] != BEFORE:
        raise ValueError('x86 gallery function preimage differs')
    target = reward.VA + START
    # Preserve x86 callee-saved registers and 16-byte call alignment.
    code = bytearray.fromhex('5589e553575683e4f083ec10')
    code += bytes.fromhex('8b4508890424c744240400000000')
    code += reward._branch(b'\xe8', target + len(code), DUMMY)
    code += bytes.fromhex('85c0')
    empty_branch = len(code); code += bytes(6)
    # Object -> class -> vtable, slot 0x38 and its MethodInfo at 0x3c.
    code += bytes.fromhex('89c68b008b40488b58388b783c85db')
    valid_branch = len(code); code += bytes(6)
    # Missing icon getter: return the same null as an absent item. EBX
    # contains the empty virtual slot here and cannot index the runtime GOT.
    missing = len(code)
    code += bytes.fromhex('31c0eb0090909090')
    valid = len(code)
    code += bytes.fromhex('897c2404893424ffd3')
    end = len(code)
    code[missing + 3] = end - missing - 4
    code += bytes.fromhex('8d65f45e5f5b5dc3')
    code[empty_branch:empty_branch + 6] = reward._branch(b'\x0f\x84', target + empty_branch, target + end)
    code[valid_branch:valid_branch + 6] = reward._branch(b'\x0f\x85', target + valid_branch, target + valid)
    if START + len(code) > 0x1000 or any(data[reward.FILE_OFFSET + START:reward.FILE_OFFSET + START + len(code)]):
        raise ValueError('x86 gallery executable slot differs')
    result = bytearray(data)
    result[reward.FILE_OFFSET + START:reward.FILE_OFFSET + START + len(code)] = code
    result[SITE:SITE + len(BEFORE)] = reward._branch(b'\xe9', SITE, target) + b'\x90'
    struct.pack_into('<II', result, segment + 16, START + len(code), START + len(code))
    if hashlib.sha256(result).hexdigest() != OUTPUT_SHA256:
        raise ValueError('x86 gallery output differs')
    return bytes(result)
