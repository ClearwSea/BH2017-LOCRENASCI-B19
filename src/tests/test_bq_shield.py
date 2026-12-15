"""Run with BH3_BAKED_DIR pointing to the pre-pack B19 baked directory."""
import os
import struct
import unittest
from pathlib import Path

from packager import bq_shield
from packager.core import BuildError


def records(data):
    n = struct.unpack_from('<I', data, 8)[0]
    i = 12 + 8 * n
    refs = [(off, (k, None)) for k, off in struct.iter_unpack('<II', data[12:i])]
    j = i + 4 + 12 * struct.unpack_from('<I', data, i)[0]
    refs.extend((off, (k, v)) for k, v, off in struct.iter_unpack('<III', data[i+4:j]))
    payload = data[j+4:]
    assert len(payload) == struct.unpack_from('<I', data, j)[0]
    refs.sort()
    return [(name, payload[off:end]) for (off, name), (end, _) in
            zip(refs, refs[1:] + [(len(payload), None)])]


@unittest.skipUnless(os.environ.get('BH3_BAKED_DIR'), 'requires baked resources')
class ShieldProjection(unittest.TestCase):
    def setUp(self):
        base = Path(os.environ['BH3_BAKED_DIR'])
        self.data = (base / 'bakedabilitydata').read_bytes()
        self.names = (base / 'stringmap.txt').read_bytes()

    def test_only_dress_action_changes(self):
        before = records(self.data)
        projected = bq_shield.project(self.data, self.names)
        self.assertEqual(len(projected), len(self.data))
        after = records(projected)
        changed = [(k, old, new) for (k, old), (j, new) in zip(before, after, strict=True)
                   if (k, old) != (j, new)]
        self.assertEqual(len(changed), 1)
        name, old, new = changed[0]
        self.assertEqual(name, (6644, None))
        trigger = bytes.fromhex('91920d95cd24b505c091922692c091ca47435f00c0')
        self.assertEqual(old.count(trigger), 1)
        source = struct.pack('>f', 50015)
        target = struct.pack('>f', 65535)
        self.assertEqual(trigger[16:20], source)
        self.assertEqual(new, old.replace(trigger, trigger.replace(source, target)))
        self.assertEqual(projected, self.data.replace(old, new))
        self.assertEqual(new[197:], old[197:])

    def test_rpc_entry_decoder_position(self):
        # The failing SOV36 client reported an offset in the payload, not
        # the file. The action at +177 must retain its nested array at +178.
        projected = bq_shield.project(self.data, self.names)
        original = records(self.data)
        offset = 0
        for name, record in original:
            if name == (6644, None):
                break
            offset += len(record)
        self.assertEqual(offset + 178, 0x23c0b)
        header = len(self.data) - sum(len(record) for _, record in original)
        pos = header + offset + 178
        self.assertEqual(projected[pos-1:pos+3], bytes.fromhex('91920d95'))
        self.assertEqual(projected[pos+20], 4)
        self.assertEqual(struct.unpack_from('>f', projected, pos+15)[0], 65535)

    def test_unknown_inputs_rejected(self):
        with self.assertRaises(BuildError):
            bq_shield.project(self.data, self.names.replace(b'EffectOverrideBlueModifier', b'unknown'))
        modified = bq_shield.project(self.data, self.names)
        with self.assertRaises(BuildError):
            bq_shield.project(modified, self.names)
