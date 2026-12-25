"""Unit tests for Armada Matrix Exploration (矩阵探索 / server19_armada_rogue.py)."""
from __future__ import annotations

import unittest

import server19_armada as armada
import server19_armada_rogue as rogue
import server19_protocol as proto


def _make_account():
    acc = {
        "uid": 10001,
        "main": {"nickname": "测试舰长", "level": 80, "scoin": 10000, "hcoin": 500, "friends_point": 0},
        "avatar_list": [
            {"avatar_id": 101, "level": 80, "star": 3},
            {"avatar_id": 201, "level": 75, "star": 2},
        ],
        "material_list": [],
        "weapon_list": [],
        "stigmata_list": [],
        "friend_list": [],
    }
    rsp, _ = armada._handle("CreateArmadaReq", acc, {"name": "RogueTest"}, now=1700000000)
    assert rsp[1]["retcode"] == 0
    return acc


class TestArmadaRogue(unittest.TestCase):
    def test_not_in_armada_rejected(self):
        acc = {"uid": 1, "main": {"level": 50}, "avatar_list": [{"avatar_id": 101}]}
        for req in rogue.ROGUE_REQUESTS:
            rsp, _ = armada._handle(req, acc, {}, now=1700000000)
            self.assertEqual(rsp[1]["retcode"], 1, req)

    def test_full_rogue_lifecycle_and_proto(self):
        t0 = 1700000000
        acc = _make_account()

        # Init hard level 2 rejected while locked
        rsp, _ = armada._handle("InitRogueStageReq", acc, {"hard_level": 2, "avatar_id_list": [101]}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Init hard level 1
        rsp, _ = armada._handle("InitRogueStageReq", acc, {"hard_level": 1, "avatar_id_list": [101, 201]}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 0)

        # Reorder team positions
        rsp, _ = armada._handle("UpdateRogueStageAvatarPositionReq", acc, {"avatar_id_list": [201, 101]}, now=t0)
        self.assertEqual(rsp[1]["retcode"], 0)
        rsp, _ = armada._handle("GetRogueStageDataReq", acc, {}, now=t0)
        self.assertEqual([a["avatar_id"] for a in rsp[1]["avatar_list"]], [201, 101])
        self.assertEqual([a["position"] for a in rsp[1]["avatar_list"]], [1, 2])

        # Clear floors 1..10 -> unlocks hard level 2 & grants discovery + materials
        for floor in range(1, 11):
            rsp, _ = armada._handle("RogueStageBeginReq", acc, {"avatar_id_list": [201, 101]}, now=t0 + floor * 10)
            self.assertEqual(rsp[1]["retcode"], 0)
            self.assertEqual(rsp[1]["progress"], floor)
            rsp, _ = armada._handle("RogueStageEndReq", acc, {
                "end_status": 1,
                "energy": floor * 10,
                "avatar_list": [{"avatar_id": 201, "hp_percent": 90, "sp_percent": 50}],
            }, now=t0 + floor * 10 + 5)
            self.assertEqual(rsp[1]["retcode"], 0)
            self.assertTrue(rsp[1]["drop_item_list"])

        rsp, _ = armada._handle("GetRogueStageDataReq", acc, {}, now=t0 + 200)
        self.assertEqual(rsp[1]["progress"], 11)
        self.assertEqual(rsp[1]["max_next_hard_level"], 2)

        rsp, _ = armada._handle("GetArmadaDiscoveryReq", acc, {}, now=t0 + 200)
        self.assertGreaterEqual(rsp[1]["self_week_discovery"], 100)
        self.assertGreaterEqual(rsp[1]["armada_week_discovery"], 100)

        # Reset cooldown enforced
        rsp, _ = armada._handle("ResetRogueStageReq", acc, {}, now=t0 + 201)
        self.assertEqual(rsp[1]["retcode"], 0)
        rsp, _ = armada._handle("ResetRogueStageReq", acc, {}, now=t0 + 210)
        self.assertEqual(rsp[1]["retcode"], 1)

        # Strict protobuf encoding check across all Rogue + Armada packets
        for cmd, vals in (
            armada._armada_data_packet(acc, now=t0 + 300),
            armada._handle("GetArmadaDiscoveryReq", acc, {}, now=t0 + 300)[0],
            armada._handle("GetRogueStageDataReq", acc, {}, now=t0 + 300)[0],
        ):
            proto.encode_message(cmd, vals)


if __name__ == "__main__":
    unittest.main()
