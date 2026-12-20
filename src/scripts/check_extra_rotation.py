"""Run against packaged runtime, native library and a level 80 fixture."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch


def main():
    if len(sys.argv) != 4 or not __debug__:
        raise SystemExit('check_extra_rotation.py RUNTIME NATIVE SAVE (without -O)')
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        server19_portable.configure(root)
        with patch('time.time', return_value=1797678000):
            check(root, json.loads(Path(sys.argv[3]).read_bytes()))


def check(root, account):
    import server19_gm as gm
    import server19_spaces as sp
    import server19_extra_story as extra
    import server19_gm_overlay as overlay
    import server19_stage as stage
    import server19_protocol as proto
    path = root / 'account.json'
    for i in extra._CONFIG['ids']:
        if i not in sp.ROTATING_STAGE and i not in sp.TRIALS:
            stage._stage(account,i,create=True).update(progress=1,is_done=True)
    snapshot = json.dumps(account)
    path.write_text(snapshot)
    settings = root / 'gm-config.json'
    settings.write_text(json.dumps(dict(schema=1, abyss_temperature=333, exboss_overrides={})))
    gm.configure(root)
    week = gm.describe(root)['effective_begin']
    gm.save(root, dict(abyss_temperature=333, abyss_mode='light', next_bosses=[201,501,601]), week)
    # Opening GM initializes the existing shop cache before any settings change.
    overlay.dispatch(account, path, dict(action='state'))
    snapshot = path.read_text()
    original = gm.describe(root)
    daily = [sp.daily_acts(1797678000+i*86400) for i in range(7)]
    weekly = [sp.trial_act(1797678000+i*604800) for i in range(4)]

    def change(key, value, begin=week):
        request = dict(action='gameplay', option=key, value=value, effective_begin=begin)
        reply, packets = overlay.dispatch(account, path, request)
        assert reply['ok'] and reply['gameplay'][key] == value and not packets
        gm.configure(root)
        assert gm.rotation_offset(key) == value

    seen = set()
    for day in range(7):
        change('exploration_days', day)
        for offset in range(4):
            change('trial_weeks', offset)
            assert sp.trial_act() == weekly[offset] and sp.daily_acts() == daily[day]
            rows = {r['id'] for r in stage.available_stage_list(account)}
            expected = {i for i, act in sp.ROTATING_STAGE.items() if act in daily[day]}
            assert len(expected) == 39 and rows.intersection(sp.ROTATING_STAGE) == expected
            assert sp.rotation_key() == (frozenset(daily[day]), weekly[offset])
            packets = extra.rotation_packets(account)
            assert [name for name,_ in packets] == ['GetStageDataRsp','GetExtraStoryDataRsp']
            for packet in packets:
                proto.encode_message(*packet)
            assert {r['id'] for r in packets[0][1]['stage_list']}.intersection(sp.ROTATING_STAGE) == expected
            seen.update(expected)
            acts = {r['act_id'] for ch in (1,2) for r in extra.response(
                'GetExtraStoryActivityActReq', account, {'chapter_id':ch})[1]['act_list']}
            assert acts.intersection(sp.ROTATING_STAGE.values()) == daily[day]
            assert acts.intersection(weekly) == {weekly[offset]}
    assert seen == set(sp.ROTATING_STAGE)
    before = settings.read_bytes()
    for key, bad in [('trial_weeks',4), ('exploration_days',7), ('trial_weeks',-1),
                     ('trial_weeks',False), ('exploration_days','1'), ('trial_weeks',1.0)]:
        try:
            change(key, bad)
        except ValueError:
            assert settings.read_bytes() == before
        else:
            raise AssertionError(bad)
    for active, begin in [(True,week),(False,week-604800)]:
        state = {'stage_runtime':{'active':{'stage_id':220168}}} if active else {}
        try:
            overlay.save_gameplay(path, state, dict(option='trial_weeks',value=0,effective_begin=begin))
        except ValueError:
            assert settings.read_bytes() == before
        else:
            raise AssertionError('accepted stale or mid-battle request')
    overlay.save_gameplay(path, account, dict(option='temperature',value=333,effective_begin=week))
    assert sp.daily_acts() == daily[6] and sp.trial_act() == weekly[3]
    change('exploration_days',0)
    change('trial_weeks',0)
    assert gm.describe(root) == original
    final = json.loads(path.read_bytes())
    initial = json.loads(snapshot)
    assert final == initial, [k for k in set(final)|set(initial) if final.get(k)!=initial.get(k)]
    print('28 combinations, 162 stages, active/stale/invalid rejection, legacy save, auto restore PASS')


if __name__ == '__main__':
    main()
