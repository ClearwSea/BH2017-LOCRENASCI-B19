"""Replay fast-mode transactions on a disposable unlocked, three-star save."""
import json
import os
import sys
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory


def main():
    if len(sys.argv) != 4 or not __debug__:
        raise SystemExit('check_fast_mode.py RUNTIME NATIVE THREE_STAR_SAVE')
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with TemporaryDirectory() as tmp:
        server19_portable.configure(tmp)
        run(Path(tmp) / 'account.json', Path(sys.argv[3]).read_bytes())


def run(path, fixture):
    import server19_protocol as proto
    import server19_stage as stage
    import server19_battle_session as session

    def prepare(count):
        a = json.loads(fixture)
        a['main']['stamina'] = 160
        a['material_list'] = [m for m in a['material_list'] if m['id'] != 9007]
        if count:
            a['material_list'].append(dict(id=9007, num=count))
        return a

    def call(name, **params):
        raw = proto.encode_message(name, params)
        return stage.response(name, a, proto.decode_message(name, raw), account_path=path)[1]

    def chips():
        saved = json.loads(path.read_bytes())
        assert saved['material_list'] == a['material_list']
        return sum(m['num'] for m in saved['material_list'] if m['id'] == 9007)

    teams = {220107: [302,301,104], 220106: [101,0,0,102,0,0,103,0,0],
             231101: [101,102,103], 10101: [101,102,103]}
    cases = 0
    for sid, flag, count, status in product(teams, (None, False, True), (0, 1, 5), (0, 1, 3, 4)):
        a = prepare(count)
        path.write_text(json.dumps(a))
        before = path.read_bytes()
        req = dict(stage_id=sid, avatar_id_list=teams[sid])
        if flag is not None:
            req['is_fast_pass_stage'] = flag
        if sid == 220107 and flag is None:
            assert proto.encode_message('StageBeginReq', req).hex() == '08cbb70d10ae0210ad021068'
        b = call('StageBeginReq', **req)
        assert call('StageBeginReq', **req) == b
        cases += 1
        if flag and not count:
            assert b['retcode'] == 22 and path.read_bytes() == before
            continue
        assert not b['retcode'], (req, b)
        cfg = stage.stage_config(sid)
        assert a['main']['stamina'] == 160 - cfg['staminaCost']
        left = count - int(bool(flag))
        assert chips() == left
        snapshots = dict(stage.notification_snapshot(a))
        if flag:
            rows = snapshots['GetEquipmentDataRsp']['material_list']
            assert [m['num'] for m in rows if m['id'] == 9007] == [left]
        changed = dict(req, is_fast_pass_stage=not flag)
        assert call('StageBeginReq', **changed)['retcode'] != 0
        assert chips() == left
        if not status:
            for _ in range(2):
                session.recover(a, path, 'restart')
        else:
            body = dict(stage_id=sid, end_status=status, stage_pass_time=43)
            if status == 1:
                body.update(scoin_reward=cfg['scoinReward'], avatar_exp_reward=cfg['avatarExpReward'],
                            challenge_index_list=list(range(len(cfg['challengeList']))),
                            drop_item_list=b['drop_item_list'],
                            avatar_list=[dict(avatar_id=i,hp_percent=70,sp_percent=20,is_die=False)
                                         for i in teams[sid] if i])
            raw = proto.encode_message('StageEndReqBody', body)
            for _ in range(2):
                assert not call('StageEndReq', body=raw, sign=stage.stage_end_signature(raw,b['sign_key']))['retcode']
        assert not a['stage_runtime']['active'] and chips() == left
    for reason in ('stars', 'level', 'stamina', 'wrong_chapter', 'duplicate'):
        a = prepare(1)
        sid = 224105 if reason == 'wrong_chapter' else 231101
        if reason == 'stars':
            next(v for v in a['stage_list'] if v['id'] == sid)['challenge_index_list'] = [0,1]
        if reason == 'level':
            a['main']['level'] = 34
        if reason == 'stamina':
            a['main']['stamina'] = 0
        if reason == 'duplicate':
            a['material_list'].append(dict(id=9007,num=1))
        path.write_text(json.dumps(a))
        before = path.read_bytes()
        result = call('StageBeginReq', stage_id=sid, avatar_id_list=teams[231101], is_fast_pass_stage=True)
        assert result['retcode'] == (4 if reason == 'stamina' else 22), (reason,result)
        assert before == path.read_bytes()
        cases += 1
    # Race two copies of one request for the last chip. All callers must
    # observe one committed plan, even before client inventory refresh.
    from concurrent.futures import ThreadPoolExecutor
    from unittest.mock import patch
    a = prepare(1)
    path.write_text(json.dumps(a))
    before = path.read_bytes()
    req = dict(stage_id=231101, avatar_id_list=teams[231101], is_fast_pass_stage=True)
    with patch.object(stage, '_save', side_effect=OSError('test write failure')):
        assert call('StageBeginReq', **req)['retcode'] != 0
        assert path.read_bytes() == before and chips() == 1
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: call('StageBeginReq', **req), range(2)))
    assert first == second and not first['retcode']
    assert chips() == 0 and a['main']['stamina'] == 130
    crystal = a['main']['hcoin']
    assert call('AvatarReviveReq', is_retry=False)['retcode'] == 0
    assert call('AvatarReviveReq', is_retry=True)['retcode'] == 0
    assert a['main']['hcoin'] == crystal - 30 and chips() == 0
    assert a['stage_runtime']['active']['fast_mode']['cost'] == 1
    session.recover(a, path, 'restart')
    assert not call('StageBeginReq', stage_id=231101, avatar_id_list=teams[231101])['retcode']
    assert 'fast_mode' not in a['stage_runtime']['active'] and chips() == 0
    print(cases, 'fast mode cases plus rollback, concurrency, revive and next battle PASS')


if __name__ == '__main__':
    main()
