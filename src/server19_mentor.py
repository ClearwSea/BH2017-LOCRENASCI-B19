"""Minimal offline Mentor (Master/Pupil) anti-stick handlers (native 1.9).

Ensures opening the Mentor tab inside Friends or saving the local Mentor card
never hangs, throws errors, or emits unhandled-command noise. Does NOT fabricate
online mentors/pupils or touch main story/daily progression.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import time

import server19_stage as stage

HANDLED_REQUESTS = frozenset((
    "GetMasterPupilDataReq",
    "GetMasterPupilMainDataReq",
    "GetMasterPupilCardReq",
    "GetMasterPupilApplyReq",
    "GetPupilMissionReq",
    "GetPupilEvalDataReq",
    "GetRecommendMasterPupilReq",
    "AsMasterPupilCardReq",
    "AskForMasterOrPupilReq",
    "DealMasterPupilReq",
    "GetMasterFameRewardReq",
    "MasterPupilEvalReq",
    "MasterPupilCardReportReq",
))


def _default_card(account: dict) -> dict:
    saved = account.get("mentor_card")
    if isinstance(saved, dict):
        card = {k: deepcopy(v) for k, v in saved.items()
                if k in ("type", "gender", "area", "interest", "declaration", "uid", "is_recommend")}
    else:
        card = {}
    uid = int(account.get("uid", 0) or 0)
    card.setdefault("uid", uid)
    card.setdefault("type", 0)
    card.setdefault("gender", 0)
    card.setdefault("area", 0)
    card.setdefault("interest", 0)
    card.setdefault("declaration", "")
    card.setdefault("is_recommend", False)
    return card


def _i32(val, default: int = 0) -> int:
    if isinstance(val, bool) or not isinstance(val, int):
        return default
    if val < 0:
        return 0
    return min(val, 0x7FFFFFFF)


def _u32(val, default: int = 0) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val < 0:
        return default
    return min(val, 0xFFFFFFFF)


def _handle(name: str, account: dict, values: dict) -> tuple[tuple[str, dict] | None, bool]:
    if name not in HANDLED_REQUESTS:
        return None, False
    if name == "MasterPupilCardReportReq":
        return None, False
    rsp = name[:-3] + "Rsp"

    if name == "GetMasterPupilDataReq":
        return (rsp, {"retcode": 0, "type": _u32(values.get("type")), "data_list": []}), False
    if name == "GetMasterPupilMainDataReq":
        return (rsp, {"retcode": 0, "type": _i32(values.get("type"))}), False
    if name == "GetMasterPupilCardReq":
        return (rsp, {"retcode": 0, "card": _default_card(account)}), False
    if name == "GetMasterPupilApplyReq":
        return (rsp, {"retcode": 0, "type": _i32(values.get("type")), "msg_list": []}), False
    if name == "GetPupilMissionReq":
        return (rsp, {"retcode": 0, "uid": _u32(values.get("uid")), "step_id": 0, "mission_list": []}), False
    if name == "GetPupilEvalDataReq":
        return (rsp, {"retcode": 0}), False
    if name == "GetRecommendMasterPupilReq":
        return (rsp, {"retcode": 0, "type": _i32(values.get("type")), "msg_list": []}), False
    if name == "AsMasterPupilCardReq":
        card = _default_card(account)
        if isinstance(values.get("card"), dict):
            incoming = values["card"]
            if "declaration" in incoming and isinstance(incoming["declaration"], str):
                card["declaration"] = incoming["declaration"][:120]
            if isinstance(incoming.get("type"), int) and not isinstance(incoming.get("type"), bool):
                card["type"] = _i32(incoming["type"])
        if isinstance(values.get("declaration"), str):
            card["declaration"] = values["declaration"][:120]
        account["mentor_card"] = card
        return (rsp, {"retcode": 0}), True
    if name == "AskForMasterOrPupilReq":
        return (rsp, {"retcode": 1, "type": _i32(values.get("type")), "ask_uid": _u32(values.get("ask_uid"))}), False
    if name == "DealMasterPupilReq":
        return (rsp, {"retcode": 1, "uid": _u32(values.get("uid")), "op": _i32(values.get("op")), "type": _i32(values.get("type"))}), False
    if name == "GetMasterFameRewardReq":
        return (rsp, {"retcode": 1, "level": _u32(values.get("level")), "reward_list": []}), False
    if name == "MasterPupilEvalReq":
        return (rsp, {"retcode": 1, "uid": _u32(values.get("uid")), "star": 0, "step_id": 0, "comment": ""}), False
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
