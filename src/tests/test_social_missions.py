import sys
import unittest
from pathlib import Path

SRC = Path(r"G:\Temp-Plat\b7\19src\app\src")
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import server19_protocol as proto
import server19_social_missions as sm


def _base_account(in_armada=True):
    return {
        "uid": 10001,
        "main": {"level": 40, "scoin": 1000, "hcoin": 100, "stamina": 100, "skill_point": 10, "friends_point": 0},
        "material_list": [],
        "weapon_list": [],
        "stigmata_list": [],
        "avatar_list": [],
        "armada_data": {"status": 4 if in_armada else 1},
    }


class SocialMissionsTest(unittest.TestCase):
    def test_excludes_extrastory_and_mentor_blockers(self):
        acc = _base_account(in_armada=True)
        rows = sm.mission_rows(acc)
        ids = {r["mission_id"] for r in rows}
        self.assertEqual(ids, {75001, 75002, 75003, 75004, 75005, 70002, 13012})
        for bad in (75364, 75365, 13028, 13029, 13031):
            self.assertNotIn(bad, ids)
        proto.encode_message("GetMissionDataRsp", {"retcode": 0, "is_all": True, "mission_list": rows})

    def test_not_in_armada_hides_armada_missions(self):
        acc = _base_account(in_armada=False)
        ids = {r["mission_id"] for r in sm.mission_rows(acc)}
        self.assertEqual(ids, {70002, 13012})
        self.assertEqual(sm.claim(acc, 75001)["retcode"], 3)

    def test_full_linkage_and_idempotent_claims(self):
        acc = _base_account(in_armada=True)
        # 75001 login claim -> +60 hcoin & +1 to 75005
        r = sm.claim(acc, 75001)
        self.assertEqual(r["retcode"], 0)
        self.assertEqual(acc["main"]["hcoin"], 160)
        self.assertEqual(sm.claim(acc, 75001)["retcode"], 3)

        # 3 consign orders -> 75002 finish
        for _ in range(3):
            sm.note_event(acc, "consign_finish")
        # 1 rogue floor -> 75003 finish
        sm.note_event(acc, "rogue_floor_win")
        # 1 sakura/xuanyuan boss -> 75004 finish
        sm.note_event(acc, "armada_boss_sakura_xuanyuan_win")
        # 1 assist win -> 13012 finish, 70002 = 1/50
        sm.note_event(acc, "stage_win_assist")

        rows = {r["mission_id"]: r for r in sm.mission_rows(acc)}
        self.assertEqual(rows[75002]["status"], sm.MISSION_FINISH)
        self.assertEqual(rows[75003]["status"], sm.MISSION_FINISH)
        self.assertEqual(rows[75004]["status"], sm.MISSION_FINISH)
        self.assertEqual(rows[13012]["status"], sm.MISSION_FINISH)
        self.assertEqual(rows[70002]["status"], sm.MISSION_DOING)
        self.assertEqual(rows[70002]["progress"], 1)

        # Claim 75002, 75003, 75004, 13012
        for mid in (75002, 75003, 75004, 13012):
            res = sm.claim(acc, mid)
            self.assertEqual(res["retcode"], 0)
            proto.encode_message("GetMissionRewardRsp", res)
            self.assertEqual(sm.claim(acc, mid)["retcode"], 3)

        self.assertEqual(acc["main"]["scoin"], 2000)
        self.assertEqual(acc["main"]["friends_point"], 25)
        mats = {m["id"]: m["num"] for m in acc["material_list"]}
        self.assertEqual(mats.get(9101), 45)

        # Advance 75005 to 18 and claim
        for _ in range(10):
            sm.note_event(acc, "armada_boss_win")
        self.assertEqual(sm.claim(acc, 75005)["retcode"], 0)
        mats = {m["id"]: m["num"] for m in acc["material_list"]}
        self.assertEqual(mats.get(9101), 75)

        # Advance 70002 to 50 and claim
        sm.note_event(acc, "stage_win_assist", count=49)
        self.assertEqual(sm.claim(acc, 70002)["retcode"], 0)
        self.assertEqual(acc["main"]["scoin"], 17000)


if __name__ == "__main__":
    unittest.main()
