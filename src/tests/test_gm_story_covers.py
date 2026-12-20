import base64
from io import BytesIO
from pathlib import Path
import unittest
from unittest.mock import patch

from PIL import Image

from packager.core import BuildError, read_json
from packager.extra_modes import story_covers


ASSETS = Path(__file__).resolve().parents[1] / 'android-server-probe/app/src/main/assets'


class StoryCoverTests(unittest.TestCase):
    def test_all_chapters_and_shared_cycles(self):
        covers = story_covers(ASSETS)
        index = covers['index']
        main = {str(r['id']) for r in read_json(ASSETS / 'story-data.json')['chapters']}
        self.assertEqual(set(index['story']), main)
        for key in main:
            self.assertTrue(index['story'][key].endswith(f'picmainstory{key}.png'))
        for key, sprite in [('1', 1), ('2', 2), ('4', 4), ('7', 8)]:
            self.assertTrue(index['extra'][key].endswith(f'picextrastory{sprite}.png'))
        for key, sprite in [('1', 3), ('2', 3), ('3', 3), ('4', 7)]:
            self.assertTrue(index['sakura'][key].endswith(f'picextrastory{sprite}.png'))
        unique = {path for group in index.values() for path in group.values()}
        self.assertEqual(len(unique), 12)
        self.assertEqual(set(covers['previews']), unique)
        for uri in covers['previews'].values():
            head, raw = uri.split(',', 1)
            self.assertEqual(head, 'data:image/jpeg;base64')
            with Image.open(BytesIO(base64.b64decode(raw, validate=True))) as preview:
                preview.load()
                self.assertEqual(preview.size, (216, 304))

    def check_rejected(self, modify):
        data = read_json(ASSETS / 'prototype-data.json')
        modify(data)
        with patch('packager.extra_modes.read_json', return_value=data), self.assertRaises(BuildError):
            story_covers(ASSETS)

    def test_no_silent_missing_poster(self):
        self.check_rejected(lambda data: data['chapterCovers'].update({'4': 'prototype-assets/missing.png'}))

    def test_duplicate_extra_id(self):
        self.check_rejected(lambda data: data['extra'].append(data['extra'][0]))

    def test_missing_cycle(self):
        self.check_rejected(lambda data: data['sakuraEntryCovers'].pop('2'))


if __name__ == '__main__':
    unittest.main()
