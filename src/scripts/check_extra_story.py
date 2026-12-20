"""Exercise the generated runtime against a disposable copy of a level 80 test save.

Supply runtime directory, libil2cpp.so and a test save with nine trained avatars.
No personal save or machine-specific paths are included in this test.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

def main():
    if (len(sys.argv) != 4 and not (len(sys.argv) == 5 and sys.argv[4] == '--tiers')) or not __debug__:
        raise SystemExit('Run without -O: check_extra_story.py RUNTIME NATIVE TEST_SAVE [--tiers]')
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with tempfile.TemporaryDirectory() as scratch:
        w = Path(scratch)
        server19_portable.configure(w / 'save')
        import server19_spaces as sp, server19_stage as s, server19_extra_story as extra, server19_protocol as proto
        a = json.loads(Path(sys.argv[3]).read_bytes())
        assert len(extra._CONFIG['ids']) == 447
        a.pop('stage_runtime', None)
        a['stage_list'] = [r for r in a['stage_list'] if r['id'] not in sp.CHALLENGE and r['id'] not in sp.TRIALS and (r['id'] != 217106)]
        a.pop('kallen_challenge', None)
        a['main']['stamina'] = 160
        teams = [v['avatar_id'] for v in a['avatar_list'] if v['level'] >= 65]
        assert not sp.unlocked(a, 1)
        for i in range(217101, 217107):
            r = s._stage(a, i, create=True)
            r.update(is_done=True, progress=1)
        path = w / 'local.json'
        path.write_text(json.dumps(a))

        # The server difficulty preference is distinct from the client frenzy chip.
        before = json.loads(path.read_bytes())
        initial = extra.response('GetExtraStoryDataReq', a)[1]['is_dynamic_hard_lv']
        for expected in (not initial, initial):
            reply = extra.response('SwitchDynamicHardLvReq', a, account_path=path)
            assert reply == ('SwitchDynamicHardLvRsp', dict(retcode=0, is_dynamic_hard_lv=expected))
            proto.encode_message(*reply)
            saved = json.loads(path.read_bytes())
            snapshot = extra.response('GetExtraStoryDataReq', saved)
            assert snapshot[1]['is_dynamic_hard_lv'] is expected
            proto.encode_message(*snapshot)
            assert all(saved.get(k) == before.get(k) for k in ('main', 'stage_list', 'material_list'))
        print('Dynamic difficulty toggle, reload and restore PASS', flush=True)

        def select(d, ok):
            r = extra.response(sp.RESET, a, dict(chapter_id=8, difficulty=d), account_path=path)
            assert (r[1]['retcode'] == 0) == ok, r
            proto.encode_message(*sp.snapshot(a))

        def play(i, team):
            a['main']['stamina'] = 160
            path.write_text(json.dumps(a))
            req = dict(stage_id=i, avatar_id_list=team)
            n, b = s.response('StageBeginReq', a, req, account_path=path)
            assert not b['retcode'], (i, team, b)
            assert s.response('StageBeginReq', a, req, account_path=path)[1] == b
            raw = proto.encode_message('StageEndReqBody', dict(stage_id=i, end_status=1, stage_pass_time=43, scoin_reward=s.stage_config(i)['scoinReward'], avatar_exp_reward=s.stage_config(i)['avatarExpReward'], challenge_index_list=list(range(len(s.stage_config(i)['challengeList']))), drop_item_list=b['drop_item_list'], avatar_list=[dict(avatar_id=j, hp_percent=70, sp_percent=20, is_die=False) for j in team if j]))
            req = dict(body=raw, sign=s.stage_end_signature(raw, b['sign_key']))
            n, res = s.response('StageEndReq', a, req, account_path=path)
            assert not res['retcode'], (i, res)
            bal = a['main']['hcoin']
            assert s.response('StageEndReq', a, req, account_path=path)[1] == res and a['main']['hcoin'] == bal
            proto.encode_message(n, res)
            return res
        if "--tiers" in sys.argv:
            import server19_extra_achievements as ach
            high = {i for r in extra._CONFIG['acts'] if r['areaId']//100 in (1,2,4) and r['actType'] in (1,3)
                    for i in r['stageIdList'] if i >= 220000}
            assert len(high) == 94 and len(ach.CATALOG) == 162
            a.pop('stage_runtime', None)
            a.pop('extra_achievement_runtime', None)
            a['stage_list'] = []
            path.write_text(json.dumps(a))
            assert extra.claim_group_rewards(a, 10102, path)['retcode'] != 0
            assert not high.intersection(r['id'] for r in s.available_stage_list(a))
            fixed = {i for r in extra._CONFIG['acts'] if r['actType']==2 for i in r['stageIdList']}
            assert len(fixed)==22
            for i in extra._CONFIG['ids']:
                if i < 220000 and i not in sp.TRIALS and i not in sp.ROTATING_STAGE and i not in fixed:
                    s._stage(a, i, create=True).update(progress=1, is_done=True)
            multi = 0
            for i in sorted(high):
                config = s.stage_config(i)
                assert i in {r['id'] for r in s.available_stage_list(a)}, i
                slots = teams[:3]
                if config['teamNum'] > 1:
                    multi += 1
                    slots = [v for avatar in teams[:config['teamNum']] for v in (avatar,0,0)]
                    assert s._begin(a, dict(stage_id=i,avatar_id_list=teams[:3]))[1]['retcode'] == 13
                assert len(play(i, slots)['challenge_list']) == len(config['challengeList'])
                assert not play(i, slots)['challenge_list']
                if i % 5 == 0:
                    print('tiers', i, flush=True)
            assert multi == 7
            for i in sorted(fixed):
                cfg = s.stage_config(i)
                slots = [teams[0],0,0,teams[1],0,0] if i == 224115 else teams[:3]
                assert i in {r['id'] for r in s.available_stage_list(a)}, i
                assert len(play(i, slots)['challenge_list']) == len(cfg['challengeList'])
                if i < 220000:
                    mid = next(m for m,r in ach.CATALOG.items() if r['stage_id']==i)
                    assert not ach.claim(a,mid)['retcode'] and ach.claim(a,mid)['retcode']
                    path.write_text(json.dumps(a))
            groups = {v['group_id'] for v in ach.CATALOG.values() if v['stage_id'] in high}
            assert len(groups) == 18
            for gid in sorted(groups):
                result = extra.claim_group_rewards(a, gid, path)
                assert not result['retcode'], (gid,result)
                proto.encode_message('GetExtraStoryAchieveRewardRsp', result)
                before = path.read_bytes()
                extra.claim_group_rewards(a, gid, path)
                assert before == path.read_bytes()
            assert len(a['extra_achievement_runtime']['claimed_ids']) == 110
            print('94 stages x2, 22 hidden/EX, 110 claims PASS', flush=True)
            from server19_business_clock import day_bounds
            start = day_bounds()[0]
            seen = set()
            for day in range(7):
                now = start + day*86400
                with patch('time.time', return_value=now):
                    today = sp.daily_acts()
                    assert len(today)==13 and today == sp.daily_acts(now+86399)
                    assert not today.intersection(sp.daily_acts(now-1))
                    current = {i for i in sp.ROTATING_STAGE if sp.is_current(i)}
                    assert len(current)==39
                    assert current == {r['id'] for r in s.available_stage_list(a) if r['id'] in sp.ROTATING_STAGE}
                    off = next(i for i in sp.ROTATING_STAGE if i not in current)
                    assert s._begin(a,dict(stage_id=off,avatar_id_list=teams[:3]))[1]['retcode']==7
                    for name in ('GetExtraStoryDataReq','GetExtraStoryActivityActReq'):
                        for chapter in (1,2):
                            response = extra.response(name,a,dict(chapter_id=chapter))
                            proto.encode_message(*response)
                            body = response[1]
                            acts = body['act_list'] if 'act_list' in body else [
                                act for ch in body['chapter_list'] if ch['chapter_id']==chapter
                                for area in ch['area_list'] for act in area['act_list']]
                            actual = {v['act_id'] for v in acts if v['act_id'] in sp.ROTATING_STAGE.values()}
                            assert actual == {v for v in today if v//1000 == 19+chapter}
                    for i in sorted(current - seen):
                        play(i, teams[:3])
                        seen.add(i)
                    print('day',day,len(seen),flush=True)
            assert seen == set(sp.ROTATING_STAGE)
            print('162 rotating stages PASS')
            return
        select(2, False)
        for d in [1, 2, 3]:
            select(d, True)
            select(d % 3 + 1, False)
            for i, (difficulty, area) in sorted(sp.CHALLENGE.items()):
                if d != difficulty:
                    continue
                offset = (area - 801) * 3
                if area > 801:
                    assert sp.check(a, i, teams[:3], 0)
                play(i, teams[offset:offset + 3])
                assert not play(i, teams[offset:offset + 3])['challenge_list']
            print('difficulty', d, 'ok', len(a['kallen_challenge']['weekly_rewards']), a['kallen_challenge']['pending'])
            assert len(a['kallen_challenge']['weekly_rewards']) == len(sp.AREAS[d]) * 6 and (not a['kallen_challenge']['pending'])
            a['kallen_challenge']['week'] -= 1
            sp.refresh(a, int(sp.time.time()))
            assert not any((r['id'] in sp.CHALLENGE for r in a['stage_list']))
            path.write_text(json.dumps(a))
        select(1, True)
        assert not play(228101, teams[:3])['challenge_list']
        seen = set()
        now = int(sp.time.time())
        for week in range(4):
            with patch.object(sp.time, 'time', return_value=now + week * 604800):
                acts = extra.response('GetExtraStoryActivityActReq', a, {'chapter_id':2})[1]['act_list']
                active = [r['act_id'] for r in acts if 31001 <= r['act_id'] <= 31004]
                assert active == [sp.trial_act()]
                seen.update(active)
                for i in sorted(sp.TRIALS):
                    team = list(s.STORY_TRIAL_AVATARS[i])
                    if 31001 + (i % 100 - 31)//5 != active[0]:
                        assert sp.check(a, i, team, 0) == 7
                        continue
                    play(i, team)
                    play(i, team)
        assert seen == {31001,31002,31003,31004}
        print('108 stages x2 PASS')
if __name__ == '__main__':
    main()
