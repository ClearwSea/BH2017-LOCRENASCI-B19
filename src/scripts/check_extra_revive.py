"""Extra-story revive checks against a disposable, unlocked save."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory


def main():
    if len(sys.argv) != 4 or not __debug__:
        raise SystemExit("check_extra_revive.py RUNTIME NATIVE UNLOCKED_SAVE")
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with TemporaryDirectory() as tmp:
        server19_portable.configure(tmp)
        import server19_stage as stage
        account = json.loads(Path(sys.argv[3]).read_bytes())
        path = Path(tmp) / 'account.json'
        account['main'].update(hcoin=29, stamina=160)
        path.write_text(json.dumps(account))
        def call(name, **params):
            return stage.response(name, account, params, account_path=path)[1]
        def revive(retry=False):
            return call('AvatarReviveReq', is_retry=retry)
        assert revive()['retcode'] == 4
        assert not call('StageBeginReq', stage_id=231101, avatar_id_list=[101,0,0])['retcode']
        assert revive(True)['retcode'] == 1
        assert revive()['retcode'] == 2 and account['main']['hcoin'] == 29
        account['main']['hcoin'] = 60
        path.write_text(json.dumps(account))
        assert revive() == {'retcode':0, 'revive_times':1}
        assert account['main']['hcoin'] == 30
        for _ in range(3):
            assert revive(True) == {'retcode':0, 'revive_times':1}
        assert account['main']['hcoin'] == 30
        assert len(json.loads(path.read_bytes())['stage_runtime']['active']['revive_audit']) == 1
        print('231101 out-of-battle, insufficient balance, 30 cost and retry x3 PASS')


if __name__ == '__main__':
    main()
