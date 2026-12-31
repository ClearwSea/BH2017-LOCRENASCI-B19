"""Projection guards. BH3_PACKAGED_BAKED_DIR points at a generated _baked directory."""
from pathlib import Path
import hashlib
import os
import json
import zipfile
import struct
import tempfile
import unittest

from packager import activity_abilities as activity
from packager.core import BuildError


def records(data, strings):
    _, _, n = struct.unpack_from('<III', data)
    pos = 12 + n * 8
    variants, = struct.unpack_from('<I', data, pos)
    refs = {off: (strings[i], None) for i, off in struct.iter_unpack('<II', data[12:pos])}
    pos += 4
    end = pos + variants * 12
    refs.update({off: (strings[i], strings[j])
                 for i, j, off in struct.iter_unpack('<III', data[pos:end])})
    size, = struct.unpack_from('<I', data, end)
    payload = data[end + 4:]
    if len(refs) != n + variants or len(payload) != size or min(refs) != 0:
        raise ValueError('Invalid packed ability offsets')
    bounds = sorted(refs) + [size]
    return {refs[i]: payload[i:j] for i, j in zip(bounds, bounds[1:])}


class ActivityAbilityTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get('BH3_PACKAGED_BAKED_DIR') and os.environ.get('BH3_PACKAGED_NATIVE_LIBRARY'),
                         'requires signed build resources and native library')
    def test_ability_capabilities_require_reviewed_table(self):
        from packager.runtime_data import resource_capabilities

        root = Path(os.environ['BH3_PACKAGED_BAKED_DIR'])
        native = Path(os.environ['BH3_PACKAGED_NATIVE_LIBRARY'])
        abilities = (root / 'bakedabilitydata').read_bytes()
        strings = (root / 'stringmap.txt').read_bytes()
        self.assertEqual(hashlib.sha256(abilities).hexdigest(), activity.PROJECTED_SHA256)
        expected = ['avatar_combo_resist_v1', 'avatar_ordinary_shield_predicate_v1']
        # Recompute valid manifest digests even for the negative case.
        for table, caps in [(abilities, expected), (abilities[:-1] + bytes([abilities[-1] ^ 1]), [])]:
            with self.subTest(reviewed=bool(caps)), tempfile.TemporaryDirectory() as tmp:
                manifest = Path(tmp) / 'client-resources.json'
                entries = []
                with zipfile.ZipFile(manifest.with_suffix('.zip'), 'w') as archive:
                    for name, raw in [('stringmap.txt', strings), ('bakedabilitydata', table)]:
                        path = 'private/data/bh3-server19-baked/_baked/' + name
                        archive.writestr(path, raw)
                        entries.append(dict(path=path, size=len(raw), pack='main',
                                            sha256=hashlib.sha256(raw).hexdigest()))
                manifest.write_text(json.dumps(dict(entries=entries)), encoding='utf8')
                self.assertEqual(resource_capabilities(native, manifest), caps)

    def test_roots_and_non_overlapping_edits(self):
        self.assertEqual(len(activity.EDITS), 19)
        self.assertTrue({f'Level_BossRush_Buff_{i}' for i in range(1000, 1014)} <= activity.EDITS.keys())
        for name, (before, after, operations) in activity.EDITS.items():
            with self.subTest(name=name):
                self.assertNotEqual(before, after)
                end = 0
                for left, right, replacement in operations:
                    self.assertGreaterEqual(left, end)
                    self.assertLess(left, right)
                    self.assertIsInstance(replacement, bytes)
                    end = right

    def test_unexpected_string_index_never_edits_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'stringmap.txt').write_bytes(b'unrelated')
            target = root / 'bakedabilitydata'
            target.write_bytes(b'original')
            with self.assertRaises(BuildError):
                activity.apply(root)
            self.assertEqual(target.read_bytes(), b'original')

    @unittest.skipUnless(os.environ.get('BH3_PACKAGED_BAKED_DIR'), 'requires generated client resources')
    def test_all_projected_records_and_cross_reference(self):
        root = Path(os.environ['BH3_PACKAGED_BAKED_DIR'])
        strings = (root / 'stringmap.txt').read_text(encoding='utf8').split(chr(31))
        actual = records((root / 'bakedabilitydata').read_bytes(), strings)
        for name, (_, expected, _) in activity.EDITS.items():
            self.assertEqual(hashlib.sha256(actual[name, None]).hexdigest(), expected, name)
        cast = actual['BOSS_080_CrossJudas_PropAbility', None]
        self.assertEqual(cast[44], 0xcd)
        lookup = struct.unpack_from('>H', cast, 45)[0]
        self.assertEqual(strings[lookup], 'Theresa_Weapon_Skill_SpiritLance_Fire')
        with self.assertRaises(BuildError):
            activity.adapt_ability_data((root / 'bakedabilitydata').read_bytes(),
                                        (root / 'stringmap.txt').read_bytes(), activity.EDITS)
