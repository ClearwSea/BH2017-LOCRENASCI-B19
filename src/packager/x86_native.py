"""Rebuild the bounded x86 Bridge profile from the original client library."""
import base64
import hashlib
import json
from pathlib import Path
import zlib


def apply_bytes(source):
    spec = json.loads((Path(__file__).resolve().parents[1] / 'rules/native-x86-bridge.json').read_bytes())
    if len(source) != spec['input_bytes'] or hashlib.sha256(source).hexdigest() != spec['input_sha256']:
        raise ValueError('Unsupported original x86 native input')
    result = bytearray(source)
    end = 0
    for edit in spec['changes']:
        offset = edit['offset']
        before, after = bytes.fromhex(edit['before']), bytes.fromhex(edit['after'])
        if offset < end or len(before) != len(after) or source[offset:offset + len(before)] != before:
            raise ValueError('Overlapping or mismatched x86 native instruction preimage')
        result[offset:offset + len(after)] = after
        end = offset + len(before)
    result.extend(zlib.decompress(base64.b64decode(spec['append_zlib_base64'], validate=True)))
    if len(result) != spec['output_bytes'] or hashlib.sha256(result).hexdigest() != spec['output_sha256']:
        raise ValueError('x86 native output does not match its pinned profile')
    return bytes(result)
