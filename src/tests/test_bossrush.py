"""Unit tests for server19_bossrush.py."""
from __future__ import annotations

import unittest

import server19_bossrush as br
import server19_protocol as proto


class TestBossRush(unittest.TestCase):
    def test_choose_and_query_buffs(self):
        acc = {"uid": 10001}

        # Unknown activity rejected
        rsp, _ = br._handle("GetBossRushActivityReq", acc, {"activity_id": 99999})
        self.assertEqual(rsp[1]["retcode"], 1)

        # Valid activity 25001 populates default valid buff per pool (prevents native index crash)
        rsp, _ = br._handle("GetBossRushActivityReq", acc, {"activity_id": 25001})
        self.assertEqual(rsp[1]["retcode"], 0)
        self.assertEqual(len(rsp[1]["buff_list"]), 3)
        self.assertEqual(rsp[1]["buff_list"][0]["pool_id"], 101)
        proto.encode_message(rsp[0], rsp[1])

        # Wrong pool for activity 25001 rejected
        rsp, _ = br._handle("ChooseBossRushBuffReq", acc, {"activity_id": 25001, "pool_id": 109, "buff_id": 3009})
        self.assertEqual(rsp[1]["retcode"], 1)

        # Wrong buff for pool 101 rejected
        rsp, _ = br._handle("ChooseBossRushBuffReq", acc, {"activity_id": 25001, "pool_id": 101, "buff_id": 3005})
        self.assertEqual(rsp[1]["retcode"], 1)

        # Valid choice persists & encodes cleanly
        rsp, dirty = br._handle("ChooseBossRushBuffReq", acc, {"activity_id": 25001, "pool_id": 101, "buff_id": 3001})
        self.assertEqual(rsp[1]["retcode"], 0)
        self.assertTrue(dirty)

        rsp, _ = br._handle("GetBossRushActivityReq", acc, {"activity_id": 25001})
        self.assertEqual(rsp[1]["buff_list"][0], {"pool_id": 101, "buff_id": 3001})
        proto.encode_message(rsp[0], rsp[1])

    def test_activity_list_and_gm_controls(self):
        acc = {"uid": 10001, "main": {"level": 40}}
        br.configure_battle()
        self.assertEqual(len(br.stage_snapshots(acc)), 3)

        act = {"activity_list": []}
        br.update_activity_list(act, acc)
        self.assertEqual([r["activity_id"] for r in act["activity_list"]], [25001, 25002, 25003])
        proto.encode_message("GetWeekDayActivityDataRsp", {"retcode": 0, "is_whole_data": True, "activity_list": act["activity_list"]})

        # GM switch to single theme
        br.gm_command(acc, {"operation": "mode", "mode": "single", "selected": 25002})
        act2 = {"activity_list": []}
        br.update_activity_list(act2, acc)
        self.assertEqual([r["activity_id"] for r in act2["activity_list"]], [25002])

        # Record wins & reset
        br.record_win(acc, 150002)
        self.assertEqual(br.completed_today(acc, 25002), 1)
        br.gm_command(acc, {"operation": "reset"})
        self.assertEqual(br.completed_today(acc, 25002), 0)

        # GM buff pick
        desc = br.gm_command(acc, {"operation": "buff", "activity_id": 25001, "pool_id": 101, "buff_id": 3002})
        self.assertEqual(desc["items"][0]["pools"][0]["chosen"], 3002)


if __name__ == "__main__":
    unittest.main()
