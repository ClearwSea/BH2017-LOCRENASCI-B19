"""Fourth-cycle servant feeding and passive material collection."""

# Skill 9 in servantskilldata and Servant_Skill_Info_9 in textmap_servant.
COLLECT_LEVEL = 8
COLLECT_SECONDS = 23 * 60 * 60
# Offline policy: one of each one-star fire, ore, herb and timber from the
# Sakura gathering table. First claim is ready on unlock, no stacked claims.
COLLECT_MATERIALS = (5550, 5553, 5556, 5562)


def collect(account, catalog, now):
    from server19_commissions import Commissions
    world = account['openworld_data']
    if (not catalog.get('fourth_cycle') or 405 not in world['finish_story_id_list']
            or world.get('servant_level', 0) < COLLECT_LEVEL):
        return {'retcode': 2}  # SERVANT_LEVEL_LIMIT
    now = int(now)
    if now < world.get('next_servant_collect_time', 0):
        return {'retcode': 3}  # IN_CD_TIME
    reward = dict(exp=0, scoin=0, hcoin=0, stamina=0, skill_point=0,
                  friends_point=0, duty_point=0, item_list=[
                      dict(id=item_id, level=0, num=1) for item_id in COLLECT_MATERIALS])
    # The caller holds the stage transaction lock. A full inventory rejects
    # the entire claim before any material or timestamp can be committed.
    Commissions.grant(account, reward)
    world['next_servant_collect_time'] = now + COLLECT_SECONDS
    return dict(retcode=0, reward_list=[reward])



def add_exp(account, values, catalog):
    world = account['openworld_data']
    if not catalog.get('fourth_cycle') or 405 not in world['finish_story_id_list']:
        return {'retcode': 1}
    identity, count = values.get('material_id'), values.get('material_num')
    if type(identity) is not int or type(count) is not int or count <= 0:
        return {'retcode': 1}
    config = next((r for r in catalog['servant_materials'] if r['ID'] == identity), None)
    owned = next((r for r in account.get('material_list', []) if r['id'] == identity), None)
    if config is None or owned is None or owned['num'] < count:
        return {'retcode': 1}
    levels = {r['Level']: r for r in catalog['servant_levels']}
    # Original CalculateLevelAfter76668 caps at max_quest_level, not its
    # weekly rolled-back current level; GetServantMaxLevel70292 reads table max.
    cap = min(max(levels), max(1, world['quest_data'].get('max_quest_level', 1)))
    level, exp = world['servant_level'], world['servant_exp']
    if level >= cap and exp >= levels[level]['Exp']:
        return {'retcode': 1}
    total = exp + config['ServantExpProvide'] * count
    while level < cap and total >= levels[level]['Exp']:
        total -= levels[level]['Exp']
        level += 1
    # At the adventure-level ceiling, the original preview still has an
    # EXP bar for that level. Do not silently discard overflowing materials.
    if level >= cap and total > levels[level]['Exp']:
        return {'retcode': 1}
    owned['num'] -= count
    world.update(servant_level=level, servant_exp=total)
    return {'retcode': 0}
