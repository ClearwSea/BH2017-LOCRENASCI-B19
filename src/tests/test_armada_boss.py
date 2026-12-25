"""Unit tests for Armada Boss (Boss入侵 / server19_armada_boss.py)."""
from __future__ import annotations

import unittest

import server19_armada as armada
import server19_armada_boss as boss


def _make_account(uid=10001, level=80, popl=2000, fund=5000):
    acc = {
        "uid": uid,
        "main": {"nickname": "测试舰长", "level": level, "scoin": 10000, "hcoin": 500, "friends_point": 0},
        "avatar_list": [{"avatar_id": 101, "level": level, "star": 3}],
        "material_list": [],
        "weapon_list": [],
        "stigmata_list": [],
        "friend_list": [],
    }
    rsp, _ = armada._handle("CreateArmadaReq", acc, {"name": "BossTest"}, now=1700000000)
    assert rsp[1]["retcode"] == 0, rsp
    acc["armada_data"]["armada"]["brief"]["popl"] = popl
    acc["armada_data"]["armada"]["brief"]["fund"] = fund
    return acc


class TestArmadaBoss(unittest.TestCase):
    def test_not_in_armada_rejected(self):
        acc = {"uid": 1, "main": {"level": 50}, "avatar_list": [{"avatar_id": 101}]}
        for req in ("GetArmadaStageReq", "OpenArmadaStageReq", "ArmadaStageBeginReq",
                    "ArmadaStageEndReq", "GetArmadaStageRewardReq", "TakeArmadaStageRewardReq",
                    "ArmadaBossGetMpStatusReq"):
            rsp, _ = armada._handle(req, acc, {}, now=1700000000)
            self.assertEqual(rsp[1]["retcode"], 1, req)

    def test_open_fight_kill_and_reward_lifecycle(self):
        t0 = 1700000000
        acc = _make_account(popl=1000, fund=1000)

        # Cannot open locked tier 2 yet
        rsp, _ = armada._handle("OpenArmadaStageReq", acc, {"hard_level": 2}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Open tier 1 (costs SummonPop=200)
        rsp, dirty = armada._handle("OpenArmadaStageReq", acc, {"hard_level": 1}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 0)
        self.assertTrue(dirty)
        self.assertEqual(acc["armada_data"]["armada"]["brief"]["popl"], 800)

        rsp, _ = armada._handle("GetArmadaStageReq", acc, {}, now=t0)
        st = rsp[1]
        self.assertIn(st["boss_id"], {100, 101, 102, 103, 104, 105})
        total_hp = st["boss_total_hp"]
        self.assertGreater(total_hp, 0)
        self.assertEqual(st["boss_left_hp"], total_hp)
        self.assertEqual(st["left_fight_times"], 3)

        # Cannot take reward at 0% damage
        rsp, _ = armada._handle("TakeArmadaStageRewardReq", acc, {}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Bad avatar rejected
        rsp, _ = armada._handle("ArmadaStageBeginReq", acc, {"avatar_id_list": [999]}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Fight 1: deal 35% damage (unlocks stage 1 milestone)
        rsp, _ = armada._handle("ArmadaStageBeginReq", acc, {"avatar_id_list": [101]}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 0)
        dmg1 = (total_hp * 35) // 100
        rsp, _ = armada._handle("ArmadaStageEndReq", acc, {"boss_damage": dmg1, "end_status": 1}, now=t0 + 10)
        self.assertEqual(rsp[1]["retcode"], 0)
        self.assertGreater(rsp[1]["add_scoin"], 0)

        # Cooldown enforced
        rsp, _ = armada._handle("ArmadaStageBeginReq", acc, {"avatar_id_list": [101]}, now=t0 + 15)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Fight 2 after cooldown: finish boss
        t2 = t0 + 10 + boss.FIGHT_COOLDOWN_SECONDS + 1
        rsp, _ = armada._handle("ArmadaStageBeginReq", acc, {"avatar_id_list": [101]}, now=t2)
        self.assertEqual(rsp[1]["retcode"], 0)
        rsp, _ = armada._handle("ArmadaStageEndReq", acc, {"boss_damage": total_hp, "end_status": 1}, now=t2 + 5)
        self.assertEqual(rsp[1]["retcode"], 0)

        # Check killed state, next tier unlocked, kill reward granted
        rsp, _ = armada._handle("GetArmadaStageReq", acc, {}, now=t2 + 6)
        st2 = rsp[1]
        self.assertEqual(st2["boss_left_hp"], 0)
        self.assertEqual(st2["max_hard_level"], 2)
        self.assertEqual((st2["hp_1_percent"], st2["hp_2_percent"], st2["hp_3_percent"]), (100, 100, 100))
        self.assertEqual(st2["left_fight_times"], 1)
        m9101_before = next((r["num"] for r in acc["material_list"] if r["id"] == 9101), 0)
        self.assertGreaterEqual(m9101_before, 1)

        # Claim milestone rewards: filters dead 3110, routes 80001 to Armada fund, blocks double claim
        fund_before = acc["armada_data"]["armada"]["brief"]["fund"]
        rsp, _ = armada._handle("TakeArmadaStageRewardReq", acc, {}, now=t2 + 7)
        self.assertEqual(rsp[1]["retcode"], 0)
        self.assertEqual(rsp[1]["reward_id_list"], [931001, 932001, 933001])
        for rp in rsp[1]["reward_list"]:
            for it in rp.get("item_list", []):
                self.assertNotEqual(it["id"], 3110)
        self.assertGreater(acc["armada_data"]["armada"]["brief"]["fund"], fund_before)

        # Double claim blocked
        rsp, _ = armada._handle("TakeArmadaStageRewardReq", acc, {}, now=t2 + 8)
        self.assertEqual(rsp[1]["retcode"], 1)

        # MP status query works cleanly offline
        rsp, _ = armada._handle("ArmadaBossGetMpStatusReq", acc, {"uid_list": [10001, 99999]}, now=t2 + 8)
        self.assertEqual(rsp[1]["retcode"], 0)
        by_uid = {r["uid"]: r["error_status"] for r in rsp[1]["member_status_list"]}
        self.assertEqual(by_uid[10001], 0)
        self.assertEqual(by_uid[99999], 1)

        # Next day resets left_fight_times to 3
        rsp, _ = armada._handle("GetArmadaStageReq", acc, {}, now=t2 + 86400)
        self.assertEqual(rsp[1]["left_fight_times"], 3)

        # Strict protobuf encoding check across all Armada + Boss packets
        import server19_protocol as proto
        for cmd, vals in (
            armada._armada_data_packet(acc, now=t2 + 86400),
            armada._handle("GetArmadaStageReq", acc, {}, now=t2 + 86400)[0],
            armada._handle("GetArmadaStageRewardReq", acc, {}, now=t2 + 86400)[0],
            armada._handle("ArmadaBossGetMpStatusReq", acc, {"uid_list": [10001]}, now=t2 + 86400)[0],
        ):
            proto.encode_message(cmd, vals)


if __name__ == "__main__":
    unittest.main()
