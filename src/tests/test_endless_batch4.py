import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_endless_batch3 as third

en = third.en
war = en.war
gm = en.gm
T = third.T
BOT = third.BOT


class EndlessModeTests(unittest.TestCase):
    new_account = third.EndlessWarTests.new_account
    legacy_account = third.EndlessWarTests.legacy_account
    request = third.EndlessWarTests.request
    begin = third.EndlessWarTests.begin
    finish = third.EndlessWarTests.finish
    fixture = third.EndlessWarTests.fixture
    use = third.EndlessWarTests.use
    incoming = third.EndlessWarTests.incoming

    def setUp(self):
        third.EndlessWarTests.setUp(self)
        self.enterContext(patch.object(gm,'_CONFIG',{}))

    def mode(self, value):
        gm._CONFIG['abyss_mode'] = value

    def test_old_config_and_legacy_save_preserves_mode(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'gm-config.json'
            p.write_text(json.dumps(dict(schema=1,abyss_temperature=333,exboss_overrides={})))
            gm.configure(d)
            self.assertEqual(gm.abyss_mode(),'standard')
            nxt = gm.period(T)[1]
            old = dict(abyss_temperature=333,next_bosses=[701,201,1001])
            gm.save(d,dict(old,abyss_mode='light'),nxt,T)
            gm.save(d,dict(old,abyss_temperature=555),nxt,T)
            gm.configure(d)
            self.assertEqual(gm.abyss_mode(),'light')
            self.assertEqual(gm.bosses_for_period(nxt),old['next_bosses'])
            before=p.read_bytes()
            for bad in (None,{},True,1,'unknown'):
                with self.assertRaises(ValueError):
                    gm.save(d,dict(old,abyss_mode=bad),nxt,T)
                self.assertEqual(before,p.read_bytes())

    def test_peace_no_new_attacks_in_either_direction(self):
        a,s=self.fixture()
        self.mode('peace')
        s['decision_at']=0
        for i in range(1,200):en.state(a,T+i*60,'session-1')
        for item in (70002,70003,70008,70013,70014):
            self.use(a,item,0 if item in (70013,70014) else BOT,T+12000,1)
            self.assertEqual(s['items'][str(item)],1)
        self.assertFalse(s['wars'] or s['bombs'])
        self.use(a,70001,0,T+12000)

    def test_peace_does_not_clear_existing_bomb_or_stop_clock(self):
        a,s=self.fixture()
        self.incoming(a,s)
        self.mode('peace')
        s['interaction_time']=5399
        en.state(a,T+1,'session-1')
        self.assertEqual(s['progress'],4)
        self.assertEqual(s['wars'][-1]['type'],3)

    def test_switch_does_not_reset_exposure_or_retaliation(self):
        a,s=self.fixture()
        self.use(a,70002,BOT)
        war.record_hit(s,70002)
        for mode in ('peace','standard','light'):
            self.mode(mode)
            self.assertFalse(war.eligible(s,70002))
        s['interaction_time']=900
        en.state(a,T,'session-1')
        self.assertFalse(s['bombs'])
        self.mode('standard')
        s['interaction_time']=1000
        en.state(a,T,'session-1')
        self.assertEqual(len(s['bombs']),1)

    def test_rolling_limit_and_cooldown(self):
        a,s=self.fixture()
        war.record_hit(s,70002)
        s['interaction_time']=899
        self.assertFalse(war.eligible(s,70013))
        s['interaction_time']=900
        self.assertTrue(war.eligible(s,70013))
        war.record_hit(s,70013)
        s['interaction_time']=3599
        self.assertFalse(war.eligible(s,70003))
        s['interaction_time']=3600
        self.assertTrue(war.eligible(s,70003))
        self.mode('light')
        self.assertFalse(war.eligible(s,70003))
        s['interaction_time']=4500
        self.assertTrue(war.eligible(s,70003))
        self.assertFalse(war.eligible(s,70008))

    def test_bomb_window_and_heavy_limit(self):
        a,s=self.fixture()
        self.incoming(a,s)
        self.begin(a,T)
        self.finish(a,T+1)
        s['interaction_time']=7199
        self.assertFalse(war.eligible(s,70003))
        s['interaction_time']=7200
        self.assertTrue(war.eligible(s,70003))
        self.assertFalse(war.eligible(s,70008))
        new=en.state(a,s['end'],'session-1')
        self.assertTrue(war.eligible(new,70008))

    def test_protected_entrant_leaves_trap_for_next_bot(self):
        a,s=self.fixture()
        en.rules.place_trap(s,BOT,8,70013,T)
        war.record_hit(s,70002)
        self.assertNotIn(70013,self.begin(a,T)['effect_item_id_list'])
        self.assertEqual(en.rules.take_trap(s,BOT+1,8,T),70013)

    def test_trap_counts_only_once_and_blocks_direct_hit(self):
        a,s=self.fixture()
        en.rules.place_trap(s,BOT,8,70014,T)
        self.begin(a,T)
        self.begin(a,T)
        self.finish(a,T+1,4)
        self.assertEqual(s['incoming_times'],[0])
        self.assertFalse(war.strike(a,s,en.ranks(a,s,T+1),BOT,a['uid'],70002,T+1))

    def test_native_gm_offers_all_modes_and_reads_back_state(self):
        panel=Path(__file__).parents[1]/'android-server-probe/app/src/main/java/local/bh3/server19probe/gm/GmBattleTab.java'
        text=panel.read_text(encoding='utf8')
        self.assertIn('ui.button("深渊互动",()->select(2))',text)
        self.assertIn('gameplay("abyss_mode",keys[index])',text)
        self.assertIn('optString("abyss_mode","standard")',text)
        for mode in ('standard','light','peace'):
            self.assertIn('"'+mode+'"',text)
