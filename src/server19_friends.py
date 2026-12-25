"""Local virtual friends with locked starter identities and persistent relations.

Starter fixtures (21001, 21002) remain permanently locked in the friend list.
Additional simulated captains come from server19_friend_pool (800000001..40),
using deterministic offline profiles, short auto-accept delays, bond progress,
and 1-hour assistant cooldowns. Never fakes remote users or unknown UIDs.
"""
from copy import deepcopy
import json
from pathlib import Path
import random
import time

import server19_business_clock as clock
import server19_friend_pool as pool
import server19_stage as stage

PROFILE_FILE = Path(__file__).with_name("server19_virtual_friend_profiles.json")
LOCKED_FRIEND_UIDS = frozenset((21001, 21002))
MAX_FRIEND_NUM = 100
DEFAULT_ASSIST_FREEZE_SECONDS = 3600
RECOMMEND_LIMIT = 10

# Native 1.9 proto.AddFriendAction values (verified from client19 global-metadata.dat).
ADD_FRIEND_ACTION_ASK = 1
ADD_FRIEND_ACTION_AGREE = 2
ADD_FRIEND_ACTION_REJECT = 3

# Native 1.9 proto.AddFriendRsp.Retcode values.
ADD_SUCC = 0
ADD_FAIL = 1
ADD_TARGET_NOT_EXIST = 2
ADD_FRIEND_FULL = 3
ADD_IS_SELF = 5
ADD_IS_FRIEND = 6
ADD_TARGET_IN_ASK_LIST = 9

# Native 1.9 proto.DelFriendRsp.Retcode values.
DEL_SUCC = 0
DEL_FAIL = 1
DEL_TARGET_NOT_FRIEND = 2

HANDLED_REQUESTS = frozenset((
    "GetFriendListReq",
    "GetRecommendFriendListReq",
    "GetAskAddFriendListReq",
    "GetAssistantFrozenListReq",
    "GetPlayerDetailDataReq",
    "GetOtherPlayerCardDataReq",
    "AddFriendReq",
    "DelFriendReq",
    "GetInviteFriendReq",
    "GetInviteeFriendReq",
    "AcceptFriendInviteReq",
))

MUTATION_REQUESTS = frozenset(("AddFriendReq", "DelFriendReq"))


def _now(now=None):
    return int(time.time() if now is None else now)


def _player_uid(account):
    return int((account or {}).get("uid", 0) or 0)


def _player_level(account):
    return int(((account or {}).get("main") or {}).get("level", 16) or 16)


def profiles():
    if not PROFILE_FILE.exists():
        return []
    rows = json.loads(PROFILE_FILE.read_bytes())["profiles"]
    if len({row["brief"]["uid"] for row in rows}) != len(rows):
        raise ValueError("Duplicate local virtual friend UID")
    return rows


def starter_profile(uid, *, now=None):
    row = next((deepcopy(r) for r in profiles() if r["brief"]["uid"] == uid), None)
    if row is not None:
        row["brief"]["last_login_time"] = _now(now)
        lv = int(row["brief"].get("avatar_level", row["brief"].get("level", 1)) or 1)
        star = int(row["brief"].get("avatar_star", 1) or 1)
        est = 180 + lv * 22 + star * 65 + 25
        if int(row["brief"].get("avatar_combat", 0) or 0) <= 0:
            row["brief"]["avatar_combat"] = est
        leader = (row.get("detail") or {}).get("leader_avatar")
        if isinstance(leader, dict) and int(leader.get("avatar_combat", 0) or 0) <= 0:
            leader["avatar_combat"] = est
    return row


def lookup_profile(uid, account=None, *, now=None):
    """Return a valid local virtual captain profile (starter or pool), or None."""
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return None
    row = starter_profile(uid, now=now)
    if row is not None:
        return row
    if uid in pool.POOL_UID_SET:
        return pool.build_profile(_player_uid(account), _player_level(account), uid, now=now)
    return None


def assistant(uid, account=None):
    """Return assistant profile for stage entry validation (starters + pool)."""
    return lookup_profile(uid, account=account)


def _saved_friend_map(account):
    """Normalize existing account['friend_list'] entries keyed by UID."""
    result = {}
    for row in account.get("friend_list", []):
        if isinstance(row, dict) and isinstance(row.get("uid"), int):
            result[row["uid"]] = row
    return result


def _ensure_friend_entry(account, uid, *, bond=None, now=None):
    now = _now(now)
    profile = lookup_profile(uid, account, now=now)
    if profile is None:
        return None
    saved = account.setdefault("friend_list", [])
    existing = next((r for r in saved if isinstance(r, dict) and r.get("uid") == uid), None)
    brief = deepcopy(profile["brief"])
    if existing is not None:
        brief["bond"] = int(existing.get("bond", 0) or 0) if bond is None else int(bond)
        existing.update(brief)
        return existing
    brief["bond"] = 0 if bond is None else int(bond)
    saved.append(brief)
    return brief


def ensure_locked_friends(account, *, now=None):
    changed = False
    existing = _saved_friend_map(account)
    for row in profiles():
        uid = row["brief"]["uid"]
        if uid not in existing:
            _ensure_friend_entry(account, uid, now=now)
            changed = True
    return changed


def settle_pending_asks(account, *, now=None):
    """Auto-accept outgoing friend asks whose simulated delay has elapsed."""
    now = _now(now)
    pending = account.get("friend_pending_asks", [])
    if not isinstance(pending, list) or not pending:
        return False
    changed = False
    keep = []
    existing = _saved_friend_map(account)
    for entry in pending:
        if not isinstance(entry, dict):
            changed = True
            continue
        uid = entry.get("uid")
        accept_at = int(entry.get("accept_at", 0) or 0)
        if uid in existing:
            changed = True
            continue
        if accept_at <= now and len(existing) < MAX_FRIEND_NUM and lookup_profile(uid, account, now=now):
            _ensure_friend_entry(account, uid, now=now)
            existing[uid] = True
            changed = True
        else:
            keep.append(entry)
    if changed:
        account["friend_pending_asks"] = keep
    return changed


def prune_frozen(account, *, now=None):
    now = _now(now)
    frozen = account.get("assistant_frozen", {})
    if not isinstance(frozen, dict):
        account["assistant_frozen"] = {}
        return True
    active = {k: int(v) for k, v in frozen.items() if isinstance(v, (int, float)) and int(v) > now}
    if len(active) != len(frozen):
        account["assistant_frozen"] = active
        return True
    return False


def is_assistant_frozen(account, uid, *, now=None):
    now = _now(now)
    frozen = account.get("assistant_frozen", {})
    if not isinstance(frozen, dict):
        return False
    return int(frozen.get(str(int(uid)), 0) or 0) > now


def freeze_assistant(account, uid, *, now=None, seconds=DEFAULT_ASSIST_FREEZE_SECONDS):
    now = _now(now)
    seconds = max(0, int(seconds))
    frozen = account.setdefault("assistant_frozen", {})
    if not isinstance(frozen, dict):
        frozen = {}
        account["assistant_frozen"] = frozen
    if seconds <= 0:
        frozen.pop(str(int(uid)), None)
        return 0
    until = now + seconds
    frozen[str(int(uid))] = until
    return until


def add_bond(account, uid, delta):
    """Increase bond for an existing friend (starter or added)."""
    uid = int(uid)
    delta = int(delta)
    if delta <= 0:
        return 0
    ensure_locked_friends(account)
    for row in account.get("friend_list", []):
        if isinstance(row, dict) and row.get("uid") == uid:
            row["bond"] = int(row.get("bond", 0) or 0) + delta
            return row["bond"]
    return 0


def friend_uids(account):
    ensure_locked_friends(account)
    return [int(r["uid"]) for r in account.get("friend_list", [])
            if isinstance(r, dict) and isinstance(r.get("uid"), int)]


def is_friend(account, uid):
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return False
    if uid in LOCKED_FRIEND_UIDS:
        return True
    return any(isinstance(r, dict) and r.get("uid") == uid for r in account.get("friend_list", []))


def all_friend_briefs(account, *, now=None):
    now = _now(now)
    ensure_locked_friends(account, now=now)
    result = []
    seen = set()
    for row in account.get("friend_list", []):
        if not isinstance(row, dict) or not isinstance(row.get("uid"), int):
            continue
        uid = row["uid"]
        if uid in seen:
            continue
        seen.add(uid)
        profile = lookup_profile(uid, account, now=now)
        if profile is not None:
            brief = deepcopy(profile["brief"])
            brief["bond"] = int(row.get("bond", 0) or 0)
            result.append(brief)
        else:
            brief = deepcopy(row)
            brief["last_login_time"] = now
            result.append(brief)
    return result


def _daily_ask_uids(account, *, now=None):
    """Draw 1..3 incoming friend requests once per game day and persist them.

    Never refills the pool on the same day after agreeing or rejecting an ask.
    """
    now = _now(now)
    day = clock.day_key(now)
    friends = set(friend_uids(account))
    pending = {int(r["uid"]) for r in account.get("friend_pending_asks", [])
               if isinstance(r, dict) and isinstance(r.get("uid"), int)}
    stored = account.get("friend_daily_asks")
    if not isinstance(stored, dict) or stored.get("day") != day or not isinstance(stored.get("uids"), list):
        available = [uid for uid in pool.pool_uids() if uid not in friends and uid not in pending]
        drawn = pool.daily_incoming_asks(_player_uid(account), day, available)
        account["friend_daily_asks"] = {"day": day, "uids": drawn}
    else:
        drawn = [int(x) for x in stored.get("uids", []) if isinstance(x, int)]
    handled = account.get("friend_handled_asks", {})
    if not isinstance(handled, dict) or handled.get("day") != day:
        handled_set = set()
    else:
        handled_set = {int(x) for x in handled.get("uids", []) if isinstance(x, int)}
    return day, [uid for uid in drawn if uid not in handled_set and uid not in friends and uid not in pending]


def _mark_ask_handled(account, day, uid):
    handled = account.setdefault("friend_handled_asks", {})
    if not isinstance(handled, dict) or handled.get("day") != day:
        account["friend_handled_asks"] = {"day": day, "uids": [int(uid)]}
        return
    uids = handled.setdefault("uids", [])
    if int(uid) not in uids:
        uids.append(int(uid))


def _frozen_snapshot(account, *, now=None):
    now = _now(now)
    frozen = account.get("assistant_frozen", {})
    rows = []
    if isinstance(frozen, dict):
        for k, until in sorted(frozen.items(), key=lambda x: int(x[0])):
            left = int(until) - now
            if left > 0:
                rows.append({"uid": int(k), "left_frozen_time": left})
    return rows


def _friend_list_packet(account, *, now=None):
    friends = all_friend_briefs(account, now=now)
    return "GetFriendListRsp", {
        "retcode": 0,
        "is_whole_data": True,
        "friend_list": friends,
        "assistant_num": len(friends),
    }


def _ask_list_packet(account, *, now=None):
    _, ask_uids = _daily_ask_uids(account, now=now)
    asks = []
    for uid in ask_uids:
        profile = lookup_profile(uid, account, now=now)
        if profile is not None:
            asks.append(deepcopy(profile["brief"]))
    return "GetAskAddFriendListRsp", {"retcode": 0, "ask_list": asks}


def notification_snapshot(account, command=None, *, now=None):
    if command == "AddFriendReq":
        return [_friend_list_packet(account, now=now), _ask_list_packet(account, now=now)]
    if command == "DelFriendReq":
        return [_friend_list_packet(account, now=now)]
    return []


def _handle_add(account, values, *, now=None):
    now = _now(now)
    action = values.get("action")
    target = values.get("target_uid")
    rsp = {"retcode": ADD_FAIL, "action": int(action) if isinstance(action, int) else 0,
           "target_uid": int(target) if isinstance(target, int) else 0}
    if type(action) is not int or action not in (ADD_FRIEND_ACTION_ASK, ADD_FRIEND_ACTION_AGREE, ADD_FRIEND_ACTION_REJECT):
        return "AddFriendRsp", rsp
    if type(target) is not int or target <= 0:
        rsp["retcode"] = ADD_TARGET_NOT_EXIST
        return "AddFriendRsp", rsp
    if target == _player_uid(account):
        rsp["retcode"] = ADD_IS_SELF
        return "AddFriendRsp", rsp
    if lookup_profile(target, account, now=now) is None:
        rsp["retcode"] = ADD_TARGET_NOT_EXIST
        return "AddFriendRsp", rsp

    ensure_locked_friends(account, now=now)
    settle_pending_asks(account, now=now)
    day, incoming = _daily_ask_uids(account, now=now)

    if action == ADD_FRIEND_ACTION_REJECT:
        if target not in incoming:
            rsp["retcode"] = ADD_FAIL
            return "AddFriendRsp", rsp
        _mark_ask_handled(account, day, target)
        rsp["retcode"] = ADD_SUCC
        return "AddFriendRsp", rsp

    if is_friend(account, target):
        rsp["retcode"] = ADD_IS_FRIEND
        return "AddFriendRsp", rsp
    if len(friend_uids(account)) >= MAX_FRIEND_NUM:
        rsp["retcode"] = ADD_FRIEND_FULL
        return "AddFriendRsp", rsp

    if action == ADD_FRIEND_ACTION_AGREE:
        if target not in incoming:
            rsp["retcode"] = ADD_FAIL
            return "AddFriendRsp", rsp
        _ensure_friend_entry(account, target, now=now)
        _mark_ask_handled(account, day, target)
        rsp["retcode"] = ADD_SUCC
        return "AddFriendRsp", rsp

    # ADD_FRIEND_ACTION_ASK
    if target in incoming:
        _ensure_friend_entry(account, target, now=now)
        _mark_ask_handled(account, day, target)
        rsp["retcode"] = ADD_SUCC
        return "AddFriendRsp", rsp

    pending = account.setdefault("friend_pending_asks", [])
    if any(isinstance(r, dict) and r.get("uid") == target for r in pending):
        rsp["retcode"] = ADD_TARGET_IN_ASK_LIST
        return "AddFriendRsp", rsp
    delay = pool.accept_delay(_player_uid(account), target)
    pending.append({"uid": target, "ask_at": now, "accept_at": now + delay})
    rsp["retcode"] = ADD_SUCC
    return "AddFriendRsp", rsp


def _handle_del(account, values, *, now=None):
    target = values.get("target_uid")
    rsp = {"retcode": DEL_FAIL, "target_uid": int(target) if isinstance(target, int) else 0}
    if type(target) is not int or target <= 0:
        rsp["retcode"] = DEL_TARGET_NOT_FRIEND
        return "DelFriendRsp", rsp
    if target in LOCKED_FRIEND_UIDS:
        # Starter friends are permanently pinned and cannot be removed.
        rsp["retcode"] = DEL_FAIL
        return "DelFriendRsp", rsp
    saved = account.get("friend_list", [])
    new_list = [r for r in saved if not (isinstance(r, dict) and r.get("uid") == target)]
    if len(new_list) == len(saved):
        rsp["retcode"] = DEL_TARGET_NOT_FRIEND
        return "DelFriendRsp", rsp
    account["friend_list"] = new_list
    rsp["retcode"] = DEL_SUCC
    return "DelFriendRsp", rsp


def response(request_name, account, values=None, *, account_path=None, now=None):
    if request_name not in HANDLED_REQUESTS:
        return None
    values = values or {}
    now = _now(now)

    if request_name == "GetInviteFriendReq":
        return "GetInviteFriendRsp", {
            "retcode": 0,
            "my_invite_code": "",
            "has_invite_num": 0,
            "my_invite_reward_list": [],
        }
    if request_name == "GetInviteeFriendReq":
        return "GetInviteeFriendRsp", {
            "retcode": 0,
            "invitee_code": "",
            "invitee_reward_list": [],
        }
    if request_name == "AcceptFriendInviteReq":
        return "AcceptFriendInviteRsp", {"retcode": 1, "invite_uid": 0}

    if request_name in ("GetOtherPlayerCardDataReq", "GetPlayerDetailDataReq"):
        raw_target = values.get("target_uid", 0)
        if type(raw_target) is not int:
            target = int(raw_target) if isinstance(raw_target, str) and raw_target.strip().isdigit() else 0
        else:
            target = raw_target
        if target <= 0:
            if request_name == "GetOtherPlayerCardDataReq":
                return "GetOtherPlayerCardDataRsp", {"retcode": 1, "target_uid": 0}
            return None
        profile = lookup_profile(target, account, now=now)
        if profile is None:
            if request_name == "GetOtherPlayerCardDataReq":
                return "GetOtherPlayerCardDataRsp", {"retcode": 1, "target_uid": target}
            return None
        if request_name == "GetOtherPlayerCardDataReq":
            likes = int(account.get("friend_like_totals", {}).get(str(target), 0) or 0)
            base_likes = (pool.profile_like_base(_player_uid(account), target, profile["brief"]["level"])
                          if target in pool.POOL_UID_SET else 0)
            leader = deepcopy(profile["detail"].get("leader_avatar"))
            card = {
                "uid": profile["brief"]["uid"],
                "avatar_list": [{"index": 0, "avatar": leader}] if leader else [],
                "msg_data": {"msg_index": 0, "msg_config": 1, "msg_list": []},
                "island_like_num": base_likes + likes,
            }
            return "GetOtherPlayerCardDataRsp", {
                "retcode": 0,
                "target_uid": profile["brief"]["uid"],
                "card_data": card,
                "player_data": deepcopy(profile["detail"]),
            }
        return "GetPlayerDetailDataRsp", {"retcode": 0, "detail": deepcopy(profile["detail"])}

    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve() if account_path is not None else None

    def _run(current):
        changed = False
        changed |= ensure_locked_friends(current, now=now)
        changed |= settle_pending_asks(current, now=now)
        changed |= prune_frozen(current, now=now)
        if request_name == "GetFriendListReq":
            return _friend_list_packet(current, now=now), changed
        if request_name == "GetRecommendFriendListReq":
            _, incoming_asks = _daily_ask_uids(current, now=now)
            excluded = {int(x) for x in values.get("filter_uid_list", []) if isinstance(x, int)}
            excluded.update(friend_uids(current))
            excluded.update(incoming_asks)
            excluded.update(int(r["uid"]) for r in current.get("friend_pending_asks", [])
                            if isinstance(r, dict) and isinstance(r.get("uid"), int))
            candidates = [uid for uid in pool.pool_uids() if uid not in excluded]
            # Keep deterministic rotation per game day.
            day = clock.day_key(now)
            rng = random.Random(pool._seed(_player_uid(current), day, "recommend"))
            rng.shuffle(candidates)
            recs = []
            for uid in candidates[:RECOMMEND_LIMIT]:
                profile = lookup_profile(uid, current, now=now)
                if profile is not None:
                    recs.append(deepcopy(profile["brief"]))
            return ("GetRecommendFriendListRsp", {"retcode": 0, "recommend_list": recs}), changed
        if request_name == "GetAskAddFriendListReq":
            prev_daily = deepcopy(current.get("friend_daily_asks"))
            pkt = _ask_list_packet(current, now=now)
            return pkt, (changed or current.get("friend_daily_asks") != prev_daily)
        if request_name == "GetAssistantFrozenListReq":
            return ("GetAssistantFrozenListRsp", {"retcode": 0, "frozen_list": _frozen_snapshot(current, now=now)}), changed
        if request_name == "AddFriendReq":
            packet = _handle_add(current, values, now=now)
            return packet, (packet[1]["retcode"] == ADD_SUCC)
        if request_name == "DelFriendReq":
            packet = _handle_del(current, values, now=now)
            return packet, (packet[1]["retcode"] == DEL_SUCC)
        return None, changed

    if path is None:
        packet, _ = _run(account)
        return packet

    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        packet, dirty = _run(current)
        if dirty or current != before:
            stage._save(path, before, current)
        stage._sync(account, current)
        return packet
