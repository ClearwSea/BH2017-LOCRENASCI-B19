"""Offline ExBoss score population, using the existing Endless identities.

Scores are simulation data only. Player results come from the ExBoss battle
protocol. The population is deterministic for a period and never writes the
player account or interferes with native UI and battle objects.
"""
from bisect import bisect_left
import random
import math

import server19_endless as endless

_POPULATION = 10000  # Includes the local player and 9999 simulated captains.
_UID_BASE = 900000000
_MAX_U32 = (1 << 32) - 1
_LEADERS = {
    101: ('第二名我求你了', '我就差一分啊！', '差两分睡不着'),
    102: ('停手吧你没机会的', '差一分你给我等着', '第二名也给我等着'),
    103: endless.INFINITE_LEADERS,
}
_UID_OFFSETS = {101: 19, 102: 38, 103: 0}


def captain_runs(player, uid, begin, end, now, boss_caps, events=None):
    """Stable specialist and play hours, with fresh attempts each week."""
    profile = random.Random(endless.seed(player, 'arena-profile', uid))
    specialty = profile.choice((1001, 201, 3001, 4001, 501, 601, 701, 8001, 9001))
    skill = profile.randint(77, 92)
    # Week starts at 04:00 local time. Morning, lunch and evening players.
    hours = profile.choice((3, 8, 15, 18))
    late = profile.choice((0, 1, 2))
    runs = {}
    roots = sorted(boss_caps)
    opener = specialty if specialty in roots else profile.choice(roots)
    for root, cap in sorted(boss_caps.items()):
        rng = random.Random(endless.seed(player, begin, uid, root))
        percent = min(99, skill + rng.randint(-3, 3) + (8 if root == specialty else 0))
        goal = max(1, cap * percent // 100)
        # A first clear, a gear/team improvement and a final push. A player's
        # preferred boss gets priority even when the GM reorders the roster.
        first = 0 if root == opener else rng.randint(0, late)
        middle = rng.randint(max(2, first+1), 4)
        final = rng.randint(5, 6)
        value, reached = 0, begin
        for day, ratio in [(first, rng.randint(36, 58)), (middle, rng.randint(72, 90)), (final, 100)]:
            minute = (day * 24 + hours) * 60 + rng.randint(-60, 115)
            if root == opener and day == first:
                minute = rng.randint(5, 240)
            tick = begin + (end - begin) * minute // 10080
            points = goal * ratio // 100
            if events is not None and now >= tick and points > value:
                events.append((tick, uid, points - value))
            if now >= tick and points > value:
                value, reached = points, tick
        runs[root] = (value, reached)
    return runs


def population_bands(events, begin, end, now, ceiling):
    """Scale score bands, not individual scores, to the visible field.

    Each cohort publishes every six hours. Preserve the first posting time for
    equal scores so merely refreshing cannot change the ordering of a tie.
    """
    events.sort()
    totals = {}
    cursor = 0
    upper = max(1, ceiling * 70 // 100)
    bands = []
    for batch in range(1, 113):
        tick = begin + math.ceil(batch * (end - begin) / 112)
        if tick > now:
            break
        while cursor < len(events) and events[cursor][0] <= tick:
            _, uid, delta = events[cursor]
            totals[uid] = totals.get(uid, 0) + delta
            cursor += 1
        limit = max(0, min(totals.values()) - 1) if len(totals) == 16 else 0
        bands.append(min(limit, upper))
    profiles = []
    for group in range(4):
        times = [begin]
        for idx in range(4 + group, len(bands)+1, 4):
            times.append(begin + math.ceil(idx * (end - begin) / 112))
        for pace in (60, 72, 84, 96, 108):
            curve = [0] + [min(bands[idx-1], upper * idx // pace)
                           for idx in range(4 + group, len(bands)+1, 4)]
            profiles.append((curve, times))
    return upper, profiles


def leaderboard(account, begin, end, now, score, achieved_time, rank_id, names, score_ceiling, *, boss_caps=None):
    """Return original 1.9 rank response fields from one deterministic field.

    The highest group's first three use Endless's infinite-group identities;
    the lower groups have their own requested leaders and disjoint UIDs.
    Other displayed names come from the same Endless name pool;
    anonymous population members contribute to the percentage and are never
    returned as fake profile records. Period score bands are diagnostic values
    and should be calibrated against actual ExBoss client results.
    """
    unique_names = list(dict.fromkeys(names))
    if not (0 < score_ceiling <= _MAX_U32 and 0 <= score <= score_ceiling
            and begin < end and len(unique_names) >= 48 and rank_id in _LEADERS):
        raise ValueError('Invalid score, period or Endless name pool')
    if boss_caps is not None and (len(boss_caps) != 3 or sum(boss_caps.values()) != score_ceiling
                                  or min(boss_caps.values()) < 1):
        raise ValueError('Invalid arena scoring limits')
    roster = begin if boss_caps is None else 'regulars'
    rng = random.Random(endless.seed(account['uid'], roster, 'exboss', 'names'))
    sampled = rng.sample(unique_names, 48)
    offset = (rank_id - 101) * 16
    visible_names = list(_LEADERS[rank_id]) + sampled[offset:offset + 16]
    uid_base = _UID_BASE + _UID_OFFSETS[rank_id]
    fraction = min(1.0, max(0.0, (now - begin) / (end - begin)))
    rng = random.Random(endless.seed(account['uid'], begin, rank_id, 'exboss'))

    # Visible NPCs are the leading part of the same population, not a second
    # independent leaderboard. Lower population goals and slower pace ensure
    # that omitted anonymous NPCs cannot outrank the visible sixteen.
    def progress(goal, pace):
        value = int(goal * min(1.0, fraction / pace))
        reached = begin + math.ceil(value * pace * (end - begin) / goal)
        return value, reached

    visible, events = [], []
    for index in range(3, 19):
        goal = rng.randint(max(1, score_ceiling * 73 // 100), max(1, score_ceiling * 99 // 100))
        pace = rng.uniform(.35, .50)
        if boss_caps is None:
            value, reached = progress(goal, pace)
        else:
            runs = captain_runs(account['uid'], uid_base + index, begin, end, now, boss_caps, events)
            value = sum(points for points, _ in runs.values())
            reached = max(t for _, t in runs.values())
        visible.append((value, uid_base + index, visible_names[index], reached))
    if boss_caps is not None:
        upper, profiles = population_bands(events, begin, end, now, score_ceiling)
    anonymous = []
    for index in range(_POPULATION - 20):
        goal = rng.randint(max(1, score_ceiling // 48), max(1, score_ceiling * 70 // 100))
        if boss_caps is None:
            anonymous.append(progress(goal, rng.uniform(.50, 1.0)))
        else:
            curve, times = profiles[index % len(profiles)]
            value = goal * curve[-1] // upper
            threshold = (value * upper + goal - 1) // goal
            anonymous.append((value, times[bisect_left(curve, threshold)]))

    # Fixed leaders retain an earlier tie-break if the user reaches the exact
    # theoretical ceiling; simulated scores never exceed that ceiling.
    leader_base = max(score, score_ceiling * 98 // 100, *(row[0] for row in visible))
    leaders = [(min(score_ceiling, leader_base + 3 - i), uid_base + i, visible_names[i], begin) for i in range(3)]
    def before(value, reached):
        return value > score or (value == score and reached <= achieved_time)
    ahead = 3 + sum(before(value, reached) for value, _, _, reached in visible)
    ahead += sum(before(value, reached) for value, reached in anonymous)
    player_rank = min(10000, ahead + 1) if score else 0

    rows = []
    for value, uid, nickname, reached in sorted(leaders + visible, key=lambda x: (-x[0], x[3], x[1])):
        position = 1 + sum(other[0] > value or (other[0] == value and (other[3], other[1]) < (reached, uid))
                           for other in leaders + visible)
        if score and (score > value or (score == value and achieved_time < reached)):
            position += 1
        rows.append({'uid': uid, 'score': value, 'rank': position, 'nickname': nickname,
                     'armada_id': 0, 'armada_name': ''})
    mine = {'uid': account['uid'], 'score': score, 'rank': player_rank,
            'nickname': account['main'].get('nickname', ''), 'armada_id': 0,
            'armada_name': ''}
    return {'retcode': 0, 'rank_id': rank_id, 'my_rank': mine,
            'rank_list': rows, 'is_filtered': False}
