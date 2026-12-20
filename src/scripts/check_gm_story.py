"""Packaged B19 progression, reset safety, rotations and inventory regression.

Use an isolated level 80 fixture with three trained avatars and completed intro.
The input account is never modified. No device or network needed.
"""
from copy import deepcopy
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    if len(sys.argv) != 4 or not __debug__:
        raise SystemExit('check_gm_story.py RUNTIME NATIVE LEVEL_80_SAVE')
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        server19_portable.configure(root)
        with patch('time.time', return_value=1797678000) as clock:
            run(root, json.loads(Path(sys.argv[3]).read_bytes()), clock)


def check_capacity_catalog(account, stage_ids):
    """Exercise both sides of the capacity boundary for every repeat candidate."""
    import server19_avatar_fragments as fragments
    import server19_repeat_drops as drops
    import server19_stage as stage

    policy = drops.policy_snapshot()
    count = 0
    for sid in sorted(stage_ids):
        cfg = stage.stage_config(sid)
        fixed = stage.first_clear_drop_plan(cfg)
        original = deepcopy(fixed)
        drops.overflow(account, fixed)
        assert fixed == original
        pool = drops.candidates(cfg, policy)
        for category in ('material', 'equipment'):
            start = policy['weights']['material'] if category == 'equipment' and pool['material'] else 0
            for index, candidate in enumerate(pool[category]):
                with patch.object(drops.secrets, 'randbelow', side_effect=[start, index]) as rng:
                    plan, audit = drops.draw(cfg)
                identity = candidate['item_id']
                assert rng.call_count == 2 and plan[0]['item_id'] == identity and plan[0]['num'] == 1
                kind, meta = stage._item_metadata(identity)
                inventory = {'main': {'equipment_size_limit': 1}}
                if kind == 'material':
                    row, key = {'id': identity, 'num': meta['quantityLimit'] - 1}, 'num'
                    inventory['material_list'] = [row]
                elif kind == 'avatar_fragment':
                    row = {'avatar_id': fragments.AUDITED_IDS[identity], 'fragment': meta['quantityLimit'] - 1}
                    inventory['avatar_list'], key = [row], 'fragment'
                else:
                    assert kind in ('stigmata', 'weapon')
                initial = deepcopy(audit)
                assert drops.fit(inventory, plan, audit) == plan and audit == initial
                if kind in ('stigmata', 'weapon'):
                    inventory['weapon_list'] = [{}]
                else:
                    row[key] += 1
                before = deepcopy(inventory)
                assert drops.fit(inventory, plan, audit) == [] and inventory == before
                assert audit['capacity_skip']['item'] == plan[0]
                begin = dict(stage_id=sid, progress=cfg['maxProgress'], drop_item_list=[])
                active = dict(stage_id=sid, drop_policy=drops.SOURCE_POLICY, drop_audit=audit,
                              drop_plan=[], begin_response=begin)
                assert drops.validate_active(active, cfg)
                audit['capacity_skip']['owned'] -= 1
                assert not drops.validate_active(active, cfg)
                count += 1
    print('PASS capacity on', len(stage_ids), 'stages and', count, 'repeat candidates', flush=True)


def run(root, fixture, clock):
    import server19_gm_overlay as overlay
    import server19_gm_story as story
    import server19_spaces as sp
    import server19_gm as gm
    import server19_stage as stage
    import server19_repeat_drops as drops
    import server19_avatar_fragments as fragments
    import server19_extra_story as extra
    import server19_battle_lab as lab
    import server19_exboss_practice as practice
    import server19_protocol as proto

    path = root/'account.json'
    cfg = root/'gm-config.json'
    a = deepcopy(fixture)
    now = clock.return_value
    a['main']['stamina'] = 160
    a.pop('gm_story', None)
    a.pop('stage_runtime', None)
    team = [r['avatar_id'] for r in a['avatar_list'] if r['level'] >= 65][:3]
    assert len(team) == 3
    base = dict(action='story_edit', kind='story', chapter=1, difficulty=1)
    state = {}

    def store():
        path.write_text(json.dumps(a), encoding='utf-8')

    def send(action='story_state', **kwargs):
        request = dict(revision=state.get('revision'), **kwargs)
        reply, packets = overlay.dispatch(a, path, dict(request, action=action))
        assert reply['ok'] and json.loads(path.read_bytes()) == a
        for packet in packets:
            proto.encode_message(*packet)
        state.update(reply['story'])
        return packets

    def reject(**kw):
        before = path.read_bytes(), cfg.read_bytes() if cfg.exists() else None
        try:
            send(**kw)
        except ValueError:
            assert before == (path.read_bytes(), cfg.read_bytes() if cfg.exists() else None)
        else:
            raise AssertionError(kw)

    def enter(i):
        request = dict(stage_id=i, avatar_id_list=team)
        name, b = stage.response('StageBeginReq', a, request, account_path=path)
        assert not b['retcode'], (i, b)
        proto.encode_message(name, b)
        assert stage.response('StageBeginReq', a, request, account_path=path)[1] == b
        return b

    def win(i, b, challenges=None):
        config = stage.stage_config(i)
        raw = proto.encode_message('StageEndReqBody', dict(stage_id=i, end_status=1,
            stage_pass_time=43, scoin_reward=config['scoinReward'], avatar_exp_reward=config['avatarExpReward'],
            challenge_index_list=(list(range(len(config['challengeList']))) if challenges is None else challenges),
            drop_item_list=b['drop_item_list'],
            avatar_list=[dict(avatar_id=k, hp_percent=65, sp_percent=14, is_die=False) for k in team]))
        request = dict(body=raw, sign=stage.stage_end_signature(raw, b['sign_key']))
        name, v = stage.response('StageEndReq', a, request, account_path=path)
        assert not v['retcode'], (i, v)
        proto.encode_message(name, v)
        saved = path.read_bytes()
        assert stage.response('StageEndReq', a, request, account_path=path)[1] == v
        assert path.read_bytes() == saved
        return v

    def complete(i):
        r = stage._stage(a, i, create=True)
        r.update(is_done=True, progress=1, enter_times=0)
        return r

    def records(ids):
        return {r['id']:deepcopy(r) for r in a['stage_list'] if r['id'] in ids}

    def clear(ids):
        a['stage_list'] = [r for r in a['stage_list'] if r['id'] not in ids]
        for i in ids:
            a.get('stage_editor_stars', {}).pop(str(i), None)

    def check_rotation():
        nonlocal now
        saved = path.read_bytes()
        daily = state['rotation']['daily']
        assert len(daily) == 54 and len(state['rotation']['weekly']) == 4
        for row in daily:
            expected = set(state['rotation']['orders'][row['offset']])
            send('story_rotation', kind='daily', target=row['id'])
            gm.configure(root)
            assert row['id'] in expected == sp.daily_acts()
            assert set(state['rotation']['today']) == expected
            assert len(expected) == 13
            assert {i for i in sp.ROTATING_STAGE if sp.is_current(i)} == {
                i for i, act in sp.ROTATING_STAGE.items() if act in expected}
        for i in range(31001,31005):
            send('story_rotation', kind='weekly', target=i)
            assert sp.trial_act() == i
        conf = gm.describe(root)
        gm.save(root, dict(abyss_temperature=17, next_bosses=None), conf['effective_begin'])
        gm.configure(root)
        assert sp.trial_act() == 31004
        for kind, target in [('daily', 31002), ('weekly', 31005), ('exploration_days', True), ('trial_weeks', 4)]:
            reject(action='story_rotation', kind=kind, target=target)
        # Verify expiry on a midweek rollover, then Monday, at 04:00 Beijing.
        monday, end = gm.period(now)
        clock.return_value = monday + 2*86400 - 1
        send()
        send('story_rotation', kind='daily', target=20031)
        send('story_rotation', kind='weekly', target=31002)
        assert 20031 in sp.daily_acts() and sp.trial_act() == 31002
        clock.return_value += 1
        reject(action='story_rotation', kind='auto')
        assert gm.temporary_offset('exploration_days', clock.return_value) is None
        assert gm.temporary_offset('trial_weeks', clock.return_value) is not None
        clock.return_value = end
        assert gm.temporary_offset('trial_weeks', end) is None
        clock.return_value = now
        send()
        for k, v in [('exploration_days', 6), ('trial_weeks', 3)]:
            send('story_rotation', kind=k, target=v)
            assert gm.rotation_offset(k, end+86400) == v
        send('story_rotation', kind='auto')
        assert not any(gm.rotation_offset(k) for k in gm.ROTATION_LIMITS)
        assert gm.temperature_override() == 17 and path.read_bytes() == saved
        print('PASS rotations, 54 daily, 4 weekly, expiry, stale requests and legacy offsets', flush=True)

    store()
    send()
    assert len(state['lines']) == 27
    assert sum(len(g['stages']) for g in state['lines']) == 698
    check_rotation()
    for k in ('stage_runtime', 'openworld_runtime', 'endless_runtime', 'exboss_runtime'):
        old = deepcopy(a.get(k))
        a.setdefault(k,{})['active'] = {'id':123}
        store()
        for args in (dict(action='story_challenge',target=0), dict(action='story_rotation',kind='auto'),
                     dict(action='story_sakura',target=101), dict(base,option='reset')):
            reject(**args)
        if old is None:
            a.pop(k)
        else:
            a[k] = old
    store()
    with patch.object(lab, 'active', {'id':1}):
        reject(**base, option='reset')
    with patch.object(practice, 'mode', return_value={'active': {'id':1}}):
        reject(**base, option='reset')
    send()
    reject(**base, option='unlock', target=228101)
    reject(action='story_sakura',target=9999)
    print('PASS six battle states and scope guards', flush=True)

    clear(set(sp.CHALLENGE))
    complete(217106)
    a['kallen_challenge'] = dict(week=sp.week_index(now), difficulty=0, areas={})
    store()
    send()
    reject(action='story_challenge',target=3)
    send('story_challenge',target=1)
    for i in (228101,228102):
        assert win(i,enter(i))['challenge_list']
    old = deepcopy(a['kallen_challenge'])
    assert set(old['weekly_rewards']) == {12230,60521}
    a['kallen_challenge'].pop('reward_difficulty', None)
    a['kallen_challenge']['completed'] = 2
    store()
    send()
    assert state['challenge']['reward'] == 1
    send('story_challenge',target=0)
    for k in ('weekly_rewards','paid','pending','reward_notice'):
        assert a['kallen_challenge'].get(k) == old.get(k)
    assert not records(sp.CHALLENGE) and not a['kallen_challenge']['areas']
    assert state['challenge']['choices'] == [1,2,3]
    send('story_challenge',target=2)
    for i in (238101,238102):
        win(i,enter(i))
    assert a['kallen_challenge']['weekly_rewards'] == old['weekly_rewards']
    send()
    send('story_challenge',target=1)
    for i in (228101,228102):
        assert not win(i,enter(i))['challenge_list']
    assert a['kallen_challenge']['weekly_rewards'] == old['weekly_rewards']
    clock.return_value = gm.period(now)[1]
    send()
    assert state['challenge']['reward'] == 0
    send('story_challenge',target=2)
    for i in (238101,238102):
        assert not win(i,enter(i))['challenge_list']
    assert set(a['kallen_challenge']['weekly_rewards']) == {12240,60531}
    print('PASS space reset, legacy lock, no duplicate challenge or cross-tier weekly rewards, Monday', flush=True)

    clock.return_value = now
    a = deepcopy(fixture)
    a.pop('gm_story', None)
    a['main']['stamina'] = 160
    a['stage_runtime'] = dict(schema=1,active=None,settlements=[])
    cat = story.catalog()[0]['stages']
    story_ids = {r['id'] for r in cat if r['kind']=='story'}
    fixed = {r['id'] for r in cat if r['kind']=='extra'}
    special = extra._CONFIG['ids'] - fixed
    assert len(fixed)==177 and len(story_ids)==521 and len(special)==270
    clear(story_ids|fixed)
    for k in ('mission_runtime','mission_data'):
        a.pop(k,None)
    store()
    send()
    untouched = records(special)
    balance = deepcopy(a['main'])
    send(**base,option='all')
    assert len(records(story_ids))==521
    assert records(special)==untouched and not records(fixed)
    send(**base,option='restore')
    assert not records(story_ids) and not a['mission_runtime']['claimed_ids']
    send(**base,option='unlock',target=10136)
    assert 10136 in {v['id'] for v in stage.available_stage_list(a)}
    assert not stage._stage(a,10136)
    send(**base,option='restore')
    for chapter in (1,2,4,7):
        kw = dict(base,kind='extra',chapter=chapter)
        send(**kw,option='chapter')
        assert set(records(fixed)) == {r['id'] for r in cat if r['kind']=='extra' and r['editor_chapter_id']==chapter}
        send(**kw,option='restore')
        assert not records(fixed)
    for sid,scope in sp.EX_STARS.items():
        kw=dict(base,kind='extra',chapter=4,difficulty=2)
        send(**kw,option='unlock',target=sid)
        assert sid in {v['id'] for v in stage.available_stage_list(a)}
        assert sum(len(v.get('challenge_index_list',[])) for v in records(scope).values())>=10
        send(**kw,option='restore')
    assert records(special)==untouched and a['main']==balance
    print('PASS 521 story, 177 fixed extras, 270 excluded, EX star gates and restore',flush=True)
    kw=dict(base,kind='extra')
    sid=210101
    b=enter(sid)
    assert b['progress']==0 and b['drop_item_list']
    v=win(sid,b,[0])
    assert len(v['challenge_list']) == 1
    send()
    send(**kw, option='max')
    send(**kw, option='restore')
    assert stage._stage(a,sid)['challenge_index_list'] == [0]
    send()
    send(**kw,option='reset')
    assert not stage._stage(a,sid)['is_done'] and stage._stage(a,sid)['enter_times']==1
    b=enter(sid)
    assert b['progress']==1
    assert [v['challenge_index'] for v in win(sid,b)['challenge_list']] == [1,2]
    send()
    send(**kw,option='restore')
    assert stage._stage(a,sid)['enter_times']==2 and stage._stage(a,sid)['is_done']
    send('story_sakura',target=201)
    assert state['sakura']['cycle']==2 and state['sakura']['current']==201
    send('story_sakura',target=101)
    assert state['sakura']['cycle']==1 and state['sakura']['current']==101
    print('PASS replay after reset, quotas, Sakura',flush=True)

    for sid,item,draw,index in [(210101,4001,0,0),(220107,10403,0,1),
                               (210101,20004,49,0),(210102,30016,49,0),(10101,4001,0,0)]:
        a = deepcopy(fixture)
        a['stage_runtime']=dict(schema=1,active=None,settlements=[])
        a['main']['stamina']=160
        for i in extra._CONFIG['ids']|story_ids:
            complete(i)
        if item in (20004,30016):
            a['main']['equipment_size_limit']=len(a['weapon_list'])+len(a['stigmata_list'])
        elif item==10403:
            next(r for r in a['avatar_list'] if r['avatar_id']==fragments.AUDITED_IDS[item])['fragment']=2999
        else:
            a['material_list']=[r for r in a['material_list'] if r['id']!=item]+[dict(id=item,num=stage._item_metadata(item)[1]['quantityLimit'])]
        store()
        original=drops.draw
        def roll(config):
            with patch.object(drops.secrets,'randbelow',side_effect=[draw,index]):
                return original(config)
        with patch.object(drops,'draw',side_effect=roll) as rng:
            reply=enter(sid)
            assert rng.call_count==1 and reply['drop_item_list']==[]
        assert a['stage_runtime']['active']['drop_audit']['capacity_skip']['item']['item_id']==item
        assert (root/'repeat-full').is_file()
        win(sid,reply)
    # A concurrent GM grant after Begin can fill a stack before settlement.
    a['material_list'] = [v for v in a['material_list'] if v['id'] != 4001]
    store()
    with patch.object(drops, 'draw', side_effect=roll):
        reply = enter(10101)
    assert reply['drop_item_list'][0]['item_id'] == 4001
    a['material_list'].append(dict(id=4001,num=stage._item_metadata(4001)[1]['quantityLimit']))
    store()
    win(10101,reply)
    receipt = a['stage_runtime']['settlements'][-1]
    assert not receipt['accepted_drops'] and receipt['drop_audit']['full_at_end'] == reply['drop_item_list']
    clear({210101})
    a['material_list']=[v for v in a['material_list'] if v['id']!=3002]+[dict(id=3002,num=stage._item_metadata(3002)[1]['quantityLimit'])]
    store()
    before=path.read_bytes()
    assert stage.response('StageBeginReq',a,dict(stage_id=210101,avatar_id_list=team),account_path=path)[1]['retcode']==6
    assert before==path.read_bytes()
    print('PASS repeat capacity, retries, fixed reward preflight',flush=True)


    check_capacity_catalog(fixture, story_ids | extra._CONFIG['ids'])

    # Two consoles can confirm against the same snapshot. Exactly one must commit.
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    a = deepcopy(fixture)
    a.pop('gm_story', None)
    a['stage_runtime'] = dict(schema=1, active=None, settlements=[])
    store()
    send()
    snapshot = deepcopy(a)
    baseline = path.read_bytes()
    request = dict(base, option='reset', revision=state['revision'])
    for payload in [request, dict(action='story_rotation', kind='weekly', target=31003,
                                  revision=state['revision'])]:
        before_cfg = cfg.read_bytes()
        try:
            with patch('os.replace', side_effect=OSError('simulated disk failure')):
                overlay.dispatch(a, path, payload)
        except OSError:
            pass
        else:
            raise AssertionError('failed replacement must not be acknowledged')
        assert a == snapshot and path.read_bytes() == baseline and cfg.read_bytes() == before_cfg
    barrier = Barrier(2)

    def submit(_):
        barrier.wait(timeout=10)
        try:
            result, _ = overlay.dispatch(a, path, deepcopy(request))
            return result['ok']
        except ValueError as e:
            assert '刷新' in str(e), str(e)
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [False, True]
    assert json.loads(path.read_bytes()) == a
    send()
    send(**base, option='restore')
    before = {v['id']: v for v in snapshot['stage_list'] if v['id'] in story_ids}
    assert records(story_ids) == before
    assert a.get('stage_editor_stars', {}) == snapshot.get('stage_editor_stars', {})
    assert a['main'] == snapshot['main']
    print('PASS failed writes, stale concurrent confirmations, restore and balances', flush=True)

    # The new control must not drop an outstanding in-game challenge award.
    a = deepcopy(fixture)
    a['stage_runtime'] = dict(schema=1, active=None, settlements=[])
    clear(set(sp.CHALLENGE))
    complete(217106)
    complete(228102)
    a['kallen_challenge'] = dict(week=sp.week_index(now), difficulty=1, areas={})
    ch = a['kallen_challenge']
    with patch.object(stage, '_grant_drops', side_effect=ValueError('capacity exceeded')):
        sp.milestones(a, ch, 1, 801)
        assert ch['pending'] == [12230]
        store()
        send()
        send('story_challenge', target=0)
    assert a['kallen_challenge']['pending'] == [12230] and not records(sp.CHALLENGE)
    sp.deliver(a, a['kallen_challenge'])
    assert a['kallen_challenge']['pending'] == []
    delivered = deepcopy(a)
    sp.deliver(a, a['kallen_challenge'])
    assert delivered == a
    print('PASS reset while reward pending, exactly one delivery', flush=True)

    # Jump forward then replay every Sakura part in reverse on one isolated account.
    a = deepcopy(fixture)
    a['stage_runtime'] = dict(schema=1, active=None, settlements=[])
    a.pop('openworld_runtime', None)
    a.pop('openworld_data', None)
    a.pop('openworld_editor_skipped', None)
    store()
    send()
    items = [v['id'] for v in state['sakura']['parts']]
    assert len(items) == 37
    original = deepcopy(a['main'])
    for sid in reversed(items):
        send('story_sakura', target=sid)
        assert state['sakura']['current'] == sid and state['sakura']['done'] == items.index(sid)
        assert a['main'] == original
    print('PASS all 37 Sakura tasks and no direct rewards on jump', flush=True)


if __name__ == '__main__':
    main()
