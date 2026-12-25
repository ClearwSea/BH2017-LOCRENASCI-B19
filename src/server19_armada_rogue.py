"""Armada Matrix Exploration (矩阵探索 / RogueStage* / GetArmadaDiscovery*) offline simulation.

Anchored strictly to native 1.9 tables:
- roguestagedata (800 rows: 4 difficulties x 200 floors, from client-resources _exceloutput)
- roguestagehardleveldata (4 difficulties, unlockNextHardLevel 10/15/30/200)
- materialdata (validates drop IDs before granting)
"""
from __future__ import annotations

from copy import deepcopy
import random
import time

import server19_armada_economy as economy
import server19_business_clock as clock
import server19_stage as stage

STATUS_CHOOSE_CONTACT = 3
STATUS_JOINED = 4

ROGUE_REQUESTS = frozenset((
    "GetArmadaDiscoveryReq",
    "GetRogueStageDataReq",
    "InitRogueStageReq",
    "ResetRogueStageReq",
    "UpdateRogueStageAvatarPositionReq",
    "RogueStageBeginReq",
    "RogueStageEndReq",
))

ROGUE_MUTATION_REQUESTS = frozenset((
    "InitRogueStageReq",
    "ResetRogueStageReq",
    "UpdateRogueStageAvatarPositionReq",
    "RogueStageEndReq",
))

RESET_COOLDOWN_SECONDS = 60
MAX_HARD_LEVEL = 4
DEFAULT_DISCOVER_VALUE = 10
DEFAULT_DROPS = (9101, 7022, 9007)

_HARD_UNLOCK = {
    1: 10,
    2: 15,
    3: 30,
    4: 200,
}


def _now(now=None) -> int:
    return int(time.time() if now is None else now)


def _next_monday_4am(now: int) -> int:
    dt = clock.local_now(now)
    days_ahead = (7 - dt.weekday()) % 7
    if days_ahead == 0 and dt.hour >= 4:
        days_ahead = 7
    return now + days_ahead * 86400


def _hard_unlock_map() -> dict[int, int]:
    out = dict(_HARD_UNLOCK)
    try:
        rows = stage._table("roguestagehardleveldata") or []
        for r in rows:
            h = r.get("rogueHard")
            u = r.get("unlockNextHardLevel")
            if isinstance(h, int) and isinstance(u, int) and h > 0 and u > 0:
                out[h] = u
    except Exception:
        pass
    return out


def _stage_row(hard_level: int, progress: int) -> dict | None:
    try:
        rows = stage._table("roguestagedata") or []
        for r in rows:
            if int(r.get("rogueHard", 0) or 0) == hard_level and int(r.get("level", 0) or 0) == progress:
                return r
    except Exception:
        pass
    return None


def _rogue_state(state: dict, *, now=None) -> dict:
    now = _now(now)
    wk = f"{clock.local_now(now).isocalendar()[0]}-W{clock.local_now(now).isocalendar()[1]:02d}"
    r = state.setdefault("rogue_state", {})
    if not isinstance(r, dict):
        r = {}
        state["rogue_state"] = r
    r.setdefault("max_next_hard_level", 1)
    r.setdefault("next_able_reset_time", 0)
    r.setdefault("hard_level", 0)
    r.setdefault("progress", 0)
    r.setdefault("random_seed", 0)
    r.setdefault("avatar_list", [])
    r.setdefault("energy", 0)
    r.setdefault("buff_list", [])
    r.setdefault("active", None)
    r.setdefault("week_key", wk)
    r.setdefault("self_week_discovery", 0)
    r.setdefault("armada_week_discovery", 0)
    r.setdefault("join_time", now)
    if r.get("week_key") != wk:
        r["week_key"] = wk
        r["self_week_discovery"] = 0
        r["armada_week_discovery"] = 0
    return r


def _stage_data_packet(r: dict) -> dict:
    return {
        "retcode": 0,
        "max_next_hard_level": int(r.get("max_next_hard_level", 1) or 1),
        "next_able_reset_time": int(r.get("next_able_reset_time", 0) or 0),
        "hard_level": int(r.get("hard_level", 0) or 0),
        "progress": int(r.get("progress", 0) or 0),
        "random_seed": int(r.get("random_seed", 0) or 0),
        "avatar_list": deepcopy(r.get("avatar_list", [])),
    }


def _discovery_packet(r: dict, *, now=None) -> dict:
    now = _now(now)
    return {
        "retcode": 0,
        "armada_week_discovery": int(r.get("armada_week_discovery", 0) or 0),
        "self_week_discovery": int(r.get("self_week_discovery", 0) or 0),
        "next_refresh_time": _next_monday_4am(now),
        "cur_time": now,
        "join_time": int(r.get("join_time", now) or now),
        "join_armada_week_discovery": int(r.get("armada_week_discovery", 0) or 0),
    }


def _build_floor_drops(hard_level: int, progress: int) -> list[dict]:
    row = _stage_row(hard_level, progress)
    mats = economy._material_map()
    ids = []
    if row:
        raw = row.get("displayDropList") or []
        if isinstance(raw, str):
            ids = [int(x) for x in raw.split(",") if x.strip().isdigit()]
        elif isinstance(raw, list):
            ids = [int(x) for x in raw if isinstance(x, int) and x > 0]
    if not ids:
        ids = list(DEFAULT_DROPS)
    out = []
    for iid in ids:
        if not mats or iid in mats:
            out.append({"item_id": iid, "level": 0, "num": 1 if iid != 9101 else 2})
    return out


def handle(name: str, account: dict, state: dict, values: dict, *, now=None) -> tuple[tuple[str, dict] | None, bool]:
    if name not in ROGUE_REQUESTS:
        return None, False
    now = _now(now)
    status = int(state.get("status", 0) or 0)
    armada = state.get("armada")
    rsp_name = name[:-3] + "Rsp"

    if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not isinstance(armada, dict):
        return (rsp_name, {"retcode": 1}), False

    r = _rogue_state(state, now=now)
    changed = False

    if name == "GetArmadaDiscoveryReq":
        return (rsp_name, _discovery_packet(r, now=now)), changed

    if name == "GetRogueStageDataReq":
        return (rsp_name, _stage_data_packet(r)), changed

    if name == "InitRogueStageReq":
        hard = values.get("hard_level", 1)
        max_hard = int(r.get("max_next_hard_level", 1) or 1)
        if type(hard) is not int or not 1 <= hard <= min(MAX_HARD_LEVEL, max_hard):
            return (rsp_name, {"retcode": 1}), changed
        raw_ids = values.get("avatar_id_list") or []
        if isinstance(raw_ids, int):
            raw_ids = [raw_ids]
        if not isinstance(raw_ids, list) or not raw_ids or len(raw_ids) > 12:
            return (rsp_name, {"retcode": 1}), changed
        owned = {a.get("avatar_id") for a in account.get("avatar_list", []) if isinstance(a, dict)}
        clean = []
        for aid in raw_ids:
            if type(aid) is not int or aid not in owned or aid in clean:
                return (rsp_name, {"retcode": 1}), changed
            clean.append(aid)
        seed = random.SystemRandom().randint(1, 0x7FFFFFFF)
        avatars = [
            {"avatar_id": aid, "position": idx + 1, "hp_percent": 100, "sp_percent": 0, "prop_list": []}
            for idx, aid in enumerate(clean)
        ]
        r.update({
            "hard_level": hard,
            "progress": 1,
            "random_seed": seed,
            "avatar_list": avatars,
            "energy": 0,
            "buff_list": [],
            "active": None,
        })
        return (rsp_name, {"retcode": 0}), True

    if name == "ResetRogueStageReq":
        if int(r.get("next_able_reset_time", 0) or 0) > now:
            return (rsp_name, {"retcode": 1}), changed
        r.update({
            "hard_level": 0,
            "progress": 0,
            "random_seed": 0,
            "avatar_list": [],
            "energy": 0,
            "buff_list": [],
            "active": None,
            "next_able_reset_time": now + RESET_COOLDOWN_SECONDS,
        })
        return (rsp_name, {"retcode": 0}), True

    if name == "UpdateRogueStageAvatarPositionReq":
        raw_ids = values.get("avatar_id_list") or []
        if isinstance(raw_ids, int):
            raw_ids = [raw_ids]
        by_id = {a["avatar_id"]: a for a in r.get("avatar_list", []) if isinstance(a, dict) and "avatar_id" in a}
        if not by_id or not isinstance(raw_ids, list) or len(raw_ids) != len(by_id):
            return (rsp_name, {"retcode": 1}), changed
        if set(raw_ids) != set(by_id.keys()):
            return (rsp_name, {"retcode": 1}), changed
        reordered = []
        for idx, aid in enumerate(raw_ids):
            entry = deepcopy(by_id[aid])
            entry["position"] = idx + 1
            reordered.append(entry)
        r["avatar_list"] = reordered
        return (rsp_name, {"retcode": 0}), True

    if name == "RogueStageBeginReq":
        hard = int(r.get("hard_level", 0) or 0)
        prog = int(r.get("progress", 0) or 0)
        if hard <= 0 or prog <= 0:
            return (rsp_name, {"retcode": 1}), changed
        raw_ids = values.get("avatar_id_list") or []
        if isinstance(raw_ids, int):
            raw_ids = [raw_ids]
        valid = {a["avatar_id"] for a in r.get("avatar_list", []) if isinstance(a, dict) and a.get("hp_percent", 0) > 0}
        if not isinstance(raw_ids, list) or not raw_ids or any(type(aid) is not int or aid not in valid for aid in raw_ids):
            return (rsp_name, {"retcode": 1}), changed
        drops = _build_floor_drops(hard, prog)
        r["active"] = {"avatar_id_list": raw_ids, "hard_level": hard, "progress": prog, "drops": drops}
        return (rsp_name, {
            "retcode": 0,
            "energy": int(r.get("energy", 0) or 0),
            "random_seed": int(r.get("random_seed", 1) or 1),
            "drop_item_list": deepcopy(drops),
            "hard_level": hard,
            "progress": prog,
            "buff_list": deepcopy(r.get("buff_list", [])),
        }), True

    if name == "RogueStageEndReq":
        active = r.get("active")
        if not isinstance(active, dict):
            return (rsp_name, {"retcode": 1}), changed
        end_status = values.get("end_status", 1)
        if type(end_status) is not int or end_status not in (1, 2, 3, 4):
            return (rsp_name, {"retcode": 1}), changed
        r["active"] = None
        if isinstance(values.get("energy"), int) and values["energy"] >= 0:
            r["energy"] = min(100000, values["energy"])
        if isinstance(values.get("buff_list"), list):
            r["buff_list"] = [b for b in values["buff_list"] if isinstance(b, dict)][:20]
        if isinstance(values.get("avatar_list"), list):
            by_id = {a["avatar_id"]: a for a in r.get("avatar_list", []) if isinstance(a, dict)}
            for upd in values["avatar_list"]:
                if isinstance(upd, dict) and upd.get("avatar_id") in by_id:
                    target = by_id[upd["avatar_id"]]
                    if isinstance(upd.get("hp_percent"), int):
                        target["hp_percent"] = max(0, min(100, upd["hp_percent"]))
                    if isinstance(upd.get("sp_percent"), int):
                        target["sp_percent"] = max(0, min(100, upd["sp_percent"]))

        granted = []
        if end_status == 1:
            hard = int(active["hard_level"])
            prog = int(active["progress"])
            for d in active.get("drops", []):
                iid = int(d.get("item_id", 0) or 0)
                num = int(d.get("num", 0) or 0)
                if iid > 0 and num > 0:
                    economy._add_mat(account, iid, num)
                    granted.append({"item_id": iid, "level": int(d.get("level", 0) or 0), "num": num})
            row = _stage_row(hard, prog)
            disc = int((row or {}).get("discoverValue", DEFAULT_DISCOVER_VALUE) or DEFAULT_DISCOVER_VALUE)
            r["self_week_discovery"] = int(r.get("self_week_discovery", 0) or 0) + disc
            r["armada_week_discovery"] = int(r.get("armada_week_discovery", 0) or 0) + disc
            unlock_at = _hard_unlock_map().get(hard, 10)
            if prog >= unlock_at and hard < MAX_HARD_LEVEL:
                r["max_next_hard_level"] = max(int(r.get("max_next_hard_level", 1) or 1), hard + 1)
            r["progress"] = min(200, prog + 1)
            r["random_seed"] = random.SystemRandom().randint(1, 0x7FFFFFFF)
            try:
                import server19_social_missions as social_missions
                social_missions.note_event(account, "rogue_floor_win")
            except Exception:
                pass

        return (rsp_name, {
            "retcode": 0,
            "end_status": end_status,
            "drop_item_list": granted,
            "progress": int(r.get("progress", 0) or 0),
            "max_next_hard_level": int(r.get("max_next_hard_level", 1) or 1),
        }), True

    return None, changed
