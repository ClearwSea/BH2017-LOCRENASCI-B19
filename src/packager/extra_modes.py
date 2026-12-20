"""Restore the chapter 8 and chapter 2 trial catalogs from the selected inputs."""
import base64
from io import BytesIO
import json
import shutil
import zipfile
from .core import ROOT, BuildError, write_json, read_json


def prepare(work, client):
    import server19_resources as res
    runtime = work / 'runtime'
    catalog = runtime / 'server19-run/kallen-20261025/all-open-delivery'
    source = runtime / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset'
    data = work / 'resources/private/data'
    metadata = data / 'bh3-server19-metadata/_exceloutputasset'
    areas = {801, 802, 803, 204}
    acts = [r for r in read_json(source/'extrastoryact') if r['areaId'] in areas]
    stages = {i for r in acts for i in r['stageIdList'] if i}
    trials = {i for r in acts if r['areaId'] == 204 for i in r['stageIdList']}
    avatars = {r['ID']: r['avatarID'] for r in read_json(metadata/'avatartrialdata')}
    teams = {r['stageID']: [avatars[i] for i in r['avatarList']]
             for r in read_json(metadata/'leveltrialdata')
             if r['stageID'] in trials and not r['allowedPlayerAvatar']}
    levels = {r['levelId']: r for r in read_json(catalog/'stagedata_main') if r['levelId'] in stages}
    scripts = {r['luaFile'].lower() for r in levels.values()}
    if (len(acts), len(stages), len(trials), len(scripts)) != (22,108,60,78) or set(teams) != trials or set(levels) != stages:
        raise BuildError('Incomplete extra story catalog')
    # 7209 first appears in 2.0. The 1.9 inventory cannot render or grant it.
    for table in (catalog/'stagedata_main', metadata/'stagedata_main'):
        rows = read_json(table)
        for row in rows:
            if row['levelId'] in stages - trials:
                row['displayDropList'] = [i for i in row['displayDropList'] if i != 7209]
                row['firstDisplayDropList'] = [i for i in row['firstDisplayDropList'] if i['id'] != 7209]
        write_json(table, rows)
    mapping = {r['path']: r for r in res.resource_map(client)}
    with zipfile.ZipFile(client) as package:
        for name in sorted(scripts):
            if not name.startswith(('lua/levels/kallen_challenge/', 'lua/levels/extrastory_02/')) or '..' in name:
                raise BuildError('Unexpected extra story path: '+name)
            script = res.text_asset(res.object_bytes(package, mapping[name])[1])[1]
            target = data / 'bh3-server19-resources' / name
            if not script or (target.exists() and target.read_bytes() != script):
                raise BuildError('Missing or conflicting script: '+name)
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(script)
    for table in (catalog/'extrastoryact', metadata/'extrastoryact'):
        rows = [r for r in read_json(table) if r['areaId'] not in areas] + acts
        if len({r['actId'] for r in rows}) != len(rows):
            raise BuildError('Duplicate extra story act')
        write_json(table, rows)
    path = catalog/'runtime-ready.json'
    ready = read_json(path)
    ready['stage_ids'] = sorted(set(ready['stage_ids']) | stages)
    ready['areas_with_available_acts'] = sorted(set(ready['areas_with_available_acts']) | areas)
    ready['prescribed_trial_rosters'].update({str(i): a for i,a in teams.items()})
    ready['kallen_boundary'].update(story_only=False, challenge_acts_open=True)
    from . import extra_difficulties
    tiers = extra_difficulties.extend(catalog, metadata, source, data/'bh3-server19-resources', ready)
    from . import extra_exploration
    exploration = extra_exploration.extend(catalog, metadata, source, data/'bh3-server19-resources',
                                            ready, client, mapping)
    write_json(path, ready)
    return dict(acts=len(acts), levels=len(levels), scripts=len(scripts), trials=len(teams), difficulties=tiers, exploration=exploration)


def story_covers(assets):
    """The offline GM page only allows data URLs. Reuse shared posters across cycles."""
    from PIL import Image

    data = read_json(assets / 'prototype-data.json')
    covers = {
        'story': data['chapterCovers'],
        'extra': {str(row['id']): row['cover'] for row in data['extra']},
        'sakura': {key: row['file'] for key, row in data['sakuraEntryCovers'].items()},
    }
    if (set(covers['story']) != set('123456') or set(covers['extra']) != set('1247')
            or len(data['extra']) != 4 or set(covers['sakura']) != set('1234')):
        raise BuildError('Incomplete B19 GM chapter or cycle cover index')
    previews = {}
    with zipfile.ZipFile(assets / 'artwork.zip') as art:
        for path in sorted({p for group in covers.values() for p in group.values()}):
            if not path.startswith('prototype-assets/') or path not in art.NameToInfo:
                raise BuildError('Missing B19 GM cover: ' + path)
            with Image.open(BytesIO(art.read(path))) as image:
                if image.size != (324, 456):
                    raise BuildError('Unexpected B19 GM cover dimensions: ' + path)
                thumb = BytesIO()
                image.convert('RGB').resize((216, 304), Image.Resampling.LANCZOS).save(thumb, 'JPEG', quality=88)
            previews[path] = 'data:image/jpeg;base64,' + base64.b64encode(thumb.getvalue()).decode('ascii')
    return dict(index=covers, previews=previews)


def install(work):
    root = work / 'runtime'
    for name in ('server19_spaces.py','server19_extra_story.py','server19_fast_mode.py','server19_gm_story.py','server19_repeat_drops.py'):
        shutil.copyfile(ROOT/name, root/name)

    def edit(name, pairs):
        path = root/name
        text = path.read_text(encoding='utf-8')
        for before, after in pairs:
            if text.count(before) != 1:
                raise BuildError('Unexpected extra story hook: '+before)
            text = text.replace(before, after)
        path.write_text(text, encoding='utf-8')

    edit('server19_gm_overlay.py', [
        ("        elif action == 'gameplay':", """        elif action in ('story_state', 'story_edit', 'story_rotation', 'story_challenge', 'story_sakura'):
            import server19_gm_story
            extra['story'], story_packets = server19_gm_story.execute(current, path, request, now)
        elif action == 'gameplay':"""),
        ("    packets = [refresh] if action == 'exboss_practice' else []",
         "    packets = [refresh] if action == 'exboss_practice' else (story_packets if 'story' in extra else [])"),
        ("    if option == 'abyss_mode':", """    if option in gameplay.ROTATION_LIMITS:
        import server19_gm_story
        server19_gm_story.require_idle(account, path)
        return gameplay.save_rotation(path, account, option, request.get('value'), next_week)
    if option == 'abyss_mode':""")])
    panel = (ROOT / 'packager/gm_story.js').read_text(encoding='utf-8')
    if panel.count('/*STORY_COVERS*/ null') != 1:
        raise BuildError('Missing GM story cover placeholder')
    covers = story_covers(ROOT / 'android-server-probe/app/src/main/assets')
    panel = panel.replace('/*STORY_COVERS*/ null', json.dumps(covers, separators=(',', ':')).replace('<', '\\u003c'))
    edit(work.resolve()/'gm2017.html', [
        ('</style>', """#storyPanel .gmRow{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin:6px 0}
#storyPanel .gmRow label{flex:1;min-width:135px}
#storyPanel .gmPreview{white-space:pre-line;line-height:1.55;margin:8px 0}
#storyPanel .apply{color:#081829;background:#38bce8}
#storyPanel .danger{color:#ff9d98}
#storyPanel summary{color:#79d9ff;cursor:pointer}
#storyPanel .gmSheet{display:flex;gap:12px;align-items:flex-start;margin-top:10px}
#storyPanel .gmControls{flex:1;min-width:0}
#storyPanel .gmPoster{display:block;flex:none;width:clamp(100px,19vw,152px);padding:4px;line-height:1.8;overflow:hidden}
#storyPanel .gmPoster img{display:block;width:100%;height:auto}
#storyPanel .gmPoster[aria-pressed=true]{border-color:#38bce8;background:#162f40;color:#b7eaff}
#storyPanel .gmGallery{display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
#storyPanel .gmGallery .gmPoster{width:clamp(88px,14vw,136px)}
#storyPanel .gmChallengeArt{width:66px;float:right;margin:0 0 4px 8px}
@media(max-width:480px){#storyPanel .gmSheet{gap:6px}#storyPanel .gmRow label{min-width:110px}
#storyPanel .gmSheet>.gmPoster{width:92px;font-size:12px}}
</style>"""),
        ('<section id="supply"', '<section id="storyPanel" aria-label="主线与外传" hidden></section>\n<section id="supply"'),
        ("label:'玩法设置'", "label:'深渊与战场'"),
        ("  {id:'supply',", "  {id:'storyPanel',label:'主线与外传',open:function(){storyPanel.refresh();}},\n  {id:'supply',"),
        ('modules.forEach(function(module){', panel+'\nmodules.forEach(function(module){')])
    edit('server19_stage.py', [
        ('    progress = level.get("progress", 0)\n    drop_audit = None',
         '''    progress = level.get("progress", 0)
    # Replay a previously paid level after a GM rewind without manufacturing
    # another first clear. The visible map remains at the rewound progress.
    replay_paid = not progress and account.get('gm_story', {}).get('paid', {}).get(str(stage_id), {}).get('done')
    if replay_paid:
        progress = config['maxProgress']
    drop_audit = None'''),
        ('    elif progress == config["maxProgress"] and level.get("is_done") is True:',
         '    elif progress == config["maxProgress"] and (level.get("is_done") is True or replay_paid):'),
        ('    previous = set(level.get("challenge_index_list", []))',
         '''    previous = set(level.get("challenge_index_list", []))
        paid_stars = account.get("gm_story", {}).get("paid", {}).get(str(stage_id), {}).get("stars", [])
        held = account.get("gm_story", {}).get("quota_only", [])
        if stage_id in held:
            held.remove(stage_id)'''),
        ('        _grant_drops(account, drops)',
         '''        import server19_gm_story
        import server19_repeat_drops
        server19_gm_story.record_win(account, stage_id, result)
        if (drops and active.get("drop_policy") == server19_repeat_drops.SOURCE_POLICY
                and server19_repeat_drops.overflow(account, body["drop_item_list"])):
            # Another grant may have filled this stack after Begin.
            active['drop_audit']['full_at_end'] = deepcopy(body['drop_item_list'])
            body['drop_item_list'] = []
            drops = {}
        _grant_drops(account, drops)'''),
        ('        plan, drop_audit = server19_repeat_drops.draw(config)',
         '''        plan, drop_audit = server19_repeat_drops.draw(config)
        plan = server19_repeat_drops.fit(account, plan, drop_audit)'''),
        ('        plan = first_clear_drop_plan(config)',
         '''        plan = first_clear_drop_plan(config)
        import server19_repeat_drops
        if server19_repeat_drops.overflow(account, plan):
            return name, {"retcode": 6}'''),
        ('                _sync(account, current)\n            else:',
         '''                _sync(account, current)
                if request_name == 'StageBeginReq' and not before.get('stage_runtime', {}).get('active'):
                    active = current.get('stage_runtime', {}).get('active') or {}
                    if active.get('drop_audit', {}).get('capacity_skip'):
                        import server19_repeat_drops
                        server19_repeat_drops.notify(path.parent)
                elif request_name == 'StageEndReq':
                    old = before.get('stage_runtime', {}).get('settlements', [])
                    new = current.get('stage_runtime', {}).get('settlements', [])
                    if len(new) > len(old) and new[-1].get('drop_audit', {}).get('full_at_end'):
                        import server19_repeat_drops
                        server19_repeat_drops.notify(path.parent)
            else:'''),
        ('    if request.get("is_fast_pass_stage", False) is not False:',
         '    import server19_fast_mode as fast_mode\n    fast = request.get("is_fast_pass_stage", False)\n    if type(fast) is not bool:'),
        ('"avatar_id_list": avatars, **({"assistant_uid": assistant_uid}',
         '"avatar_id_list": avatars, **({"is_fast_pass_stage": True} if fast else {}), **({"assistant_uid": assistant_uid}'),
        ('    cost = config["staminaCost"]',
         '    if fast and not fast_mode.eligible(account, config, level):\n        return name, {"retcode": 22}\n    cost = config["staminaCost"]'),
        ('        runtime["active"]["assistant_uid"] = assistant_uid',
         '        runtime["active"]["assistant_uid"] = assistant_uid\n    if fast:\n        fast_mode.charge(account, runtime["active"])'),
        ('def notification_snapshot(account):', 'import server19_fast_mode\n\ndef notification_snapshot(account):'),
        ('"material_list": [deepcopy(m) for m in account.get("material_list", []) if m.get("num", 0) > 0]}),',
         '"material_list": server19_fast_mode.inventory(account)}),'),
        ('def chapter_star_count(account, chapter_id, difficulty):',
         'def chapter_star_count(account, chapter_id, difficulty, *, target=None):'),
        ('    wins = missions._confirmed_wins(account)',
         '''    import server19_spaces as spaces
    scope = spaces.EX_STARS.get(target)
    wins = missions._confirmed_wins(account)'''),
        ('        if identity not in wins and str(identity) not in editor_stars:',
         '''        if scope is not None and identity not in scope:
            continue
        if identity not in wins and str(identity) not in editor_stars:'''),
        ('    if level is None or not level.get("enter_times", 0):',
         '''    if extra_refill and level and level.get("enter_times", 0) < config["enterTimes"]:
        return name, {"retcode": 4}
    if level is None or not level.get("enter_times", 0):'''),
        ('    today = day_key(now)',
         '''    import server19_spaces as spaces
    spaces.refresh_attempts(account, now)
    today = day_key(now)'''),
        ('    if (config["type"] != 1 or config["difficulty"] not in (2, 3)',
         '''    import server19_spaces as spaces
    extra_refill = config["type"] == 7 and identity in spaces.LIMITED
    if not spaces.is_current(identity):
        return name, {"retcode": 5}
    if extra_refill and identity in spaces.TRIALS and 31001 + (identity % 100 - 31)//5 != spaces.trial_act():
        return name, {"retcode": 5}
    if ((config["type"] != 1 and not extra_refill) or config["difficulty"] not in (2, 3)'''),
        ('            result = handlers[request_name](current, request_values or {})',
         '''            if request_name == 'StageBeginReq':
                import server19_spaces
                server19_spaces.acknowledge(current, path.parent)
            result = handlers[request_name](current, request_values or {})'''),
        ('    rows = deepcopy(account.get("stage_list", []))',
         '''    import server19_spaces as spaces
    account = dict(account, stage_list=deepcopy(account.get("stage_list", [])),
                   kallen_challenge=deepcopy(account.get("kallen_challenge", {})))
    spaces.refresh(account, int(time.time()))
    quota_only = set(account.get('gm_story', {}).get('quota_only', ()))
    rows = [r for r in account["stage_list"] if r['id'] not in quota_only or r.get('is_done')]
    held = {r["id"]: r for r in account["stage_list"] if r['id'] in quota_only and not r.get('is_done')}'''),
        ('        rows.append(_empty_stage(stage_id))', '        rows.append(held.get(stage_id) or _empty_stage(stage_id))'),
        ('prerequisites = [value for value in config["preLevelID"] if value]',
         'prerequisites = spaces.prerequisites(account, stage_id, [value for value in config["preLevelID"] if value])'),
        ('    return rows\n\n\ndef chapter_star_count',
         '    return spaces.visible_rows(rows)\n\n\ndef chapter_star_count'),
        ('    for prerequisite_id in config["preLevelID"]:',
         '''    import server19_spaces as spaces
    if stage_id in spaces.CHALLENGE or stage_id in spaces.TRIALS or stage_id in spaces.LIMITED:
        spaces.refresh(account, int(time.time()))
    for prerequisite_id in spaces.prerequisites(account, stage_id, config["preLevelID"]):'''),
        ('    level = _stage(account, stage_id, create=True)',
         '''    error = spaces.check(account, stage_id, occupied, assistant_uid)
    if error:
        return name, {"retcode": error}
    level = _stage(account, stage_id, create=True)'''),
        ('    if drop_audit is not None:',
         '''    if stage_id in spaces.CHALLENGE:
        runtime["active"]["space_gear"] = list(spaces.equipment(account, occupied)[1:])
    if drop_audit is not None:'''),
        ('            if index not in previous:',
         '''            if index not in previous and index not in paid_stars and index not in account.get("kallen_challenge", {}).get("paid", {}).get(str(stage_id), []):'''),
        ('    runtime["settlements"].append({"request_digest": digest,',
         '''    import server19_spaces
    server19_spaces.settle(account, active, body, status == STAGE_WIN)
    runtime["settlements"].append({"request_digest": digest,''')])
    # Both map availability and Begin must enforce the same area boundary.
    gate = 'config["difficulty"]) < config["unlockStarNum"]:'
    stage_path = root/'server19_stage.py'
    code = stage_path.read_text(encoding='utf-8')
    if code.count(gate) != 2:
        raise BuildError('Missing extra story star gates')
    stage_path.write_text(code.replace(gate, 'config["difficulty"], target=stage_id) < config["unlockStarNum"]:'), encoding='utf-8')
    edit('server19.py', [
        ('        session = server19_battle_session.Session()', '''        session = server19_battle_session.Session()
        import server19_spaces as spaces
        rotation = spaces.rotation_key()'''),
        ('                        request_values = proto.decode_message(name, frame.body)',
         '''                        request_values = proto.decode_message(name, frame.body)
                        import server19_spaces as spaces
                        if name in (spaces.GET, spaces.RESET):
                            prior_receipt = account.get('kallen_challenge', {}).get('reward_notice', {}).get('token')'''),
        ('                        for packet_name, packet_values in packets:',
         '''                        if name in (spaces.GET, spaces.RESET):
                            receipt = account.get('kallen_challenge', {}).get('reward_notice', {}).get('token')
                            if receipt and receipt != prior_receipt:
                                # Overflow retries can credit inventory outside StageEndReq.
                                packets = [p for p in server19_stage.notification_snapshot(account)
                                           if p[0] in ('GetMainDataRsp', 'GetAvatarDataRsp', 'GetEquipmentDataRsp')] + packets
                        if (name == 'GetExtraStoryAchieveDataReq' and values.get('retcode') == 0
                                and request_values.get('chapter_id') == 8):
                            try:
                                spaces.publish(account, RUN)
                            except (OSError, ValueError, KeyError, TypeError) as exc:
                                event('space_reward_notice_error', message=str(exc))
                        for packet_name, packet_values in packets:'''),
        ('                        packets = [(rsp_name, values)]',
        '''                        packets = [(rsp_name, values)]
                        if values.get('retcode') == 0:
                            # Unity indexes ActivityAct by the chapter snapshot cached at login.
                            # Refresh both catalogs before exposing a new act, including at 04:00.
                            if name == 'GetExtraStoryActivityActReq':
                                current_rotation = spaces.rotation_key()
                                if current_rotation != rotation:
                                    packets = server19_extra_story.rotation_packets(account) + packets
                                    rotation = current_rotation
                            if name == spaces.RESET or (name == 'StageEndReq' and values.get('stage_id') in spaces.CHALLENGE):
                                packets.append(spaces.response(spaces.GET, account, {'chapter_id':8}, RUN / 'account.json'))
                            if name == spaces.RESET:
                                # Reset acknowledgement opens the map immediately.
                                # Supply the chosen tier and stage state first.
                                packets = [server19_initialization.response('GetStageDataReq', account),
                                           packets[1], packets[0]]''')])
    return True
