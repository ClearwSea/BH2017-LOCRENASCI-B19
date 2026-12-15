"""B19 arena regression using a generated runtime and temporary accounts."""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from copy import deepcopy
from unittest.mock import patch

if os.environ.get('BH3_TEST_RUNTIME'):
    sys.path.insert(0, os.environ['BH3_TEST_RUNTIME'])
    import server19_battle_session as session
    import server19_exboss as ex
    import server19_exboss_practice as lab
    import server19_exboss_rank as rank
    import server19_endless as endless
    import server19_gm as gm


@unittest.skipUnless(os.environ.get('BH3_TEST_RUNTIME'), 'requires generated runtime')
class ArenaModes(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)/'account.json'
        self.addCleanup(lab.recover, self.path, 'server_start')
        self.now = ex.ROTATION_EPOCH + 3600
        self.a = dict(schema=1, uid=1024, main=dict(level=80, nickname='TEST'),
                      avatar_list=[dict(avatar_id=i, star=1, weapon_unique_id=i,
                                        stigmata_unique_id_1=20000+i) for i in [302, 301, 104]])
        self.team = [302, 301, 104]
        self.s = ex._state(self.a, self.now)
        self.path.write_text(json.dumps(self.a))
        self.names = ['c-%03d' % i for i in range(100)]
        patcher = patch.object(endless, 'CATALOG', {'bot_names': self.names})
        patcher.start()
        self.addCleanup(patcher.stop)

    def switch(self, tier):
        v = lab.describe(ex, self.a, self.path, self.now)
        return lab.switch(ex, self.a, self.path, self.now, dict(tier=tier, **v))[1]['boss_info']

    def call(self, name, **fields):
        return ex.response(name+'Req', self.a, fields, account_path=self.path, now=self.now)[1]

    def begin(self, boss):
        return self.call('ExBossStageBegin', boss_id=boss, avatar_id_list=self.team)['retcode']

    def end(self, boss, status=1):
        return self.call('ExBossStageEnd', boss_id=boss, end_status=status, score=31000)['retcode']

    def test_all_rank_keys_survive_practice_to_formal(self):
        self.s['bosses']['201']['score'] = 1940
        self.s['score_time'] = self.now
        self.path.write_text(json.dumps(self.a))
        for tier in (5, 0):
            self.switch(tier)
            before = deepcopy(self.a['exboss_runtime'])
            replies = {}
            for group in (103, 101, 102, 101):
                req = ex.proto.decode_message('GetExBossRankReq', bytes([8, group]))
                reply = self.call('GetExBossRank', **req)
                self.assertEqual(reply['rank_id'], group)
                self.assertEqual(reply['my_rank']['score'], 1940 if group == 103 else 0)
                replies[group] = {row['uid'] for row in reply['rank_list']}
            self.assertEqual(len(set.union(*replies.values())), 57)
            self.assertEqual(self.call('GetExBossRank')['rank_id'], 103)
            self.assertEqual(self.call('GetExBossRank', rank_id=104)['retcode'], 1)
            self.assertEqual(self.a['exboss_runtime'], before)

    def test_all_difficulties_do_not_touch_formal_progress(self):
        self.s['enter_times'] = 5
        self.s['bosses']['201'].update(avatars=self.team, weapons=[302], stigmata=[20302], score=15400)
        self.s['score_rewards'] = [19]
        self.s['last_end'] = dict(rewards=[123])
        self.a['exboss_notifications'] = [dict(id=7)]
        self.a['exboss_rank_receipts'] = [dict(begin=self.now-700000, claimed=False)]
        self.path.write_text(json.dumps(self.a))
        before = self.path.read_bytes()
        self.assertEqual(self.begin(1001), 1)
        for tier in range(1, 6):
            info = self.switch(tier)
            self.assertEqual(info, self.call('GetExBossInfo')['boss_info'])
            self.assertEqual(info['enter_times'], 0)
            for row in info['boss_id_list']:
                self.assertFalse(row['avatar_id_list'] or row['weapon_id_list'] or row['stigmata_id_list'])
                boss = row['boss_id']
                for status in (1, 2, 3, 4):
                    self.assertEqual(self.begin(boss), 0)
                    self.assertEqual(self.begin(boss), 0)
                    with self.assertRaises(ValueError):
                        self.switch(0)
                    self.assertEqual(self.end(boss+100, status), 1)
                    self.assertEqual(self.end(boss, status), 0)
                    self.assertEqual(self.end(boss, status), 0)
        self.assertEqual(self.switch(0)['enter_times'], 5)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.a, json.loads(before))
        self.assertEqual(self.begin(1001), 1)

    def test_formal_lock_before_and_after(self):
        self.s['bosses']['201']['weapons'] = [302]
        self.path.write_text(json.dumps(self.a))
        self.assertEqual(self.begin(1001), 1)
        self.switch(1)
        self.assertEqual(self.begin(1001), 0)
        self.assertEqual(self.end(1001), 0)
        self.switch(0)
        self.assertEqual(self.begin(1001), 1)
        self.assertEqual(self.begin(201), 0)
        with self.assertRaises(ValueError):
            self.switch(1)
        self.assertEqual(self.end(201, 2), 0)
        self.assertEqual(self.a['exboss_runtime']['enter_times'], 1)

    def test_interruption_reconnect_and_rollover(self):
        before = self.path.read_bytes()
        self.switch(2)
        self.assertEqual(self.begin(1002), 0)
        self.now += 7*86400
        self.assertEqual(self.end(1002), 0)
        self.assertEqual(self.begin(502), 0)
        session.recover(self.a, self.path, 'client_login')
        self.assertEqual(self.end(502), 1)
        self.assertEqual(self.begin(602), 0)
        session.recover(self.a, self.path, 'server_start')
        self.assertFalse(lab.mode(self.path))
        self.assertEqual(self.path.read_bytes(), before)

    def test_invalid_requests(self):
        for tier in [True, -1, 6, None]:
            with self.assertRaises(ValueError):
                self.switch(tier)
        view = lab.describe(ex, self.a, self.path, self.now)
        self.switch(3)
        with self.assertRaises(ValueError):
            lab.switch(ex, self.a, self.path, self.now, dict(tier=0, **view))
        for team in [[], [302,302], [999], [1,2,3,4]]:
            self.assertEqual(self.call('ExBossStageBegin', boss_id=1003, avatar_id_list=team)['retcode'], 1)
        self.assertEqual(self.begin(1001), 1)
        self.a['main']['level'] = 37
        with self.assertRaises(ValueError):
            self.switch(1)

    def test_rank_preserves_formal_score(self):
        self.s['bosses']['201']['score'] = 28000
        self.path.write_text(json.dumps(self.a))
        def table(name, **kw):
            return [dict(BossId=i, MonsterBaseScore=16000) for i in kw['identities']]
        with patch.object(ex.stage, '_table', side_effect=table):
            old = self.call('GetExBossRank')
            self.assertEqual(old['my_rank']['score'], 28000)
            self.switch(2)
            self.assertEqual(self.begin(1002), 0)
            self.assertEqual(self.end(1002), 0)
            self.assertEqual(self.call('GetExBossRank'), old)

    def test_regulars_and_scheduled_scores(self):
        caps = {501:32000, 3001:32000, 601:32000}
        def board(start, day, group=103):
            return rank.leaderboard(self.a, start, start+604800, start+day*86400,
                                    32000, start, group, self.names, 96000, boss_caps=caps)
        for group in (101,102,103):
            weeks = [board(start, 7, group) for start in (0, 604800)]
            names = lambda b: {v['uid']:v['nickname'] for v in b['rank_list']}
            self.assertEqual(names(weeks[0]), names(weeks[1]))
            self.assertNotEqual(weeks[0]['rank_list'], weeks[1]['rank_list'])
            prior, position = {}, 0
            for day in [0, 1, 2, 3, 4, 5, 6, 7]:
                b = board(0, day, group)
                self.assertGreaterEqual(b['my_rank']['rank'], position)
                position = b['my_rank']['rank']
                for row in b['rank_list']:
                    self.assertTrue(prior.get(row['uid'],0) <= row['score'] <= 96000)
                    prior[row['uid']] = row['score']
                self.assertEqual(len({v['rank'] for v in b['rank_list']}),19)
        a = rank.captain_runs(1024, 900000003, 0, 604800, 604800, caps)
        b = rank.captain_runs(1024, 900000003, 0, 604800, 604800, dict(reversed(list(caps.items()))))
        self.assertEqual(a,b)
        self.assertGreater(len(set(a.values())),1)

    def test_anonymous_population_does_not_pile_up_at_cutoff(self):
        caps = {501:32000, 3001:32000, 601:32000}
        for day in range(1, 8):
            def board(score):
                return rank.leaderboard(self.a, 0, 604800, day*86400, score, 1,
                                        103, self.names, 96000, boss_caps=caps)
            cutoff = board(1)['rank_list'][-1]['score']
            shift = board(cutoff-2)['my_rank']['rank'] - board(cutoff)['my_rank']['rank']
            self.assertLess(shift, 25)

    def test_legacy_week_settles_before_new_rules(self):
        self.s.pop('rank_model')
        self.s['bosses']['201']['score'] = 22000
        self.s['score_time'] = self.now
        def table(name, **kw):
            if name == 'exbossrankreward':
                return []
            return [dict(BossId=i, MonsterBaseScore=16000) for i in kw['identities']]
        with patch.object(ex.stage, '_table', side_effect=table):
            expected = rank.leaderboard(self.a, self.s['begin'], self.s['end'], self.now,
                                        22000, self.now, 103, self.names, 96000)
            self.assertEqual(ex._rank(self.a, self.s, self.now), expected)
            with patch.object(rank, 'leaderboard', wraps=rank.leaderboard) as scoring:
                fresh = ex._state(self.a, self.now+604800)
                self.assertIsNone(scoring.call_args.kwargs['boss_caps'])
                self.assertEqual(fresh['rank_model'], 2)
                ex._rank(self.a, fresh, self.now+604800)
                self.assertEqual(scoring.call_args.kwargs['boss_caps'], {4001:32000,501:32000,601:32000})
