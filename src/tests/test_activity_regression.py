"""End-to-end protocol checks with an isolated, generated B19 runtime."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from unittest.mock import patch


@unittest.skipUnless(os.environ.get('BH3_TEST_RUNTIME') and os.environ.get('BH3_PACKAGED_NATIVE_LIBRARY'),
                     'requires the generated runtime and its matching native library')
class ActivityRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        sys.path.insert(0, os.environ['BH3_TEST_RUNTIME'])
        cls.addClassCleanup(sys.path.pop, 0)
        import server19_portable as portable
        import server19_stage as stage
        import server19_bossrush as rush
        import server19_protocol as proto
        import server19_openworld as world
        import server19_sakura_servant as servant
        import server19_bossrush_practice as practice
        import server19_battle_session as session
        import server19_gm_overlay as gm
        portable.configure(cls.tmp.name)
        cls.sim, cls.session, cls.gm = practice, session, gm
        cls.stage, cls.rush, cls.proto = stage, rush, proto
        cls.world, cls.servant = world, servant

    def setUp(self):
        self.path = Path(self.tmp.name) / 'account.json'
        self.sim.recover(self.path, 'server_start')
        self.addCleanup(self.sim.recover, self.path, 'server_start')
        self.account = dict(schema=1, uid=1024, is_first_login=False,
                            main=dict(level=60, exp=0, stamina=200, hcoin=700, scoin=100000, equipment_size_limit=10000),
                            avatar_list=[dict(avatar_id=101, star=3, level=20, exp=0)],
                            weapon_list=[], stigmata_list=[], material_list=[], stage_list=[],
                            openworld_data=dict(cycle=4, finish_story_id_list=[405], servant_level=8))
        self.path.write_text(json.dumps(self.account), encoding='utf-8')

    def test_quota_uses_wins_including_legacy_saves(self):
        for sid, aid in self.rush.STAGE_ACTIVITY.items():
            with self.subTest(stage=sid):
                state = deepcopy(self.account)
                stale = self.stage._empty_stage(sid)
                stale['enter_times'] = 3
                state['stage_list'].append(stale)
                request = dict(stage_id=sid, avatar_id_list=[101, 0, 0])
                self.assertEqual(next(r for r in self.stage.available_stage_list(state)
                                      if r['id'] == sid)['enter_times'], 0)
                self.assertEqual(stale['enter_times'], 3)  # querying does not mutate saved rows
                for i, status in enumerate((4, 2, 4, 1, 1, 1)):
                    begin = self.stage._begin(state, request)[1]
                    self.assertEqual(begin['retcode'], 0)
                    self.assertEqual(self.stage._begin(state, request)[1], begin)
                    self.assertEqual(state['main']['stamina'], 200 - 10 * (i + 1))
                    body = dict(stage_id=sid, end_status=status, stage_pass_time=90,
                                drop_item_list=begin['drop_item_list'] if status == 1 else [])
                    raw = self.proto.encode_message('StageEndReqBody', body)
                    end = dict(body=raw, sign=self.stage.stage_end_signature(raw, begin['sign_key']))
                    result = self.stage._end(state, end)
                    self.assertEqual(result[1]['retcode'], 0)
                    self.assertEqual(self.stage._end(state, end), result)
                    self.assertEqual(self.rush.completed_today(state, aid), max(i - 2, 0))
                    self.assertEqual(stale['enter_times'], max(i - 2, 0))
                self.assertEqual(self.stage._begin(state, request)[1]['retcode'], 7)
                self.assertEqual(state['main']['stamina'], 140)
                self.rush.gm_command(state, {'operation': 'reset'})
                self.assertEqual(stale['enter_times'], 0)
                self.assertTrue(stale['is_done'])
                self.assertEqual(stale['min_stage_time'], 90)
                self.assertEqual(self.stage._begin(state, request)[1]['retcode'], 0)

    def test_rollover_at_four_and_no_stale_activity(self):
        now = datetime(2026, 12, 30, 3, 59, 59)
        state = self.account
        state['stage_list'] = [dict(id=150002, enter_times=31, progress=1)]
        self.rush.record_win(state, 150002, now)
        for when, count in ((now, 1), (now + timedelta(seconds=1), 0)):
            self.stage.rollover_stage_attempts(state, when)
            packets = {}
            self.rush.update_activity_list(packets, state, when)
            self.assertEqual(packets['activity_list'][1]['enter_times'], count)
            self.assertEqual(self.rush.stage_snapshots(state, when)[1]['enter_times'], count)
            self.assertEqual(state['stage_list'][0]['enter_times'], count)
            self.assertEqual(state['stage_list'][0]['progress'], 1)

    def claim(self, now):
        with patch.object(self.world.time, 'time', return_value=now):
            reply = self.world.response('TakeServantCollectRewardReq', self.account, {}, account_path=self.path)
        self.proto.encode_message(*reply)
        return reply[1]

    def test_collection_once_per_elapsed_23_hours(self):
        now = 1798700000
        result = self.claim(now)
        self.assertEqual(result['retcode'], 0)
        self.assertEqual([r['id'] for r in result['reward_list'][0]['item_list']], [5550, 5553, 5556, 5562])
        packets = self.world.commission_snapshot('TakeServantCollectRewardReq', self.account, account_path=self.path)
        for packet in packets:
            self.proto.encode_message(*packet)
        self.assertEqual(packets[0][1]['data_type'], 6)
        self.assertEqual(packets[0][1]['next_servant_collect_time'], now + 82800)
        self.assertIn('GetEquipmentDataRsp', [p[0] for p in packets])
        after = self.path.read_bytes()
        self.account = json.loads(after)
        for when in (now, now - 1, now + 82799):
            self.assertEqual(self.claim(when)['retcode'], 3)
            self.assertEqual(after, self.path.read_bytes())
        self.assertEqual(self.claim(now + 82800)['retcode'], 0)
        self.assertEqual({i['id']: i['num'] for i in self.account['material_list']},
                         {5550: 2, 5553: 2, 5556: 2, 5562: 2})

    def test_collection_rejections_are_atomic(self):
        for level, stories, full, ret in [(7, [405], False, 2), (8, [], False, 2), (8, [405], True, 1)]:
            self.account['openworld_data'].update(servant_level=level, finish_story_id_list=stories)
            if full:
                self.account['material_list'] = [dict(id=5562, num=self.stage._item_metadata(5562)[1]['quantityLimit'])]
            before = json.dumps(self.account).encode()
            self.path.write_bytes(before)
            self.assertEqual(self.claim(1798700000)['retcode'], ret)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(self.account, json.loads(before))

    def write(self):
        self.path.write_text(json.dumps(self.account), encoding="utf8")
        return self.path.read_bytes()

    def switch(self, target=True):
        self.rush.gm_command(self.account, dict(operation="practice", enabled=target, expected=not target), self.path)

    def begin(self, sid=150001, **extra):
        request = dict(stage_id=sid, avatar_id_list=[101, 0, 0])
        request.update(extra)
        return self.stage.response("StageBeginReq", self.account, request, account_path=self.path)[1]

    def end(self, begin, status=1, seconds=90, *, sign=None, **extra):
        body = dict(stage_id=begin["stage_id"], end_status=status, stage_pass_time=seconds,
                    drop_item_list=begin["drop_item_list"] if status == 1 else [])
        body.update(extra)
        raw = self.proto.encode_message("StageEndReqBody", body)
        req = dict(body=raw, sign=sign or self.stage.stage_end_signature(raw, begin["sign_key"]))
        return self.stage.response("StageEndReq", self.account, req, account_path=self.path)[1]

    def test_each_theme_at_zero_stamina_and_full_quota(self):
        self.account["main"]["stamina"] = 0
        for sid in self.rush.STAGE_ACTIVITY:
            self.account["stage_list"].append(self.stage._empty_stage(sid))
            for _ in range(3):
                self.rush.record_win(self.account, sid)
        snapshot = deepcopy(self.account)
        raw = self.write()
        self.switch()
        projection = self.rush.stage_snapshots(self.account)
        self.assertEqual([(v["enter_times"], v["stamina_discount"]) for v in projection], [(0, 0)] * 3)
        for sid in self.rush.STAGE_ACTIVITY:
            for status in (4, 2, 3, 1):
                first = self.begin(sid)
                self.assertEqual(first["retcode"], 0)
                self.assertEqual(first["drop_item_list"], [])
                self.assertEqual(first, self.begin(sid))
                self.assertNotEqual(self.begin(10101)["retcode"], 0)
                with self.assertRaises(ValueError):
                    self.switch(False)
                result = self.end(first, status, challenge_index_list=[0, 1])
                self.assertEqual(result["retcode"], 0)
                for key in ("player_exp_reward", "avatar_exp_reward", "scoin_reward", "friends_point_add"):
                    self.assertEqual(result[key], 0)
                self.assertFalse(result["challenge_list"])
                self.assertEqual(self.end(first, status, challenge_index_list=[0, 1]), result)
            history = self.sim.session(self.path)["history"][str(sid)]
            self.assertEqual(len(history["recent"]), 4)
            self.assertEqual(history["best"]["seconds"], 90)
        self.switch(False)
        self.assertEqual(snapshot, self.account)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertEqual([v["enter_times"] for v in self.rush.stage_snapshots(self.account)], [3] * 3)
        self.assertEqual(self.begin()["retcode"], 7)

    def test_practice_revive_and_retry_leave_formal_currency_untouched(self):
        original = deepcopy(self.account)
        raw = self.write()
        self.switch()
        begin = self.begin()
        self.assertEqual(begin["retcode"], 0)

        def revive(retry):
            packet = self.stage.response("AvatarReviveReq", self.account,
                                         {"is_retry": retry}, account_path=self.path)
            self.proto.encode_message(*packet)
            return packet[1]

        self.assertNotEqual(revive(True)["retcode"], 0)
        reply = revive(False)
        self.assertEqual(reply, {"retcode": 0, "revive_times": 1})
        self.assertEqual(revive(True), reply)
        self.assertEqual(self.end(begin, 4)["retcode"], 0)
        info = self.rush.gm_describe(self.account, self.path)["items"][0]
        self.assertEqual(info["simulation"]["recent"][0]["revives"], 1)
        self.assertEqual(info["formal"]["recent"], [])
        self.switch(False)
        self.assertEqual(self.account, original)
        self.assertEqual(self.path.read_bytes(), raw)

    def test_simulation_keeps_only_eight_results_and_cannot_mask_formal_best(self):
        level = self.stage._empty_stage(150001)
        level.update(min_stage_time=174, progress=1, is_done=True)
        self.account["stage_list"].append(level)
        raw = self.write()
        self.switch()
        for seconds in range(40, 50):
            result = self.end(self.begin(), seconds=seconds)
            self.assertEqual(result["retcode"], 0)
        self.switch(False)
        item = self.rush.gm_describe(self.account, self.path)["items"][0]
        self.assertEqual(item["simulation"]["best"]["seconds"], 40)
        self.assertEqual([r["seconds"] for r in item["simulation"]["recent"]], list(range(49, 41, -1)))
        self.assertEqual(item["formal"], {"best": {"seconds": 174}, "recent": []})
        self.assertEqual(self.path.read_bytes(), raw)

    def test_reject_invalid_settlement_and_cross_battle_retry(self):
        raw = self.write()
        self.switch()
        first = self.begin()
        self.assertNotEqual(self.end(first, sign="0" * 64)["retcode"], 0)
        self.assertNotEqual(self.end(first, drop_item_list=[dict(item_id=3007, num=1)])["retcode"], 0)
        self.assertEqual(self.end(first, challenge_index_list=[3])["retcode"], 4)
        self.assertEqual(self.end(first, stage_id=150002)["retcode"], 2)
        self.assertTrue(self.sim.session(self.path)["active"])
        good = self.end(first)
        self.assertEqual(good["retcode"], 0)
        second = self.begin(150003)
        self.assertEqual(self.end(first), good)
        self.assertEqual(self.begin(150003), second)
        self.assertEqual(self.end(second, 4)["retcode"], 0)
        self.assertEqual(self.path.read_bytes(), raw)
        self.switch(False)
        self.assertNotEqual(self.end(second, 4)["retcode"], 0)

    def test_reconnect_and_return_to_paid_play(self):
        raw = self.write()
        self.switch()
        begin = self.begin()
        revive = self.stage.response("AvatarReviveReq", self.account, {}, account_path=self.path)
        self.assertEqual(revive[1], dict(retcode=0, revive_times=1))
        self.assertEqual(self.stage.response("AvatarReviveReq", self.account, {"is_retry": True},
                                             account_path=self.path), revive)
        self.session.recover(self.account, self.path, "client_login")
        self.assertTrue(self.sim.enabled(self.path))
        self.assertFalse(self.sim.session(self.path)["active"])
        self.assertNotEqual(self.end(begin)["retcode"], 0)
        self.assertEqual(raw, self.path.read_bytes())
        self.session.recover(self.account, self.path, "server_start")
        self.assertFalse(self.sim.enabled(self.path))
        paid = self.begin()
        self.assertTrue(paid["drop_item_list"])
        self.assertEqual(self.account["main"]["stamina"], 190)
        with self.assertRaises(ValueError):
            self.switch()
        self.assertEqual(self.end(paid)["retcode"], 0)
        self.assertEqual(self.rush.completed_today(self.account, 25001), 1)

    def test_practice_only_buff_and_session_boundaries(self):
        raw = self.write()
        self.switch()
        self.assertFalse(self.sim.enabled(self.path.with_name("elsewhere.json")))
        with self.assertRaises(ValueError):
            self.switch()
        with self.assertRaises(ValueError):
            self.rush.gm_command(self.account, dict(operation="reset"), self.path)
        choose = dict(activity_id=25001, pool_id=101, buff_id=3001)
        args = ("ChooseBossRushBuffReq", self.account, choose)
        self.assertEqual(self.rush.response(*args, account_path=self.path)[1]["retcode"], 0)
        begin = self.begin()
        self.assertNotEqual(self.rush.response(*args, account_path=self.path)[1]["retcode"], 0)
        self.end(begin, max_combo_num=16, be_hit_times=2, evade_success_times=4)
        info = self.rush.gm_describe(self.account, self.path)["items"][0]
        self.assertEqual(info["simulation"]["best"]["buffs"], ["物理增伤"])
        self.assertEqual(info["simulation"]["best"]["max_combo_num"], 16)
        self.assertEqual(info["formal"]["recent"], [])
        self.switch(False)
        self.assertEqual(self.path.read_bytes(), raw)
        self.assertNotIn("boss_rush_data", self.account)
        self.assertEqual(self.rush.gm_describe(self.account, self.path)["items"][0]["pools"][0]["chosen"], 0)

    def test_formal_history_pins_best_without_inventing_legacy_details(self):
        level = self.stage._empty_stage(150001)
        level.update(min_stage_time=174, progress=1, is_done=True)
        self.account["stage_list"].append(level)
        self.write()
        def info():
            return self.rush.gm_describe(self.account, self.path)["items"][0]["formal"]
        self.assertEqual(info()["best"], {"seconds": 174})
        for status, seconds in [(1, 200), (1, 65)] + [(4, i) for i in range(1, 10)]:
            req = dict(stage_id=150001, avatar_id_list=[101, 0, 0])
            start = self.stage._begin(self.account, req)[1]
            self.write()
            result = self.end(start, status, seconds)
            self.assertEqual(result["retcode"], 0)
            self.assertEqual(result, self.end(start, status, seconds))
            if seconds == 200:
                self.assertEqual(info()["best"], {"seconds": 174})
        state = info()
        self.assertEqual(state["best"]["seconds"], 65)
        self.assertEqual(state["best"]["team"], ["领域装·白练"])
        self.assertEqual([r["seconds"] for r in state["recent"]], list(range(9, 1, -1)))
        self.rush.gm_command(self.account, dict(operation="reset"))
        self.assertEqual(info(), state)
