"""Sakura emergency quests must preview the same item grant that can be claimed."""
import json
from pathlib import Path
import tempfile
import unittest

from packager import sakura_quest_preview as preview
from packager.core import BuildError


class SakuraPreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.catalog = self.work / preview.CATALOG
        self.meta = self.work / 'resources' / preview.JSON_TABLES / 'openworldquestdata'
        self.table = self.work / 'resources' / preview.TSV_TABLES / 'openworldquestdata'
        for target in (self.catalog, self.meta, self.table):
            target.parent.mkdir(parents=True)
        urgent = dict(questId=3002, questType=3, questArea=101, rewardId=502101)
        other = dict(urgent, questId=1711, questType=1)
        catalog = dict(levels=[dict(keyQuestID=0, keyQuestReward=0),
                               dict(keyQuestID=3002, keyQuestReward=961011)],
                       key_quests=[urgent], rewards={'961011': {'hcoin': 60}})
        self.catalog.write_bytes(json.dumps(catalog).encode())
        self.meta.write_bytes(json.dumps([urgent, other], separators=(',', ':')).encode() + b'\r\n')
        self.table.write_bytes(b'questId\tquestType\tquestArea\trewardId\textra\n'
                               b'1711\t1\t101\t502101\tshared\n3002\t3\t101\t502101\t\n')
        self.meta.with_name('rewarddata').write_bytes(b'[{"RewardID":961011}]')
        self.table.with_name('rewarddata').write_bytes(b'RewardID\tname\n961011\ttest\n')

    def test_shared_reference_reward_and_claim_catalog_are_preserved(self):
        old = {p: p.read_bytes() for p in self.work.rglob('*') if p.is_file()}
        for _ in range(2):
            self.assertEqual(preview.apply(self.work), {'emergency_quests': 1})
            for path, data in old.items():
                if path == self.meta:
                    data = data.replace(b'502101', b'961011', 1)
                if path == self.table:
                    data = data.replace(b'\t502101\t\n', b'\t961011\t\n')
                self.assertEqual(path.read_bytes(), data)

    def test_invalid_table_leaves_both_encodings_alone(self):
        original = self.table.read_bytes()
        for data in (original.replace(b'502101', b'502102'), original.split(b'3002')[0],
                     original + original.splitlines(keepends=True)[-1],
                     original.replace(b'3002\t3', b'3002\t1')):
            with self.subTest(data=data):
                self.table.write_bytes(data)
                before = self.meta.read_bytes()
                with self.assertRaises(BuildError):
                    preview.apply(self.work)
                self.assertEqual(before, self.meta.read_bytes())
                self.assertEqual(data, self.table.read_bytes())

    def test_missing_client_grant_and_ambiguous_key_are_rejected(self):
        self.meta.with_name('rewarddata').write_bytes(b'[]')
        with self.assertRaises(BuildError):
            preview.apply(self.work)
        data = json.loads(self.catalog.read_bytes())
        data['levels'].append(data['levels'][-1])
        with self.assertRaises(BuildError):
            preview.reward_links(data)
