import os,sys,json,tempfile,unittest
from pathlib import Path
if os.environ.get('BH3_TEST_RUNTIME'):
    sys.path.insert(0, os.environ['BH3_TEST_RUNTIME'])
    import server19_battle_session as sessions
    import server19_exboss as ex


def make_account(dress):
    account = dict(schema=1, uid=1024, main=dict(level=80, nickname='test'),
                   avatar_list=[], weapon_list=[], stigmata_list=[])
    for avatar, weapon, stigs in [(302, 25096, [30595, 30598, 30601]),
                                  (301, 20116, [30389, 30390, 30391]),
                                  (104, 20036, [30864, 0, 0])]:
        row = dict(avatar_id=avatar, star=1, weapon_unique_id=avatar,
                   dress_id=dress if avatar == 302 else 0)
        account['weapon_list'].append(dict(unique_id=avatar, id=weapon))
        for slot, item in enumerate(stigs, 1):
            uid = 20001 + len(account['stigmata_list']) if item else 0
            row[f'stigmata_unique_id_{slot}'] = uid
            if item:
                account['stigmata_list'].append(dict(unique_id=uid, id=item))
        account['avatar_list'].append(row)
    return account


@unittest.skipUnless(os.environ.get('BH3_TEST_RUNTIME'), 'requires generated runtime')
class BattleRecovery(unittest.TestCase):
    def test_interrupted_bq_team(self):
        for boss, week, other in [(3001, 0, 201), (501, 1, 601)]:
            for dress in (0, 50015):
                for mode in ('server_start', 'client_login'):
                    with self.subTest(boss=boss, dress=dress, mode=mode), tempfile.TemporaryDirectory() as d:
                        self.check_recovery(Path(d)/'a.json', boss, week, other, dress, mode)

    def check_recovery(self, path, boss, week, other, dress, mode):
        now = ex.ROTATION_EPOCH + week * 604800 + 3600
        account = make_account(dress)
        path.write_text(json.dumps(account), encoding='utf8')

        def begin(target, team, when):
            return ex.response('ExBossStageBeginReq', account,
                               dict(boss_id=target, avatar_id_list=team),
                               account_path=path, now=when)[1]['retcode']

        self.assertEqual(begin(boss, [302, 301, 104], now), 0)
        account = json.loads(path.read_bytes())
        state = account['exboss_runtime']
        self.assertEqual(state['active']['weapons'], [302, 301, 104])
        self.assertEqual(state['active']['stigmata'], list(range(20001, 20008)))
        self.assertEqual(state['enter_times'], 1)
        expected = json.loads(path.read_bytes())
        expected['exboss_runtime']['active'] = None
        if mode == 'server_start':
            sessions.recover(account, path, mode)
        else:
            self.addCleanup(sessions.OWNERS.pop, str(path.resolve()), None)
            with sessions.Session().frame('PlayerLoginReq', account, path, lambda *a, **kw: None):
                pass
        self.assertEqual(json.loads(path.read_bytes()), expected)
        self.assertFalse(sessions.recover(account, path, 'repeat')['cleared'])
        self.assertEqual(len(list(path.parent.glob('a-interrupted-*.json'))), 1)
        self.assertEqual(begin(other, [104], now + 1), 0)
        sessions.recover(account, path, 'server_start')
        self.assertEqual(begin(boss, [302, 301, 104], now + 86400), 0)
        self.assertEqual(account['exboss_runtime']['enter_times'], 1)
