"""Offline Armada & Friend-assist mission linkage (native 1.9 IDs).

Covers only audited, real 1.9 mission rows from missiondata + rewarddata:
  Armada daily (type=6):
    75001 登入战舰               (fw=1,  tot=1, 60 hcoin)
    75002 完成3次舰团委托         (fw=86, tot=3, 9101 x15)
    75003 完成1层矩阵探索         (fw=87, tot=1, 9101 x15)
    75004 完成1次八重樱或黑姬麟关 (fw=51, tot=1, 9101 x15)
  Armada weekly (type=7):
    75005 舰团的藏宝图            (fw=82, tot=18, 30224 x1)
  Friend assist (finishWay=16):
    70002 为了友情 (weekly)       (tot=50, 15000 scoin)
    13012 协同作战 (one-time)     (tot=1,  1000 scoin + 25 fp)

NOTE: 75364 / 75365 are Bronya ExtraStory missions ("沉睡的银狼"), NOT
Armada/Friend tasks, so they are intentionally excluded.
NOTE: Mentor missions (13028/13029/13031, 65xxx) are intentionally NOT
published here so they can never block main story or daily progression.
"""
from __future__ import annotations

from copy import deepcopy
import time

import server19_business_clock as clock
import server19_stage as stage

MISSION_DOING = 2
MISSION_FINISH = 3
MISSION_CLOSE = 5

ARMADA_DAILY_IDS = (75001, 75002, 75003, 75004)
ARMADA_WEEKLY_IDS = (75005,)
FRIEND_WEEKLY_IDS = (70002,)
FRIEND_ONETIME_IDS = (13012,)
SOCIAL_MISSION_IDS = ARMADA_DAILY_IDS + ARMADA_WEEKLY_IDS + FRIEND_WEEKLY_IDS + FRIEND_ONETIME_IDS

TARGETS = {
    75001: 1,
    75002: 3,
    75003: 1,
    75004: 1,
    75005: 18,
    70002: 50,
    13012: 1,
}

# Exact fallback rewards matching B19 rewarddata (used only if table lookup unavailable in bare unit tests).
_FALLBACK_REWARDS = {
    75001: {"exp": 0, "scoin": 0, "hcoin": 60, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": []},
    75002: {"exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": [{"id": 9101, "level": 0, "num": 15}]},
    75003: {"exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": [{"id": 9101, "level": 0, "num": 15}]},
    75004: {"exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": [{"id": 9101, "level": 0, "num": 15}]},
    75005: {"exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": [{"id": 9101, "level": 0, "num": 30}]},
    70002: {"exp": 0, "scoin": 15000, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 0, "duty_point": 0, "item_list": []},
    13012: {"exp": 0, "scoin": 1000, "hcoin": 0, "stamina": 0, "skill_point": 0, "friends_point": 25, "duty_point": 0, "item_list": []},
}


def _in_armada(account: dict) -> bool:
    ad = account.get("armada_data")
    return isinstance(ad, dict) and int(ad.get("status", 0) or 0) == 4


def _runtime(account: dict, now=None) -> dict:
    day = clock.day_key(now)
    week = clock.week_key(now)
    rt = account.setdefault("social_mission_runtime", {
        "schema": 1,
        "day_key": day,
        "week_key": week,
        "daily_progress": {},
        "daily_claimed": [],
        "weekly_progress": {},
        "weekly_claimed": [],
        "onetime_progress": {},
        "onetime_claimed": [],
    })
    if not isinstance(rt, dict):
        rt = {"schema": 1, "day_key": day, "week_key": week,
              "daily_progress": {}, "daily_claimed": [],
              "weekly_progress": {}, "weekly_claimed": [],
              "onetime_progress": {}, "onetime_claimed": []}
        account["social_mission_runtime"] = rt
    for k in ("daily_progress", "weekly_progress", "onetime_progress"):
        if not isinstance(rt.get(k), dict):
            rt[k] = {}
    for k in ("daily_claimed", "weekly_claimed", "onetime_claimed"):
        if not isinstance(rt.get(k), list):
            rt[k] = []
    if rt.get("day_key") != day:
        rt["day_key"] = day
        rt["daily_progress"] = {}
        rt["daily_claimed"] = []
    if rt.get("week_key") != week:
        rt["week_key"] = week
        rt["weekly_progress"] = {}
        rt["weekly_claimed"] = []
    return rt


def _inc(bucket: dict, mission_id: int, amount: int) -> None:
    if amount <= 0:
        return
    key = str(mission_id)
    cur = int(bucket.get(key, 0) or 0)
    bucket[key] = min(TARGETS[mission_id], cur + amount)


def note_event(account: dict, kind: str, count: int = 1, *, now=None) -> list[int]:
    """Advance social mission counters. Safe to call inside existing locks."""
    if not isinstance(account, dict) or count <= 0:
        return []
    rt = _runtime(account, now)
    updated: list[int] = []
    if kind == "consign_finish":
        _inc(rt["daily_progress"], 75002, count)
        _inc(rt["weekly_progress"], 75005, count)
        updated.extend((75002, 75005))
    elif kind == "rogue_floor_win":
        _inc(rt["daily_progress"], 75003, count)
        _inc(rt["weekly_progress"], 75005, count)
        updated.extend((75003, 75005))
    elif kind == "armada_boss_win":
        _inc(rt["weekly_progress"], 75005, count)
        updated.append(75005)
    elif kind == "armada_boss_sakura_xuanyuan_win":
        _inc(rt["daily_progress"], 75004, count)
        _inc(rt["weekly_progress"], 75005, count)
        updated.extend((75004, 75005))
    elif kind == "stage_win_assist":
        _inc(rt["weekly_progress"], 70002, count)
        if 13012 not in rt["onetime_claimed"]:
            _inc(rt["onetime_progress"], 13012, count)
            updated.append(13012)
        updated.append(70002)
    return updated


def _reward_of(mission_id: int) -> dict:
    try:
        rows = stage._table("rewarddata", field="RewardID", identities=(mission_id,))
        if len(rows) == 1:
            row = rows[0]
            items = []
            for idx in range(1, 6):
                iid = int(row.get(f"RewardItem{idx}ID", 0) or 0)
                num = int(row.get(f"RewardItem{idx}Num", 0) or 0)
                lv = int(row.get(f"RewardItem{idx}Level", 0) or 0)
                if iid > 0 and num > 0:
                    try:
                        stage._item_metadata(iid)
                    except Exception:
                        continue
                    items.append({"id": iid, "level": lv, "num": num})
            if mission_id == 75005 and not items:
                # 1.9 deployed stigmatadata omits 30224 (布洛妮娅·魔力(下)); grant Armada currency instead.
                items.append({"id": 9101, "level": 0, "num": 30})
            return {
                "exp": int(row.get("RewardExp", 0) or 0),
                "scoin": int(row.get("RewardSCoin", 0) or 0),
                "hcoin": int(row.get("RewardHCoin", 0) or 0),
                "stamina": int(row.get("RewardStamina", 0) or 0),
                "skill_point": int(row.get("RewardSkillPoint", 0) or 0),
                "friends_point": int(row.get("RewardFriendPoint", 0) or 0),
                "duty_point": int(row.get("RewardDutyPoint", 0) or 0),
                "item_list": items,
            }
    except Exception:
        pass
    return deepcopy(_FALLBACK_REWARDS[mission_id])


def _progress_of(rt: dict, mission_id: int, account: dict) -> int:
    if mission_id == 75001:
        return 1 if _in_armada(account) else 0
    if mission_id in ARMADA_DAILY_IDS:
        return int(rt["daily_progress"].get(str(mission_id), 0) or 0)
    if mission_id in ARMADA_WEEKLY_IDS or mission_id in FRIEND_WEEKLY_IDS:
        return int(rt["weekly_progress"].get(str(mission_id), 0) or 0)
    return int(rt["onetime_progress"].get(str(mission_id), 0) or 0)


def _is_claimed(rt: dict, mission_id: int) -> bool:
    if mission_id in ARMADA_DAILY_IDS:
        return mission_id in rt["daily_claimed"]
    if mission_id in ARMADA_WEEKLY_IDS or mission_id in FRIEND_WEEKLY_IDS:
        return mission_id in rt["weekly_claimed"]
    return mission_id in rt["onetime_claimed"]


def _mark_claimed(rt: dict, mission_id: int) -> None:
    if mission_id in ARMADA_DAILY_IDS:
        if mission_id not in rt["daily_claimed"]:
            rt["daily_claimed"].append(mission_id)
        _inc(rt["weekly_progress"], 75005, 1)
    elif mission_id in ARMADA_WEEKLY_IDS or mission_id in FRIEND_WEEKLY_IDS:
        if mission_id not in rt["weekly_claimed"]:
            rt["weekly_claimed"].append(mission_id)
    else:
        if mission_id not in rt["onetime_claimed"]:
            rt["onetime_claimed"].append(mission_id)


def mission_rows(account: dict, now=None) -> list[dict]:
    """Emit native GetMissionDataRsp.mission_list entries for social missions."""
    rt = _runtime(account, now)
    d_begin, d_end = clock.day_bounds(now)
    in_arm = _in_armada(account)
    rows: list[dict] = []

    for mid in SOCIAL_MISSION_IDS:
        if mid in (ARMADA_DAILY_IDS + ARMADA_WEEKLY_IDS) and not in_arm:
            continue
        target = TARGETS[mid]
        claimed = _is_claimed(rt, mid)
        prog = _progress_of(rt, mid, account)
        if claimed:
            status = MISSION_CLOSE
            shown_prog = target
        elif prog >= target:
            status = MISSION_FINISH
            shown_prog = target
        else:
            status = MISSION_DOING
            shown_prog = prog
        entry = {"mission_id": mid, "status": status, "progress": shown_prog}
        if mid in ARMADA_DAILY_IDS:
            entry["begin_time"] = d_begin
            entry["end_time"] = d_end
        rows.append(entry)
    return rows


def claim(account: dict, mission_id: int, now=None) -> dict | None:
    """Claim one completed social mission reward; returns None for unrelated IDs."""
    if mission_id not in SOCIAL_MISSION_IDS:
        return None
    if mission_id in (ARMADA_DAILY_IDS + ARMADA_WEEKLY_IDS) and not _in_armada(account):
        return {"retcode": 3}
    rt = _runtime(account, now)
    if _is_claimed(rt, mission_id):
        return {"retcode": 3}
    prog = _progress_of(rt, mission_id, account)
    if prog < TARGETS[mission_id]:
        return {"retcode": 3}

    reward = _reward_of(mission_id)
    main = account.setdefault("main", {})
    for key in ("scoin", "hcoin", "stamina", "skill_point", "friends_point"):
        if reward[key]:
            main[key] = stage._u32(int(main.get(key, 0) or 0) + reward[key], f"social mission {key}")
    items = {(it["id"], it["level"]): it["num"] for it in reward["item_list"]}
    if items:
        stage._grant_drops(account, items)
    _mark_claimed(rt, mission_id)
    return {"retcode": 0, "reward_list": [reward]}
