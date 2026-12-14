import unittest
from copy import deepcopy
import test_endless_batch1 as base

endless = base.endless
rules = endless.rules
now = base.MORNING + 10


class EndlessBatchTwo(unittest.TestCase):
    setUp = base.EndlessBatchOneTests.setUp
    new_account = base.EndlessBatchOneTests.new_account
    legacy_account = base.EndlessBatchOneTests.legacy_account
    request = base.EndlessBatchOneTests.request
    begin = base.EndlessBatchOneTests.begin
    finish = base.EndlessBatchOneTests.finish

    def use(self, a, item, uid=0, t=now, code=0):
        self.request('UseEndlessItemReq', a, t, dict(item_id=item, target_uid=uid), retcode=code)

    def test_minimum_time_reload_and_settlement(self):
        a = self.legacy_account(7, 32)
        self.begin(a, now)
        self.finish(a, now+1, seconds=1)
        self.begin(a, now+2)
        self.finish(a, now+4, seconds=2)
        data = self.request('GetEndlessDataReq', a, now+5)
        self.assertEqual([p['uid'] for p in data['endless_data_list'][:3]], [900000000, 900000001, a['uid']])
        self.assertEqual(a['endless_runtime']['best_floor33_seconds'], 1)
        endless.state(a, base.NEXT_PERIOD)
        self.assertEqual(a['endless_rewards'][0]['rank'], 3)

    def test_only_two_locked_only_in_infinite(self):
        for group in (6, 7):
            a = self.legacy_account(group)
            self.use(a, rules.WEAKNESS, 900000000, now+301, int(group==7))
            if group == 7:
                self.use(a, 70003, 900000001, now+301, 1)
                self.assertFalse(a['endless_runtime']['wars'])
                self.use(a, rules.WEAKNESS, 900000002, now+301)

    def test_entry_retry_exit_and_continue(self):
        for status in (1, 2, 3, 4):
            a = self.new_account()
            self.use(a, rules.STRENGTH)
            self.use(a, rules.RESIST)
            s = a['endless_runtime']
            self.assertTrue(rules.weaken(s, now))
            self.assertFalse(rules.weaken(s, now+1))
            self.assertTrue(rules.place_trap(s, 900000003, 1, 70013, now))
            self.request('EndlessStageBeginReq', a, now, {}, retcode=1)
            first = self.begin(a, now)
            self.assertEqual(first['effect_item_id_list'], [70001, 70016, 70002, 70013])
            self.assertEqual(first, self.begin(a, now+1))
            self.assertFalse(s['traps'])
            self.finish(a, now+2, status)
            self.assertEqual(s['effects'][0]['effect_times'], 3-int(status==1))
            again = self.begin(a, now+3, session='next')
            self.assertEqual(again['effect_item_id_list'], [70016] if status==1 else [70016, 70002])

    def test_own_trap_ignored_and_no_overwrite(self):
        a = self.new_account()
        self.use(a, 70014)
        self.use(a, 70013, code=1)
        self.assertEqual(self.begin(a, now)['effect_item_id_list'], [])
        s = a['endless_runtime']
        self.assertIn('1', s['traps'])
        self.assertEqual(s['items']['70013'], 1)

    def test_offline_order_and_delayed_clear(self):
        a = self.new_account()
        self.use(a, 70013)
        self.use(a, 70002, 900000001)
        s = a['endless_runtime']
        for index, bot in enumerate(s['bots']):
            bot.update(first_login_time=now, floor_schedule=[now + (2 if index==1 else 5)], goal=1)
        other = deepcopy(a)
        endless.state(a, now+6)
        self.assertFalse(s['traps'])
        self.assertEqual([b['progress'] for b in s['bots'][:2]], [1,0])
        endless.state(a, now+40)
        endless.state(other, now+40)
        self.assertEqual(s['bots'], other['endless_runtime']['bots'])
        self.assertEqual(s['bots'][1]['floor_times'], [now+32])

    def test_expiry_and_summit_reentry(self):
        a = self.legacy_account(7, 33)
        s = endless.state(a, now)
        rules.weaken(s, now)
        rules.place_trap(s, 900000003, 33, 70014, now)
        self.assertEqual(self.begin(a, now+7200)['effect_item_id_list'], [])
        self.assertIn('33', s['traps'])
