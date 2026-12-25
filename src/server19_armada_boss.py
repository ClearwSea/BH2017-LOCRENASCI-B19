"""Armada Boss (Boss入侵 / ArmadaStage*) offline simulation.

Anchored strictly to native 1.9 tables:
- armadastageharddata (70 tiers, rewards 931001..933070 in rewarddata)
- armadastagebossdata (7 bosses 100..106 from client-resources _exceloutput)
- uniquemonsterdata (all 6 UniqueIDs 29/36/53/97/122/123 exist in B19)
Reuses economy._reward_row_to_proto() to filter missing item 3110 and route
virtual reward ID 80001 to Armada fund.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import random
import time

import server19_armada_economy as economy
from server19_business_clock import day_key
import server19_stage as stage

STATUS_CHOOSE_CONTACT = 3
STATUS_JOINED = 4

BOSS_REQUESTS = frozenset((
    "GetArmadaStageReq",
    "OpenArmadaStageReq",
    "ArmadaStageBeginReq",
    "ArmadaStageEndReq",
    "GetArmadaStageRewardReq",
    "TakeArmadaStageRewardReq",
    "ArmadaBossGetMpStatusReq",
))

BOSS_MUTATION_REQUESTS = frozenset((
    "OpenArmadaStageReq",
    "ArmadaStageEndReq",
    "TakeArmadaStageRewardReq",
))

DAILY_FIGHT_TIMES = 3
FIGHT_COOLDOWN_SECONDS = 30
BOSS_WINDOW_SECONDS = 86400
MAX_UINT32 = 0xFFFFFFFF

# Verified from private/data/bh3-server19-resources/data/_exceloutput/armadastagebossdata
FALLBACK_BOSSES = (
    {"BossID": 100, "Name": "UniqueMonsterName01", "Weight": 10, "BaseHP": 300000, "UniqueID": 29},
    {"BossID": 101, "Name": "UniqueMonsterName02", "Weight": 10, "BaseHP": 300000, "UniqueID": 36},
    {"BossID": 102, "Name": "UniqueMonsterName03", "Weight": 10, "BaseHP": 300000, "UniqueID": 53},
    {"BossID": 103, "Name": "UniqueMonsterName04", "Weight": 10, "BaseHP": 300000, "UniqueID": 97},
    {"BossID": 104, "Name": "UniqueMonsterName05", "Weight": 5, "BaseHP": 300000, "UniqueID": 122},
    {"BossID": 105, "Name": "UniqueMonsterName05", "Weight": 5, "BaseHP": 300000, "UniqueID": 122},
    {"BossID": 106, "Name": "UniqueMonsterName06", "Weight": 0, "BaseHP": 300000, "UniqueID": 123},
)

STAGE_THRESHOLDS = (30, 60, 100)


def _now(now=None) -> int:
    return int(time.time() if now is None else now)


def _hard_rows() -> dict[int, dict]:
    try:
        rows = stage._table("armadastageharddata")
    except Exception:
        rows = []
    out = {}
    for r in rows or []:
        hl = r.get("HardLevel")
        if isinstance(hl, int) and hl > 0:
            out[hl] = r
    return out


def _boss_rows() -> list[dict]:
    try:
        rows = stage._table("armadastagebossdata")
        cleaned = [r for r in (rows or []) if isinstance(r.get("BossID"), int) and r.get("BaseHP")]
        if cleaned:
            return cleaned
    except Exception:
        pass
    return [dict(r) for r in FALLBACK_BOSSES]


def _pick_boss(seed_key: str) -> dict:
    bosses = _boss_rows()
    weighted = [b for b in bosses if int(b.get("Weight", 0) or 0) > 0] or bosses
    weights = [max(1, int(b.get("Weight", 1) or 1)) for b in weighted]
    rng = random.Random(int(hashlib.sha256(seed_key.encode("utf-8")).hexdigest()[:16], 16))
    return rng.choices(weighted, weights=weights, k=1)[0]


def _boss_state(state: dict, *, now=None) -> dict:
    now = _now(now)
    b = state.setdefault("boss_state", {})
    if not isinstance(b, dict):
        b = {}
        state["boss_state"] = b
    b.setdefault("max_hard_level", 1)
    b.setdefault("hard_grade", 1)
    b.setdefault("hard_level", 1)
    b.setdefault("boss_id", 0)
    b.setdefault("boss_begin_time", 0)
    b.setdefault("boss_end_time", 0)
    b.setdefault("boss_total_hp", 0)
    b.setdefault("boss_left_hp", 0)
    b.setdefault("summon_progress", 0)
    b.setdefault("is_take", False)
    b.setdefault("fight_list", [])
    b.setdefault("last_damage_rate", 0)
    b.setdefault("next_fight_time", 0)
    b.setdefault("fight_day", day_key(now))
    b.setdefault("left_fight_times", DAILY_FIGHT_TIMES)
    b.setdefault("active", None)
    b.setdefault("open_begin_time", 0)
    b.setdefault("open_end_time", 0)
    b.setdefault("kill_reward_material_id", 9101)
    b.setdefault("kill_reward_material_num", 1)
    return b


def _refresh_day(b: dict, *, now=None) -> bool:
    dk = day_key(now)
    changed = False
    if b.get("fight_day") != dk:
        b["fight_day"] = dk
        b["left_fight_times"] = DAILY_FIGHT_TIMES
        b["next_fight_time"] = 0
        changed = True
    return changed


def _hp_stage_percents(total_hp: int, left_hp: int) -> tuple[int, int, int]:
    if total_hp <= 0:
        return (0, 0, 0)
    dealt = max(0, min(total_hp, total_hp - max(0, left_hp)))
    pct = (dealt * 100) // total_hp
    # Each milestone field reports 0..100 completion toward 30%, 60%, 100%.
    p1 = min(100, (pct * 100) // STAGE_THRESHOLDS[0])
    p2 = min(100, (pct * 100) // STAGE_THRESHOLDS[1])
    p3 = min(100, (pct * 100) // STAGE_THRESHOLDS[2])
    return (p1, p2, p3)


def _stage_packet(state: dict, *, now=None) -> dict:
    now = _now(now)
    b = _boss_state(state, now=now)
    total_hp = int(b.get("boss_total_hp", 0) or 0)
    left_hp = int(b.get("boss_left_hp", 0) or 0)
    p1, p2, p3 = _hp_stage_percents(total_hp, left_hp)
    return {
        "retcode": 0,
        "hard_grade": int(b.get("hard_grade", 1) or 1),
        "hard_level": int(b.get("hard_level", 1) or 1),
        "summon_progress": int(b.get("summon_progress", 0) or 0),
        "boss_id": int(b.get("boss_id", 0) or 0),
        "boss_begin_time": int(b.get("boss_begin_time", 0) or 0),
        "boss_end_time": int(b.get("boss_end_time", 0) or 0),
        "boss_total_hp": total_hp,
        "boss_left_hp": left_hp,
        "next_fight_time": int(b.get("next_fight_time", 0) or 0),
        "hp_1_percent": p1,
        "hp_2_percent": p2,
        "hp_3_percent": p3,
        "is_take": bool(b.get("is_take", False)),
        "open_begin_time": int(b.get("open_begin_time", 0) or 0),
        "open_end_time": int(b.get("open_end_time", 0) or 0),
        "fight_list": deepcopy(b.get("fight_list", [])),
        "left_fight_times": int(b.get("left_fight_times", DAILY_FIGHT_TIMES)),
        "max_hard_level": int(b.get("max_hard_level", 1) or 1),
        "kill_reward_material_id": int(b.get("kill_reward_material_id", 9101) or 9101),
        "last_damage_rate": int(b.get("last_damage_rate", 0) or 0),
    }


def _reward_packet(state: dict, *, now=None) -> dict:
    b = _boss_state(state, now=now)
    total_hp = int(b.get("boss_total_hp", 0) or 0)
    left_hp = int(b.get("boss_left_hp", 0) or 0)
    p1, p2, p3 = _hp_stage_percents(total_hp, left_hp)
    return {
        "retcode": 0,
        "hp_1_percent": p1,
        "hp_2_percent": p2,
        "hp_3_percent": p3,
        "is_take": bool(b.get("is_take", False)),
        "kill_reward_material_id": int(b.get("kill_reward_material_id", 9101) or 9101),
        "kill_reward_material_num": int(b.get("kill_reward_material_num", 1) or 0),
        "last_damage_rate": int(b.get("last_damage_rate", 0) or 0),
    }


def _is_boss_active(b: dict, now: int) -> bool:
    return (
        int(b.get("boss_id", 0) or 0) > 0
        and int(b.get("boss_total_hp", 0) or 0) > 0
        and int(b.get("boss_begin_time", 0) or 0) <= now < int(b.get("boss_end_time", 0) or 0)
    )


def handle(name: str, account: dict, state: dict, values: dict, *,
           is_manager: bool, now=None) -> tuple[tuple[str, dict] | None, bool]:
    if name not in BOSS_REQUESTS:
        return None, False
    now = _now(now)
    status = int(state.get("status", 0) or 0)
    armada = state.get("armada")
    in_armada = status in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) and isinstance(armada, dict)
    rsp_name = name[:-3] + "Rsp"

    if not in_armada:
        return (rsp_name, {"retcode": 1}), False

    b = _boss_state(state, now=now)
    changed = _refresh_day(b, now=now)
    hard_map = _hard_rows()

    if name == "GetArmadaStageReq":
        return (rsp_name, _stage_packet(state, now=now)), changed

    if name == "ArmadaBossGetMpStatusReq":
        uid_list = values.get("uid_list") or []
        if not isinstance(uid_list, list):
            uid_list = [uid_list] if isinstance(uid_list, int) else []
        members = {m["uid"] for m in armada.get("member_list", []) if isinstance(m.get("uid"), int)}
        out = []
        for u in uid_list:
            if type(u) is int and u > 0:
                out.append({
                    "uid": u,
                    "error_status": 0 if u in members else 1,
                    "next_fight_time": int(b.get("next_fight_time", 0) or 0) if u == int(account.get("uid", 0) or 0) else 0,
                })
        return (rsp_name, {"retcode": 0, "member_status_list": out}), changed

    if name == "OpenArmadaStageReq":
        if not is_manager:
            return (rsp_name, {"retcode": 1}), changed
        hl = values.get("hard_level", 1)
        if type(hl) is not int or hl not in hard_map:
            return (rsp_name, {"retcode": 1}), changed
        if hl > int(b.get("max_hard_level", 1) or 1):
            return (rsp_name, {"retcode": 1}), changed
        if _is_boss_active(b, now) and int(b.get("boss_left_hp", 0) or 0) > 0:
            return (rsp_name, {"retcode": 1}), changed
        row = hard_map[hl]
        summon_pop = int(row.get("SummonPop", 0) or 0)
        cur_popl = int(armada["brief"].get("popl", 0) or 0)
        if cur_popl < summon_pop:
            return (rsp_name, {"retcode": 1}), changed
        armada["brief"]["popl"] = cur_popl - summon_pop
        boss = _pick_boss(f"{account.get('uid')}:{armada['brief']['id']}:{hl}:{now}")
        hp_ratio = max(1, int(row.get("BossHPRatio", 1) or 1))
        total_hp = min(MAX_UINT32, max(1000, int(boss.get("BaseHP", 300000)) * hp_ratio))
        kr = row.get("KillReward") or [9101, 1]
        kr_id = int(kr[0]) if isinstance(kr, list) and len(kr) >= 2 else 9101
        kr_num = int(kr[1]) if isinstance(kr, list) and len(kr) >= 2 else 1
        b.update({
            "hard_level": hl,
            "boss_id": int(boss["BossID"]),
            "boss_begin_time": now,
            "boss_end_time": now + BOSS_WINDOW_SECONDS,
            "open_begin_time": now,
            "open_end_time": now + BOSS_WINDOW_SECONDS,
            "boss_total_hp": total_hp,
            "boss_left_hp": total_hp,
            "summon_progress": summon_pop,
            "is_take": False,
            "fight_list": [],
            "last_damage_rate": 0,
            "next_fight_time": 0,
            "active": None,
            "kill_reward_material_id": kr_id,
            "kill_reward_material_num": kr_num,
        })
        return (rsp_name, {"retcode": 0, "hard_level": hl}), True

    if name == "ArmadaStageBeginReq":
        if not _is_boss_active(b, now):
            return (rsp_name, {"retcode": 1}), changed
        if int(b.get("boss_left_hp", 0) or 0) <= 0:
            return (rsp_name, {"retcode": 1}), changed
        if int(b.get("left_fight_times", 0) or 0) <= 0:
            return (rsp_name, {"retcode": 1}), changed
        if int(b.get("next_fight_time", 0) or 0) > now:
            return (rsp_name, {"retcode": 1}), changed
        raw_avatars = values.get("avatar_id_list") or []
        if isinstance(raw_avatars, int):
            raw_avatars = [raw_avatars]
        if not isinstance(raw_avatars, list) or not raw_avatars:
            return (rsp_name, {"retcode": 1}), changed
        owned = {a.get("avatar_id") for a in account.get("avatar_list", []) if isinstance(a, dict)}
        clean_avatars = []
        for aid in raw_avatars:
            if type(aid) is not int or aid not in owned or aid in clean_avatars:
                return (rsp_name, {"retcode": 1}), changed
            clean_avatars.append(aid)
        is_body = bool(values.get("is_fight_body", False))
        b["active"] = {
            "avatar_id_list": clean_avatars,
            "is_fight_body": is_body,
            "boss_id": int(b["boss_id"]),
            "hard_level": int(b["hard_level"]),
            "begin_time": now,
        }
        return (rsp_name, {"retcode": 0, "is_fight_body": is_body, "is_mp_mode": False}), True

    if name == "ArmadaStageEndReq":
        active = b.get("active")
        if not isinstance(active, dict):
            return (rsp_name, {"retcode": 1}), changed
        end_status = values.get("end_status", 1)
        if type(end_status) is not int or end_status not in (1, 2, 3, 4):
            return (rsp_name, {"retcode": 1}), changed
        raw_dmg = values.get("boss_damage", 0)
        if type(raw_dmg) is not int or raw_dmg < 0:
            return (rsp_name, {"retcode": 1}), changed
        is_body = bool(values.get("is_fight_body", active.get("is_fight_body", False)))
        b["active"] = None
        if end_status != 1:
            return (rsp_name, {"retcode": 0, "add_scoin": 0, "end_status": end_status, "is_fight_body": is_body}), True

        total_hp = int(b.get("boss_total_hp", 0) or 0)
        left_hp = int(b.get("boss_left_hp", 0) or 0)
        dealt = min(left_hp, min(MAX_UINT32, raw_dmg))
        new_left = max(0, left_hp - dealt)
        b["boss_left_hp"] = new_left
        b["left_fight_times"] = max(0, int(b.get("left_fight_times", 0) or 0) - 1)
        b["next_fight_time"] = now + FIGHT_COOLDOWN_SECONDS
        rate = min(100, (dealt * 100) // total_hp) if total_hp > 0 else 0
        b["last_damage_rate"] = rate

        p_uid = int(account.get("uid", 0) or 0)
        flist = b.setdefault("fight_list", [])
        row_me = next((r for r in flist if r.get("uid") == p_uid), None)
        if row_me is None:
            row_me = {"uid": p_uid, "total_damage": 0, "is_fight_body": is_body, "kill_reward_material_num": 0}
            flist.append(row_me)
        row_me["total_damage"] = min(MAX_UINT32, int(row_me.get("total_damage", 0) or 0) + dealt)
        row_me["is_fight_body"] = is_body

        hl = int(b.get("hard_level", 1) or 1)
        hrow = hard_map.get(hl) or {}
        base_scoin = int(hrow.get("ScoinReward", 1000) or 1000)
        add_scoin = base_scoin if new_left == 0 else max(100, (base_scoin * max(10, rate)) // 100)
        main = account.setdefault("main", {})
        main["scoin"] = min(economy.MAX_SCOIN, int(main.get("scoin", 0) or 0) + add_scoin)

        if new_left == 0 and left_hp > 0:
            kr_id = int(b.get("kill_reward_material_id", 9101) or 9101)
            kr_num = int(b.get("kill_reward_material_num", 1) or 1)
            economy._add_mat(account, kr_id, kr_num)
            row_me["kill_reward_material_num"] = kr_num
            max_hl = max(hard_map.keys(), default=70)
            b["max_hard_level"] = min(max_hl, max(int(b.get("max_hard_level", 1) or 1), hl + 1))

        try:
            import server19_social_missions as social_missions
            bid = int(b.get("boss_id", 0) or 0)
            ev = "armada_boss_sakura_xuanyuan_win" if bid in (104, 105, 106) else "armada_boss_win"
            social_missions.note_event(account, ev)
        except Exception:
            pass

        return (rsp_name, {
            "retcode": 0,
            "add_scoin": add_scoin,
            "end_status": end_status,
            "is_fight_body": is_body,
        }), True

    if name == "GetArmadaStageRewardReq":
        return (rsp_name, _reward_packet(state, now=now)), changed

    if name == "TakeArmadaStageRewardReq":
        if bool(b.get("is_take", False)):
            return (rsp_name, {"retcode": 1}), changed
        total_hp = int(b.get("boss_total_hp", 0) or 0)
        left_hp = int(b.get("boss_left_hp", 0) or 0)
        if total_hp <= 0:
            return (rsp_name, {"retcode": 1}), changed
        p1, p2, p3 = _hp_stage_percents(total_hp, left_hp)
        hl = int(b.get("hard_level", 1) or 1)
        hrow = hard_map.get(hl) or {}
        unlocked = []
        if p1 >= 100 and hrow.get("Stage1RewardID"):
            unlocked.append(int(hrow["Stage1RewardID"]))
        if p2 >= 100 and hrow.get("Stage2RewardID"):
            unlocked.append(int(hrow["Stage2RewardID"]))
        if p3 >= 100 and hrow.get("Stage3RewardID"):
            unlocked.append(int(hrow["Stage3RewardID"]))
        if not unlocked:
            return (rsp_name, {"retcode": 1}), changed
        reward_list = []
        for rid in unlocked:
            rproto, fund_gain = economy._reward_row_to_proto(rid)
            economy._apply_reward(account, armada, rproto, fund_gain)
            if rproto:
                reward_list.append(rproto)
        b["is_take"] = True
        return (rsp_name, {
            "retcode": 0,
            "reward_id_list": unlocked,
            "reward_list": reward_list,
            "kill_reward_material_id": int(b.get("kill_reward_material_id", 9101) or 9101),
            "kill_reward_material_num": int(b.get("kill_reward_material_num", 1) or 0) if left_hp == 0 else 0,
        }), True

    return None, changed
