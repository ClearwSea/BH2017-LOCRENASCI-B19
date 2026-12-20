"""Chapter 8 weekly challenge. Changes participate in the stage transaction."""
from copy import deepcopy
from pathlib import Path
import time
import json
import uuid

import server19_stage as stage
import server19_gm as gm

AREAS = {d: list(range(801, 803 if d == 1 else 804)) for d in (1, 2, 3)}
LEVELS = {1: 30, 2: 50, 3: 65}
FINALS = {1: 228206, 2: 238306, 3: 248306}
CHALLENGE = {(21+d)*10000 + 8000 + (area-800)*100 + n: (d, area)
             for d, areas in AREAS.items() for area in areas for n in range(1, 7)}
TRIALS = {base+n for base in (211100, 221100, 231100) for n in range(31,51)}
GET = 'GetExtraStoryChallengeModeDataReq'
RESET = 'ResetExtraStoryChallengeModeReq'


# Only deployed stages may participate in daily resets or paid refills.
LIMITED = set()
EMPTY_DISPLAY = {base + n for base in (210190, 220190, 230190) for n in (1, 2, 3)}


# All Extra rows use chapterId 0. Each Eternal Memory EX follows four
# hard stages in its own area (401..404); unrelated stars cannot unlock it.
EX_STARS = {i: range(i - 4, i) for i in (224105, 224110, 224115, 224120)}


def difficulty(identity):
    if identity in CHALLENGE:
        return CHALLENGE[identity][0]
    tier = identity // 10000 - 20
    if tier not in (1, 2, 3):
        raise ValueError('Unknown extra difficulty: ' + str(identity))
    return tier


def validate_level(row):
    identity = row['levelId']
    if row['type'] != 7 or row['difficulty'] != difficulty(identity):
        raise ValueError('Inconsistent extra difficulty: ' + str(identity))
    if row['unlockStarNum'] and (identity not in EX_STARS or row['unlockStarNum'] != 10
                                 or row['preLevelID'] != [identity - 1]):
        raise ValueError('Unknown extra star gate: ' + str(identity))
    if identity in EMPTY_DISPLAY and row['displayDropList'] == [0] and row['dropList'] == '0':
        row['displayDropList'] = []
    ids = row['displayDropList']
    if any(type(i) is not int or i <= 0 for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('Invalid extra display items: ' + str(identity))
    if not 0 < row['enterTimes'] <= 65535 or row['resetTimes'] < 0:
        raise ValueError('Invalid extra attempts: ' + str(identity))


def refresh_attempts(account, now):
    # Keep the original trial day marker so existing saves roll over once.
    from server19_business_clock import game_date
    from datetime import date
    day = (game_date(now) - date(1970, 1, 1)).days
    state = account.get('kallen_challenge')
    if state is None:
        if not any(r['id'] in LIMITED or r['id'] in TRIALS for r in account.get('stage_list', [])):
            return
        state = account.setdefault('kallen_challenge', {})
    if state.get('day', day) < day:
        for r in account.get('stage_list', []):
            if r['id'] in LIMITED or r['id'] in TRIALS:
                r.update(enter_times=0, reset_times=0, assist_enter_times=0)
    state['day'] = max(day, state.get('day', day))


def week_index(now):
    return ((now + 4*3600)//86400 + 3)//7


ROTATION = {}
ROTATING_STAGE = {}


def configure_rotation(acts):
    slots = {}
    stages = {}
    for row in acts:
        if row['actType'] != 4 or row['areaId'] == 204:
            continue
        key = (row['areaId'], row['location'])
        slots.setdefault(key, []).append(row['actId'])
        for i in row['stageIdList']:
            if i in stages:
                raise ValueError('Duplicate rotating stage')
            stages[i] = row['actId']
    if slots and (len(slots) != 13 or len(stages) != 162):
        raise ValueError('Incomplete exploration rotation')
    ROTATION.clear()
    ROTATION.update({k: sorted(v) for k, v in slots.items()})
    ROTATING_STAGE.clear()
    ROTATING_STAGE.update(stages)


def daily_acts(now=None):
    from server19_business_clock import game_date
    now = time.time() if now is None else now
    index = game_date(now).toordinal()
    index += gm.rotation_offset('exploration_days', now)
    return {choices[index % len(choices)] for choices in ROTATION.values()}


def is_current(identity, now=None):
    act = ROTATING_STAGE.get(identity)
    return act is None or act in daily_acts(now)


def visible_rows(rows):
    current = daily_acts()
    return [r for r in rows if r['id'] not in ROTATING_STAGE or ROTATING_STAGE[r['id']] in current]


def trial_act(now=None):
    # All four acts use map slot 9. Rotate in table order each Monday.
    now = int(time.time() if now is None else now)
    return 31001 + (week_index(now) + gm.rotation_offset('trial_weeks', now)) % 4


def rotation_key():
    now = int(time.time())
    return frozenset(daily_acts(now)), trial_act(now)


def refresh(account, now):
    week = week_index(now)
    state = account.setdefault('kallen_challenge', {})
    rows = account.get('stage_list', [])
    refresh_attempts(account, now)
    active = account.get('stage_runtime', {}).get('active') or {}
    if state.get('week', week) < week and active.get('stage_id') not in CHALLENGE:
        rows[:] = [r for r in rows if r['id'] not in CHALLENGE]
        state.update(week=week, difficulty=0, areas={}, weekly_rewards=[])
        state.pop('reward_difficulty', None)
    state.setdefault('week', week)
    state.setdefault('difficulty', 0)
    state.setdefault('areas', {})
    return state


def unlocked(account, d):
    if d not in LEVELS or account['main']['level'] < LEVELS[d]:
        return False
    if d > 1 and account.get('kallen_challenge', {}).get('completed', 0) >= d-1:
        return True
    row = stage._stage(account, FINALS.get(d-1, 217106))
    return bool(row and row.get('is_done') and row.get('progress', 0) >= 1)


def prerequisites(account, identity, required):
    if identity in (238101, 248101) and unlocked(account, CHALLENGE[identity][0]):
        return []
    return required


def equipment(account, team):
    avatars = [v for v in account['avatar_list'] if v['avatar_id'] in team]
    weapons = {v.get('weapon_unique_id') for v in avatars}
    stigma = {v.get('stigmata_unique_id_'+str(i)) for v in avatars for i in (1,2,3)}
    return avatars, sorted(filter(None, weapons)), sorted(filter(None, stigma))


def recover(row, difficulty, now):
    hours = (now-row['last_recover_time'])//3600
    if hours > 0:
        row['hp_percent'] = min(100, row['hp_percent'] + hours*(4 if difficulty == 3 else 6))
        row['last_recover_time'] += hours*3600
        row['is_die'] = not row['hp_percent']


def check(account, identity, team, assistant):
    if not is_current(identity):
        return 7
    if identity in TRIALS:
        if 31001 + (identity % 100 - 31)//5 != trial_act():
            return 7
        return 0 if sorted(team) == sorted(stage.STORY_TRIAL_AVATARS[identity]) else 5
    if identity not in CHALLENGE:
        return 0
    d, area = CHALLENGE[identity]
    now = int(time.time())
    state = refresh(account, now)
    if state['difficulty'] != d or not unlocked(account, d):
        return 34
    avatars, weapons, stigma = equipment(account, team)
    if assistant or len(avatars) != 3 or any(v['level'] < LEVELS[d] for v in avatars):
        return 13
    for entry in state['areas'].values():
        roster = {v['avatar_id']: v for v in entry['avatar_list']}
        if entry['area_id'] != area:
            if (set(team).intersection(roster) or set(weapons).intersection(entry['weapon_uid_list'])
                    or set(stigma).intersection(entry['stigmata_uid_list'])):
                return 5
        else:
            if len(set(team).union(roster)) > 6:
                return 13
            for i in set(team).intersection(roster):
                recover(roster[i], d, now)
                if roster[i]['is_die']:
                    return 5
    return 0


def empty(area):
    return dict(area_id=area, avatar_list=[], weapon_uid_list=[], stigmata_uid_list=[])


def settle(account, active, body, won):
    identity = active['stage_id']
    if identity not in CHALLENGE:
        return
    d, area = CHALLENGE[identity]
    state = account['kallen_challenge']
    entry = state['areas'].setdefault(str(area), empty(area))
    roster = {v['avatar_id']: v for v in entry['avatar_list']}
    team = active['avatar_id_list']
    now = int(time.time())
    if won:
        milestones(account, state, d, area)
        if identity == FINALS[d]:
            state['completed'] = max(d, state.get('completed', 0))
        paid = state.setdefault('paid', {})
        paid[str(identity)] = sorted(set(paid.get(str(identity), [])) | set(body.get('challenge_index_list', [])))
        for field, items in zip(('weapon_uid_list','stigmata_uid_list'), active['space_gear']):
            entry[field] = sorted(set(entry[field]).union(items))
        for i in team:
            roster.setdefault(i, dict(avatar_id=i, hp_percent=100, sp_percent=0,
                                      last_recover_time=now, is_die=False))
    for v in body.get('avatar_list', []):
        i = v.get('avatar_id')
        if i in team and i in roster:
            row = roster[i]
            hp = 0 if v.get('is_die') else min(100, v.get('hp_percent', row['hp_percent']))
            row.update(hp_percent=hp, sp_percent=min(100,v.get('sp_percent',row['sp_percent'])),
                       last_recover_time=now, is_die=not hp)
    entry['avatar_list'] = list(roster.values())


def snapshot(account):
    now = int(time.time())
    state = refresh(account, now)
    d = state['difficulty']
    # Locked spaces have no team state yet. Keep their cards in the map
    # catalog, but do not advertise them as active challenge destinations.
    entries = []
    for area in AREAS.get(d, []):
        if area != 801:
            previous = (21+d)*10000 + 8000 + (area-801)*100 + 6
            row = stage._stage(account, previous)
            if not row or not row.get('is_done') or row.get('progress', 0) < 1:
                break
        entries.append(state['areas'].get(str(area), empty(area)))
    for entry in entries:
        for row in entry['avatar_list']:
            recover(row, d, now)
    return GET[:-3]+'Rsp', dict(retcode=0, chapter_id=8, choose_difficulty=d,
                                is_can_reset=not d, challenge_area_list=entries)


def response(name, account, values, account_path):
    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve()
    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        state = refresh(current, int(time.time()))
        chapter = values.get('chapter_id', 8)
        if chapter == 8:
            acknowledge(current, path.parent)
            deliver(current, state)
        if name == RESET:
            d = values.get('difficulty', 0)
            ok = chapter == 8 and state['difficulty'] in (0, d) and unlocked(current, d)
            if ok:
                state['difficulty'] = d
            result = RESET[:-3]+'Rsp', dict(retcode=0 if ok else 1, chapter_id=chapter, difficulty=d)
        elif chapter == 8:
            result = snapshot(current)
        else:
            result = GET[:-3]+'Rsp', dict(retcode=1, chapter_id=chapter)
        stage.proto.encode_message(*result)
        if current != before:
            stage._save(path, before, current)
        stage._sync(account, current)
        return result


MILESTONES = {}


def configure(directory):
    """Join 1.9 mission conditions to rewards. Never use the chapter preview."""
    import json
    base = directory.parents[2] / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset'
    missions = {v['id']: v for v in json.loads((base/'missiondata').read_bytes())}
    rewards = {v['RewardID']: v for v in json.loads((base/'rewarddata').read_bytes())}
    catalog = {}
    for identity, (d, area) in sorted(CHALLENGE.items()):
        if identity % 2:
            continue
        offset = 3*(area-801) + identity%10//2 - 1
        for mid, way in ((12220+10*d+offset,5),(60511+10*d+offset,71)):
            m = missions[mid]
            r = rewards[m['rewardId']]
            if (m['finishWay'] != way or m['rewardId'] != mid
                    or (way == 5 and m['finishParaInt'] != identity)
                    or (way == 71 and m['totalProgress'] != (4,10,16)[offset%3])
                    or any(r['Reward'+k] for k in ('Exp','Stamina','SkillPoint','FriendPoint','DutyPoint'))):
                raise ValueError('Unexpected space mission '+str(mid))
            items = {r[f'RewardItem{i}ID']: r[f'RewardItem{i}Num'] for i in range(1,6)
                     if r[f'RewardItem{i}ID']}
            if not set(items) <= {7208,10112}:
                raise ValueError('Unsupported space reward')
            catalog[mid] = (d,area,identity if way==5 else None,m['totalProgress'],
                            dict(scoin=r['RewardSCoin'],hcoin=r['RewardHCoin'],items=items))
    MILESTONES.clear()
    MILESTONES.update(catalog)


def reward_difficulty(state):
    # A pre-GM save can already have earned tiers. A pending award from a
    # previous week is not proof of a payout in the current week.
    if state.get('reward_difficulty') in LEVELS:
        return state['reward_difficulty']
    for mid in state.get('weekly_rewards', []):
        if mid in MILESTONES:
            return MILESTONES[mid][0]
    return 0


def reset_challenge(account, now):
    state = refresh(account, now)
    if not state['difficulty']:
        raise ValueError('本周尚未选择挑战难度')
    if account.get('stage_runtime', {}).get('active'):
        raise ValueError('请先结束当前战斗')
    state.update(difficulty=0, areas={})
    account['stage_list'] = [r for r in account['stage_list'] if r['id'] not in CHALLENGE]
    for sid in CHALLENGE:
        account.get('stage_editor_stars', {}).pop(str(sid), None)


def milestones(account, state, d, area):
    # No native achievement group survives in this input. Credit completed
    # tiers automatically. Preserve overflow across weeks for a later retry.
    wins = {v['id']: v for v in account.get('stage_list', [])
            if CHALLENGE.get(v['id']) == (d,area) and v.get('is_done')}
    stars = sum(len(set(v.get('challenge_index_list', []))) for v in wins.values())
    if reward_difficulty(state) not in (0, d):
        deliver(account, state)
        return
    paid = state.setdefault('weekly_rewards', [])
    pending = state.setdefault('pending', [])
    fresh = set()
    for mid,(diff,zone,level,threshold,reward) in MILESTONES.items():
        if (diff,zone) != (d,area) or mid in paid:
            continue
        if (level in wins if level else stars >= threshold):
            state['reward_difficulty'] = d
            paid.append(mid)
            pending.append(mid)
            fresh.add(mid)
    deliver(account, state, fresh)


def deliver(account, state, fresh=()):
    from server19_account_maintenance import SCOIN_LIMIT
    for mid in list(state.get('pending', [])):
        reward = MILESTONES[mid][-1]
        inventory = {k: deepcopy(account.get(k, [])) for k in ('material_list','avatar_list')}
        try:
            stage._grant_drops(inventory, {(i,0): n for i,n in reward['items'].items()})
            balances = {k: stage._u32(account['main'][k]+reward[k], k) for k in ('scoin','hcoin')}
        except ValueError:
            continue
        if balances['scoin'] > SCOIN_LIMIT:
            continue
        account.update(inventory)
        account['main'].update(balances)
        state['pending'].remove(mid)
        # Store the actual credit in the same transaction as the inventory.
        # Never use preview values, ungranted milestones or the stage reward.
        notice = state.setdefault('reward_notice', {'amounts': {}, 'sources': []})
        notice['token'] = uuid.uuid4().hex
        source = '通关奖励' if mid < 60000 else '空间同步奖励'
        if mid not in fresh:
            source += '补发'
        if source not in notice['sources']:
            notice['sources'].append(source)
        for key, amount in {**balances_from(reward), **reward['items']}.items():
            if amount:
                totals = notice['amounts']
                totals[str(key)] = totals.get(str(key), 0) + amount


def balances_from(reward):
    return {key: reward[key] for key in ('scoin', 'hcoin')}


def acknowledge(account, directory):
    state = account.get('kallen_challenge', {})
    notice = state.get('reward_notice')
    if not notice:
        return
    try:
        if (directory/'space-reward-seen').read_bytes() == notice['token'].encode('ascii'):
            del state['reward_notice']
    except OSError:
        pass


def publish(account, directory):
    # Called by the map's achievement query after the result screen has closed.
    # A UI failure cannot roll back a win or trigger another grant.
    notice = account.get('kallen_challenge', {}).get('reward_notice')
    if not notice:
        return
    labels = [('scoin','金币'), ('hcoin','水晶'), ('7208','特典卡带'),
              ('10112','圣仪装·今样角色灵魂')]
    rows = [dict(label=label, num=notice['amounts'][key]) for key,label in labels
            if notice['amounts'].get(key, 0) > 0]
    if not rows:
        return
    receipt = dict(token=notice['token'], source='  ·  '.join(notice['sources']), rows=rows)
    path = directory/'space-reward-ready.json'
    tmp = directory/('space-reward-'+uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
