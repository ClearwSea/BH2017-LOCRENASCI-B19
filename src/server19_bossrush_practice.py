"""Boss Rush practice. Keep session data out of account.json and all formal receipts.

All calls are serialized by the existing offline session/account locks. Only
the server can select practice. A client request cannot turn off payment.
"""
from copy import deepcopy
from pathlib import Path
import hashlib

import server19_protocol as proto
import server19_stage as stage


_sessions = {}
POLICY = "bossrush_practice_v1"


def _key(path):
    return Path(path or stage.DEFAULT_ACCOUNT).resolve()


def session(path=None):
    return _sessions.get(_key(path), {})


def enabled(path=None):
    return bool(session(path).get("enabled"))


def recover(path, reason):
    if reason == "server_start":
        _sessions.pop(_key(path), None)
    elif session(path):
        # A brief reconnect may leave the practice indicator on screen.
        # Never silently switch to a paid battle while that is possible.
        session(path).update(active=None, last=None)


def switch(account, path, request):
    target = request.get("enabled")
    if type(target) is not bool or request.get("expected") is not enabled(path):
        raise ValueError("挑战模式已变更，请重新打开面板")
    if account.get("stage_runtime", {}).get("active") or session(path).get("active"):
        raise ValueError("请先结束当前战斗")
    if target and account.get("main", {}).get("level", 1) < 15:
        raise ValueError("深层战场在舰长 15 级开放")
    state = _sessions.setdefault(_key(path), {"history": {}})
    if target != enabled(path):
        state.update(enabled=target, active=None, last=None,
                     buffs=deepcopy(account.get("boss_rush_data", {})) if target else {})


def _token(values):
    body, sign = values.get("body"), values.get("sign")
    if (isinstance(body, (bytes, bytearray)) and 1 <= len(body) <= 1024 * 1024
            and isinstance(sign, str) and len(sign) == 64):
        return hashlib.sha256(bytes(body) + b"\0" + sign.encode("utf-8")).digest()
    return None


def routes(name, values, path):
    if name not in ("StageBeginReq", "StageEndReq", "AvatarReviveReq", "FinishGuideReportReq",
                    "GetBossRushActivityReq", "ChooseBossRushBuffReq"):
        return False
    state = session(path)
    if not state.get("enabled"):
        return False
    import server19_bossrush as rush
    if name in rush.HANDLED_REQUESTS or state.get("active"):
        return True
    if name == "StageBeginReq":
        return values.get("stage_id") in rush.BATTLE_STAGE_IDS
    last = state.get("last")
    return bool(name == "StageEndReq" and last and _token(values) == last[0])


def validate(active, config):
    import server19_bossrush as rush
    begin = active.get("begin_response", {})
    return (active.get("drop_policy") == POLICY and active.get("stamina_cost") == 0
            and config["levelId"] in rush.STAGE_ACTIVITY
            and active.get("stage_id") == begin.get("stage_id") == config["levelId"]
            and active.get("drop_plan") == begin.get("drop_item_list") == [])


def handle_stage(name, account, values, path):
    """Validate the native transaction on a disposable copy, keeping only the
    active battle, one retry receipt and the small practice history in memory.
    """
    if not routes(name, values, path):
        return None
    import server19_bossrush as rush
    state = session(path)
    if account.get("stage_runtime", {}).get("active"):
        return name[:-3] + "Rsp", {"retcode": 1}
    if name == "StageBeginReq" and values.get("stage_id") not in rush.BATTLE_STAGE_IDS:
        return "StageBeginRsp", {"retcode": 1}
    token = _token(values) if name == "StageEndReq" else None
    if token and state.get("last") and state["last"][0] == token:
        return deepcopy(state["last"][1])

    shadow = deepcopy(account)
    shadow["stage_runtime"] = {"schema": 1, "active": deepcopy(state.get("active")), "settlements": []}
    shadow["boss_rush_data"] = deepcopy(state["buffs"])
    shadow["boss_rush_history"] = deepcopy(state["history"])
    if name == "StageBeginReq":
        result = stage._begin(shadow, values, bossrush_practice=True)
    elif name == "StageEndReq":
        stage._stage(shadow, state["active"]["stage_id"], create=True)
        result = stage._end(shadow, values, bossrush_practice=True)
    elif name == "AvatarReviveReq":
        result = stage._revive(shadow, values)
    else:
        result = stage._guide(shadow, values)
    proto.encode_message(*result)
    if result[1].get("retcode") == 0:
        if name == "StageEndReq":
            state.update(active=None, last=(token, deepcopy(result)), history=shadow["boss_rush_history"])
        else:
            state["active"] = shadow["stage_runtime"]["active"]
    return result
