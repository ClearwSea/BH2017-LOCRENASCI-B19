"""Live story GM. Commands run under the same account lock as stage settlement."""
from collections import defaultdict
from copy import deepcopy
from functools import lru_cache
import hashlib
import json

import server19_editor_progress as editor
import server19_extra_story as extra
import server19_gm as gm
import server19_spaces as spaces
import server19_stage as stage


def require_idle(account, path):
    import server19_battle_lab as lab
    import server19_battle_session as session
    import server19_exboss_practice as practice
    if (lab.active is not None or practice.mode(path).get('active') is not None
            or any(account.get(k, {}).get('active') is not None for k in session.RUNTIMES)):
        raise ValueError('请先结束当前战斗或离开轮回地图')


@lru_cache(maxsize=1)
def _catalog(directory):
    # Only persistent story rows are editable. A weekly trial, space or
    # off-schedule exploration must never be unlocked by a story operation.
    catalog = editor.catalog_from_configured_runtime()
    excluded = set(spaces.ROTATING_STAGE) | spaces.TRIALS | set(spaces.CHALLENGE)
    catalog['stages'] = [r for r in catalog['stages'] if r['id'] not in excluded]
    texts = {r['ID']: r['Text'] for r in stage._table('textmap')}
    chapters = {r['chapterId']: texts[r['nameTextId']] for r in extra._CONFIG['chapters']}
    areas = {r['areaId']: texts[r['nameTextId']] for r in extra._CONFIG['areas']}
    groups = defaultdict(list)
    for row in catalog['stages']:
        groups[row['kind'], row['editor_chapter_id'], row['difficulty']].append(row)
    acts = {}
    for act in extra._CONFIG['acts']:
        if act['actType'] == 4:
            acts[act['actId']] = dict(id=act['actId'], name=texts[act['nameTextId']],
                                      area=areas[act['areaId']], chapter=act['areaId']//100)
    parts = [dict(id=r['StoryID'], cycle=r['Cycle'], name=texts[r['Name']])
             for r in catalog['sakura']['stories'] if r['StoryType'] == 1 and 1 <= r['Cycle'] <= 4]
    return catalog, groups, chapters, acts, sorted(parts, key=lambda r: (r['cycle'], r['id']))


def catalog():
    return _catalog(extra._CONFIG['directory'])


def _day_offset(act, now):
    from server19_business_clock import game_date
    index = game_date(now).toordinal()
    for choices in spaces.ROTATION.values():
        if act in choices:
            return (choices.index(act) - index) % len(choices)
    raise ValueError('未知探索关卡')


def _rotation(acts, now):
    from server19_business_clock import game_date
    index = game_date(now).toordinal()
    orders = [[slot[(index+i) % len(slot)] for _, slot in sorted(spaces.ROTATION.items())]
              for i in range(7)]
    daily = [dict(acts[a], offset=_day_offset(a, now)) for a in sorted(set(spaces.ROTATING_STAGE.values()))]
    return dict(daily=daily, orders=orders, weekly=[acts[i] for i in range(31001, 31005)],
                today=orders[gm.rotation_offset('exploration_days', now)], trial=spaces.trial_act(now),
                offsets={key: gm.rotation_offset(key, now) for key in gm.ROTATION_LIMITS},
                temporary={key: gm.temporary_offset(key, now) is not None for key in gm.ROTATION_LIMITS})


def _rotate(path, req, now):
    kind, target = req.get('kind'), req.get('target')
    if kind == 'auto':
        gm.rotate_once(path, dict.fromkeys(gm.ROTATION_LIMITS, 0), {}, now)
        return
    if type(target) is not int:
        raise ValueError('请选择轮换目标')
    if isinstance(kind, str) and kind in gm.ROTATION_LIMITS:
        gm.rotate_once(path, {kind: target}, {}, now)
        return
    if kind == 'daily':
        key, offset = 'exploration_days', _day_offset(target, now)
    elif kind == 'weekly' and 31001 <= target <= 31004:
        key = 'trial_weeks'
        offset = (target - 31001 - spaces.week_index(now)) % 4
    else:
        raise ValueError('未知轮换目标')
    gm.rotate_once(path, {key: 0}, {key: [gm.period_key(key, now), offset]}, now)


def _revision(account, now):
    # A confirmation for another save, week, or already changed state cannot apply.
    fields = ('uid', 'stage_list', 'stage_editor_stars', 'gm_story', 'kallen_challenge')
    data = [account.get(k) for k in fields]
    world = account.get('openworld_data', {})
    data.extend([account['main']['level'], world.get('cycle'), world.get('finish_story_id_list'),
                 world.get('cur_story_list'), account.get('mission_runtime', {}).get('claimed_ids'),
                 [(gm.period_key(k, now), gm.rotation_offset(k, now), gm.temporary_offset(k, now))
                  for k in gm.ROTATION_LIMITS]])
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:24]


def describe(account, now):
    _, groups, chapters, acts, parts = catalog()
    visible = {r['id'] for r in stage.available_stage_list(account)}
    saved = {r['id']: r for r in account.get('stage_list', [])}
    lines = []
    for (kind, ch, diff), rows in sorted(groups.items()):
        levels = []
        for r in rows:
            sid = r['id']
            v = saved.get(sid, {})
            levels.append([sid, r['display_name'], bool(v.get('is_done')),
                           len(v.get('challenge_index_list', [])), len(r['challengeList']), sid in visible])
        lines.append(dict(kind=kind, chapter=ch, difficulty=diff, stages=levels,
                          name=chapters[ch] if kind == 'extra' else '第 %d 章' % ch))
    copy = dict(account, stage_list=deepcopy(account.get('stage_list', [])),
                kallen_challenge=deepcopy(account.get('kallen_challenge', {})))
    state = spaces.refresh(copy, now)
    difficulty = state['difficulty']
    locks = list(state['areas'].values())
    done = sum(r.get('is_done', False) for r in copy['stage_list'] if r['id'] in spaces.CHALLENGE)
    challenge = dict(difficulty=difficulty, done=done, total=len(spaces.AREAS.get(difficulty, []))*6,
                     heroes=sum(len(v['avatar_list']) for v in locks),
                     weapons=sum(len(v['weapon_uid_list']) for v in locks),
                     stigmata=sum(len(v['stigmata_uid_list']) for v in locks),
                     reward=spaces.reward_difficulty(state),
                     choices=[d for d in spaces.LEVELS if spaces.unlocked(copy, d)])
    world = account.get('openworld_data', {})
    finished = set(world.get('finish_story_id_list', []))
    next_part = next((r for r in parts if r['id'] not in finished), None)
    sakura = dict(cycle=world.get('cycle') or 1, parts=parts,
                  current=next_part['id'] if next_part else 0,
                  done=sum(r['id'] in finished for r in parts))
    return dict(revision=_revision(account, now), lines=lines, challenge=challenge,
                rotation=_rotation(acts, now), sakura=sakura,
                backups=sorted(account.get('gm_story', {}).get('backups', {})))


# Never rewind daily resources, other modes or inventory through a story restore.
_QUOTAS = ('enter_times', 'reset_times', 'assist_enter_times')


def _snapshot(account, ids):
    return dict(stages=[{k: deepcopy(v) for k, v in r.items() if k not in _QUOTAS}
                        for r in account['stage_list'] if r['id'] in ids],
                stars={k: deepcopy(v) for k, v in account.get('stage_editor_stars', {}).items()
                       if int(k) in ids})


def _replace(account, ids, snap):
    saved = editor._stage_records(account)
    rows = [r for r in account['stage_list'] if r['id'] not in ids]
    replacement = {r['id']: r for r in snap['stages']}
    if (len(replacement) != len(snap['stages']) or not replacement.keys() <= ids
            or any(int(k) not in ids for k in snap['stars'])):
        raise ValueError('备份与当前章节不匹配')
    meta = account['gm_story']
    held = set(meta.get('quota_only', [])) - ids
    held.update(snap.get('quota_only', []))
    for sid in sorted(ids):
        quotas = {k: saved.get(sid, {}).get(k, 0) for k in _QUOTAS}
        if sid in replacement:
            rows.append(dict(replacement[sid], **quotas))
        elif any(quotas.values()):
            rows.append(dict(editor._empty_stage(sid), **quotas))
            held.add(sid)
        account.get('stage_editor_stars', {}).pop(str(sid), None)
    meta['quota_only'] = sorted(held)
    account['stage_list'] = rows
    account.setdefault('stage_editor_stars', {}).update(snap['stars'])


def _remember(account, ids, meta):
    # Keep irreversible reward entitlement separate from the reversible map.
    # Fresh GM-only stars/clears must not consume a restored first clear.
    virtual = set(meta.get('virtual', []))
    paid = meta.setdefault('paid', {})
    for row in account['stage_list']:
        sid = row['id']
        if sid not in ids or sid in virtual:
            continue
        if row.get('is_done') or row.get('challenge_index_list'):
            key = str(sid)
            value = paid.setdefault(key, dict(done=False, stars=[]))
            value['done'] = value['done'] or bool(row.get('is_done'))
            value['stars'] = sorted(set(value['stars']) | set(row.get('challenge_index_list', [])))


def record_win(account, sid, result):
    # A real win while a GM edit is in effect can earn additional challenges.
    # Never infer a payout from the displayed, potentially edited star count.
    meta = account.get('gm_story', {})
    if sid not in meta.get('virtual', []):
        return
    value = meta.setdefault('paid', {}).setdefault(str(sid), dict(done=False, stars=[]))
    value['done'] = True
    value['stars'] = sorted(set(value['stars']) | {v['challenge_index'] for v in result['challenge_list']})


def _rewind_missions(account, additions):
    import server19_missions as missions
    runtime = account.get('mission_runtime')
    if not runtime or not additions:
        return
    graph = missions.mission_catalog()
    removed = set(additions)
    protected = set(runtime['claimed_ids']) - removed
    protected.update(r['mission_id'] for r in runtime['receipts'])
    for mid in list(protected):
        while mid and mid in graph and graph[mid]['predecessor'] not in protected:
            mid = graph[mid]['predecessor']
            if not mid:
                break
            protected.add(mid)
    runtime['claimed_ids'] = [i for i in runtime['claimed_ids'] if i in protected]


def _edit_progress(account, req):
    catalog_data, groups, _, _, _ = catalog()
    kind, ch, diff, op = (req.get(k) for k in ('kind', 'chapter', 'difficulty', 'option'))
    if (kind not in ('story', 'extra') or type(ch) is not int or type(diff) is not int
            or (kind, ch, diff) not in groups):
        raise ValueError('请选择当前版本的章节和难度')
    scope = 'story' if kind == 'story' else 'extra%d' % ch
    rows = [r for r in catalog_data['stages'] if r['kind'] == kind
            and (kind == 'story' or r['editor_chapter_id'] == ch)]
    ids = {r['id'] for r in rows}
    editor._stage_records(account)
    meta = account.setdefault('gm_story', {})
    backups = meta.setdefault('backups', {})
    snap = _snapshot(account, ids)
    _remember(account, ids, meta)
    if op == 'restore':
        if scope not in backups:
            raise ValueError('没有该范围的修改前备份')
        target = backups.pop(scope)
        _replace(account, ids, target)
        if kind == 'story':
            _rewind_missions(account, target.get('added', []))
        virtual = set(meta.get('virtual', [])) - ids
        meta['virtual'] = sorted(virtual | set(target.get('virtual', [])))
        return
    snap['quota_only'] = sorted(ids.intersection(meta.get('quota_only', [])))
    snap['virtual'] = sorted(ids.intersection(meta.get('virtual', [])))
    before = set(account.get('mission_runtime', {}).get('claimed_ids', []))
    if op == 'reset':
        _replace(account, ids, dict(stages=[], stars={}))
    elif op == 'unlock':
        sid = req.get('target')
        if type(sid) is not int or sid not in {r['id'] for r in groups[kind, ch, diff]}:
            raise ValueError('目标关卡与所选章节不符')
        editor._unlock(account, dict(catalog_data, stages=rows), sid)
    elif op in ('max', 'chapter', 'all'):
        if op == 'all' and kind != 'story':
            raise ValueError('外传仅支持逐篇操作')
        for k, chapter, difficulty in sorted(groups):
            if k == kind and (op == 'all' or (chapter == ch and (op == 'chapter' or difficulty == diff))):
                editor._max_stars(account, catalog_data, dict(kind=k, chapter_id=chapter, difficulty=difficulty))
    else:
        raise ValueError('未知剧情操作')
    held = set(meta.get('quota_only', []))
    meta['quota_only'] = sorted(held - {r['id'] for r in account['stage_list'] if r.get('is_done')})
    if _snapshot(account, ids) == {k: snap[k] for k in ('stages', 'stars')}:
        raise ValueError('当前进度已满足要求，无需修改')
    if kind == 'story':
        snap['added'] = sorted(set(account.get('mission_runtime', {}).get('claimed_ids', [])) - before)
    backups[scope] = snap
    prior = {r['id']: r for r in snap['stages']}
    changed = {r['id'] for r in account['stage_list'] if r['id'] in ids and r.get('is_done')
               and (r['id'] in snap['virtual'] or not prior.get(r['id'], {}).get('is_done')
                    or prior[r['id']].get('challenge_index_list') != r.get('challenge_index_list'))}
    meta['virtual'] = sorted((set(meta.get('virtual', [])) - ids) | changed)


def execute(account, path, request, now):
    import server19_initialization as init
    import server19_missions as missions
    action = request['action']
    packets = []
    if action != 'story_state':
        require_idle(account, path)
        if request.get('revision') != _revision(account, now):
            raise ValueError('进度或轮换已改变，请刷新后重试')
        if action == 'story_rotation':
            _rotate(path, request, now)
        elif action == 'story_challenge':
            target = request.get('target')
            if type(target) is not int or target not in (0, 1, 2, 3):
                raise ValueError('无效的挑战难度')
            state = spaces.refresh(account, now)
            if target and not spaces.unlocked(account, target):
                raise ValueError('尚未解锁该难度')
            if state['difficulty']:
                spaces.reset_challenge(account, now)
            elif not target:
                raise ValueError('本周尚未选择难度')
            state['difficulty'] = target
            packets = extra.rotation_packets(account) + [spaces.snapshot(account)]
        elif action == 'story_sakura':
            target = request.get('target')
            parts = {r['id']:r for r in catalog()[4]}
            if type(target) is not int or target not in parts:
                raise ValueError('请选择有效轮回任务')
            editor._sakura(account, catalog()[0], dict(cycle=parts[target]['cycle'], story_id=target))
            packets = [init.response('GetOpenworldReq', account, dict(data_type=0))]
        elif action == 'story_edit':
            _edit_progress(account, request)
            missions.synchronize(account)
            packets = extra.rotation_packets(account) + [missions.mission_snapshot(account)]
        else:
            raise ValueError('未知的剧情编辑请求')
        for packet in packets:
            stage.proto.encode_message(*packet)
    return describe(account, now), packets
