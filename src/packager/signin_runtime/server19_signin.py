"""Monthly sign-in and catch-up (补签) service for Server 19.

Maintains daily sign-in rotation based on month parity (odd/even),
and enables catching up for missed days up to the current calendar day.
"""
from copy import deepcopy
import datetime
from pathlib import Path
import time

import server19_business_clock as clock
import server19_duty as duty
import server19_stage as stage

HANDLED_REQUESTS = frozenset((
    "GetSignInRewardStatusReq",
    "GetSignInRewardReq",
))


# User-approved replacement is scoped to sign-in, preserving table/status IDs.
# 客户端同步显示10000金币；不影响共享任务奖励表或领取状态。
def _reward_of(reward_id):
    return duty._reward_of(60048 if reward_id in (1211, 1212, 1213, 1214) else reward_id)


def _get_table_for_month(month):
    table_name = "oddsigninrewarddata" if (month % 2 == 1) else "evensigninrewarddata"
    return stage._table(table_name)


def _ensure_runtime(account, now=None):
    now = now if type(now) is datetime.date else clock.game_date(now)
    r = account.get("sign_in_runtime")
    if not isinstance(r, dict):
        r = account["sign_in_runtime"] = {}
    stamp = r.get("last_sign_time")
    try:
        previous = clock.game_date(stamp) if type(stamp) is int and stamp > 0 else now
    except (ValueError, OverflowError, OSError):
        previous, stamp = now, 0
    r["last_sign_time"] = stamp if type(stamp) is int and stamp > 0 else 0
    if type(r.get("month")) is not int or not 1 <= r["month"] <= 12:
        r["month"] = previous.month
    if type(r.get("year")) is not int or not 1 <= r["year"] <= 9999:
        r["year"] = previous.year - int(not r["last_sign_time"] and r["month"] > now.month)
    days = r.get("signed_days", 0)
    r["signed_days"] = min(31, max(0, days)) if type(days) is int else 0
    if "month_archive" in r and not isinstance(r["month_archive"], list):
        r["month_archive"] = []
    if (now.year, now.month) > (r["year"], r["month"]):
        r.setdefault("month_archive", []).append({k: r.get(k) for k in ("year", "month", "signed_days", "last_sign_time")})
        r["year"] = now.year
        r["month"] = now.month
        r["signed_days"] = 0
        r["last_sign_time"] = 0
    return r


def status_info(account, now=None):
    now = now if type(now) is datetime.date else clock.game_date(now)
    r = _ensure_runtime(account, now)
    table = _get_table_for_month(now.month)
    total_days = len(table)
    signed_days = r.get("signed_days", 0)

    # Catch-up (补签): if signed_days < current day of month, can sign in
    can_sign = ((r["year"], r["month"]) == (now.year, now.month)
                and signed_days < now.day and signed_days < total_days)
    next_day = min(signed_days + 1, total_days)
    next_reward_id = table[next_day - 1]["rewardItemID"] if total_days > 0 else 0

    return {
        "retcode": 0,
        "is_need_sign_in": can_sign,
        "next_sign_in_day": next_day,
        "next_sign_in_reward_id": next_reward_id,
    }


def _response(name, account, values=None, *, account_path=None, now=None):
    if name not in HANDLED_REQUESTS:
        return None

    now = now if type(now) is datetime.date else clock.game_date(now)

    if name == "GetSignInRewardStatusReq":
        return "GetSignInRewardStatusRsp", status_info(account, now)

    if name == "GetSignInRewardReq":
        path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve()
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            r = _ensure_runtime(current, now)
            table = _get_table_for_month(now.month)
            total_days = len(table)
            signed_days = r.get("signed_days", 0)

            if (r["year"], r["month"]) != (now.year, now.month) or signed_days >= now.day or signed_days >= total_days:
                return "GetSignInRewardRsp", {"retcode": 1, "reward_list": []}

            end_day = min(now.day, total_days)
            combined_reward = {
                "exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0,
                "skill_point": 0, "friends_point": 0, "duty_point": 0,
                "item_list": [],
                "_items": {},
            }
            for day in range(signed_days + 1, end_day + 1):
                reward_id = table[day - 1]["rewardItemID"]
                r_item = _reward_of(reward_id)
                for k in ("exp", "scoin", "hcoin", "stamina", "skill_point", "friends_point", "duty_point"):
                    combined_reward[k] += r_item.get(k, 0)
                for it in r_item.get("item_list", []):
                    existing = next((x for x in combined_reward["item_list"] if x["id"] == it["id"]), None)
                    if existing:
                        existing["num"] += it.get("num", 1)
                    else:
                        combined_reward["item_list"].append(deepcopy(it))
                for it_id, count in r_item.get("_items", {}).items():
                    combined_reward["_items"][it_id] = combined_reward["_items"].get(it_id, 0) + count

            settle(current, combined_reward.pop("_items"), combined_reward)
            combined_reward["_items"] = {}
            public_reward = duty._pay(current, combined_reward)
            r["signed_days"] = end_day
            r["last_sign_time"] = int(clock.local_now().timestamp())

            stage._save(path, before, current)
            stage._sync(account, current)

        return "GetSignInRewardRsp", {
            "retcode": 0,
            "reward_list": [public_reward],
        }

    return None


def settle(account, drops, reward):
    """Commit the payable portion and outstanding balance in the same save."""
    import server19_gacha as gacha
    import server19_avatar_fragments as fragments
    from server19_account_maintenance import SCOIN_LIMIT
    pending = account.setdefault("signin_pending", {})
    for (item, level), count in drops.items():
        key = f"{item}:{level}"
        pending[key] = pending.get(key, 0) + count
    gold = pending.pop("gold", 0) + reward.get("scoin", 0)
    paid = min(gold, max(0, SCOIN_LIMIT - account["main"].get("scoin", 0)))
    reward["scoin"] = paid
    for key, count in list(pending.items()):
        item, level = map(int, key.split(":"))
        cards = stage._table("avatardata", field="avatarCardID", identities=(item,))
        if cards:
            avatar = cards[0]["avatarID"]
            owned = next((a for a in account["avatar_list"] if a["avatar_id"] == avatar), {})
            if owned.get("star", 0):
                item = cards[0]["avatarFragmentID"]
                count *= gacha._duplicate_fragments(account, avatar)
                del pending[key]
                key = f"{item}:0"
                level = 0
                count += pending.get(key, 0)
                pending[key] = count
            else:
                if count != 1:
                    raise ValueError("Unexpected sign-in card quantity")
                try:
                    gacha._grant_card(account, item, signin=True)
                except ValueError as exc:
                    if str(exc) == "Original weapon UID range is exhausted":
                        continue
                    raise
                del pending[key]
                continue
        kind, meta = stage._item_metadata(item)
        if kind == "material":
            rows = account.setdefault("material_list", [])
            matches = [x for x in rows if x["id"] == item]
            used = sum(x["num"] for x in matches)
            if len(matches) > 1:
                if used > meta["quantityLimit"]:
                    continue
                matches[0]["num"] = used
                rows[:] = [x for x in rows if x["id"] != item or x is matches[0]]
        elif kind == "avatar_fragment":
            used = sum(a.get("fragment", 0) for a in account["avatar_list"]
                       if a["avatar_id"] == fragments.AUDITED_IDS[item])
        else:
            used = None
        amount = count if used is None else min(count, max(0, meta["quantityLimit"] - used))
        if amount:
            try:
                stage._grant_drops(account, {(item, level): amount}, signin=True)
            except ValueError as exc:
                if used is None and amount == 1 and str(exc) == "Original equipment UID range is exhausted":
                    continue
                raise
            if amount == count:
                del pending[key]
            else:
                pending[key] = count - amount
    if gold > paid:
        pending["gold"] = gold - paid
    if not pending:
        del account["signin_pending"]


def retry_pending(account, path):
    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        wallet = {}
        settle(current, {}, wallet)
        current["main"]["scoin"] = current["main"].get("scoin", 0) + wallet["scoin"]
        if current != before:
            stage._save(path, before, current)
        stage._sync(account, current)


def _notice(text):
    # The 1.9 monthly dialog only displays a single reward line.
    import sys
    if "java" not in sys.modules:
        return
    try:
        from java import jclass, dynamic_proxy
        app = jclass("com.chaquo.python.Python").getPlatform().getApplication()
        Toast = jclass("android.widget.Toast")
        class Show(dynamic_proxy(jclass("java.lang.Runnable"))):
            def run(self):
                try:
                    Toast.makeText(app, text, Toast.LENGTH_LONG).show()
                except Exception:
                    import traceback
                    traceback.print_exc()
        jclass("android.os.Handler")(app.getMainLooper()).post(Show())
    except Exception:
        import traceback
        traceback.print_exc()


def guarded(fn, name, account, values, *, account_path=None, **kwargs):
    try:
        if name == "GetNewbieReq" and account.get("signin_pending"):
            retry_pending(account, Path(account_path or stage.DEFAULT_ACCOUNT).resolve())
        result = fn(name, account, values, account_path=account_path, **kwargs)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError) as exc:
        import traceback
        traceback.print_exc()
        _notice("签到未完成，请检查存档和可用空间后重试")
        failure = {"retcode": 1}
        if name == "TakeNewbieLoginRewardReq":
            failure["take_days"] = (values or {}).get("take_days", 0)
        return name[:-3] + "Rsp", failure
    if result and result[1].get("retcode") == 0 and result[1].get("reward_list"):
        lines = []
        if name == "GetSignInRewardReq":
            reward = result[1]["reward_list"][0]
            lines.append("本月已签到 %d 天" % account["sign_in_runtime"]["signed_days"])
            lines.append("水晶 +%d  金币 +%d  物品 %d 种" %
                         (reward["hcoin"], reward["scoin"], len(reward["item_list"])))
        if account.get("signin_pending"):
            lines.append("超出上限的奖励已暂存，腾出空间后重新登录补发")
        if lines:
            _notice("\n".join(lines))
    return result


def response(name, account, values=None, *, account_path=None, now=None):
    if name not in HANDLED_REQUESTS:
        return None
    return guarded(_response, name, account, values, account_path=account_path, now=now)

