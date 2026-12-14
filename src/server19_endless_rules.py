"""Shared Endless item rules for the game server and the build preview."""

STRENGTH = 70001
WEAKNESS = 70002
HIDE = 70015
RESIST = 70016
SUMMIT = 70017

STRENGTH_SECONDS = 90
WEAKNESS_SECONDS = 7200
WEAKNESS_FLOORS = 1
BOMB_SECONDS = 5400
BOMB_RANK_GAP = 2
BOMB_LIMIT = 1
BOMB_FLOORS = {70003: 1, 70008: 3}
HIDE_SECONDS = 1800
SUMMIT_SECONDS = 300
TRAP_CHARGES = 1
TARGET_COOLDOWN_SECONDS = 60

_EFFECT_CHARGES = {STRENGTH: 1, RESIST: 3}


def effect_charges(item_id):
    return _EFFECT_CHARGES.get(item_id, 0)


def eligible_ids(catalog):
    return [item_id for item_id in catalog['item_ids'] if item_id != SUMMIT]


def initial_items(catalog):
    return {str(item_id): 1 for item_id in eligible_ids(catalog)}


def drop_id(catalog, floor):
    ids = eligible_ids(catalog)
    if not ids:
        raise ValueError('Endless catalog has no eligible rewards')
    if floor < 1:
        raise ValueError('Endless floor must be positive')
    return ids[(floor - 1) % len(ids)]


def migrate_items(s, catalog):
    """Move the retired inventory item into the ordinary invisibility stack."""
    # The two IDs are fixed even when an older catalog omits one of them.
    items = s.get('items', {})
    count = items.pop(str(SUMMIT), 0)
    if count:
        hide_key = str(HIDE)
        items[hide_key] = items.get(hide_key, 0) + count


def grant_summit(s, now):
    """Apply the one-time summit effect and report whether it was granted."""
    if s.get('summit_granted'):
        return False
    s['summit_granted'] = True
    expires = now + SUMMIT_SECONDS
    if expires > s.get('hidden_until', 0):
        s['hidden_until'] = expires
        s['hidden_item'] = SUMMIT
    return True


def consume_started_strength(s):
    """A loaded pre-upgrade battle may still have its applied strength pending."""
    active = s.get('active') or {}
    if STRENGTH in active.get('response', {}).get('effect_item_id_list', ()):
        s['effects'] = [x for x in s.get('effects', ()) if x['item_id'] != STRENGTH]


TRAPS = (70013, 70014)


def weaken(target, now):
    effects = target.setdefault('effects', [])
    if any(e['item_id'] == WEAKNESS and e['expire_time'] > now for e in effects):
        return False
    effects[:] = [e for e in effects if e['item_id'] != WEAKNESS]
    effects.append(dict(item_id=WEAKNESS, effect_times=WEAKNESS_FLOORS,
                        expire_time=now + WEAKNESS_SECONDS))
    return True


def place_trap(s, uid, floor, item, now):
    traps = s.setdefault('traps', {})
    if item not in TRAPS or str(floor) in traps or not 1 <= floor <= 33:
        return False
    traps[str(floor)] = dict(uid=uid, item_id=item, placed_at=now)
    return True


def take_trap(s, uid, floor, now):
    traps = s.get('traps', {})
    trap = traps.get(str(floor))
    if trap and trap['uid'] != uid and trap['placed_at'] <= now:
        return traps.pop(str(floor))['item_id']
