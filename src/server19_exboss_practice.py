"""Per-login ExBoss practice. Call under the account transaction lock.

No practice state goes into the save, including pending attempts and retries.
"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json

import server19_protocol as proto

_sessions = {}


def mode(path):
    return _sessions.get(Path(path).resolve(), {})


def recover(path, reason):
    # On reconnect drop an unfinished attempt, never silently start charging
    # attempts again while the practice indicator is still on screen.
    if reason == 'server_start':
        _sessions.pop(Path(path).resolve(), None)
    elif mode(path):
        mode(path).update(active=None, last=None)


def describe(ex, account, path, now):
    view = ex.describe_current(account, now)
    p = mode(path)
    view.update(practice=p.get('tier', 0), practice_active=bool(p.get('active')))
    if not p:
        return view
    view['revision'] = hashlib.sha256(json.dumps(
        [view['revision'], view['practice'], view['practice_active']]).encode()).hexdigest()
    return view


def _formal(ex, account, now):
    # Isolate weekly rollover and any unclaimed rewards from the live save.
    shadow = deepcopy(account)
    return ex._state(shadow, now)


def _view(ex, state, tier):
    info = ex._info(state, None)
    if tier:
        info['enter_times'] = 0
        info['boss_id_list'] = [
            dict(boss_id=root + tier - 1, score=0, avatar_id_list=[],
                 weapon_id_list=[], stigmata_id_list=[]) for root in ex._state_roots(state)]
    return info


def switch(ex, account, path, now, request):
    view = describe(ex, account, path, now)
    tier = request.get('tier')
    if type(tier) is not int or not 0 <= tier <= 5:
        raise ValueError('请选择正式挑战或模拟难度')
    if view['active'] or view['practice_active']:
        raise ValueError('请先结束当前战斗')
    if view['revision'] != request.get('revision') or view['begin'] != request.get('begin'):
        raise ValueError('本周战场已变更，请重新打开设置')
    if not view['available'] and tier:
        raise ValueError('记忆战场暂不可用')
    state = _formal(ex, account, now)
    info = _view(ex, state, tier)
    result = {'retcode': 0, 'boss_info': info}
    proto.encode_message('GetExBossInfoRsp', result)
    key = Path(path).resolve()
    if tier:
        _sessions[key] = dict(tier=tier, active=None, last=None, uid=account['uid'])
    else:
        _sessions.pop(key, None)
    return ('GetExBossInfoRsp', result)


def rank_response(ex, account, state, request, now):
    # The UI waits for one distinct key per configured bracket before it
    # releases the all-ranks view. Never carry personal scores across groups.
    group = request.get('rank_id', state['rank_id'])
    if type(group) is not int or group not in ex.DAILY_LIMITS:
        return {'retcode': 1}
    if group != state['rank_id']:
        state = dict(state, rank_id=group, score_time=0,
                     bosses={key: dict(row, score=0) for key, row in state['bosses'].items()})
    return ex._rank(account, state, now)


def _handle(ex, p, account, name, request, now):
    if account['uid'] != p['uid'] or account['main']['level'] < 38:
        return {'retcode': 1}
    if name == 'ExBossStageEndReq':
        # A run started before rollover is still a practice run.
        active = p['active']
        if not active:
            last = p.get('last')
            return last[1] if last and last[0] == request else {'retcode': 1}
        status = request.get('end_status')
        score = request.get('score', 0)
        if (request.get('boss_id') != active['boss'] or status not in (1, 2, 3, 4)
                or type(score) is not int or not 0 <= score <= (1 << 32) - 4):
            return {'retcode': 1}
        result = {'retcode': 0, 'end_status': status, 'boss_id': active['boss']}
        p.update(active=None, last=(deepcopy(request), result))
        return result
    if name == 'GetExBossScheduleReq':
        return ex._handle(name, deepcopy(account), request, now)
    if name == 'ExBossStageBeginReq' and p['active']:
        team = request.get('avatar_id_list', [])
        team = team if isinstance(team, list) else [team]
        return {'retcode': 0 if p['active'] == dict(boss=request.get('boss_id'), team=team) else 1}
    state = _formal(ex, account, now)
    if name == 'GetExBossRankReq':
        return rank_response(ex, account, state, request, now)
    info = _view(ex, state, p['tier'])
    if name == 'GetExBossInfoReq':
        return {'retcode': 0, 'boss_info': info}
    if name != 'ExBossStageBeginReq':
        return {'retcode': 1}
    team = request.get('avatar_id_list', [])
    team = team if isinstance(team, list) else [team]
    boss = request.get('boss_id')
    owned = {a['avatar_id'] for a in account.get('avatar_list', []) if a.get('star', 0) > 0}
    if (boss not in [r['boss_id'] for r in info['boss_id_list']] or not 1 <= len(team) <= 3
            or len(set(team)) != len(team) or not set(team) <= owned):
        return {'retcode': 1}
    run = dict(boss=boss, team=team)
    p.update(active=run, last=None)
    return {'retcode': 0}


def response(ex, account, path, name, request, now):
    candidate = deepcopy(mode(path))
    result = _handle(ex, candidate, account, name, request, now)
    response_name = name[:-3] + 'Rsp'
    proto.encode_message(response_name, result)
    if result['retcode'] == 0:
        _sessions[Path(path).resolve()] = deepcopy(candidate)
    return response_name, result
