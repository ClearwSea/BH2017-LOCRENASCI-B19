from copy import deepcopy
import unittest
import test_endless_batch1 as base

en = base.endless
war = en.war
T = base.MORNING + 400
BOT = 900000000


class EndlessWarTests(unittest.TestCase):
    setUp = base.EndlessBatchOneTests.setUp
    new_account = base.EndlessBatchOneTests.new_account
    legacy_account = base.EndlessBatchOneTests.legacy_account
    request = base.EndlessBatchOneTests.request
    begin = base.EndlessBatchOneTests.begin
    finish = base.EndlessBatchOneTests.finish

    def fixture(self, floor=7):
        a = self.legacy_account(5, floor)
        s = en.state(a, T, 'session-1')
        for i, b in enumerate(s['bots']):
            b.update(first_login_time=T-100, progress=floor, max_progress=floor,
                     goal=floor, floor_schedule=[T-5]*floor, floor_times=[T-5]*floor,
                     claimed_floors=list(range(1,floor+1)),progress_time=T-4+i,
                     personality='复仇')
        s['decision_at'] = 1000000
        return a,s

    def use(self,a,item,target=0,t=T,code=0):
        return self.request('UseEndlessItemReq',a,t,dict(item_id=item,target_uid=target),retcode=code)

    def incoming(self,a,s,item=70008):
        self.assertTrue(war.strike(a,s,en.ranks(a,s,T),BOT,a['uid'],item,T))
        war.report(s,BOT,a['uid'],item)

    def test_bounds_and_no_waste(self):
        a,s = self.fixture()
        self.use(a,70008,BOT+2,code=1)
        self.assertEqual(s['items']['70008'],1)
        self.use(a,70008,BOT+1)
        self.use(a,70003,BOT+1,T+61,1)
        self.assertEqual(len([b for b in s['bombs'] if b['target_uid']==BOT+1]),1)
        self.assertEqual(s['items']['70003'],1)

    def test_last_window(self):
        a,s = self.fixture()
        self.use(a,70008,BOT,s['end']-5399,1)
        a,s = self.fixture()
        self.use(a,70008,BOT,s['end']-5400)
        self.assertEqual(len(s['bombs']),1)

    def test_pending_both_directions_pause_on_logout(self):
        a,s = self.fixture()
        self.incoming(a,s)
        self.use(a,70003,BOT)
        en.state(a,T+30,'session-1')
        en.state(a,T+8000,'new')
        for uid in (BOT,a['uid']):
            self.assertEqual(war.waiting(s,uid,T+8000)[0]['burst_time'],T+8000+5370)
        en.state(a,T+8300,'new')
        self.assertEqual(s['interaction_time'],30)

    def test_win_cancels_without_duplicates(self):
        a,s = self.fixture()
        self.incoming(a,s)
        self.begin(a,T)
        self.finish(a,T+10)
        self.finish(a,T+10)
        self.assertEqual([r['type'] for r in s['wars']],[1,2])
        self.assertFalse(s['bombs'])

    def test_failure_exit_and_retry_cannot_defuse(self):
        for status in (2,3,4):
            a,s = self.fixture()
            self.incoming(a,s)
            self.begin(a,T)
            self.finish(a,T+5,status)
            self.assertEqual(len(s['bombs']),1)
            s['interaction_time']=5399
            en.state(a,T+6,'session-1')
            en.state(a,T+6,'session-1')
            self.assertEqual((s['progress'],s['max_progress'],s['bombed_num']),(4,7,1))
            self.assertEqual(s['wars'][-1]['type'],3)
            self.assertFalse(self.begin(a,T+8)['drop_item_list'])
            self.assertFalse(self.finish(a,T+10)['drop_item_list'])

    def test_expiry_during_battle_and_late_win(self):
        a,s = self.fixture()
        self.incoming(a,s)
        self.begin(a,T)
        s['interaction_time']=5399
        en.state(a,T+1,'session-1')
        self.assertEqual(s['progress'],4)
        self.assertEqual(self.finish(a,T+3)['progress'],5)
        self.assertEqual(s['claimed_floors'],list(range(1,8)))

    def test_close_with_unfinished_fight(self):
        a,s = self.fixture()
        self.incoming(a,s)
        self.begin(a,T)
        s.update(interaction_time=5399,interaction_sample_time=s['end']-1)
        n = en.state(a,s['end'],'session-1')
        self.assertEqual(a['endless_rewards'][0]['progress'],4)
        self.assertFalse(n['bombs'])
        self.assertFalse(n['wars'])

    def test_bot_recovers_without_loot(self):
        a,s = self.fixture()
        self.use(a,70008,BOT)
        b=s['bots'][0]
        inventory=deepcopy(b['items'])
        s['interaction_time']=5399
        en.state(a,T+1)
        s['interaction_time']=5400
        en.state(a,T+2)
        self.assertEqual(b['progress'],4)
        self.assertEqual(s['burst_bomb_num'],1)
        en.state(a,T+542)
        self.assertEqual(b['progress'],7)
        self.assertEqual(b['items'],inventory)
        self.assertEqual(len(b['claimed_floors']),7)

    def test_offline_bot_victory_defuses(self):
        a,s=self.fixture()
        self.use(a,70003,BOT)
        b=s['bots'][0]
        b['goal']+=1
        b['floor_schedule'].append(T+120)
        en.state(a,T+9000,'new')
        self.assertFalse(s['bombs'])
        self.assertEqual(s['wars'][-1]['type'],2)

    def test_invisible_and_expiry(self):
        a,s=self.fixture()
        self.use(a,70015)
        self.assertFalse(war.strike(a,s,en.ranks(a,s,T),BOT,a['uid'],70003,T))
        self.assertEqual(s['hidden_until'],T+1800)
        self.begin(a,T+1)
        self.assertEqual(s['hidden_until'],0)
        a,s=self.fixture()
        self.use(a,70015)
        en.state(a,T+1800)
        self.assertEqual(s['hidden_until'],0)

    def test_retaliation_and_inventory(self):
        a,s=self.fixture()
        self.use(a,70002,BOT)
        b=s['bots'][0]
        before=b['items']['70003']
        en.state(a,T+59,'session-1')
        self.assertFalse(s['bombs'])
        en.state(a,T+60,'session-1')
        self.assertEqual(b['items']['70003'],before-1)
        self.assertEqual(s['bombs'][0]['target_uid'],a['uid'])
        saved=deepcopy(s)
        for _ in range(5):en.state(a,T+60,'session-1')
        self.assertEqual(s,saved)

    def test_autonomous_and_bounded_history(self):
        a,s=self.fixture()
        s['decision_at']=0
        en.state(a,T,'session-1')
        self.assertEqual(s['bombs'][0]['target_uid'],a['uid'])
        for i in range(50):
            war.report(s,BOT+i%10,a['uid'],70002)
        self.assertEqual(len(en.data(a,s,T)['war_info_list']),30)

    def test_shield_cannot_be_overwritten_or_targeted(self):
        a,s=self.fixture()
        en.rules.grant_summit(s,T)
        self.use(a,70015,code=1)
        self.assertFalse(war.strike(a,s,en.ranks(a,s,T),BOT,a['uid'],70002,T))
        self.begin(a,T)
        self.assertEqual(s['hidden_until'],T+300)
        self.finish(a,T+8,4)
        self.assertTrue(war.strike(a,s,en.ranks(a,s,T+301),BOT,a['uid'],70002,T+301))

    def test_ordinary_hide_breaks_on_attack_but_does_not_clear_bomb(self):
        a,s=self.fixture()
        self.incoming(a,s)
        self.use(a,70015)
        self.assertEqual(len(s['bombs']),1)
        self.use(a,70002,BOT)
        self.assertEqual(s['hidden_until'],0)
        self.assertEqual(len(s['bombs']),1)

    def test_can_never_drop_below_zero(self):
        a,s=self.fixture(1)
        self.incoming(a,s)
        s['interaction_time']=5400
        en.state(a,T)
        self.assertEqual(s['progress'],0)
        self.assertFalse(self.begin(a,T+5)['drop_item_list'])

    def test_limit_reaction_during_battle(self):
        a,s=self.fixture()
        self.begin(a,T)
        s['decision_at']=0
        for second in range(30,241,30):en.state(a,T+second,'session-1')
        self.assertEqual(s['wars'],[])
        self.assertFalse(war.strike(a,s,en.ranks(a,s,T+240),BOT,a['uid'],70003,T+240))

    def test_group_switch_removes_revenge_and_countdowns(self):
        from server19_endless_clock import reset_group
        a,s=self.fixture()
        self.use(a,70003,BOT)
        self.incoming(a,s)
        reset_group(s)
        self.assertFalse(s['bombs'] or s['wars'] or s['bots'])
        self.assertNotIn('decision_at',s)
        self.assertNotIn('updates',s)

    def test_drinking_ends_ordinary_hide_only_on_success(self):
        for item in (70001,70016):
            a,s=self.fixture()
            self.use(a,70015)
            self.use(a,70002,BOT+50,code=1)
            self.assertGreater(s['hidden_until'],T)
            self.use(a,item)
            self.assertEqual(s['hidden_until'],0)
            a,s=self.fixture()
            en.rules.grant_summit(s,T)
            self.use(a,item)
            self.assertEqual(s['hidden_until'],T+300)
