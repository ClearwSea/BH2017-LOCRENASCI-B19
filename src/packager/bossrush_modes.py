"""Scoped hooks into the already assembled, audited stage and GM handlers."""
from .core import BuildError


def _edits(source, replacements):
    for before, after in replacements:
        if source.count(before) != 1:
            raise BuildError("Unexpected Boss Rush hook: " + before[:80])
        source = source.replace(before, after, 1)
    return source


def stage(source):
    source = _edits(source, [
        ("def _begin(account, request):", "def _begin(account, request, *, bossrush_practice=False):"),
        ("def _end(account, request):", "def _end(account, request, *, bossrush_practice=False):"),
        ("def _has_audited_active_plan(active, config):",
         """def _has_audited_active_plan(active, config, *, bossrush_practice=False):
    if bossrush_practice:
        import server19_bossrush_practice
        return server19_bossrush_practice.validate(active, config)"""),
        ('        if not _has_audited_active_plan(active, config):',
         '        if not _has_audited_active_plan(active, config, bossrush_practice=bossrush_practice):'),
        ('        if status == STAGE_WIN and not _has_audited_active_plan(active, config):',
         '        if status == STAGE_WIN and not _has_audited_active_plan(active, config, bossrush_practice=bossrush_practice):'),
        ('    import server19_bossrush as _br_t\n',
         '''    import server19_bossrush as _br_t
    if bossrush_practice and (stage_id not in _br_t.STAGE_ACTIVITY or fast):
        return name, {"retcode": 1}
'''),
        ('        if _br.completed_today(account, _br.STAGE_ACTIVITY[stage_id]) >= _br.DAILY_LIMIT:',
         '        if not bossrush_practice and _br.completed_today(account, _br.STAGE_ACTIVITY[stage_id]) >= _br.DAILY_LIMIT:'),
        ('    cost = config["staminaCost"]\n',
         '    cost = 0 if bossrush_practice else config["staminaCost"]\n'),
        ('''    elif stage_id in _br.STAGE_ACTIVITY:
        plan = _br.drop_plan(stage_id, progress)''',
         '''    elif bossrush_practice:
        import server19_bossrush_practice
        plan, drop_policy = [], server19_bossrush_practice.POLICY
    elif stage_id in _br.STAGE_ACTIVITY:
        plan = _br.drop_plan(stage_id, progress)'''),
        ('    if assistant_uid:\n        runtime["active"]["assistant_uid"] = assistant_uid',
         '''    if stage_id in _br.STAGE_ACTIVITY:
        _br.capture_team(account, runtime["active"], _trial_ids)
    if assistant_uid:
        runtime["active"]["assistant_uid"] = assistant_uid'''),
        ('    player_exp_audit = None\n    if status == STAGE_WIN:',
         '''    import server19_bossrush as rush
    if bossrush_practice and stage_id not in rush.STAGE_ACTIVITY:
        return name, {"retcode": 2}
    if stage_id in rush.STAGE_ACTIVITY:
        rush.record_result(account, active, body, level, bossrush_practice)
    if bossrush_practice:
        return name, result
    player_exp_audit = None
    if status == STAGE_WIN:'''),
        ('''        try:
            if request_name == 'StageBeginReq':
                import server19_spaces''',
         '''        try:
            import server19_bossrush_practice
            practice_packet = server19_bossrush_practice.handle_stage(
                request_name, before, request_values or {}, path)
            if practice_packet is not None:
                return practice_packet
            if request_name == 'StageBeginReq':
                import server19_spaces'''),
        ('    server19_bossrush.sync_stage_counts(account, rows)\n',
         '    server19_bossrush.project_stage_counts(account, rows)\n'),
    ])
    # Do not reject an empty practice payout because a formal inventory or
    # XP preview cannot fit. The unchanged preflight remains mandatory otherwise.
    begin = '    # Preview the shared compatible EXP/level-reward plan'
    end = '    _grant_drops(preview, _drop_totals(plan))\n'
    if source.count(begin) != 1 or source.count(end) != 1 or source.index(begin) >= source.index(end):
        raise BuildError("Unexpected stage preview block")
    preview = source[source.index(begin):source.index(end) + len(end)]
    protected = ''.join('    ' + line if line.strip() else line for line in preview.splitlines(True))
    return source.replace(preview, '    if not bossrush_practice:\n' + protected, 1)


def server(source):
    return _edits(source, [
        ('                        if name != "KeepAliveNotify":\n                            server19_stage.refresh_account(',
         '''                        import server19_bossrush_practice
                        rush_sim = server19_bossrush_practice.routes(name, request_values, RUN / "account.json")
                        if name != "KeepAliveNotify" and not rush_sim:
                            server19_stage.refresh_account('''),
        ('                        if values.get("retcode") == 0 and name not in (',
         '                        if not rush_sim and values.get("retcode") == 0 and name not in ('),
        ('                        if name in ("StageBeginReq", "StageEndReq") and values.get("retcode") == 0:',
         '''                        if rush_sim and name in ("StageBeginReq", "StageEndReq"):
                            event("bossrush_practice", command=name, stage_id=values.get("stage_id"),
                                  retcode=values.get("retcode"))
                        if not rush_sim and name in ("StageBeginReq", "StageEndReq") and values.get("retcode") == 0:'''),
        ('                        if name == "StageEndReq" and values.get("retcode") == 0:\n'
         '                            packets.append(server19_missions.mission_snapshot(account))',
         '                        if not rush_sim and name == "StageEndReq" and values.get("retcode") == 0:\n'
         '                            packets.append(server19_missions.mission_snapshot(account))'),
    ])


def gm(source):
    return _edits(source, [
        ("            br_state = br.gm_command(current, request) if action == 'bossrush_op' else br.gm_describe(current)",
         """            br_state = br.gm_command(current, request, path) if action == 'bossrush_op' else br.gm_describe(current, path)"""),
        ("'bossrush': __import__('server19_bossrush').gm_describe(current)",
         "'bossrush': __import__('server19_bossrush').gm_describe(current, path)"),
        ("""        if action not in ('exboss_practice', 'bossrush_state', 'chat_ai_state', 'chat_ai_save', 'chat_ai_test', 'chat_ai_test_poll'):
            stage._save(path, before, current)
        stage._sync(account, current)""",
         """        rush_readonly = (action == 'bossrush_state' or (action == 'bossrush_op' and
                         (request.get('operation') == 'practice' or br_state['practice'])))
        if not rush_readonly:
            if action not in ('exboss_practice', 'chat_ai_state', 'chat_ai_save', 'chat_ai_test', 'chat_ai_test_poll'):
                stage._save(path, before, current)
            stage._sync(account, current)""")
    ])


def install(runtime):
    hooks = {
        "server19_stage.py": stage, "server19.py": server, "server19_gm_overlay.py": gm,
        "server19_battle_session.py": lambda source: _edits(source, [
            ("        practice.recover(path, reason)\n",
             "        practice.recover(path, reason)\n"
             "        import server19_bossrush_practice\n"
             "        server19_bossrush_practice.recover(path, reason)\n")]),
    }
    for name, transform in hooks.items():
        path = runtime / name
        updated = transform(path.read_text(encoding="utf8"))
        compile(updated, name, "exec")
        path.write_bytes(updated.encode("utf8"))
