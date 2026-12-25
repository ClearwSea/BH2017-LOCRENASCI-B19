"""Unit and edge-case tests for offline Armada phase 1 backend."""
import json
from pathlib import Path
import tempfile
import unittest

import server19_armada as armada
import server19_protocol as proto


def _make_account(uid=10001, level=50):
    return {
        "schema": 1,
        "uid": uid,
        "main": {
            "nickname": "测试团长",
            "level": level,
            "scoin": 50000,
            "hcoin": 1000,
            "stamina": 120,
            "friends_point": 0,
            "equipment_size_limit": 200,
        },
        "avatar_list": [{"avatar_id": 101, "level": level, "star": 2, "exp": 0}],
        "weapon_list": [],
        "stigmata_list": [],
        "material_list": [],
        "friend_list": [],
    }


def _enc(name, payload):
    proto.encode_message(name, payload)


class ArmadaPhase1Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "account.json"
        self.account = _make_account()
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, req, vals=None, now=1800000000):
        name, rsp = armada.response(req, self.account, vals or {}, account_path=self.path, now=now)
        _enc(name, rsp)
        return name, rsp

    def test_recommend_search_apply_cancel_and_auto_join(self):
        _, init = self._call("GetArmadaDataReq")
        self.assertEqual(init["status"], armada.STATUS_NOT_JOIN)
        _, rec = self._call("GetRecommendArmadaReq")
        self.assertEqual(len(rec["armada_list"]), 3)
        _, found = self._call("SearchArmadaReq", {"name": "圣芙蕾雅"})
        self.assertEqual([r["id"] for r in found["armada_list"]], [50002])

        # Manual-approval Armada: pending -> cancel -> re-apply -> auto-approved after delay.
        _, ap = self._call("ApplyJoinArmadaReq", {"armada_id": 50002}, now=1800000000)
        self.assertEqual(ap["retcode"], 0)
        _, dup = self._call("ApplyJoinArmadaReq", {"armada_id": 50002}, now=1800000001)
        self.assertEqual(dup["retcode"], armada.APPLY_HAS_APPLIED)
        _, cn = self._call("CancelApplyArmadaReq", {"armada_id": 50002}, now=1800000002)
        self.assertEqual(cn["retcode"], 0)
        _, st = self._call("GetArmadaDataReq", now=1800000003)
        self.assertEqual(st["status"], armada.STATUS_NOT_JOIN)

        # Re-apply and wait 20s -> auto-joined as member.
        self._call("ApplyJoinArmadaReq", {"armada_id": 50002}, now=1800000010)
        _, joined = self._call("GetArmadaDataReq", now=1800000035)
        self.assertEqual(joined["status"], armada.STATUS_JOINED)
        self.assertEqual(joined["armada"]["position"], armada.POS_MEMBER)
        # Normal member can quit freely.
        _, qt = self._call("QuitArmadaReq", now=1800000040)
        self.assertEqual(qt["retcode"], armada.QUIT_SUCC)

        # Auto-pass Armada joins immediately.
        _, ap2 = self._call("ApplyJoinArmadaReq", {"armada_id": 50001}, now=1800000050)
        self.assertEqual(ap2["retcode"], 0)
        _, j2 = self._call("GetArmadaDataReq", now=1800000050)
        self.assertEqual(j2["status"], armada.STATUS_JOINED)
        self.assertEqual(j2["armada"]["brief"]["id"], 50001)

    def test_create_manage_positions_bulletin_cabins_and_weird_inputs(self):
        # Weird creation inputs
        for bad in ("", "   ", "12345", "has space", "超长舰团名称超过十个字啦"):
            _, rsp = self._call("CreateArmadaReq", {"name": bad})
            self.assertEqual(rsp["retcode"], armada.CREATE_NAME_FORMAT_ERROR, f"bad={bad!r}")
        _, rep = self._call("CreateArmadaReq", {"name": "休伯利安二队"})
        self.assertEqual(rep["retcode"], armada.CREATE_NAME_REPEAT)

        # Strict creation cost matching client UI (200 hcoin + 10000 scoin).
        self.account["main"]["hcoin"] = 199
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")
        _, no_hcoin = self._call("CreateArmadaReq", {"name": "本地舰团QA"})
        self.assertEqual(no_hcoin["retcode"], armada.CREATE_HCOIN_LACK)
        self.account["main"]["hcoin"] = 1000
        self.account["main"]["scoin"] = 9999
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")
        _, no_scoin = self._call("CreateArmadaReq", {"name": "本地舰团QA"})
        self.assertEqual(no_scoin["retcode"], armada.CREATE_SCOIN_LACK)
        self.account["main"]["scoin"] = 50000
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

        # Valid create deducts exact cost and pushes GetMainDataRsp to refresh HUD
        _, ok = self._call("CreateArmadaReq", {"name": "本地舰团QA"})
        self.assertEqual(ok["retcode"], 0)
        self.assertEqual(self.account["main"]["hcoin"], 800)
        self.assertEqual(self.account["main"]["scoin"], 40000)
        pushes = armada.notification_snapshot(self.account, command="CreateArmadaReq")
        self.assertIn("GetMainDataRsp", [p[0] for p in pushes])
        _, d = self._call("GetArmadaDataReq")
        self.assertEqual(d["status"], armada.STATUS_JOINED)
        self.assertEqual(d["armada"]["position"], armada.POS_LEADER)
        # Leader cannot quit directly
        _, qt = self._call("QuitArmadaReq")
        self.assertEqual(qt["retcode"], armada.QUIT_IS_LEADER)

        # Bulletin & apply settings
        _, b = self._call("SetArmadaBulletinReq", {"bulletin": "测试公告", "contact": "本地群号"})
        self.assertEqual(b["retcode"], 0)
        _, s = self._call("SetArmadaApplyReq", {"apply_level": 20, "auto_pass": True, "auto_pass_level": 40})
        self.assertEqual(s["retcode"], 0)

        # Daily simulated member applicants do not refill on same day
        _, m1 = self._call("GetArmadaManageDataReq")
        asks = [a["uid"] for a in m1["apply_list"]]
        self.assertTrue(1 <= len(asks) <= 2)
        _, deal = self._call("DealArmadaApplyReq", {"target_uid": asks[0], "agree": False})
        self.assertEqual(deal["retcode"], 0)
        _, m2 = self._call("GetArmadaManageDataReq")
        self.assertNotIn(asks[0], [a["uid"] for a in m2["apply_list"]])
        self.assertEqual([a["uid"] for a in m2["apply_list"]], asks[1:])

        # Build ownership must echo owner uid and expiry timestamp for client build mode
        _, own = self._call("GetArmadaBuildOwnershipReq", now=1800000000)
        self.assertEqual(own["retcode"], 0)
        self.assertEqual(own["build_owner"], self.account["uid"])
        self.assertGreater(own["build_ownership_time"], 1800000000)

        # Build new hangar cabin on empty grid 5, verify cap and grid checks
        _, bad_grid = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_HANGAR, "cabin_id": 0, "grid_id": 0})
        self.assertEqual(bad_grid["retcode"], armada.CABIN_UP_GRID_ERROR)
        _, build = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_HANGAR, "cabin_id": 0, "grid_id": 5})
        self.assertEqual(build["retcode"], 0)
        # Hangar cap at Lv.1 is 1 -> second hangar fails
        _, full = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_HANGAR, "cabin_id": 0, "grid_id": 6})
        self.assertEqual(full["retcode"], armada.CABIN_UP_FULL)

        # Upgrade contact cabin, then complete timer after delay
        _, up = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_CONTACT, "cabin_id": 1, "grid_id": 1}, now=1800000000)
        self.assertEqual(up["retcode"], 0)
        _, busy = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_EXCHEQUER, "cabin_id": 1, "grid_id": 2}, now=1800000001)
        self.assertEqual(busy["retcode"], armada.CABIN_UP_BUSY)
        _, done = self._call("GetArmadaDataReq", now=up["level_up_end_time"] + 1)
        lv = next(c["level"] for c in done["armada"]["contact_list"] if c["id"] == 1)
        self.assertEqual(lv, 2)

        # Move cabins validation
        valid_grids = done["armada"]["grid_list"]
        _, mv_bad = self._call("MoveArmadaCabinReq", {"grid_list": valid_grids[:-1]})
        self.assertEqual(mv_bad["retcode"], armada.MOVE_DATA_ERROR)
        moved = [dict(g, id=g["id"] + 10 if g["id"] < 10 else g["id"]) for g in valid_grids]
        _, mv_ok = self._call("MoveArmadaCabinReq", {"grid_list": moved})
        self.assertEqual(mv_ok["retcode"], 0)

        # Build boss cabin Lv.1 (grid 7) and workshop Lv.1 (grid 8), check ap_cap & Lv.2 limit
        _, build_boss = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_BOSS, "cabin_id": 0, "grid_id": 7})
        self.assertEqual(build_boss["retcode"], 0)
        _, up_boss_2 = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_BOSS, "cabin_id": build_boss["cabin_id"], "grid_id": 7})
        self.assertEqual(up_boss_2["retcode"], armada.CABIN_UP_LEVEL_LACK)
        _, up_hangar_2 = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_HANGAR, "cabin_id": build["cabin_id"], "grid_id": 5})
        self.assertEqual(up_hangar_2["retcode"], armada.CABIN_UP_LEVEL_LACK)
        # Building a 4th cabin needs fund; verify lack-of-fund reject, then top up and build Workshop Lv.1
        _, ws_nofund = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_WORKSHOP, "cabin_id": 0, "grid_id": 8})
        self.assertEqual(ws_nofund["retcode"], armada.CABIN_UP_FUND_LACK)
        self.account["armada_data"]["armada"]["brief"]["fund"] = 4000
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")
        _, build_ws = self._call("LevelUpArmadaCabinReq", {"type": armada.CABIN_WORKSHOP, "cabin_id": 0, "grid_id": 8})
        self.assertEqual(build_ws["retcode"], 0)

        # Armada mail -> system notice history + GetMailDataRsp + 60s CD
        _, mail_empty = self._call("ArmadaSendMailReq", {"content": "   "}, now=1800002000)
        self.assertEqual(mail_empty["retcode"], 1)
        _, mail_ok = self._call("ArmadaSendMailReq", {"content": "今晚记得清委托！", "sender": "测试团长"}, now=1800002000)
        self.assertEqual(mail_ok["retcode"], 0)
        _, mail_cd = self._call("ArmadaSendMailReq", {"content": "连发测试"}, now=1800002010)
        self.assertEqual(mail_cd["retcode"], 2)
        _, inbox = self._call("GetMailDataReq", now=1800002010)
        self.assertEqual(inbox["retcode"], 0)
        self.assertEqual(len(inbox["mail_list"]), 1)
        self.assertEqual(inbox["mail_list"][0]["content"], "今晚记得清委托！")
        self.assertTrue(inbox["mail_list"][0]["is_attachment_got"])
        _, ad = self._call("GetArmadaDataReq", now=1800002010)
        self.assertEqual(ad["last_mail_time"], 1800002000)
        self.assertEqual(ad["armada"]["brief"]["ap_cap"], 1040)

        # Dissolve and cancel
        _, ds = self._call("DissolveArmadaReq", now=1800001000)
        self.assertEqual(ds["retcode"], 0)
        _, cds = self._call("CancelDissolveArmadaReq", now=1800001010)
        self.assertEqual(cds["retcode"], 0)
        _, after = self._call("GetArmadaDataReq", now=1800001010)
        self.assertEqual(after["armada"]["dissolve_time"], 0)


if __name__ == "__main__":
    unittest.main()
