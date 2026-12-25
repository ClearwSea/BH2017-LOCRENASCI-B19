"""Offline Boss Rush activity, buffs, and playable stages (native 1.9 protocol).

Anchored strictly to native 1.9 tables: activitybossrush, bossrushbuffpool,
bossrushbufflist, weekdayactivity (25001..25003), and stagedata_activity TSV
rows (150001..150003). Never accepts unknown activity, pool, or buff IDs.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path

import server19_business_clock as clock
import server19_stage as stage

HANDLED_REQUESTS = frozenset((
    "GetBossRushActivityReq",
    "ChooseBossRushBuffReq",
))

DROP_POLICY = "bossrush_compat_v1"
DAILY_LIMIT = 3
ACTIVITY_IDS = (25001, 25002, 25003)
STAGE_ACTIVITY = {
    150001: 25001,
    150002: 25002,
    150003: 25003,
}
BATTLE_STAGE_IDS = tuple(STAGE_ACTIVITY.keys())

ACTIVITY_TITLES = {
    25001: "风之战场",
    25002: "崩坏战场",
    25003: "机械战场",
}

# Verified against B19 client-resources.zip data/_exceloutput/stagedata_activity.
STAGE_CONFIGS = {
    150001: {
        "levelId": 150001,
        "name": "StageName_BossRush_01",
        "chapterId": 0,
        "actId": 0,
        "sectionId": 1,
        "difficulty": 1,
        "type": 2,
        "tag": [139],
        "battleType": 1,
        "enterTimes": 3,
        "resetType": 0,
        "resetCoinID": 0,
        "resetCostType": 1,
        "resetTimes": 0,
        "staminaCost": 10,
        "playerExpReward": 10,
        "seasonExpReward": 0,
        "avatarExpReward": 0,
        "avatarExpInside": 0,
        "scoinReward": 1700,
        "scoinInside": 0,
        "maxAvatarExpReward": 0,
        "maxScoinReward": 1700,
        "maxProgress": 1,
        "displayDropList": [3007, 3006],
        "firstDisplayDropList": [],
        "recommendPlayerLevel": 25,
        "unlockPlayerLevel": 15,
        "unlockStarNum": 0,
        "preLevelID": [0],
        "displayTitle": "StageTitle_BossRush_01",
        "displayDetail": "StageDetail_BossRush_01",
        "briefPicPath": "SpriteOutput/LevelBriefPic/ActPicVallige18",
        "detailPicPath": "SpriteOutput/LevelDetailPic/ScenePicVallige18",
        "luaFile": "Lua/Levels/ALPHA01/Activity_Annual_BossRush_1.lua",
        "fastBonusTime": 300,
        "sonicBonusTime": 240,
        "hardLevel": 65,
        "reviveTimes": 65535,
        "reviveCostType": 1,
        "teamNum": 1,
        "maxNumList": [3],
        "restrictList": [0],
        "loseDescList": ["StageFailTips_15", "StageFailTips_16", "StageFailTips_17", "StageFailTips_18", "StageFailTips_19", "StageFailTips_20"],
        "challengeList": [{"challengeId": 6002, "rewardId": 1}, {"challengeId": 9005, "rewardId": 1}, {"challengeId": 5009, "rewardId": 1}],
    },
    150002: {
        "levelId": 150002,
        "name": "StageName_BossRush_02",
        "chapterId": 0,
        "actId": 0,
        "sectionId": 1,
        "difficulty": 1,
        "type": 2,
        "tag": [139],
        "battleType": 1,
        "enterTimes": 3,
        "resetType": 0,
        "resetCoinID": 0,
        "resetCostType": 1,
        "resetTimes": 0,
        "staminaCost": 10,
        "playerExpReward": 10,
        "seasonExpReward": 0,
        "avatarExpReward": 0,
        "avatarExpInside": 0,
        "scoinReward": 1700,
        "scoinInside": 0,
        "maxAvatarExpReward": 0,
        "maxScoinReward": 1700,
        "maxProgress": 1,
        "displayDropList": [3003, 3002],
        "firstDisplayDropList": [],
        "recommendPlayerLevel": 25,
        "unlockPlayerLevel": 15,
        "unlockStarNum": 0,
        "preLevelID": [0],
        "displayTitle": "StageTitle_BossRush_02",
        "displayDetail": "StageDetail_BossRush_02",
        "briefPicPath": "SpriteOutput/LevelBriefPic/ActPicHimekoRelic01",
        "detailPicPath": "SpriteOutput/LevelDetailPic/ScenePicHimekoRelic01",
        "luaFile": "Lua/Levels/ALPHA01/Activity_Annual_BossRush_2.lua",
        "fastBonusTime": 300,
        "sonicBonusTime": 240,
        "hardLevel": 65,
        "reviveTimes": 65535,
        "reviveCostType": 1,
        "teamNum": 1,
        "maxNumList": [3],
        "restrictList": [0],
        "loseDescList": ["StageFailTips_15", "StageFailTips_16", "StageFailTips_17", "StageFailTips_18", "StageFailTips_19", "StageFailTips_20"],
        "challengeList": [{"challengeId": 6002, "rewardId": 1}, {"challengeId": 9005, "rewardId": 1}, {"challengeId": 5009, "rewardId": 1}],
    },
    150003: {
        "levelId": 150003,
        "name": "StageName_BossRush_03",
        "chapterId": 0,
        "actId": 0,
        "sectionId": 1,
        "difficulty": 1,
        "type": 2,
        "tag": [139],
        "battleType": 1,
        "enterTimes": 3,
        "resetType": 0,
        "resetCoinID": 0,
        "resetCostType": 1,
        "resetTimes": 0,
        "staminaCost": 10,
        "playerExpReward": 10,
        "seasonExpReward": 0,
        "avatarExpReward": 0,
        "avatarExpInside": 0,
        "scoinReward": 1700,
        "scoinInside": 0,
        "maxAvatarExpReward": 0,
        "maxScoinReward": 1700,
        "maxProgress": 1,
        "displayDropList": [3007, 3006],
        "firstDisplayDropList": [],
        "recommendPlayerLevel": 25,
        "unlockPlayerLevel": 15,
        "unlockStarNum": 0,
        "preLevelID": [0],
        "displayTitle": "StageTitle_BossRush_03",
        "displayDetail": "StageDetail_BossRush_03",
        "briefPicPath": "SpriteOutput/LevelBriefPic/ActPicMEStreet19",
        "detailPicPath": "SpriteOutput/LevelDetailPic/ScenePicMEStreet19",
        "luaFile": "Lua/Levels/ALPHA01/Activity_Annual_BossRush_3.lua",
        "fastBonusTime": 300,
        "sonicBonusTime": 240,
        "hardLevel": 65,
        "reviveTimes": 65535,
        "reviveCostType": 1,
        "teamNum": 1,
        "maxNumList": [3],
        "restrictList": [0],
        "loseDescList": ["StageFailTips_15", "StageFailTips_16", "StageFailTips_17", "StageFailTips_18", "StageFailTips_19", "StageFailTips_20"],
        "challengeList": [{"challengeId": 6002, "rewardId": 1}, {"challengeId": 9005, "rewardId": 1}, {"challengeId": 5009, "rewardId": 1}],
    },
}

# Verified real B19 buff names from textmap_bossrush.
BUFF_TEXT_ZH = {
    3000: ("潜能", "HP上限+40%"),
    3001: ("物理增伤", "物理伤害+15%"),
    3002: ("元素增伤", "元素伤害+25%"),
    3003: ("霸体", "每14秒霸体7秒"),
    3004: ("冰封", "击杀冻结所有敌人8秒"),
    3005: ("轰击", "攻击概率500%范围物伤"),
    3006: ("减速器", "攻击触发8秒时空断裂"),
    3007: ("雷电", "极限闪避200%雷伤+麻痹"),
    3008: ("底力", "HP<30%全伤+60%"),
    3009: ("嗜血", "击杀回复33%HP"),
    3010: ("寒气", "每8秒减速敌人40%"),
    3011: ("眩晕", "8%概率眩晕2秒"),
    3012: ("破盾", "对护盾伤害+45%"),
    3013: ("SP回复", "击杀回复20SP"),
}

_FIRST_DROPS = {
    150001: ((7169, 4), (3007, 1), (3006, 1)),
    150002: ((7169, 4), (3003, 1), (3002, 1)),
    150003: ((7169, 4), (3007, 1), (3006, 1)),
}
_REPEAT_DROPS = {
    150001: ((3007, 1), (3006, 1)),
    150002: ((3003, 1), (3002, 1)),
    150003: ((3007, 1), (3006, 1)),
}

_configured = False


def configure_battle():
    """Register Boss Rush stages (150001..150003) with server19_stage."""
    global _configured
    if _configured:
        return
    previous_config, previous_ids = stage.stage_config, stage.supported_stage_ids
    stage.stage_config = lambda identity=stage.STAGE_ID: (
        deepcopy(STAGE_CONFIGS[identity]) if identity in STAGE_CONFIGS else previous_config(identity)
    )
    stage.supported_stage_ids = lambda: tuple(sorted(set(previous_ids()) | set(BATTLE_STAGE_IDS)))
    _configured = True


def _activity_map() -> dict[int, dict]:
    try:
        rows = stage._table("activitybossrush") or []
    except Exception:
        rows = []
    return {int(r["activityID"]): r for r in rows if isinstance(r.get("activityID"), int)}


def allowed_trial_ids(stage_id: int) -> set[int]:
    aid = STAGE_ACTIVITY.get(stage_id)
    if aid is None:
        return set()
    act = _activity_map().get(aid) or {}
    return {int(x) for x in (act.get("avatarTrial") or []) if isinstance(x, int) and x > 0}


def trial_base_avatars(stage_id: int) -> set[int]:
    tids = allowed_trial_ids(stage_id)
    if not tids:
        return set()
    try:
        rows = stage._table("avatartrialdata") or []
    except Exception:
        return set()
    return {int(r["avatarID"]) for r in rows if r.get("ID") in tids and isinstance(r.get("avatarID"), int)}


def _pool_map() -> dict[int, list[int]]:
    try:
        rows = stage._table("bossrushbuffpool") or []
    except Exception:
        rows = []
    out: dict[int, list[int]] = {}
    for r in rows:
        pid = r.get("ID")
        bids = r.get("bossRushBuffID") or []
        if isinstance(pid, int):
            out[pid] = [int(b) for b in bids if isinstance(b, int)]
    return out


def _state(account: dict) -> dict:
    s = account.setdefault("boss_rush_data", {})
    if not isinstance(s, dict):
        s = {}
        account["boss_rush_data"] = s
    return s


def _runtime(account: dict, now=None) -> dict:
    day = clock.day_key(now)
    rt = account.setdefault("boss_rush_runtime", {"day": day, "wins": {}, "mode": "all", "selected": 25001})
    if not isinstance(rt, dict):
        rt = {"day": day, "wins": {}, "mode": "all", "selected": 25001}
        account["boss_rush_runtime"] = rt
    if rt.get("day") != day:
        rt["day"] = day
        rt["wins"] = {}
    rt.setdefault("wins", {})
    if rt.get("mode") not in ("all", "single"):
        rt["mode"] = "all"
    if rt.get("selected") not in ACTIVITY_IDS:
        rt["selected"] = 25001
    return rt


def completed_today(account: dict, activity_id: int, now=None) -> int:
    rt = _runtime(account, now)
    return int(rt["wins"].get(str(activity_id), 0) or 0)


def record_win(account: dict, stage_id: int, now=None) -> None:
    aid = STAGE_ACTIVITY.get(stage_id)
    if aid is None:
        return
    rt = _runtime(account, now)
    key = str(aid)
    rt["wins"][key] = int(rt["wins"].get(key, 0) or 0) + 1


def is_open(activity_id: int, account: dict | None = None) -> bool:
    if activity_id not in ACTIVITY_IDS:
        return False
    if account is None:
        return True
    rt = _runtime(account)
    if rt["mode"] == "single":
        return rt["selected"] == activity_id
    return True


def drop_plan(stage_id: int, progress: int = 0) -> list[dict]:
    rows = _FIRST_DROPS[stage_id] if progress == 0 else _REPEAT_DROPS[stage_id]
    out = []
    for iid, num in rows:
        _, meta = stage._item_metadata(iid)
        out.append({
            "item_id": iid,
            "level": 0,
            "num": num,
            "rarity": stage._u32(meta.get("rarity", 2), "drop rarity"),
            "is_equip_drop": False,
        })
    return out


def validate_active(active: dict, config: dict) -> bool:
    try:
        sid = active["stage_id"]
        begin = active["begin_response"]
        if sid not in STAGE_ACTIVITY or sid != config["levelId"] or sid != begin["stage_id"]:
            return False
        if active.get("drop_policy") != DROP_POLICY:
            return False
        expected = drop_plan(sid, begin.get("progress", 0))
        return active.get("drop_plan") == begin.get("drop_item_list") == expected
    except (KeyError, ValueError, TypeError):
        return False


def stage_snapshots(account: dict) -> list[dict]:
    if account.get("main", {}).get("level", 1) < 15:
        return []
    stored = {r["id"]: r for r in account.get("stage_list", []) if isinstance(r, dict) and "id" in r}
    return [deepcopy(stored.get(sid, {
        "id": sid,
        "progress": 0,
        "enter_times": 0,
        "reset_times": 0,
        "assist_enter_times": 0,
        "challenge_index_list": [],
        "stamina_discount": 100,
        "is_done": False,
    })) for sid in BATTLE_STAGE_IDS]


def update_activity_list(activity: dict, account: dict, now=None) -> None:
    """Expose playable Boss Rush entries (25001..25003) in 出击 -> 活动."""
    previous = {r["activity_id"]: r for r in activity.get("activity_list", [])}
    activity["activity_list"] = [r for r in activity.get("activity_list", [])
                                 if r["activity_id"] not in ACTIVITY_IDS]
    level = account.get("main", {}).get("level", 1)
    if level < 15:
        return
    start, end = clock.day_bounds(now)
    act_end = start + 7 * 86400
    for aid in ACTIVITY_IDS:
        if not is_open(aid, account):
            continue
        sid = next(s for s, a in STAGE_ACTIVITY.items() if a == aid)
        rec = deepcopy(previous.get(aid, {}))
        rec.update(
            activity_id=aid,
            stage_id_list=[sid],
            begin_time=start,
            end_time=end,
            activity_begin_time=start,
            activity_end_time=act_end,
            enter_times=completed_today(account, aid, now),
        )
        activity["activity_list"].append(rec)


def _handle(name: str, account: dict, values: dict) -> tuple[tuple[str, dict] | None, bool]:
    if name not in HANDLED_REQUESTS:
        return None, False
    rsp_name = name[:-3] + "Rsp"
    acts = _activity_map()
    pools = _pool_map()
    aid = values.get("activity_id")
    if type(aid) is not int or aid not in acts:
        return (rsp_name, {"retcode": 1}), False
    act = acts[aid]
    valid_pools = {int(p) for p in (act.get("buffPool") or []) if isinstance(p, int)}
    store = _state(account)
    chosen = store.setdefault(str(aid), {})
    if not isinstance(chosen, dict):
        chosen = {}
        store[str(aid)] = chosen

    if name == "GetBossRushActivityReq":
        buff_list = []
        for pid in sorted(valid_pools):
            opts = pools.get(pid, [])
            bid = chosen.get(str(pid))
            if not (isinstance(bid, int) and bid in set(opts)):
                # Keep one entry per pool slot so 1.9 BossRushPageContext avoids ArgumentOutOfRangeException,
                # while buff_id=0 avoids stalling LoadingPageContext on absent Level_BossRush_Buff_* abilities.
                bid = 0
            buff_list.append({"pool_id": pid, "buff_id": bid})
        return (rsp_name, {"retcode": 0, "buff_list": buff_list}), False

    if name == "ChooseBossRushBuffReq":
        pid = values.get("pool_id")
        bid = values.get("buff_id")
        if type(pid) is not int or pid not in valid_pools:
            return (rsp_name, {"retcode": 1}), False
        if type(bid) is not int or bid not in set(pools.get(pid, [])):
            return (rsp_name, {"retcode": 1}), False
        chosen[str(pid)] = bid
        return (rsp_name, {"retcode": 0}), True

    return None, False


def response(name: str, account: dict, values=None, *, account_path=None):
    if name not in HANDLED_REQUESTS:
        return None
    values = values or {}
    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve() if account_path is not None else None
    if path is None:
        pkt, _ = _handle(name, account, values)
        return pkt
    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        pkt, dirty = _handle(name, current, values)
        if dirty:
            stage._save(path, before, current)
            stage._sync(account, current)
    return pkt


# --- GM control helpers (used by server19_gm_overlay.py) ---

def gm_describe(account: dict) -> dict:
    acts = _activity_map()
    pools = _pool_map()
    rt = _runtime(account)
    store = _state(account)
    items = []
    for aid in ACTIVITY_IDS:
        sid = next(s for s, a in STAGE_ACTIVITY.items() if a == aid)
        chosen = store.get(str(aid), {}) if isinstance(store.get(str(aid)), dict) else {}
        pool_rows = []
        for pid in (acts.get(aid, {}).get("buffPool") or []):
            options = []
            for bid in pools.get(int(pid), []):
                nm, ds = BUFF_TEXT_ZH.get(int(bid), (f"Buff {bid}", ""))
                options.append({"id": int(bid), "name": nm, "desc": ds})
            pool_rows.append({
                "pool_id": int(pid),
                "chosen": int(chosen.get(str(pid), 0) or 0),
                "options": options,
            })
        items.append({
            "activity_id": aid,
            "stage_id": sid,
            "title": ACTIVITY_TITLES.get(aid, str(aid)),
            "wins": int(rt["wins"].get(str(aid), 0) or 0),
            "limit": DAILY_LIMIT,
            "open": is_open(aid, account),
            "pools": pool_rows,
        })
    return {
        "mode": rt["mode"],
        "selected": rt["selected"],
        "items": items,
    }


def gm_command(account: dict, request: dict) -> dict:
    op = request.get("operation")
    rt = _runtime(account)
    if op == "mode":
        mode = request.get("mode")
        sel = int(request.get("selected", rt["selected"]) or rt["selected"])
        if mode not in ("all", "single"):
            raise ValueError("无效显示模式")
        if sel not in ACTIVITY_IDS:
            raise ValueError("无效 Boss Rush 关卡")
        rt["mode"] = mode
        rt["selected"] = sel
    elif op == "reset":
        rt["wins"] = {}
    elif op == "buff":
        aid = int(request.get("activity_id", 0) or 0)
        pid = int(request.get("pool_id", 0) or 0)
        bid = int(request.get("buff_id", 0) or 0)
        pkt, _ = _handle("ChooseBossRushBuffReq", account, {"activity_id": aid, "pool_id": pid, "buff_id": bid})
        if not pkt or pkt[1].get("retcode") != 0:
            raise ValueError("无效的增益选择")
    elif op not in (None, "state"):
        raise ValueError("未知 Boss Rush 操作")
    return gm_describe(account)
