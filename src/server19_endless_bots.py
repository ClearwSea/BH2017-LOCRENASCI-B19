"""Persisted event schedules for the 19 offline Endless opponents."""

import hashlib
import heapq
import server19_endless_rules as rules
import math
import random

from server19_endless_rules import drop_id, grant_summit, initial_items


BOT_COUNT = 19
FIRST_BOT_UID = 900000000
SUMMIT_FLOOR = 33
LEADER_SECONDS = (60, 75, 90)

# Name, probability out of 100, login fraction of the target time, climb curve.
PERSONALITIES = (
    ("佛系", 25, 0.23, 0.85),
    ("普通", 30, 0.05, 1.00),
    ("保级", 15, 0.10, 1.60),
    ("冲榜", 15, 0.01, 1.90),
    ("复仇", 10, 0.35, 1.45),
    ("偷榜", 5, 0.72, 1.40),
)


def _seed(*parts):
    # Preserve the original runtime's opponent and nickname seeds.
    digest = hashlib.sha256(":".join(map(str, parts)).encode()).hexdigest()
    return int(digest[:12], 16)


def _personality(s, uid, index):
    roll = random.Random(_seed(s["begin"], s["group"], uid, index, "personality")).randrange(100)
    for name, weight, login_fraction, curve in PERSONALITIES:
        if roll < weight:
            return name, login_fraction, curve
        roll -= weight


def _schedule(s, goal, pace, login_fraction, curve, legacy):
    begin = s["begin"]
    target = (s["end"] - begin) * pace
    login = begin + math.ceil(target * login_fraction)
    floors = []
    for floor in range(1, goal + 1):
        fraction = floor / goal
        scheduled = target if floor == goal else target * (
            login_fraction + (1 - login_fraction) * fraction ** curve
        )
        if legacy:
            # Each floor remains at least as early as in the old linear projection.
            # This also keeps migration independent of the first query time.
            scheduled = min(scheduled, target * fraction)
        floors.append(begin + math.ceil(scheduled))
    return min(login, floors[0]) if floors else login, floors


def _clear(bot, floor, when, catalog, cap, begin):
    if floor not in bot["claimed_floors"]:
        item = str(drop_id(catalog, floor))
        bot["items"][item] = bot["items"].get(item, 0) + 1
        bot["claimed_floors"].append(floor)
    bot["floor_times"].append(when)
    bot["progress"] = floor
    bot["max_progress"] = max(bot["max_progress"], floor)
    seconds = bot["target_summit_seconds"]
    bot["progress_time"] = begin + seconds if floor == cap and seconds is not None else when
    if floor == SUMMIT_FLOOR:
        grant_summit(bot, when)


def _initialize(a, s, catalog, leaders, cap, legacy):
    pool = catalog.get("bot_names", [])
    name_rng = random.Random(_seed(a["uid"], s["begin"], s["group"], "names"))
    if len(pool) >= BOT_COUNT:
        names = name_rng.sample(pool, BOT_COUNT)
    else:
        names = [f"模拟舰长{index + 1:02d}" for index in range(BOT_COUNT)]
    special = LEADER_SECONDS if s["group"] == 7 else ()
    if special:
        names[:len(special)] = leaders

    bots = []
    for index, nickname in enumerate(names):
        rng = random.Random(_seed(s["begin"], s["group"], a["uid"], index))
        if "climate_opponents" in s:
            opponent = s["climate_opponents"][index]
            goal = min(cap, max(0, opponent["goal"]))
            pace = score_pace = opponent["pace"]
        else:
            goal = rng.randint(min(4, cap), cap)
            pace = rng.uniform(0.35, 0.95)
            score_pace = rng.uniform(0.35, 0.95)
        personality, login_fraction, curve = _personality(s, a["uid"], index)
        # Late challengers reserve their push for the end of a fresh season.
        # Existing saves keep the legacy progress floor and climate score.
        finish = 0.9 + 0.1 * pace if personality == "偷榜" and not legacy else pace
        first_login, schedule = _schedule(s, goal, finish, login_fraction, curve, legacy)
        score = max(1, round(180 * score_pace))
        bot = dict(
            uid=FIRST_BOT_UID + index,
            nickname=nickname,
            avatar_id=101,
            progress=0,
            max_progress=0,
            progress_time=s["begin"],
            items=initial_items(catalog),
            claimed_floors=[],
            floor_times=[],
            personality=personality,
            goal=goal,
            pace=pace,
            status="waiting",
            first_login_time=first_login,
            last_login_time=0,
            floor_schedule=schedule,
            target_summit_seconds=score if cap == SUMMIT_FLOOR else None,
        )
        if index < len(special):
            bot.update(
                goal=cap,
                first_login_time=s["begin"],
                last_login_time=s["begin"],
                floor_schedule=[s["begin"]] * cap,
                target_summit_seconds=special[index],
                status="summit",
            )
            for floor in range(1, cap + 1):
                _clear(bot, floor, s["begin"], catalog, cap, s["begin"])
        bots.append(bot)
    # Occasional friend cameo for fresh periods: replace trailing non-leader
    # slots without altering existing seasons, leaderboard size, or no-friend tests.
    friends = [
        f for f in a.get("friend_list", [])
        if isinstance(f, dict) and isinstance(f.get("uid"), int) and f.get("nickname")
        and f.get("uid") != a.get("uid")
    ]
    if friends:
        eligible = list(range(len(special), len(bots)))
        cameo_rng = random.Random(_seed(a["uid"], s["begin"], s["group"], "friend-cameo"))
        cameo_count = min(2, len(friends), len(eligible))
        if cameo_count > 0:
            picked_friends = cameo_rng.sample(friends, cameo_count)
            picked_slots = cameo_rng.sample(eligible, cameo_count)
            for slot, friend in zip(picked_slots, picked_friends):
                bots[slot]["uid"] = int(friend["uid"])
                bots[slot]["nickname"] = str(friend["nickname"])
                if friend.get("avatar_id"):
                    bots[slot]["avatar_id"] = int(friend["avatar_id"])
    return bots


def pinned(s, uid):
    return s['group'] == 7 and uid in (FIRST_BOT_UID, FIRST_BOT_UID + 1)


def pin_leaders(s, cap, best):
    if s["group"] != 7 or cap != SUMMIT_FLOOR:
        return
    times = [b["progress_time"] for b in s["bots"][2:] if b["progress"] == cap]
    if best:
        times.append(s["begin"] + best)
    anchor = min(times, default=s["begin"] + LEADER_SECONDS[2])
    for index, bot in enumerate(s["bots"][:2]):
        bot.update(progress=cap, max_progress=cap, status="summit",
                   progress_time=anchor - (2 - index))


def advance(a, s, now, catalog, leaders, best=None):
    """Resolve arrivals in time order even if multiple floors elapsed offline."""
    cap = min(SUMMIT_FLOOR, catalog["floors"])
    if not s.get("bots"):
        s["bots"] = _initialize(a, s, catalog, leaders, cap, legacy="bots" not in s)
    now = min(now, s["end"])
    queue = []

    def enqueue(bot):
        if "recover_at" in bot:
            if bot["recover_at"] <= now:
                heapq.heappush(queue, (bot["recover_at"], bot["uid"], bot))
            return
        index = bot["max_progress"]
        schedule = bot["floor_schedule"]
        if index < len(schedule) and schedule[index] <= now:
            heapq.heappush(queue, (schedule[index], bot["uid"], bot))

    for bot in s["bots"]:
        if now >= bot["first_login_time"]:
            bot["last_login_time"] = bot["first_login_time"]
            enqueue(bot)
    while queue:
        when, uid, bot = heapq.heappop(queue)
        if "recover_at" in bot:
            bot["progress"] += 1
            bot["progress_time"] = when
            bot["floor_times"].append(when)
            if bot["progress"] == bot["max_progress"]:
                del bot["recover_at"]
                if bot["progress"] == SUMMIT_FLOOR:
                    bot["progress_time"] = s["begin"] + bot["target_summit_seconds"]
                schedule = bot["floor_schedule"]
                for i in range(bot["max_progress"], len(schedule)):
                    schedule[i] = max(schedule[i], when + 180 * (i - bot["max_progress"] + 1))
            else:
                bot["recover_at"] = when + 180
            enqueue(bot)
            continue
        floor = bot["max_progress"] + 1
        if not bot.pop("pending_clear", False):
            trap = rules.take_trap(s, uid, floor, when)
            weak = any(e["item_id"] == rules.WEAKNESS and e["expire_time"] > when
                       for e in bot.get("effects", []))
            # Offline opponents have no native combat. Delay this and later
            # clears once, retaining the accepted entry across refreshes.
            delay = (15 if weak else 0) + (15 if trap else 0)
            if delay:
                schedule = bot["floor_schedule"]
                for i in range(floor - 1, len(schedule)):
                    schedule[i] += delay
                if floor == SUMMIT_FLOOR and bot["target_summit_seconds"]:
                    bot["target_summit_seconds"] += delay
                bot["pending_clear"] = True
                enqueue(bot)
                continue
        _clear(bot, floor, when, catalog, cap, s["begin"])
        bot.pop("effects", None)
        enqueue(bot)
    for bot in s["bots"]:
        if bot.get("effects") and bot["effects"][0]["expire_time"] <= now:
            bot.pop("effects")
        if now < bot["first_login_time"]:
            continue
        if bot["progress"] == cap:
            bot["status"] = "summit"
        elif bot["progress"] >= bot["goal"]:
            bot["status"] = "resting"
        else:
            bot["status"] = "climbing"
    pin_leaders(s, cap, best)
