"""Admission and charging inside the existing StageBegin transaction."""
CHIP = 9007


def eligible(account, config, level):
    if config['type'] == 7:
        import server19_extra_story as extra
        if config['levelId'] not in extra.FAST_STAGES:
            return False
    elif config['type'] != 1:
        return False
    goals = config['challengeList']
    if (not goals or not level.get('is_done') or
            account['main']['level'] < config['recommendPlayerLevel'] or
            not set(range(len(goals))).issubset(level.get('challenge_index_list', []))):
        return False
    stacks = [m for m in account.get('material_list', []) if m['id'] == CHIP]
    return len(stacks) == 1 and type(stacks[0]['num']) is int and stacks[0]['num'] > 0


def charge(account, active):
    items = account['material_list']
    item = next(m for m in items if m['id'] == CHIP)
    item['num'] -= 1
    if not item['num']:
        items.remove(item)
    active['fast_mode'] = {'chip': CHIP, 'cost': 1, 'remaining': item['num']}


def inventory(account):
    from copy import deepcopy
    items = [deepcopy(m) for m in account.get('material_list', []) if m.get('num', 0) > 0]
    active = account.get('stage_runtime', {}).get('active') or {}
    if active.get('fast_mode') and not any(m['id'] == CHIP for m in items):
        items.append({'id': CHIP, 'num': 0})
    return items
