"""Chapter 8 state, using no published or personal saves."""
import os
import sys
import unittest
from unittest.mock import patch

if os.environ.get('BH3_TEST_RUNTIME'):
    sys.path.insert(0, os.environ['BH3_TEST_RUNTIME'])
    import server19_spaces as spaces


@unittest.skipUnless(os.environ.get('BH3_TEST_RUNTIME'), 'requires generated runtime')
class SpaceTests(unittest.TestCase):
    def setUp(self):
        self.now = 1797678000
        clock = patch.object(spaces.time, 'time', return_value=self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.account = dict(main=dict(level=80), stage_list=[],
                            avatar_list=[dict(avatar_id=i, level=80, weapon_unique_id=100+i,
                                              stigmata_unique_id_1=200+i) for i in range(1,11)])
        self.state = spaces.refresh(self.account, self.now)
        self.state['difficulty'] = 1

    def team(self, ids, level=228101):
        return spaces.check(self.account, level, ids, 0)

    def clear(self, ids, level=228101):
        active = dict(stage_id=level, avatar_id_list=ids,
                      space_gear=spaces.equipment(self.account,ids)[1:])
        body = dict(challenge_index_list=[1], avatar_list=[
            dict(avatar_id=ids[0], hp_percent=40, sp_percent=15)])
        spaces.settle(self.account, active, body, True)

    def unlock(self):
        self.account['stage_list'].append(dict(id=217106,progress=1,is_done=True))

    def test_gates(self):
        self.assertEqual((len(spaces.CHALLENGE),len(spaces.TRIALS)), (48,60))
        self.assertFalse(spaces.unlocked(self.account, 1))
        self.unlock()
        self.assertTrue(spaces.unlocked(self.account, 1))
        self.assertFalse(spaces.unlocked(self.account, 2))
        self.assertTrue(self.team([1,2]))
        self.account['avatar_list'][0]['level'] = 29
        self.assertTrue(self.team([1,2,3]))

    def test_locks_and_recovery(self):
        self.unlock()
        self.clear([1,2,3])
        self.assertEqual(self.team([1,2,3]), 0)
        self.assertTrue(self.team([1,2,3],228201))
        self.assertEqual(self.team([4,5,6],228201), 0)
        v = self.account['avatar_list'][3]
        v['weapon_unique_id'] = 101
        self.assertTrue(self.team([4,5,6],228201))
        v.update(weapon_unique_id=104, stigmata_unique_id_1=201)
        self.assertTrue(self.team([4,5,6],228201))
        self.clear([4,5,6])
        self.assertTrue(self.team([5,6,7]))
        first = self.state['areas']['801']['avatar_list'][0]
        spaces.recover(first,1,self.now+3601)
        spaces.recover(first,1,self.now+3602)
        self.assertEqual((first['hp_percent'],first['sp_percent']), (46,15))

    def test_rollover(self):
        self.unlock()
        self.clear([1,2,3],228206)
        self.account['stage_list'].extend([dict(id=228206),dict(id=231131,enter_times=2)])
        self.account['stage_runtime'] = dict(active=dict(stage_id=228206))
        spaces.refresh(self.account,self.now+604800)
        self.assertEqual(self.state['difficulty'],1)
        self.account['stage_runtime']['active'] = None
        spaces.refresh(self.account,self.now+604800)
        self.assertEqual(self.state['difficulty'],0)
        self.assertEqual(self.state['areas'],{})
        self.assertEqual(self.state['paid'],{'228206':[1]})
        self.assertTrue(spaces.unlocked(self.account,2))
        self.assertEqual([r['id'] for r in self.account['stage_list']], [217106,231131])
        self.assertEqual(self.account['stage_list'][1]['enter_times'], 0)

    def test_weekly_reward_retry(self):
        reward = dict(scoin=6000, hcoin=10, items={7208:11})
        self.account['main'].update(hcoin=0, scoin=0)
        self.account['stage_list'].append(dict(id=228102, is_done=True))
        with patch.dict(spaces.MILESTONES, {12230:(1,801,228102,1,reward)},clear=True):
            with patch.object(spaces.stage,'_grant_drops',side_effect=ValueError('full')):
                spaces.milestones(self.account, self.state, 1, 801)
                spaces.milestones(self.account, self.state, 1, 801)
            self.assertEqual(self.state['pending'], [12230])
            self.assertEqual(self.account['main']['hcoin'], 0)
            spaces.refresh(self.account, self.now + 604800)
            with patch.object(spaces.stage,'_grant_drops') as grant:
                spaces.deliver(self.account, self.state)
                spaces.deliver(self.account, self.state)
                grant.assert_called_once()
            self.assertEqual(self.state['pending'], [])
            self.assertEqual(self.account['main']['hcoin'], 10)

    def test_only_reached_spaces_have_team_snapshots(self):
        self.unlock()
        def areas():
            return [v['area_id'] for v in spaces.snapshot(self.account)[1]['challenge_area_list']]
        for d, last in ((1,228106), (2,238106), (3,248106)):
            self.state['difficulty'] = d
            self.assertEqual(areas(), [801])
            self.account['stage_list'].append(dict(id=last, is_done=True, progress=1))
            self.assertEqual(areas(), [801,802])
            self.account['stage_list'].append(dict(id=last+100, is_done=True, progress=1))
            self.assertEqual(areas(), spaces.AREAS[d])

    def test_combined_receipt_only_for_actual_grants(self):
        import json
        import tempfile
        from pathlib import Path
        self.account['main'].update(hcoin=0, scoin=0)
        self.account['stage_list'].extend([
            dict(id=228101, is_done=True, challenge_index_list=[0,1,2]),
            dict(id=228102, is_done=True, challenge_index_list=[0])])
        catalog = {12230:(1,801,228102,1,dict(scoin=6000,hcoin=10,items={7208:11})),
                   60521:(1,801,None,4,dict(scoin=7500,hcoin=0,items={7208:13}))}
        with tempfile.TemporaryDirectory() as scratch, patch.dict(spaces.MILESTONES, catalog, clear=True):
            directory = Path(scratch)
            with patch.object(spaces.stage,'_grant_drops',side_effect=ValueError('full')):
                spaces.milestones(self.account, self.state, 1,801)
            self.assertNotIn('reward_notice',self.state)
            self.state['pending'].clear()
            self.state['weekly_rewards'].clear()
            with patch.object(spaces.stage,'_grant_drops') as grant:
                spaces.milestones(self.account, self.state, 1,801)
                spaces.milestones(self.account, self.state, 1,801)
                self.assertEqual(grant.call_count, 2)
            spaces.publish(self.account,directory)
            path = directory/'space-reward-ready.json'
            notice = json.loads(path.read_bytes())
            self.assertEqual(notice['source'],'通关奖励  ·  空间同步奖励')
            self.assertEqual([r['num'] for r in notice['rows']], [13500,10,24])
            spaces.publish(self.account,directory)
            self.assertEqual(notice,json.loads(path.read_bytes()))
            seen = directory/'space-reward-seen'
            seen.write_text('stale')
            spaces.acknowledge(self.account,directory)
            self.assertIn('reward_notice', self.state)
            seen.write_text(notice['token'])
            spaces.acknowledge(self.account,directory)
            self.assertNotIn('reward_notice', self.state)
            self.assertEqual(self.account['main']['scoin'], 13500)

    def test_gold_limit_delays_entire_reward(self):
        from server19_account_maintenance import SCOIN_LIMIT
        reward = dict(scoin=6000, hcoin=10, items={7208:11})
        self.account['main'].update(hcoin=0, scoin=SCOIN_LIMIT-5999)
        self.state['pending'] = [12230]
        with patch.dict(spaces.MILESTONES, {12230:(1,801,228102,1,reward)},clear=True):
            with patch.object(spaces.stage, '_grant_drops'):
                spaces.deliver(self.account, self.state)
                self.assertEqual(self.state['pending'], [12230])
                self.assertNotIn('reward_notice', self.state)
                self.assertEqual(self.account['main']['hcoin'], 0)
                self.account['main']['scoin'] -= 1
                spaces.deliver(self.account, self.state)
                spaces.deliver(self.account, self.state)
                self.assertEqual(self.account['main']['scoin'], SCOIN_LIMIT)
                self.assertEqual(self.account['main']['hcoin'], 10)
                self.assertEqual(self.state['pending'], [])

    def test_strict_extra_metadata(self):
        for i, expected in [(210101,1), (220101,2), (230101,3), (228101,1), (248101,3)]:
            self.assertEqual(spaces.difficulty(i), expected)
        row = dict(levelId=220191, difficulty=2, type=7, displayDropList=[0], dropList='0',
                   unlockStarNum=0, enterTimes=3, resetTimes=4)
        for bad in (dict(type=1), dict(difficulty=3), dict(levelId=220101),
                    dict(displayDropList=[0,1]), dict(dropList='1'), dict(enterTimes=0)):
            with self.assertRaises(ValueError):
                spaces.validate_level(dict(row, **bad))
        spaces.validate_level(row)
        self.assertEqual(row['displayDropList'], [])
