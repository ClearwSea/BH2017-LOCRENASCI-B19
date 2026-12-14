import tempfile
import unittest
from pathlib import Path
from packager import endless_rewards as rewards
from packager.core import BuildError, read_json, write_json


class EndlessOverlayTests(unittest.TestCase):
    def test_preview_first_clear_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            catalog = w / 'runtime/server19-run/endless-temperature-mapping-20261027/hp-only-delivery/catalog.json'
            table = w / 'resources/private/data/bh3-server19-metadata/_exceloutputasset/endlessdrop'
            ids = [70016, 70001, 70002, 70003, 70008, 70013, 70014, 70015]
            write_json(catalog, dict(floors=33, item_ids=ids[:3] + [70017] + ids[3:]))
            write_json(table, [dict(group=g, level=f, dropList=[], firstDropList=[],
                                    dropDisplayList=[], firstDropDisplayList=[])
                               for g in range(1, 8) for f in range(1, 34)])
            self.assertEqual(rewards.preview(w), 231)
            for row in read_json(table):
                self.assertEqual(row['firstDropDisplayList'], [ids[(row['level'] - 1) % 8]])
                self.assertFalse(row['dropDisplayList'] or row['dropList'] or row['firstDropList'])
            with self.assertRaises(BuildError):
                rewards.preview(w)

    def test_final_config_rejects_unexpected_preimage(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Path(tmp)
            p = w / 'runtime/server19.py'
            p.parent.mkdir()
            p.write_bytes(b'import server19_endless\nconfig={"endless_max_progress": 0,}\n')
            rewards.enable_continue(w)
            self.assertIn('server19_endless.max_progress()', p.read_text())
            with self.assertRaises(BuildError):
                rewards.enable_continue(w)
