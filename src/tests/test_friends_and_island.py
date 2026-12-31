"""Comprehensive unit and edge-case tests for local friends, island social, and Abyss cameo."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
import unittest

import server19_business_clock as clock
import server19_cabin as cabin
import server19_endless_bots as endless_bots
import server19_friend_pool as friend_pool
import server19_friends as friends
import server19_protocol as proto


def _make_account(uid=10001, level=40, scoin=50000, hcoin=1000, stamina=100, fp=100):
    return {
        "schema": 1,
        "uid": uid,
        "main": {
            "nickname": "测试舰长",
            "level": level,
            "scoin": scoin,
            "hcoin": hcoin,
            "stamina": stamina,
            "friends_point": fp,
            "skill_point": 20,
            "skill_point_limit": 20,
            "equipment_size_limit": 200,
        },
        "avatar_list": [{"avatar_id": 101, "level": level, "star": 2, "exp": 0}],
        "weapon_list": [],
        "stigmata_list": [],
        "material_list": [{"id": i, "num": 5} for i in range(4001, 4007)],
        "friend_list": [],
    }


def _check_encode(rsp_name, payload):
    if hasattr(proto, "encode_message"):
        proto.encode_message(rsp_name, payload)


class FriendsAndIslandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.account_path = Path(self.tmp.name) / "account.json"
        self.account = _make_account()
        self.account_path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _save_account(self):
        self.account_path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

    def _reload(self):
        return json.loads(self.account_path.read_text(encoding="utf-8"))

    def test_pool_uniqueness_and_encoding(self):
        self.assertEqual(len(friend_pool.FRIEND_NICKNAMES), 50)
        self.assertEqual(len(set(friend_pool.FRIEND_NICKNAMES)), 50)
        for name in friend_pool.FRIEND_NICKNAMES:
            self.assertLessEqual(len(name.encode("utf-16-le")) // 2, 8)
        uids = friend_pool.pool_uids()
        self.assertEqual(len(uids), 40)
        self.assertTrue(set(uids).isdisjoint(friends.LOCKED_FRIEND_UIDS))
        self.assertTrue(all(800000001 <= u < 900000000 for u in uids))
        seen_names = set()
        for uid in uids:
            profile = friend_pool.build_profile(10001, 45, uid, now=1800000000)
            self.assertIsNotNone(profile)
            self.assertNotIn(profile["brief"]["nickname"], seen_names)
            seen_names.add(profile["brief"]["nickname"])
            self.assertEqual(profile["brief"]["armada_id"], 0)
            self.assertEqual(profile["brief"]["armada_name"], "")
            _check_encode("PlayerFriendBriefData", profile["brief"])
            _check_encode("PlayerDetailData", profile["detail"])

    def test_locked_starter_friends_cannot_be_deleted(self):
        now = 1800000000
        name, rsp = friends.response("GetFriendListReq", self.account, account_path=self.account_path, now=now)
        self.assertEqual(name, "GetFriendListRsp")
        self.assertEqual(rsp["retcode"], 0)
        uids = {r["uid"] for r in rsp["friend_list"]}
        self.assertTrue(friends.LOCKED_FRIEND_UIDS.issubset(uids))

        for locked in friends.LOCKED_FRIEND_UIDS:
            dname, drsp = friends.response("DelFriendReq", self.account, {"target_uid": locked},
                                           account_path=self.account_path, now=now)
            self.assertEqual(dname, "DelFriendRsp")
            self.assertEqual(drsp["retcode"], friends.DEL_FAIL)
            self.assertTrue(friends.is_friend(self._reload(), locked))

        _, drsp = friends.response("DelFriendReq", self.account, {"target_uid": 800000001},
                                   account_path=self.account_path, now=now)
        self.assertEqual(drsp["retcode"], friends.DEL_TARGET_NOT_FRIEND)

        # Repeated queries never duplicate starter friends.
        _, rsp2 = friends.response("GetFriendListReq", self.account, account_path=self.account_path, now=now)
        self.assertEqual(len(rsp2["friend_list"]), len(rsp["friend_list"]))

    def test_add_friend_edge_cases_and_weird_inputs(self):
        now = 1800000000
        friends.response("GetFriendListReq", self.account, account_path=self.account_path, now=now)
        # Weird "bar fried rice" inputs
        for bad_values, expected in [
            ({"action": 0, "target_uid": 800000001}, friends.ADD_FAIL),
            ({"action": 99, "target_uid": 800000001}, friends.ADD_FAIL),
            ({"action": True, "target_uid": 800000001}, friends.ADD_FAIL),
            ({"action": "1", "target_uid": 800000001}, friends.ADD_FAIL),
            ({"action": 1, "target_uid": 0}, friends.ADD_TARGET_NOT_EXIST),
            ({"action": 1, "target_uid": -5}, friends.ADD_TARGET_NOT_EXIST),
            ({"action": 1, "target_uid": True}, friends.ADD_TARGET_NOT_EXIST),
            ({"action": 1, "target_uid": "800000001"}, friends.ADD_TARGET_NOT_EXIST),
            ({"action": 1, "target_uid": 999999999}, friends.ADD_TARGET_NOT_EXIST),
            ({"action": 1, "target_uid": 10001}, friends.ADD_IS_SELF),
            ({"action": 1, "target_uid": 21001}, friends.ADD_IS_FRIEND),
        ]:
            _, rsp = friends.response("AddFriendReq", self.account, bad_values,
                                      account_path=self.account_path, now=now)
            self.assertEqual(rsp["retcode"], expected, f"bad_values={bad_values}")

        # Friend cap = 100
        self.account["friend_list"] = [{"uid": 700000 + i, "nickname": f"f{i}", "level": 20, "avatar_id": 101}
                                       for i in range(100)]
        self._save_account()
        _, rsp = friends.response("AddFriendReq", self.account, {"action": 1, "target_uid": 800000001},
                                  account_path=self.account_path, now=now)
        self.assertEqual(rsp["retcode"], friends.ADD_FRIEND_FULL)

    def test_ask_delay_auto_accept_delete_and_daily_incoming(self):
        now = 1800000000
        _, ask_rsp = friends.response("GetAskAddFriendListReq", self.account, account_path=self.account_path, now=now)
        incoming = [r["uid"] for r in ask_rsp["ask_list"]]
        self.assertTrue(1 <= len(incoming) <= 3)

        # Pick a pool UID that is NOT in today's incoming asks.
        _, rec_rsp = friends.response("GetRecommendFriendListReq", self.account,
                                      {"filter_uid_list": incoming}, account_path=self.account_path, now=now)
        target = rec_rsp["recommend_list"][0]["uid"]
        self.assertNotIn(target, incoming)

        # Outgoing ask -> pending -> auto accept after delay
        _, rsp = friends.response("AddFriendReq", self.account, {"action": 1, "target_uid": target},
                                  account_path=self.account_path, now=now)
        self.assertEqual(rsp["retcode"], friends.ADD_SUCC)
        # Duplicate ask rejected
        _, dup = friends.response("AddFriendReq", self.account, {"action": 1, "target_uid": target},
                                  account_path=self.account_path, now=now)
        self.assertEqual(dup["retcode"], friends.ADD_TARGET_IN_ASK_LIST)
        # Still pending right away
        _, fl1 = friends.response("GetFriendListReq", self.account, account_path=self.account_path, now=now + 1)
        self.assertNotIn(target, {r["uid"] for r in fl1["friend_list"]})
        # Accepted after max delay (30s)
        _, fl2 = friends.response("GetFriendListReq", self.account, account_path=self.account_path, now=now + 31)
        self.assertIn(target, {r["uid"] for r in fl2["friend_list"]})

        # Delete non-locked friend succeeds; reappears eligible for recommendation
        _, drsp = friends.response("DelFriendReq", self.account, {"target_uid": target},
                                   account_path=self.account_path, now=now + 32)
        self.assertEqual(drsp["retcode"], friends.DEL_SUCC)
        self.assertFalse(friends.is_friend(self._reload(), target))

        # Incoming ask: agree first; must NOT refill a new ask on the same day.
        first_in = incoming[0]
        _, agree = friends.response("AddFriendReq", self.account, {"action": 2, "target_uid": first_in},
                                    account_path=self.account_path, now=now + 33)
        self.assertEqual(agree["retcode"], friends.ADD_SUCC)
        self.assertTrue(friends.is_friend(self._reload(), first_in))
        _, ask_after = friends.response("GetAskAddFriendListReq", self.account,
                                        account_path=self.account_path, now=now + 34)
        after_uids = [r["uid"] for r in ask_after["ask_list"]]
        self.assertNotIn(first_in, after_uids)
        self.assertEqual(after_uids, incoming[1:])
        # Recommend list must exclude remaining daily incoming asks.
        _, rec2 = friends.response("GetRecommendFriendListReq", self.account,
                                   account_path=self.account_path, now=now + 34)
        self.assertTrue(set(after_uids).isdisjoint(r["uid"] for r in rec2["recommend_list"]))

        # Agreeing a random non-asking UID fails
        _, bad_agree = friends.response("AddFriendReq", self.account, {"action": 2, "target_uid": 800000039 if 800000039 not in incoming else 800000040},
                                        account_path=self.account_path, now=now + 35)
        self.assertEqual(bad_agree["retcode"], friends.ADD_FAIL)

    def test_assistant_freeze_and_bond(self):
        now = 1800000000
        friends.ensure_locked_friends(self.account, now=now)
        until = friends.freeze_assistant(self.account, 21001, now=now)
        self.assertEqual(until, now + 3600)
        self.assertTrue(friends.is_assistant_frozen(self.account, 21001, now=now + 100))
        self.assertFalse(friends.is_assistant_frozen(self.account, 21001, now=now + 3600))
        self._save_account()
        _, frsp = friends.response("GetAssistantFrozenListReq", self.account,
                                   account_path=self.account_path, now=now + 100)
        self.assertEqual(frsp["frozen_list"], [{"uid": 21001, "left_frozen_time": 3500}])
        self.assertEqual(friends.add_bond(self.account, 21001, 10), 10)
        self.assertEqual(friends.add_bond(self.account, 21001, 5), 15)

    def test_friend_island_like_help_costs_caps_and_visit_records(self):
        # Add several pool friends so we can find active visit events deterministically.
        friends.ensure_locked_friends(self.account)
        for uid in friend_pool.pool_uids()[:15]:
            friends._ensure_friend_entry(self.account, uid)
        self._save_account()

        # Non-friend visit/like rejected
        _, nf = cabin.response("GetFriendIslandReq", self.account, {"target_uid": 800000040}, account_path=self.account_path)
        self.assertEqual(nf["retcode"], cabin.FRIEND_ISLAND_NOT_FRIEND)
        _, nfl = cabin.response("LikeFriendIslandReq", self.account, {"target_uid": 800000040}, account_path=self.account_path)
        self.assertEqual(nfl["retcode"], cabin.FRIEND_ISLAND_NOT_FRIEND)

        # Pick friend with an active event today.
        target_with_event = None
        event_id = 0
        for uid in friends.friend_uids(self.account):
            _, info = cabin.response("GetFriendIslandReq", self.account, {"target_uid": uid}, account_path=self.account_path)
            _check_encode("GetFriendIslandRsp", info)
            self.assertEqual(info["retcode"], 0)
            self.assertTrue(len(info["target_cabin_list"]) >= 4)
            if info["event_id"]:
                target_with_event = uid
                event_id = info["event_id"]
                break
        self.assertIsNotNone(target_with_event)

        # Like works once per day, increments bond and logs record_type=3.
        _, like1 = cabin.response("LikeFriendIslandReq", self.account, {"target_uid": target_with_event}, account_path=self.account_path)
        self.assertEqual(like1["retcode"], 0)
        _, like2 = cabin.response("LikeFriendIslandReq", self.account, {"target_uid": target_with_event}, account_path=self.account_path)
        self.assertEqual(like2["retcode"], cabin.LIKE_NUM_LIMIT)

        # Wrong event ID rejected without incrementing help_num (used count).
        _, bad_ev = cabin.response("HelpFriendIslandReq", self.account,
                                   {"target_uid": target_with_event, "event_id": 99999}, account_path=self.account_path)
        self.assertEqual(bad_ev["retcode"], cabin.FRIEND_ISLAND_FAIL)
        self.assertEqual(self._reload()["island_help_used"], 0)

        # Missing resource check: zero out materials & stamina -> exact native lack retcode, no help_num spent.
        ev_row = next(r for r in cabin._visit_events_table() if r["visitEventID"] == event_id)
        if ev_row.get("costStamina", 0) > 0:
            self.account["main"]["stamina"] = 0
            self._save_account()
            _, lack = cabin.response("HelpFriendIslandReq", self.account,
                                     {"target_uid": target_with_event, "event_id": event_id}, account_path=self.account_path)
            self.assertEqual(lack["retcode"], cabin.HELP_STAMINA_LACK)
            self.account["main"]["stamina"] = 100
        elif cabin._parse_material_costs(ev_row.get("costMaterial")):
            self.account["material_list"] = []
            self._save_account()
            _, lack = cabin.response("HelpFriendIslandReq", self.account,
                                     {"target_uid": target_with_event, "event_id": event_id}, account_path=self.account_path)
            self.assertEqual(lack["retcode"], cabin.HELP_MATERIAL_LACK)
            # The daily rotation also includes 4009 in the generated game table.
            self.account["material_list"] = [
                {"id": identity, "num": qty}
                for identity, qty in cabin._parse_material_costs(ev_row["costMaterial"])
            ]
        self.account["main"]["friends_point"] = cabin.FRIENDS_POINT_LIMIT - 5
        self._save_account()

        # Succeeds and clamps friends_point cleanly to cap.
        _, ok = cabin.response("HelpFriendIslandReq", self.account,
                               {"target_uid": target_with_event, "event_id": event_id}, account_path=self.account_path)
        self.assertEqual(ok["retcode"], 0)
        self.assertEqual(ok["help_num"], 1)
        self.assertEqual(ok["reward_list"][0]["friends_point"], 5)
        self.assertEqual(self._reload()["main"]["friends_point"], cabin.FRIENDS_POINT_LIMIT)
        _check_encode("HelpFriendIslandRsp", ok)

        # Second help same friend same day rejected.
        _, dup = cabin.response("HelpFriendIslandReq", self.account,
                                {"target_uid": target_with_event, "event_id": event_id}, account_path=self.account_path)
        self.assertEqual(dup["retcode"], cabin.FRIEND_ISLAND_FAIL)

        # Incoming visits are idempotent and capped at 30 without leaking '_key'.
        _, vr1 = cabin.response("GetIslandVisitRecordReq", self.account, account_path=self.account_path)
        _, vr2 = cabin.response("GetIslandVisitRecordReq", self.account, account_path=self.account_path)
        self.assertEqual(vr1, vr2)
        self.assertTrue(len(vr1["record_list"]) >= 2)
        for row in vr1["record_list"]:
            self.assertNotIn("_key", row)
            self.assertIn(row["record_type"], (1, 2, 3, 4))
        _check_encode("GetIslandVisitRecordRsp", vr1)

        # Help limit exhausted returns HELP_NUM_LIMIT.
        self.account["island_help_used"] = cabin.DAILY_HELP_NUM
        self._save_account()
        _, lim = cabin.response("HelpFriendIslandReq", self.account,
                                {"target_uid": target_with_event, "event_id": event_id}, account_path=self.account_path)
        self.assertEqual(lim["retcode"], cabin.HELP_NUM_LIMIT)

        # Unissued island plot events stay honest and reject finish.
        _, ev_q = cabin.response("GetIslandEventReq", self.account, account_path=self.account_path)
        self.assertEqual(ev_q, {"retcode": 0, "avatar_pos_list": []})
        _, ev_f = cabin.response("FinishIslandEventReq", self.account, {"event_id": 12345}, account_path=self.account_path)
        self.assertEqual(ev_f["retcode"], 1)

    def test_endless_friend_cameo_preserves_size_and_leaders(self):
        catalog = {"floors": 33, "bot_names": [f"对手{i}" for i in range(30)], "item_ids": [70001, 70002]}
        leaders = ("第二名别凹了？", "差一秒你不凹？", "没第一我睡不着啊！！")
        account = {
            "uid": 10001,
            "friend_list": [
                {"uid": 21001, "nickname": "宁静致远", "avatar_id": 101},
                {"uid": 800000001, "nickname": "云端泡面馆长", "avatar_id": 201},
                {"uid": 800000002, "nickname": "白练天下第一", "avatar_id": 301},
            ],
        }
        s = {"begin": 1900000000, "end": 1900259200, "group": 7, "items": {}, "bots": []}
        endless_bots.advance(account, s, 1900000000, catalog, leaders)
        self.assertEqual(len(s["bots"]), 19)
        # Infinite group leaders remain untouched.
        self.assertEqual([b["nickname"] for b in s["bots"][:3]], list(leaders))
        # 2 friends cameo inside non-leader slots.
        friend_uids = {f["uid"] for f in account["friend_list"]}
        cameos = [b for b in s["bots"][3:] if b["uid"] in friend_uids]
        self.assertEqual(len(cameos), 2)


if __name__ == "__main__":
    unittest.main()
