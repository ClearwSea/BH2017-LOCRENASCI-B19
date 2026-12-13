"""Run against an extracted BH2017 runtime and its matching ARM library."""
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime


def main(runtime, native):
    sys.path.insert(0, str(Path(runtime).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(native).resolve())
    import server19_portable as portable
    import server19_business_clock as clock
    from unittest.mock import patch
    local = clock.local_now
    date = datetime(2026, 12, 13, 12, tzinfo=clock.BEIJING)
    with tempfile.TemporaryDirectory() as folder, patch.object(clock, 'local_now',
            lambda now=None: local(date if now is None else now)):
        server, verified = portable.configure(folder)
        path = server.RUN / 'account.json'
        account = server.load_account()

        def write():
            path.write_text(json.dumps(account), encoding='utf8')

        def call(name, **values):
            rsp, data = server.response(name, account, values, account_path=path)
            server.proto.encode_message(rsp, data)
            return data

        account['material_list'] = [{'id': i, 'num': 9999} for i in (7033, 7091)]
        account['newbie_runtime'] = dict(login_days=3, login_active=True,
                                         last_login_date='2026-12-13')
        write()
        claim = 'TakeNewbieLoginRewardReq'
        assert call('GetNewbieReq')['login_days'] == 3
        assert call(claim, take_days=2)['retcode'] == 1
        for day in (1, 2, 3):
            assert call(claim, take_days=day)['retcode'] == 0
            assert call(claim, take_days=day)['retcode'] == 1
        assert call('GetSignInRewardReq')['retcode'] == 0
        assert call('GetSignInRewardReq')['retcode'] == 1
        pending = json.loads(path.read_bytes())['signin_pending']
        assert sorted(pending.values()) == [3, 15], pending
        for row in account['material_list']:
            if row['id'] in (7033, 7091):
                row['num'] = 9998
        write()
        call('GetNewbieReq')
        assert sorted(account['signin_pending'].values()) == [2, 14]
        for row in account['material_list']:
            if row['id'] in (7033, 7091):
                row['num'] = 100
        write()
        for _ in range(2):
            call('GetNewbieReq')
            assert 'signin_pending' not in account
            amounts = {x['id']: x['num'] for x in account['material_list']}
            assert (amounts[7033], amounts[7091]) == (102, 114)
        date = date.replace(day=12)
        assert call('GetNewbieReq')['login_days'] == 3
        date = date.replace(day=13)
        assert call('GetNewbieReq')['login_days'] == 3
        account['newbie_runtime'].update(login_days=7, has_take_days_reward_list=[1,3,4,5,6])
        account['weapon_list'].append(dict(account['weapon_list'][0], unique_id=19999))
        write()
        assert call(claim, take_days=2)['retcode'] == 0
        assert call(claim, take_days=7)['retcode'] == 0
        weapons = account['weapon_list']
        assert len({w['unique_id'] for w in weapons}) == len(weapons)
        assert [w['id'] for w in weapons[-2:]] == [20121,20303]
        assert sorted(account['newbie_runtime']['has_take_days_reward_list']) == list(range(1,8))
        print('PASS', verified, 'files, backlog, overflow, partial retry, idempotency, rollback clock, gaps, UID reuse')


if __name__ == '__main__':
    main(*sys.argv[1:])

