"""Offline captains share inventory, targeting and time rules with the player."""
import server19_gm as gm
import server19_endless_rules as rules
import server19_endless_bots as rivals


def actors(a, s):
    return {a["uid"]: s, **{b["uid"]: b for b in s["bots"]}}


def report(s, uid, target, item, kind=1):
    row = dict(uid=uid, target_uid=target, item_id=item, type=kind)
    s["wars"] = (s["wars"] + [row])[-30:]
    s["updates"] = (s.get("updates", []) + [row])[-30:]


def waiting(s, uid, now):
    return [dict(item_id=b["item_id"], burst_time=now + max(0, b["deadline"] - s["interaction_time"]))
            for b in s["bombs"] if b["target_uid"] == uid]


def eligible(s, item):
    """Shared player exposure budget for direct hits, revenge and floor traps."""
    mode = gm.abyss_mode()
    t = s['interaction_time']
    if mode == 'peace' or t < s.get('safe_until', 0):
        return False
    history = s.get('incoming_times', [])
    if sum(t - hit < 3600 for hit in history) >= (1 if mode == 'light' else 2):
        return False
    if item in rules.BOMB_FLOORS:
        if t < s.get('next_bomb_at', 0):
            return False
        if item == 70008 and (mode == 'light' or s.get('heavy_sent')):
            return False
    return True


def record_hit(s, item):
    t = s['interaction_time']
    s['incoming_times'] = (s.get('incoming_times', []) + [t])[-2:]
    s['safe_until'] = t + 900
    if item in rules.BOMB_FLOORS:
        s['next_bomb_at'] = t + 7200
        if item == 70008:
            s['heavy_sent'] = True


def player_trap(s, uid, floor, now):
    pending = s.get('traps', {}).get(str(floor))
    if not pending or not eligible(s, pending['item_id']):
        return None
    item = rules.take_trap(s, uid, floor, now)
    if item:
        record_hit(s, item)
    return item


def strike(a, s, ranks, uid, target, item, now):
    roster = actors(a, s)
    src, dst = roster[uid], roster[target]
    if gm.abyss_mode() == 'peace' or (target == a['uid'] and not eligible(s, item)):
        return False
    if uid == target or rivals.pinned(s, target) or dst.get("hidden_until", 0) > now:
        return False
    if dst.get("pending_clear") or dst.get("active"):
        return False
    if item == rules.WEAKNESS:
        if not rules.weaken(dst, now):
            return False
    elif item in rules.BOMB_FLOORS:
        if (not dst["progress"] or s["end"] - now < rules.BOMB_SECONDS
                or abs(ranks[uid] - ranks[target]) > rules.BOMB_RANK_GAP
                or waiting(s, target, now)):
            return False
        s["bombs"].append(dict(uid=uid, target_uid=target, item_id=item,
                               deadline=s["interaction_time"] + rules.BOMB_SECONDS,
                               planted=now))
    else:
        return False
    if src.get("hidden_item") == rules.HIDE:
        src.update(hidden_until=0, hidden_item=0)
    if uid == a["uid"]:
        dst["retaliate_at"] = s["interaction_time"] + 60
    if target == a["uid"]:
        record_hit(s, item)
    return True


def settle(a, s, now, victory=False):
    roster = actors(a, s)
    for b in list(s["bombs"]):
        target = b["target_uid"]
        victim = roster[target]
        left = b["deadline"] - s["interaction_time"]
        cleared = victory
        if victim is not s:
            # Use the first victory after placement, even if several floors elapsed.
            cleared = any(b["planted"] < when < now + left for when in victim["floor_times"])
            if cleared:
                left = max(left, 1)
        if left > 0 and not cleared:
            continue
        s["bombs"].remove(b)
        report(s, b["uid"], target, b["item_id"], 2 if left > 0 else 3)
        if left > 0:
            continue
        lost = min(victim["progress"], rules.BOMB_FLOORS[b["item_id"]])
        victim["progress"] -= lost
        victim["progress_time"] = now
        if victim is s:
            s["bombed_num"] = s.get("bombed_num", 0) + 1
            if s["active"]:
                s["active"]["lost"] = lost
        else:
            victim["recover_at"] = now + 180
            victim["status"] = "climbing"
            if b["uid"] == a["uid"]:
                s["burst_bomb_num"] = s.get("burst_bomb_num", 0) + 1


def act(a, s, now, ranks):
    """One decision per online interval. Never replay attacks on login."""
    t = s["interaction_time"]
    if gm.abyss_mode() == "peace" or not s["progress"] or s["active"] or now >= s["end"]:
        return
    me = a["uid"]
    available = [b for b in s["bots"] if b["progress"] and not rivals.pinned(s, b["uid"])
                 and b.get("ready_at", 0) <= t and not b.get("pending_clear")]
    revenge = [b for b in available if b.get("retaliate_at", t+1) <= t]
    if s["hidden_until"] > now or not eligible(s, rules.WEAKNESS):
        revenge = []
    if t < s.setdefault("decision_at", t+180) and not revenge:
        return
    if t < s.get("retry_at", 0):
        return
    s["retry_at"] = t + 60
    if not revenge:
        s["decision_at"] = t + 300
    order = sorted(available, key=lambda b: (abs(ranks[me]-ranks[b["uid"]]), b["uid"]))
    if not order:
        return
    turn = s.get("turn", 0)
    s["turn"] = turn + 1
    bot = revenge[0] if revenge else order[turn % min(5, len(order))]
    uid = bot["uid"]
    near = sorted((i for i in ranks if i != uid and abs(ranks[i]-ranks[uid]) <= 2
                   and not rivals.pinned(s, i)), key=lambda i: (abs(ranks[i]-ranks[uid]),i))
    targets = [me] if revenge else ([me] if me in near else []) + [i for i in near if i != me]
    if not eligible(s, rules.WEAKNESS):
        targets = [i for i in targets if i != me]
    items = [70003, 70002, 70013, 70014, 70008, 70015]
    offset = (turn + (0 if bot["personality"] in ("冲榜","复仇") else 1)) % len(items)
    choices = [70003,70008,70002] if revenge else items[offset:] + items[:offset]
    for item in choices:
        if bot["items"].get(str(item), 0) <= 0:
            continue
        target = uid
        if item in rules.TRAPS:
            if not rules.place_trap(s, uid, bot["progress"], item, now):
                continue
            if bot.get("hidden_item") == rules.HIDE:
                bot.update(hidden_item=0, hidden_until=0)
        elif item == rules.HIDE:
            if bot.get("hidden_until", 0) > now:
                continue
            bot.update(hidden_item=item, hidden_until=now+rules.HIDE_SECONDS)
        else:
            target = next((i for i in targets if strike(a,s,ranks,uid,i,item,now)), None)
            if target is None:
                continue
        bot["items"][str(item)] -= 1
        bot.pop("retaliate_at", None)
        bot["ready_at"] = t + 600
        report(s, uid, target, item)
        return
    if revenge:
        bot.pop("retaliate_at", None)
