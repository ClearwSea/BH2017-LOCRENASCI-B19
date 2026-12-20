"""Restore difficulty variants of existing map nodes, without opening exploration or EX."""
from collections import Counter, defaultdict
from .core import BuildError, read_json, write_json


def _reward(row):
    fields = ('Exp', 'HCoin', 'Stamina', 'SkillPoint', 'FriendPoint', 'DutyPoint')
    if any(row['Reward'+key] for key in fields):
        raise BuildError('Unexpected Extra achievement currency')
    items = []
    for n in range(1, 6):
        key = 'RewardItem'+str(n)
        identity = row[key+'ID']
        if identity:
            if identity not in (7008, 7009, 10402, 10403, 10501) or row[key+'Num'] <= 0 or row[key+'Level']:
                raise BuildError('Unexpected Extra achievement item')
            items.append(dict(id=identity, level=0, num=row[key+'Num']))
    return dict(exp=0, scoin=row['RewardSCoin'], hcoin=0, stamina=0, skill_point=0,
                friends_point=0, duty_point=0, item_list=items)


def extend(catalog, metadata, source, resources, ready):
    original = {r['actId']: r for r in read_json(source/'extrastoryact')}
    acts = read_json(catalog/'extrastoryact')
    area_by_stage = {}
    for act in acts:
        area = act['areaId']
        if area // 100 not in (1, 2, 4) or area == 204 or act["actType"] in (2, 4):
            continue
        row = original[act['actId']]
        normal = [i for i in row['stageIdList'] if i // 10000 == 21]
        if (row['areaId'] != area or row['location'] != act['location']
                or set(normal) != {i for i in act['stageIdList'] if i // 10000 == 21}):
            raise BuildError('Extra map node changed')
        for i in row['stageIdList']:
            if i in normal:
                continue
            if i in area_by_stage or i % 10000 + 210000 not in normal:
                raise BuildError('Unpaired Extra difficulty')
            area_by_stage[i] = area
        act['stageIdList'] = row['stageIdList']
    ids = set(area_by_stage)
    if Counter(a//100 for a in area_by_stage.values()) != {1:42, 2:36, 4:16}:
        raise BuildError('Incomplete Extra difficulty set')
    enabled = set(ready['stage_ids']) | ids
    for folder in (catalog, metadata):
        levels = {r['levelId']:r for r in read_json(folder/'stagedata_main') if r['levelId'] in ids}
        if set(levels) != ids:
            raise BuildError('Missing Extra difficulty metadata')
        for i, row in levels.items():
            script = row['luaFile'].lower()
            if (row['type'] != 7 or row['difficulty'] != i//10000-20 or row['difficulty'] not in (2, 3)
                    or set(row['preLevelID']) - enabled - {0}
                    or not script.startswith('lua/levels/') or '..' in script
                    or not (resources/script).is_file()):
                raise BuildError('Invalid Extra difficulty '+str(i))
    grouped, rewards, missions = achievements(source, area_by_stage, levels)
    missing = ids - {m['finishParaInt'] for m in missions}
    if len(grouped) != 18 or len(missions) != 88 or missing != {221116,221117,221118,231116,231117,231118}:
        raise BuildError('Extra achievement coverage changed')
    for folder in (catalog, metadata):
        write_json(folder/'extrastoryact', acts)
    count = install_achievements(catalog, metadata, source, grouped, rewards)
    ready['stage_ids'] = sorted(enabled)
    ready['missing_clear_achievement_stage_ids'] = sorted(set(ready.get('missing_clear_achievement_stage_ids', [])) | missing)
    ready['kallen_boundary']['new_achievements'] = 'No additional chapter 7/8 achievements'
    return dict(levels=len(ids), achievements=count, groups=len(grouped))


def achievements(source, area_by_stage, levels):
    ids = set(area_by_stage)
    grouped = defaultdict(list)
    rewards = {r['RewardID']: r for r in read_json(source/'rewarddata')}
    missions = [m for m in read_json(source/'missiondata') if 60000 <= m['id'] < 70000
                and m['finishWay'] == 5 and m['finishParaInt'] in ids]
    for m in missions:
        i = m['finishParaInt']
        if m['totalProgress'] != 1 or m['rewardId'] != m['id'] or m['isAutoReward']:
            raise BuildError('Unexpected Extra mission condition')
        grouped[area_by_stage[i]*100 + levels[i]['difficulty']].append(m)
    return grouped, rewards, missions


def install_achievements(catalog, metadata, source, grouped, rewards, append=False):
    offsets = Counter()
    if append:
        additions = {m['id'] for members in grouped.values() for m in members}
        for r in read_json(catalog/'extrastoryachieve'):
            if r['missionId'] not in additions:
                offsets[r['groupId']] = max(offsets[r['groupId']], r['achieveLocation'] + 1)
        if not grouped.keys() <= offsets.keys():
            raise BuildError('Unknown exploration group')
    extra = []
    groups = []
    linear = []
    links = []
    for group, members in sorted(grouped.items()):
        area, tier = divmod(group,100)
        groups.append(dict(groupID=group, rewardID=0, groupType=1, areaID=area,
                           difficulty=tier, chapterID=area//100))
        for pos, m in enumerate(sorted(members, key=lambda v:v['id'])):
            mid = m['id']
            linear.append(dict(MissionID=mid, PreMissionId=0, MinLevel=20, IsAchievement=1))
            links.append(dict(missionId=mid, groupId=group, achieveLocation=offsets[group]+pos))
            extra.append(dict(mission_id=mid, stage_id=m['finishParaInt'], group_id=group, reward=_reward(rewards[mid])))
    def merge(path, key, additions):
        rows = read_json(path)
        known = {r[key]:r for r in rows}
        for r in additions:
            if r[key] in known and known[r[key]] != r:
                raise BuildError('Conflicting Extra row in '+path.name)
            known[r[key]] = r
        write_json(path, list(known.values()))
    displays = {r['displayId']:r for r in read_json(source/'extrastoryachievedisplay')}
    for folder in (catalog, metadata):
        if append:
            merge(folder/'extrastoryachieve','missionId',links)
            merge(folder/'linearmissiondata','MissionID',linear)
            continue
        merge(folder/'extrastoryachievegroup','groupID',groups)
        merge(folder/'extrastoryachieve','missionId',links)
        merge(folder/'linearmissiondata','MissionID',linear)
        rows = read_json(folder/'extrastoryachievedisplay')
        for r in rows:
            r['groupIDList'] = displays[r['displayId']]['groupIDList']
        if {g for r in rows for g in r['groupIDList'] if g%100>1} != set(grouped):
            raise BuildError('Missing difficulty achievement tab')
        write_json(folder/'extrastoryachievedisplay', rows)
    merge(catalog/'extra-achievement-catalog.json','mission_id',extra)
    return len(extra)
