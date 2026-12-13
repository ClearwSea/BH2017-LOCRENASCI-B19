"""萌新关爱（新手登录与等级奖励）服务端实现 / Newbie Care server implementation."""
from copy import deepcopy
from datetime import datetime, timedelta
import json
from pathlib import Path

import server19_business_clock as clock
import server19_stage as stage
import server19_player_progression as player_progression

ROOT = Path(__file__).resolve().parent
META_DIR = ROOT / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset'

HANDLED_REQUESTS = frozenset((
    "GetNewbieReq",
    "TakeNewbieLoginRewardReq",
    "TakeNewbieLevelRewardReq",
))

NEWBIE_LOGIN_MAX_TRIGGER_LEVEL = 15  # 只有初始等级 <= 15 的新用户才能激活触发萌新7天登录

_LOGIN_TABLE = None
_LEVEL_TABLE = None
_REWARD_TABLE = None


def _load_metadata():
    global _LOGIN_TABLE, _LEVEL_TABLE, _REWARD_TABLE
    if _LOGIN_TABLE is None:
        _LOGIN_TABLE = {x["loginDay"]: x for x in json.loads((META_DIR / "newbieguideloginreward").read_text(encoding="utf-8"))}
        _LEVEL_TABLE = {x["unlockLevel"]: x for x in json.loads((META_DIR / "newbieguidelevelreward").read_text(encoding="utf-8"))}
        _REWARD_TABLE = {x["RewardID"]: x for x in json.loads((META_DIR / "rewarddata").read_text(encoding="utf-8"))}


def _parse_reward(row):
    items = []
    for i in range(1, 6):
        iid = row.get(f"RewardItem{i}ID", 0)
        num = row.get(f"RewardItem{i}Num", 0)
        lv = row.get(f"RewardItem{i}Level", 0)
        if iid and num:
            items.append({"id": iid, "level": lv, "num": num})
    return {
        "exp": row.get("RewardExp", 0),
        "scoin": row.get("RewardSCoin", 0),
        "hcoin": row.get("RewardHCoin", 0),
        "stamina": row.get("RewardStamina", 0),
        "skill_point": row.get("RewardSkillPoint", 0),
        "friends_point": row.get("RewardFriendPoint", 0),
        "duty_point": row.get("RewardDutyPoint", 0),
        "item_list": items,
    }


def _game_date_str():
    # 崩坏3以每日凌晨 04:00 换天
    return clock.day_key()


def _apply_reward(account, reward):
    if reward.get("exp"):
        player_progression.grant_player_exp(account["main"], reward["exp"])
    for key in ("scoin", "hcoin", "stamina"):
        val = reward.get(key, 0)
        if val:
            account["main"][key] = stage._u32(account["main"].get(key, 0) + val, f"newbie {key}")
    totals = {}
    for it in reward.get("item_list", []):
        iid = it["id"]
        # 女武神角色卡判断：存在于 avatardata 且为 avatarCardID
        card_rows = stage._table("avatardata", field="avatarCardID", identities=(iid,))
        if card_rows:
            import server19_gacha as gacha
            for _ in range(it.get("num", 1)):
                gacha._grant_card(account, iid)
        else:
            totals[(it["id"], it["level"])] = it["num"]
    if totals:
        stage._grant_drops(account, totals)


def _response(request_name, account, request_values=None, *, account_path=None):
    if request_name not in HANDLED_REQUESTS:
        return None
    _load_metadata()
    response_name = request_name[:-3] + "Rsp"
    request_values = request_values or {}

    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve()
    with stage._transaction_lock(path):
        current = stage._read(path, account)
        before = deepcopy(current)
        runtime = current.get("newbie_runtime")
        if not isinstance(runtime, dict):
            runtime = current["newbie_runtime"] = {}
        player_lvl = current.get("main", {}).get("level", 1)
        today = _game_date_str()

        def claims(key, table):
            entries = runtime.get(key)
            if not isinstance(entries, list):
                entries = []
            runtime[key] = sorted({i for i in entries if type(i) is int and i in table})
            return runtime[key]

        taken_days = claims("has_take_days_reward_list", _LOGIN_TABLE)
        taken_levels = claims("has_take_level_reward_list", _LEVEL_TABLE)
        days = runtime.get("login_days")
        days = days if type(days) is int and days > 0 else 0
        active = runtime.setdefault("login_active", bool(days or taken_days or
                                    player_lvl <= NEWBIE_LOGIN_MAX_TRIGGER_LEVEL))
        try:
            previous = datetime.strptime(runtime["last_login_date"], "%Y-%m-%d").date().isoformat()
        except (ValueError, KeyError, TypeError):
            previous = today
        # A rollback must not make the same game day count twice.
        days = max(days, max(taken_days, default=0))
        login_days = min(7, max(1, days + int(today > previous))) if active else 0
        runtime.update(login_days=login_days, last_login_date=max(today, previous))
        runtime.setdefault("last_take_date", "")

        if before != current:
            stage._save(path, before, current)
            stage._sync(account, current)
            before = deepcopy(current)

        if request_name == "GetNewbieReq":
            rsp_payload = {
                "retcode": 0,
                "login_days": login_days,
                "has_take_days_reward_list": list(taken_days),
                "has_take_level_reward_list": list(taken_levels),
            }
            return response_name, rsp_payload

        elif request_name == "TakeNewbieLoginRewardReq":
            day = int(request_values.get("take_days", 0))
            # 校验活动激活状态与基础天数
            if not runtime.get("login_active") or day not in _LOGIN_TABLE or day > login_days or day in taken_days:
                return response_name, {"retcode": 1, "take_days": day, "reward_list": []}
            # 严格按顺序领取（不可跳过前面天数）
            if any(prior not in taken_days for prior in range(1, day)):
                return response_name, {"retcode": 1, "take_days": day, "reward_list": []}

            reward_row = _REWARD_TABLE[_LOGIN_TABLE[day]["rewardID"]]
            reward = _parse_reward(reward_row)
            import server19_signin as signin
            signin.settle(current, {(i["id"], i["level"]): i["num"]
                                    for i in reward["item_list"]}, reward)
            _apply_reward(current, dict(reward, item_list=[]))
            taken_days.append(day)
            taken_days.sort()
            runtime["last_take_date"] = today
            stage._save(path, before, current)
            stage._sync(account, current)
            return response_name, {"retcode": 0, "take_days": day, "reward_list": [reward]}

        elif request_name == "TakeNewbieLevelRewardReq":
            lvl = int(request_values.get("take_level", 0))
            if lvl not in _LEVEL_TABLE or lvl > player_lvl or lvl in taken_levels:
                return response_name, {"retcode": 1, "take_level": lvl, "reward_list": []}
            reward_row = _REWARD_TABLE[_LEVEL_TABLE[lvl]["rewardID"]]
            reward = _parse_reward(reward_row)
            _apply_reward(current, reward)
            taken_levels.append(lvl)
            taken_levels.sort()
            stage._save(path, before, current)
            stage._sync(account, current)
            return response_name, {"retcode": 0, "take_level": lvl, "reward_list": [reward]}

    return None


def response(request_name, account, request_values=None, *, account_path=None):
    if request_name not in HANDLED_REQUESTS:
        return None
    if request_name == "TakeNewbieLevelRewardReq":
        return _response(request_name, account, request_values, account_path=account_path)
    import server19_signin as signin
    return signin.guarded(_response, request_name, account, request_values, account_path=account_path)
