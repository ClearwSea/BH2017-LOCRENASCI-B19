"""Install B19 arena hooks after the pinned historical overlays."""
from .core import ROOT, BuildError


def install(work):
    runtime = work / 'runtime'
    for name in ('server19_exboss_practice.py', 'server19_exboss_rank.py'):
        (runtime / name).write_bytes((ROOT / name).read_bytes())

    def patch(name, edits):
        path = runtime / name
        code = path.read_text(encoding='utf8')
        for anchor, replacement in edits:
            if code.count(anchor) != 1:
                raise BuildError('Unexpected arena hook in ' + name + ': ' + anchor)
            code = code.replace(anchor, replacement)
        compile(code, name, 'exec')
        path.write_bytes(code.encode('utf8'))

    patch('server19_exboss.py', [
        ("        return _rank(account, s, now)",
         """        import server19_exboss as ex
        import server19_exboss_practice as practice
        return practice.rank_response(ex, account, s, request, now)"""),
        ("        _fresh_roster(state, _roots(begin))",
         "        state['rank_model'] = 2\n        _fresh_roster(state, _roots(begin))"),
        ("2 * sum(row['MonsterBaseScore'] for row in finals))",
         """2 * sum(row['MonsterBaseScore'] for row in finals),
                               boss_caps=({row['BossId'] - 4: 2 * row['MonsterBaseScore']
                                           for row in finals} if s.get('rank_model') == 2 else None))"""),
        ("            result = _handle(name, current, values or {}, now)",
         """            import server19_exboss_practice as practice
            if practice.mode(path):
                import server19_exboss as ex
                return practice.response(ex, current, path, name, values or {}, now)
            result = _handle(name, current, values or {}, now)""")])
    patch('server19_battle_session.py', [
        ("        cleared = {}", """        import server19_exboss_practice as practice
        practice.recover(path, reason)
        cleared = {}""")])
    patch('server19.py', [
        ("                        if name in server19_exboss.REQUESTS and values.get('retcode') == 0:",
         """                        import server19_exboss_practice as practice
                        if (name in server19_exboss.REQUESTS and values.get('retcode') == 0
                                and not practice.mode(RUN / 'account.json')):""")])
    patch('server19_gm_overlay.py', [
        ('import server19_exboss as exboss', 'import server19_exboss as exboss\nimport server19_exboss_practice as practice'),
        ("        elif action == 'exboss_current':", """        elif action == 'exboss_practice':
            refresh = practice.switch(exboss, current, path, now, request)
        elif action == 'exboss_current':
            if practice.mode(path):
                raise ValueError('请先退出模拟挑战')"""),
        ("        stage._save(path, before, current)", """        if action != 'exboss_practice':
            stage._save(path, before, current)"""),
        ("    packets = []\n    if action == 'resources':",
         "    packets = [refresh] if action == 'exboss_practice' else []\n    if action == 'resources':"),
        ("'current_exboss': exboss.describe_current(current, now)",
         "'current_exboss': practice.describe(exboss, current, path, now)")])
