import copy
import importlib.util
import json
from pathlib import Path
import random
import sys
import types
import unittest
from unittest.mock import patch


# Exercise the real Endless handler without extracted client metadata or real saves.
spec = importlib.util.spec_from_file_location(
    'endless_batch1_under_test', Path(__file__).parents[1] / 'server19_endless.py',
)
endless = importlib.util.module_from_spec(spec)
with patch.dict(sys.modules, {
    'server19_stage': types.SimpleNamespace(_u32=lambda value, label: value),
    'server19_protocol': types.SimpleNamespace(),
}):
    spec.loader.exec_module(endless)


MORNING = 1797192000  # Monday 04:00 in Shanghai
NEXT_PERIOD = MORNING + 3 * 86400
DROP_IDS = (70001, 70002, 70003, 70008, 70013, 70014, 70015, 70016)
RETIRED = 70017


class EndlessBatchOneTests(unittest.TestCase):
    def setUp(self):
        ids = [*DROP_IDS[:4], RETIRED, *DROP_IDS[4:]]
        kinds = (1, 2, 4, 4, 5, 3, 3, 5, 1)
        catalog = {
            'floors': 33,
            'item_ids': ids,
            'items': [dict(ID=i, type=k, rarity=1, paramIntMin=3 if i == 70016 else 1)
                      for i, k in zip(ids, kinds)],
            'bot_names': [f'Captain {n}' for n in range(32)],
        }
        self.enterContext(patch.object(endless, 'CATALOG', catalog))
        self.enterContext(patch.object(endless.gm, 'temperature_override', return_value=None))

    def new_account(self):
        return dict(uid=1024, main=dict(level=80, scoin=100, hcoin=20),
                    avatar_list=[dict(avatar_id=i, star=1) for i in (101, 201, 301)])

    def legacy_account(self, group=1, progress=0):
        account = self.new_account()
        account['endless_runtime'] = dict(
            begin=MORNING, end=NEXT_PERIOD, group=group, progress=progress,
            max_progress=progress, progress_time=MORNING, active=None, hp=[],
            items={str(i): 1 for i in (*DROP_IDS, RETIRED)},
            effects=[], hidden_until=0, bot_penalties={}, bombs=[], cooldowns={}, wars=[],
            claimed_floors=list(range(1, progress + 1)), last_end=None,
        )
        return account

    def request(self, name, account, now, values=None, session='session-1', retcode=0):
        reply = endless._handle(name, account, values or {}, now, session)
        self.assertEqual(reply['retcode'], retcode, (name, reply))
        return reply

    def begin(self, account, now, team=(101,), session='session-1'):
        return self.request('EndlessStageBeginReq', account, now,
                            {'avatar_id_list': list(team)}, session)

    def finish(self, account, now, status=1, seconds=45, hp=(), session='session-1'):
        return self.request('EndlessStageEndReq', account, now, {
            'end_status': status, 'stage_pass_time': seconds, 'avatar_hp_list': list(hp),
        }, session)

    def test_bot_state_at_same_time_matches_after_100_refreshes_and_offline(self):
        frequent = self.new_account()
        offline = self.new_account()
        early = self.request('GetEndlessDataReq', frequent, MORNING)
        self.request('GetEndlessDataReq', offline, MORNING)
        for number in range(1, 101):
            refreshed = self.request('GetEndlessDataReq', frequent, MORNING + 2_400 * number)
        caught_up = self.request('GetEndlessDataReq', offline, MORNING + 240_000, session='session-2')

        self.assertEqual(refreshed, caught_up)
        self.assertEqual(frequent['endless_runtime']['bots'], offline['endless_runtime']['bots'])
        self.assertEqual(frequent['endless_runtime']['wars'], offline['endless_runtime']['wars'])
        rivals = [row for row in refreshed['endless_data_list'] if row['uid'] != frequent['uid']]
        self.assertEqual(len({row['uid'] for row in rivals}), 19)
        self.assertTrue(any(row['progress'] > 0 for row in rivals))
        self.assertNotEqual(refreshed['endless_data_list'], early['endless_data_list'])

    def test_legacy_bot_migration_preserves_the_previous_projection_floor(self):
        account = self.legacy_account(group=4, progress=8)
        now = MORNING + 90_123
        fraction = (now - MORNING) / (NEXT_PERIOD - MORNING)
        projection = {}
        for index in range(19):
            rng = random.Random(endless.seed(MORNING, 4, account['uid'], index))
            goal = rng.randint(4, 33)
            pace = rng.uniform(.35, .95)
            projection[900000000 + index] = int(goal * min(1, fraction / pace))

        data = self.request('GetEndlessDataReq', account, now)
        by_uid = {row['uid']: row for row in data['endless_data_list']}
        self.assertEqual(set(by_uid), {account['uid'], *projection})
        self.assertEqual(by_uid[account['uid']]['progress'], 8)
        for uid, floor in projection.items():
            with self.subTest(uid=uid):
                self.assertGreaterEqual(by_uid[uid]['progress'], floor)
                self.assertGreaterEqual(by_uid[uid]['max_progress'], floor)
        restored = json.loads(json.dumps(account))
        self.assertEqual(self.request('GetEndlessDataReq', restored, now, session='session-2'), data)

    def test_boundary_reward_is_paid_once_despite_rollback_and_reconnect(self):
        account = self.new_account()
        now = NEXT_PERIOD - 120
        self.begin(account, now)
        self.finish(account, now + 60)
        self.begin(account, now + 61)
        prior = account['main'].copy()

        new_period = self.request('GetEndlessDataReq', account, NEXT_PERIOD)
        self.assertEqual(new_period['begin_time'], NEXT_PERIOD)
        self.request('EndlessStageEndReq', account, NEXT_PERIOD + 1, {'end_status': 1}, retcode=1)
        reward = self.request('GetLastEndlessRewardDataReq', account, NEXT_PERIOD + 1)
        self.assertEqual(reward['begin_time'], MORNING)
        self.assertEqual(reward['progress'], 1)
        for currency in ('scoin', 'hcoin'):
            self.assertEqual(account['main'][currency],
                             prior[currency] + sum(row[currency] for row in reward['reward_list']))
        paid = account['main'].copy()

        account = json.loads(json.dumps(account))
        for now in (MORNING + 10, NEXT_PERIOD, NEXT_PERIOD + 300):
            data = self.request('GetEndlessDataReq', account, now, session='session-2')
            self.assertEqual(data['begin_time'], NEXT_PERIOD)
            self.assertEqual(self.request('GetLastEndlessRewardDataReq', account, now,
                                          session='session-2'), reward)
            self.assertEqual(account['main'], paid)
            self.assertEqual(len(account['endless_rewards']), 1)

    def test_group_seven_leaders_start_at_summit_and_keep_rank_after_player_overtakes(self):
        account = self.legacy_account(group=7, progress=32)
        data = self.request('GetEndlessDataReq', account, MORNING + 1)
        names = {row['uid']: row['nickname'] for row in data['brief_data_list']}
        leaders = data['endless_data_list'][:3]
        self.assertEqual(tuple(names[row['uid']] for row in leaders), endless.INFINITE_LEADERS)
        self.assertEqual([(row['progress'], row['max_progress']) for row in leaders], [(33, 33)] * 3)

        self.begin(account, MORNING + 10)
        self.finish(account, MORNING + 55)
        data = self.request('GetEndlessTopGroupReq', account, MORNING + 56)
        self.assertEqual([row['uid'] for row in data['endless_data_list'][:4]],
                         [900000000, 900000001, account['uid'], 900000002])
        self.assertEqual([r['progress_time'] - MORNING for r in data['endless_data_list'][:4]], [43, 44, 45, 90])
        restored = json.loads(json.dumps(account))
        self.assertEqual(self.request('GetEndlessTopGroupReq', restored, MORNING + 57,
                                      session='session-2'), data)

    def test_first_clear_wire_preview_and_awards_use_eight_items_with_stock_migration(self):
        account = self.legacy_account()
        account['endless_runtime']['items'].update({'70015': 2, '70017': 5})
        now = MORNING + 50
        data = self.request('GetEndlessDataReq', account, now)
        initial = {row['item_id']: row['num'] for row in data['item_list']}
        self.assertEqual(initial, {**dict.fromkeys(DROP_IDS, 1), 70015: 7})
        self.request('UseEndlessItemReq', account, now + 1, {'item_id': RETIRED}, retcode=1)
        for floor, item in enumerate((*DROP_IDS, DROP_IDS[0]), 1):
            with self.subTest(floor=floor):
                now += 5
                begun = self.begin(account, now)
                self.assertEqual(begun['progress'], floor - 1)
                self.assertEqual([(drop['item_id'], drop['num']) for drop in begun['drop_item_list']],
                                 [(item, 1)])
                result = self.finish(account, now + 1)
                self.assertEqual(result['drop_item_list'], begun['drop_item_list'])
                self.assertEqual(self.finish(account, now + 2), result)
                initial[item] += 1
        data = self.request('GetEndlessDataReq', account, now + 3)
        self.assertEqual({row['item_id']: row['num'] for row in data['item_list']}, initial)

    def test_summit_invisibility_is_neither_extended_nor_regranted(self):
        account = self.legacy_account(progress=32)
        now = MORNING + 1_000
        self.begin(account, now)
        self.finish(account, now + 45)

        def own_rank(at):
            data = self.request('GetEndlessDataReq', account, at)
            return next(row for row in data['endless_data_list'] if row['uid'] == account['uid'])

        first = own_rank(now + 46)
        self.assertEqual((first['hidden_item_id'], first['hidden_expire_time']), (RETIRED, now + 345))
        self.begin(account, now + 50)
        self.assertEqual(self.finish(account, now + 80, seconds=30)['drop_item_list'], [])
        self.assertEqual(own_rank(now + 81)['hidden_expire_time'], first['hidden_expire_time'])
        self.assertEqual(own_rank(now + 345)['hidden_expire_time'], 0)
        self.begin(account, now + 346)
        self.assertEqual(self.finish(account, now + 370, seconds=24)['drop_item_list'], [])
        self.assertEqual(own_rank(now + 371)['hidden_expire_time'], 0)

    def test_strength_cannot_refill_on_failure_exit_or_changed_team_after_reconnect(self):
        for status in (2, 4):
            with self.subTest(status=status):
                account = self.new_account()
                now = MORNING + 100
                self.request('UseEndlessItemReq', account, now, {'item_id': 70001})
                first = self.begin(account, now + 1, team=(101, 201))
                self.assertEqual(first['effect_item_id_list'], [70001])

                account = json.loads(json.dumps(account))
                resumed = self.begin(account, now + 2, team=(101, 201), session='session-2')
                self.assertEqual(resumed, first)
                hp = [dict(avatar_id=101, hp_percent=50, sp_percent=27),
                      dict(avatar_id=201, hp_percent=91, sp_percent=13)]
                result = self.finish(account, now + 3, status=status, hp=hp, session='session-2')
                self.assertEqual(result['drop_item_list'], [])
                self.assertEqual(self.finish(account, now + 4, status=status, hp=hp,
                                             session='session-2'), result)

                account = json.loads(json.dumps(account))
                current = self.request('GetEndlessAvatarHpReq', account, now + 5, session='session-3')
                self.assertEqual({row['avatar_id']: row['sp_percent'] for row in current['avatar_hp_list']},
                                 {101: 27, 201: 13, 301: 0})
                changed = self.begin(account, now + 6, team=(301, 101), session='session-3')
                self.assertEqual(changed['progress'], 0)
                self.assertNotIn(70001, changed['effect_item_id_list'])
