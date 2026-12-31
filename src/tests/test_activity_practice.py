"""Guard the time metric used by the native stage page."""
import json
import unittest

from packager.social_armada_overlay import _patch_stagedata_main


class ActivityTemplate(unittest.TestCase):
    def test_time_record_only_for_rush(self):
        source = [{"levelId": 45001, "RecordLevelType": 4}]
        encoded = _patch_stagedata_main(json.dumps(source).encode())
        rows = json.loads(encoded)
        self.assertEqual(rows[0], source[0])
        self.assertEqual([(r["levelId"], r["RecordLevelType"]) for r in rows[1:]],
                         [(150001, 2), (150002, 2), (150003, 2)])
        self.assertEqual(_patch_stagedata_main(encoded), encoded)
