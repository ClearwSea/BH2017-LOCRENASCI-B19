"""Armada phase 2 offline simulation: WareHouse (保税仓库) & Consigned Orders (委托回收).

Anchored strictly to native 1.9 tables (warehouserequiredata, orderclientdata,
orderitemdata, rewarddata, materialdata) and native 1.9 protobuf enums extracted
from global-metadata.dat.
"""
from __future__ import annotations

from copy import deepcopy
import random
import time

from server19_business_clock import day_key
import server19_stage as stage

# Native ArmadaPlayerStatus
STATUS_CHOOSE_CONTACT = 3
STATUS_JOINED = 4

# Native WareHouseStatus (global-metadata.dat)
WH_STATUS_NONE = 0
WH_STATUS_NORMAL = 1
WH_STATUS_DEMANDING = 2
WH_STATUS_FINISH = 3
WH_STATUS_CD = 4

# Native Retcodes (global-metadata.dat)
WH_SUCC = 0
WH_FAIL = 1
WH_NOT_IN_ARMADA = 2
WH_STATUS_ERROR = 3
POST_SCOIN_LACK = 4
POST_ITEM_LACK = 5
POST_LEVEL_LACK = 6

DONATE_SUCC = 0
DONATE_FAIL = 1
DONATE_NOT_IN_ARMADA = 2
DONATE_TARGET_NOT_IN_ARMADA = 3
DONATE_STATUS_ERROR = 4
DONATE_ITEM_LACK = 12
DONATE_TIMES_LACK = 13

CONSIGN_SUCC = 0
CONSIGN_FAIL = 1
CONSIGN_NOT_IN_ARMADA = 2
CHOOSE_STATUS_ERROR = 3
CHOOSE_INDEX_ERROR = 4
CHOOSE_TIMES_LIMIT = 5
FINISH_IN_CD_TIME = 3
FINISH_TIMES_LACK = 4
FINISH_ITEM_LACK = 12
FINISH_STATUS_ERROR = 13
FINISH_ORDER_FINISHED = 14
RESET_IN_CD_TIME = 3
TAKE_REWARD_TAKEN = 3
CHOOSE_REWARD_ITEM_NOT_EXIST = 3

# Virtual reward ID in 1.9 rewarddata representing Armada Fund (not in materialdata).
ARMADA_FUND_VIRTUAL_ID = 80001
MAX_DAILY_DONATE_TIMES = 5
MAX_DAILY_ORDER_TIMES = 8
RESET_COOLDOWN_SECONDS = 60
SIM_DONATE_FILL_SECONDS = 45
ORDER_SLOT_COUNT = 5
MAX_SCOIN = 100000000
MAX_HCOIN = 100000000
MAX_FRIEND_POINTS = 100000

ECONOMY_REQUESTS = frozenset((
    # 保税仓库 (WareHouse / Exchequer)
    "GetWareHouseDataReq",
    "PostWareHouseDemandReq",
    "CancelWareHouseDemandReq",
    "DonateWareHouseItemReq",
    "GetWareHouseItemReq",
    # 委托回收 (Consigned Orders / Workshop)
    "GetConsignedOrderDataReq",
    "GetNewConsignedOrderDataReq",
    "ChooseConsignedOrderReq",
    "FinishConsignedOrderReq",
    "ResetConsignedOrderReq",
    "GetConsignedRewardReq",
    "ChooseConsignedRewardReq",
    "TakeConsignedRewardReq",
    "GetConsignedRewardLogReq",
))

ECONOMY_MUTATION_REQUESTS = frozenset((
    "PostWareHouseDemandReq",
    "CancelWareHouseDemandReq",
    "DonateWareHouseItemReq",
    "GetWareHouseItemReq",
    "FinishConsignedOrderReq",
    "ResetConsignedOrderReq",
    "TakeConsignedRewardReq",
))

_CACHE: dict[str, object] = {}


def _now(now=None) -> int:
    return int(time.time() if now is None else now)


def _u32(val) -> int | None:
    if type(val) is not int or not 0 < val <= 0xFFFFFFFF:
        return None
    return val


def _table_rows(name: str) -> list[dict]:
    try:
        rows = stage._table(name)
        if rows:
            return rows
    except Exception:
        pass
    return []


def _material_map() -> dict[int, dict]:
    if "material_map" not in _CACHE:
        m = {int(r["ID"]): r for r in _table_rows("materialdata") if isinstance(r.get("ID"), int)}
        if m:
            _CACHE["material_map"] = m
        else:
            return {}
    return _CACHE["material_map"]  # type: ignore[return-value]


def _reward_map() -> dict[int, dict]:
    if "reward_map" not in _CACHE:
        m = {int(r["RewardID"]): r for r in _table_rows("rewarddata") if isinstance(r.get("RewardID"), int)}
        if m:
            _CACHE["reward_map"] = m
        else:
            return {}
    return _CACHE["reward_map"]  # type: ignore[return-value]


def _warehouse_rows() -> dict[int, dict]:
    rows = {}
    for r in _table_rows("warehouserequiredata"):
        if r.get("Obsolete"):
            continue
        rid = r.get("ID")
        if isinstance(rid, int):
            rows[rid] = r
    return rows


def _active_material_demands() -> list[dict]:
    mats = _material_map()
    rows = list(_warehouse_rows().values())
    if mats:
        rows = [r for r in rows if int(r.get("ItemID", 0)) in mats]
    return sorted(rows, key=lambda r: int(r["ID"]))


def _order_items() -> list[dict]:
    mats = _material_map()
    rows = [r for r in _table_rows("orderitemdata") if isinstance(r.get("orderId"), int)]
    if mats:
        rows = [r for r in rows if int(r.get("itemId", 0)) in mats]
    return sorted(rows, key=lambda r: int(r["orderId"]))


def _order_clients() -> list[int]:
    rows = _table_rows("orderclientdata")
    ids = [int(r["Id"]) for r in rows if isinstance(r.get("Id"), int)]
    return ids or [1, 2, 3, 4, 5, 6]


def _consign_reward_ids() -> list[int]:
    rmap = _reward_map()
    ids = sorted(k for k in rmap if 900011 <= k <= 900065)
    return ids or [900011]


def _daily_required_reward_id() -> int:
    rmap = _reward_map()
    for rid in range(920001, 920010):
        if rid in rmap:
            return rid
    return 920001


def _optional_reward_ids() -> list[int]:
    rmap = _reward_map()
    ids = sorted(k for k in rmap if 931001 <= k <= 931004)
    return ids or [931001, 931002, 931003, 931004]


def _get_mat_num(account: dict, item_id: int) -> int:
    total = 0
    for row in account.get("material_list", []):
        if row.get("id") == item_id:
            total += int(row.get("num", 0) or 0)
    return total


def _add_mat(account: dict, item_id: int, num: int) -> None:
    if num <= 0:
        return
    mats = _material_map()
    limit = int((mats.get(item_id) or {}).get("quantityLimit", 99999) or 99999)
    mlist = account.setdefault("material_list", [])
    existing = next((r for r in mlist if r.get("id") == item_id), None)
    if existing is None:
        mlist.append({"id": item_id, "num": min(num, limit)})
    else:
        existing["num"] = min(int(existing.get("num", 0) or 0) + num, limit)


def _consume_mat(account: dict, item_id: int, num: int) -> bool:
    if num <= 0:
        return True
    if _get_mat_num(account, item_id) < num:
        return False
    mlist = account.setdefault("material_list", [])
    rem = num
    kept = []
    for row in mlist:
        if row.get("id") == item_id and rem > 0:
            cur = int(row.get("num", 0) or 0)
            take = min(cur, rem)
            rem -= take
            left = cur - take
            if left > 0:
                row["num"] = left
                kept.append(row)
        else:
            kept.append(row)
    account["material_list"] = kept
    return True


def _reward_row_to_proto(reward_id: int) -> tuple[dict, int]:
    """Return (proto.RewardData dict, armada_fund_gain) from real 1.9 rewarddata."""
    row = _reward_map().get(int(reward_id))
    if not row:
        return {
            "exp": 0, "scoin": 0, "hcoin": 0, "stamina": 0,
            "skill_point": 0, "friends_point": 0, "item_list": [], "duty_point": 0,
        }, 0
    mats = _material_map()
    items = []
    fund = 0
    for idx in range(1, 6):
        iid = int(row.get(f"RewardItem{idx}ID", 0) or 0)
        inum = int(row.get(f"RewardItem{idx}Num", 0) or 0)
        ilv = int(row.get(f"RewardItem{idx}Level", 0) or 0)
        if not iid or inum <= 0:
            continue
        if iid == ARMADA_FUND_VIRTUAL_ID:
            fund += inum
        elif not mats or iid in mats:
            items.append({"id": iid, "level": ilv, "num": inum})
    return {
        "exp": int(row.get("RewardExp", 0) or 0),
        "scoin": int(row.get("RewardSCoin", 0) or 0),
        "hcoin": int(row.get("RewardHCoin", 0) or 0),
        "stamina": int(row.get("RewardStamina", 0) or 0),
        "skill_point": int(row.get("RewardSkillPoint", 0) or 0),
        "friends_point": int(row.get("RewardFriendPoint", 0) or 0),
        "item_list": items,
        "duty_point": int(row.get("RewardDutyPoint", 0) or 0),
    }, fund


def _apply_reward(account: dict, armada: dict | None, reward_proto: dict, fund_gain: int) -> None:
    main = account.setdefault("main", {})
    if reward_proto.get("scoin"):
        main["scoin"] = min(int(main.get("scoin", 0) or 0) + int(reward_proto["scoin"]), MAX_SCOIN)
    if reward_proto.get("hcoin"):
        main["hcoin"] = min(int(main.get("hcoin", 0) or 0) + int(reward_proto["hcoin"]), MAX_HCOIN)
    if reward_proto.get("friends_point"):
        main["friends_point"] = min(
            int(main.get("friends_point", 0) or 0) + int(reward_proto["friends_point"]),
            MAX_FRIEND_POINTS,
        )
    for item in reward_proto.get("item_list", []):
        _add_mat(account, int(item["id"]), int(item["num"]))
    if isinstance(armada, dict) and fund_gain > 0:
        brief = armada["brief"]
        brief["fund"] = min(int(brief.get("fund", 0) or 0) + fund_gain, int(brief.get("fund_cap", 6000) or 6000))
        my_uid = int(account.get("uid", 0) or 0)
        for m in armada.get("member_list", []):
            if m.get("uid") == my_uid:
                m["week_fund"] = int(m.get("week_fund", 0) or 0) + fund_gain
                m["total_fund"] = int(m.get("total_fund", 0) or 0) + fund_gain
                break


def _is_joined(state: dict) -> bool:
    return int(state.get("status", 1)) in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) and isinstance(state.get("armada"), dict)


def _sim_member_uids(account: dict, armada: dict) -> list[int]:
    my_uid = int(account.get("uid", 0) or 0)
    return [int(m["uid"]) for m in armada.get("member_list", []) if int(m.get("uid", 0)) != my_uid]


def _sync_warehouse(account: dict, state: dict, *, now: int) -> bool:
    wh = state.setdefault("warehouse", {})
    changed = False
    today = day_key(now)
    if wh.get("day") != today:
        wh["day"] = today
        wh["day_donate_times"] = 0
        # Seed 2-3 simulated teammate demands deterministically from active material rows.
        armada = state["armada"]
        sim_uids = _sim_member_uids(account, armada)
        pool = _active_material_demands()
        rng = random.Random(f"b19-wh-{account.get('uid', 0)}-{armada['brief']['id']}-{today}")
        demands = []
        if sim_uids and pool:
            picks = rng.sample(pool, k=min(len(sim_uids), len(pool), 3))
            for uid, row in zip(sim_uids, picks):
                demands.append({"id": int(row["ID"]), "uid": int(uid)})
        wh["demand_list"] = demands
        wh.setdefault("status", WH_STATUS_NORMAL)
        wh.setdefault("my_demand_id", 0)
        wh.setdefault("donate_uid", 0)
        wh.setdefault("cd_finish_time", 0)
        wh.setdefault("auto_fill_at", 0)
        changed = True

    # Settle simulated teammate auto-fill & CD completion.
    st = int(wh.get("status", WH_STATUS_NORMAL))
    if st == WH_STATUS_DEMANDING and int(wh.get("auto_fill_at", 0) or 0) and now >= int(wh["auto_fill_at"]):
        sim_uids = _sim_member_uids(account, state["armada"])
        wh["status"] = WH_STATUS_FINISH
        wh["donate_uid"] = sim_uids[0] if sim_uids else 0
        wh["auto_fill_at"] = 0
        changed = True
    elif st == WH_STATUS_CD and now >= int(wh.get("cd_finish_time", 0) or 0):
        wh["status"] = WH_STATUS_NORMAL
        wh["my_demand_id"] = 0
        wh["donate_uid"] = 0
        wh["cd_finish_time"] = 0
        changed = True
    return changed


def _make_order(seed_key: str, slot_uid: int, level: int, row: dict) -> dict:
    rng = random.Random(seed_key)
    clients = _order_clients()
    rewards = _consign_reward_ids()
    # Higher order credits pick higher-tier rewards within 900011..900065.
    credits = max(1, int(row.get("orderCredits", 1) or 1))
    tier_idx = min(len(rewards) - 1, max(0, (credits - 1) * len(rewards) // 11))
    reward_id = rewards[tier_idx]
    reward_proto, _ = _reward_row_to_proto(reward_id)
    order_lv = min(5, max(1, (credits + 1) // 2))
    return {
        "id": int(row["orderId"]),
        "consigner_uid": rng.choice(clients),
        "reward_id": int(reward_id),
        "progress": 1,
        "unique_id": int(slot_uid),
        "order_level": order_lv,
        "reward_list": reward_proto,
        "drop_item_list": [],
        "order_credit": credits,
    }


def _sync_consigned(account: dict, state: dict, *, now: int) -> bool:
    cs = state.setdefault("consigned", {})
    changed = False
    today = day_key(now)
    if cs.get("day") != today:
        cs["day"] = today
        cs["progress"] = 1
        cs["finish_order_times"] = 0
        cs["total_order_times"] = MAX_DAILY_ORDER_TIMES
        cs["armada_finish_times"] = 0
        cs["apply_order_times"] = 0
        cs["total_apply_times"] = MAX_DAILY_ORDER_TIMES
        cs["my_credit"] = 0
        cs["is_reward_taken"] = False
        cs["cd_finish_time"] = 0
        cs["next_unique_id"] = 1
        cs["my_optional_reward_list"] = [0]
        pool = _order_items()
        rng = random.Random(f"b19-cs-{account.get('uid', 0)}-{state['armada']['brief']['id']}-{today}")
        orders = []
        if pool:
            picks = rng.sample(pool, k=min(len(pool), ORDER_SLOT_COUNT))
            for idx, row in enumerate(picks):
                uid = cs["next_unique_id"]
                cs["next_unique_id"] = uid + 1
                orders.append(_make_order(f"b19-cs-slot-{today}-{idx}-{uid}", uid, int(account.get("main", {}).get("level", 1)), row))
        cs["order_list"] = orders
        changed = True
    else:
        # Migrate any legacy 0-based progress values that underflow uint32 in the 1.9 client.
        if int(cs.get("progress", 0) or 0) < 1:
            cs["progress"] = 1
            changed = True
        for o in cs.get("order_list", []):
            if int(o.get("progress", 0) or 0) < 1:
                o["progress"] = 1
                changed = True
    return changed


def _warehouse_packet(state: dict) -> tuple[str, dict]:
    wh = state.get("warehouse", {})
    my_id = int(wh.get("my_demand_id", 0) or 0)
    return "GetWareHouseDataRsp", {
        "retcode": WH_SUCC,
        "demand_list": deepcopy(wh.get("demand_list", [])),
        "status": int(wh.get("status", WH_STATUS_NORMAL)),
        "my_demand": {"id": my_id, "uid": int(wh.get("owner_uid", 0) or 0)} if my_id else {"id": 0, "uid": 0},
        "donate_uid": int(wh.get("donate_uid", 0) or 0),
        "cd_finish_time": int(wh.get("cd_finish_time", 0) or 0),
        "day_donate_times": int(wh.get("day_donate_times", 0) or 0),
        "max_donate_times": MAX_DAILY_DONATE_TIMES,
    }


def _consigned_packet(state: dict) -> tuple[str, dict]:
    cs = state.get("consigned", {})
    return "GetConsignedOrderDataRsp", {
        "retcode": CONSIGN_SUCC,
        "progress": max(1, int(cs.get("progress", 1) or 1)),
        "order_list": deepcopy(cs.get("order_list", [])),
        "cd_finish_time": int(cs.get("cd_finish_time", 0)),
        "finish_order_times": int(cs.get("finish_order_times", 0)),
        "total_order_times": int(cs.get("total_order_times", MAX_DAILY_ORDER_TIMES)),
        "armada_finish_times": int(cs.get("armada_finish_times", 0)),
        "apply_order_times": int(cs.get("apply_order_times", 0)),
        "total_apply_times": int(cs.get("total_apply_times", MAX_DAILY_ORDER_TIMES)),
        "my_credit": int(cs.get("my_credit", 0)),
        "is_reward_taken": bool(cs.get("is_reward_taken", False)),
    }


def notification_snapshot(account: dict, state: dict, command: str | None = None) -> list[tuple[str, dict]]:
    packets: list[tuple[str, dict]] = []
    if command in ECONOMY_MUTATION_REQUESTS:
        packets.append(("GetMainDataRsp", {"retcode": 0, **deepcopy(account.get("main", {}))}))
        materials = [deepcopy(m) for m in account.get("material_list", []) if m.get("num", 0) > 0]
        packets.append(("GetEquipmentDataRsp", {
            "retcode": 0,
            "weapon_list": deepcopy(account.get("weapon_list", [])),
            "stigmata_list": deepcopy(account.get("stigmata_list", [])),
            "material_list": materials,
        }))
        if command in ("PostWareHouseDemandReq", "CancelWareHouseDemandReq", "DonateWareHouseItemReq", "GetWareHouseItemReq"):
            packets.append(_warehouse_packet(state))
        elif command in ("FinishConsignedOrderReq", "ResetConsignedOrderReq", "TakeConsignedRewardReq"):
            packets.append(_consigned_packet(state))
    return packets


def handle(name: str, account: dict, state: dict, values: dict, *, now: int | None = None) -> tuple[tuple[str, dict], bool]:
    now = _now(now)
    rsp_name = name[:-3] + "Rsp"
    if not _is_joined(state):
        return (rsp_name, {"retcode": WH_NOT_IN_ARMADA}), False
    armada = state["armada"]
    changed = False

    # ---------------- 保税仓库 (WareHouse) ----------------
    if name in ("GetWareHouseDataReq", "PostWareHouseDemandReq", "CancelWareHouseDemandReq",
                "DonateWareHouseItemReq", "GetWareHouseItemReq"):
        changed = _sync_warehouse(account, state, now=now)
        wh = state["warehouse"]
        wh["owner_uid"] = int(account.get("uid", 0) or 0)

        if name == "GetWareHouseDataReq":
            return _warehouse_packet(state), changed

        if name == "PostWareHouseDemandReq":
            did = _u32(values.get("demand_id"))
            if int(wh.get("status", WH_STATUS_NORMAL)) != WH_STATUS_NORMAL:
                return ("PostWareHouseDemandRsp", {"retcode": WH_STATUS_ERROR, "demand_id": 0}), changed
            row = _warehouse_rows().get(did or 0)
            if row is None:
                return ("PostWareHouseDemandRsp", {"retcode": WH_FAIL, "demand_id": 0}), changed
            lv = int(account.get("main", {}).get("level", 1) or 1)
            if lv < int(row.get("RequireLevel", 0) or 0):
                return ("PostWareHouseDemandRsp", {"retcode": POST_LEVEL_LACK, "demand_id": did}), changed
            cost_sc = int(row.get("CostSC", 0) or 0)
            cost_item = int(row.get("CostItem", 0) or 0)
            cost_num = int(row.get("CostItemNum", 0) or 0)
            main = account.setdefault("main", {})
            if int(main.get("scoin", 0) or 0) < cost_sc:
                return ("PostWareHouseDemandRsp", {"retcode": POST_SCOIN_LACK, "demand_id": did}), changed
            if cost_item and cost_num > 0 and _get_mat_num(account, cost_item) < cost_num:
                return ("PostWareHouseDemandRsp", {"retcode": POST_ITEM_LACK, "demand_id": did}), changed
            main["scoin"] = int(main.get("scoin", 0) or 0) - cost_sc
            if cost_item and cost_num > 0:
                _consume_mat(account, cost_item, cost_num)
            wh["status"] = WH_STATUS_DEMANDING
            wh["my_demand_id"] = did
            wh["donate_uid"] = 0
            wh["auto_fill_at"] = now + SIM_DONATE_FILL_SECONDS
            return ("PostWareHouseDemandRsp", {"retcode": WH_SUCC, "demand_id": did}), True

        if name == "CancelWareHouseDemandReq":
            if int(wh.get("status", WH_STATUS_NORMAL)) != WH_STATUS_DEMANDING:
                return ("CancelWareHouseDemandRsp", {"retcode": WH_STATUS_ERROR, "demand_id": 0}), changed
            did = int(wh.get("my_demand_id", 0) or 0)
            row = _warehouse_rows().get(did)
            if row is not None:
                cost_sc = int(row.get("CostSC", 0) or 0)
                cost_item = int(row.get("CostItem", 0) or 0)
                cost_num = int(row.get("CostItemNum", 0) or 0)
                main = account.setdefault("main", {})
                main["scoin"] = min(int(main.get("scoin", 0) or 0) + cost_sc, MAX_SCOIN)
                if cost_item and cost_num > 0:
                    _add_mat(account, cost_item, cost_num)
            wh["status"] = WH_STATUS_NORMAL
            wh["my_demand_id"] = 0
            wh["donate_uid"] = 0
            wh["auto_fill_at"] = 0
            return ("CancelWareHouseDemandRsp", {"retcode": WH_SUCC, "demand_id": did}), True

        if name == "DonateWareHouseItemReq":
            target_uid = _u32(values.get("target_uid"))
            did = _u32(values.get("demand_id"))
            if int(wh.get("day_donate_times", 0) or 0) >= MAX_DAILY_DONATE_TIMES:
                return ("DonateWareHouseItemRsp", {"retcode": DONATE_TIMES_LACK}), changed
            demands = wh.get("demand_list", [])
            hit = next((d for d in demands if d.get("uid") == target_uid and d.get("id") == did), None)
            if hit is None:
                return ("DonateWareHouseItemRsp", {"retcode": DONATE_TARGET_NOT_IN_ARMADA}), changed
            row = _warehouse_rows().get(did or 0)
            if row is None:
                return ("DonateWareHouseItemRsp", {"retcode": DONATE_FAIL}), changed
            item_id = int(row.get("ItemID", 0) or 0)
            item_num = int(row.get("ItemNum", 0) or 0)
            if not _consume_mat(account, item_id, item_num):
                return ("DonateWareHouseItemRsp", {"retcode": DONATE_ITEM_LACK}), changed
            reward_proto, fund_gain = _reward_row_to_proto(int(row.get("Reward", 0) or 0))
            _apply_reward(account, armada, reward_proto, fund_gain)
            wh["demand_list"] = [d for d in demands if not (d.get("uid") == target_uid and d.get("id") == did)]
            wh["day_donate_times"] = int(wh.get("day_donate_times", 0) or 0) + 1
            return ("DonateWareHouseItemRsp", {
                "retcode": DONATE_SUCC,
                "item": {"type": 3, "id_or_unique_id": item_id, "num": item_num},
                "demand_id": did,
                "reward_list": [reward_proto],
            }), True

        if name == "GetWareHouseItemReq":
            if int(wh.get("status", WH_STATUS_NORMAL)) != WH_STATUS_FINISH:
                return ("GetWareHouseItemRsp", {"retcode": WH_STATUS_ERROR, "demand_id": 0, "status": int(wh.get("status", WH_STATUS_NORMAL)), "cd_finish_time": int(wh.get("cd_finish_time", 0) or 0)}), changed
            did = int(wh.get("my_demand_id", 0) or 0)
            row = _warehouse_rows().get(did)
            if row is not None:
                _add_mat(account, int(row.get("ItemID", 0) or 0), int(row.get("ItemNum", 0) or 0))
            cd_sec = int(row.get("CD", 3600) or 3600) if row is not None else 3600
            wh["status"] = WH_STATUS_CD
            wh["cd_finish_time"] = now + cd_sec
            return ("GetWareHouseItemRsp", {
                "retcode": WH_SUCC,
                "demand_id": did,
                "status": WH_STATUS_CD,
                "cd_finish_time": wh["cd_finish_time"],
            }), True

    # ---------------- 委托回收 (Consigned Orders) ----------------
    changed = _sync_consigned(account, state, now=now)
    cs = state["consigned"]

    if name == "GetConsignedOrderDataReq":
        return _consigned_packet(state), changed

    if name == "GetNewConsignedOrderDataReq":
        return ("GetNewConsignedOrderDataRsp", {
            "retcode": CONSIGN_SUCC,
            "progress": max(1, int(cs.get("progress", 1) or 1)),
            "order_list": deepcopy(cs.get("order_list", [])),
            "cd_finish_time": int(cs.get("cd_finish_time", 0)),
            "finish_order_times": int(cs.get("finish_order_times", 0)),
            "total_order_times": int(cs.get("total_order_times", MAX_DAILY_ORDER_TIMES)),
        }), changed

    if name == "ChooseConsignedOrderReq":
        idx = values.get("index")
        orders = cs.get("order_list", [])
        if type(idx) is not int or not (0 <= idx < len(orders)):
            return ("ChooseConsignedOrderRsp", {"retcode": CHOOSE_INDEX_ERROR}), changed
        if int(cs.get("finish_order_times", 0)) >= int(cs.get("total_order_times", MAX_DAILY_ORDER_TIMES)):
            return ("ChooseConsignedOrderRsp", {"retcode": CHOOSE_TIMES_LIMIT}), changed
        return ("ChooseConsignedOrderRsp", {"retcode": CONSIGN_SUCC, "choosen_order": deepcopy(orders[idx])}), changed

    if name == "FinishConsignedOrderReq":
        if int(cs.get("finish_order_times", 0)) >= int(cs.get("total_order_times", MAX_DAILY_ORDER_TIMES)):
            return ("FinishConsignedOrderRsp", {"retcode": FINISH_TIMES_LACK}), changed
        cid = _u32(values.get("consign_id"))
        uid_slot = values.get("unique_id")
        orders = cs.get("order_list", [])
        hit_idx = next(
            (i for i, o in enumerate(orders) if o.get("id") == cid and (not uid_slot or o.get("unique_id") == uid_slot)),
            None,
        )
        if hit_idx is None:
            return ("FinishConsignedOrderRsp", {"retcode": FINISH_ORDER_FINISHED}), changed
        order = orders[hit_idx]
        item_map = {int(r["orderId"]): r for r in _order_items()}
        row = item_map.get(int(order["id"]))
        if row is None:
            return ("FinishConsignedOrderRsp", {"retcode": CONSIGN_FAIL}), changed
        req_item = int(row["itemId"])
        req_num = int(row["itemNum"])
        if not _consume_mat(account, req_item, req_num):
            return ("FinishConsignedOrderRsp", {"retcode": FINISH_ITEM_LACK}), changed

        reward_proto, fund_gain = _reward_row_to_proto(int(order["reward_id"]))
        _apply_reward(account, armada, reward_proto, fund_gain)
        credit = int(order.get("order_credit", 1) or 1)
        cs["my_credit"] = int(cs.get("my_credit", 0)) + credit
        cs["progress"] = max(1, int(cs.get("progress", 1) or 1)) + credit
        cs["finish_order_times"] = int(cs.get("finish_order_times", 0)) + 1
        cs["armada_finish_times"] = int(cs.get("armada_finish_times", 0)) + 1
        try:
            import server19_social_missions as social_missions
            social_missions.note_event(account, "consign_finish")
        except Exception:
            pass

        # Add Armada popularity alongside fund.
        brief = armada["brief"]
        brief["popl"] = min(int(brief.get("popl", 0) or 0) + credit * 10, int(brief.get("popl_cap", 2000) or 2000))
        my_uid = int(account.get("uid", 0) or 0)
        for m in armada.get("member_list", []):
            if m.get("uid") == my_uid:
                m["week_popl"] = int(m.get("week_popl", 0) or 0) + credit * 10
                m["total_popl"] = int(m.get("total_popl", 0) or 0) + credit * 10
                break

        # Replace completed slot with a fresh order.
        pool = _order_items()
        existing_ids = {o["id"] for o in orders}
        candidates = [r for r in pool if int(r["orderId"]) not in existing_ids] or pool
        new_uid = int(cs.get("next_unique_id", 10))
        cs["next_unique_id"] = new_uid + 1
        rng = random.Random(f"b19-cs-refill-{now}-{new_uid}")
        if candidates:
            orders[hit_idx] = _make_order(f"b19-cs-new-{now}-{new_uid}", new_uid, int(account.get("main", {}).get("level", 1)), rng.choice(candidates))

        return ("FinishConsignedOrderRsp", {
            "retcode": CONSIGN_SUCC,
            "reward_list": [reward_proto],
            "drop_item_list": [],
            "item": {"type": 3, "id_or_unique_id": req_item, "num": req_num},
            "consign_id": int(order["id"]),
            "reliable_id": int(values.get("reliable_id", 0) or 0),
            "progress": int(cs["progress"]),
            "finish_order_times": int(cs["finish_order_times"]),
        }), True

    if name == "ResetConsignedOrderReq":
        if now < int(cs.get("cd_finish_time", 0) or 0):
            return ("ResetConsignedOrderRsp", {"retcode": RESET_IN_CD_TIME}), changed
        pool = _order_items()
        rng = random.Random(f"b19-cs-reset-{account.get('uid', 0)}-{now}")
        orders = []
        for idx, row in enumerate(rng.sample(pool, k=min(len(pool), ORDER_SLOT_COUNT)) if pool else []):
            uid = int(cs.get("next_unique_id", 10))
            cs["next_unique_id"] = uid + 1
            orders.append(_make_order(f"b19-cs-rst-{now}-{idx}-{uid}", uid, int(account.get("main", {}).get("level", 1)), row))
        cs["order_list"] = orders
        cs["cd_finish_time"] = now + RESET_COOLDOWN_SECONDS
        return ("ResetConsignedOrderRsp", {"retcode": CONSIGN_SUCC}), True

    if name == "GetConsignedRewardReq":
        req_proto, _ = _reward_row_to_proto(_daily_required_reward_id())
        opt_protos = [_reward_row_to_proto(rid)[0] for rid in _optional_reward_ids()]
        my_credit = int(cs.get("my_credit", 0))
        sim_credits = len(_sim_member_uids(account, armada)) * 6
        return ("GetConsignedRewardRsp", {
            "retcode": CONSIGN_SUCC,
            "required_reward_list": [req_proto],
            "optional_reward_list": opt_protos,
            "my_credit": my_credit,
            "total_credit": my_credit + sim_credits,
            "my_optional_reward_list": list(cs.get("my_optional_reward_list", [0])),
        }), changed

    if name == "ChooseConsignedRewardReq":
        choices = values.get("optional_reward_list", [])
        max_len = len(_optional_reward_ids())
        if not isinstance(choices, list) or not all(type(i) is int and 0 <= i < max_len for i in choices):
            return ("ChooseConsignedRewardRsp", {"retcode": CHOOSE_REWARD_ITEM_NOT_EXIST}), changed
        cs["my_optional_reward_list"] = list(dict.fromkeys(choices))
        return ("ChooseConsignedRewardRsp", {
            "retcode": CONSIGN_SUCC,
            "optional_reward_list": list(cs["my_optional_reward_list"]),
        }), True

    if name == "TakeConsignedRewardReq":
        if cs.get("is_reward_taken"):
            return ("TakeConsignedRewardRsp", {"retcode": TAKE_REWARD_TAKEN, "reliable_id": int(values.get("reliable_id", 0) or 0)}), changed
        req_proto, req_fund = _reward_row_to_proto(_daily_required_reward_id())
        _apply_reward(account, armada, req_proto, req_fund)
        granted = [req_proto]
        opt_ids = _optional_reward_ids()
        for idx in cs.get("my_optional_reward_list", [0]):
            if 0 <= idx < len(opt_ids):
                op, ofund = _reward_row_to_proto(opt_ids[idx])
                _apply_reward(account, armada, op, ofund)
                granted.append(op)
        cs["is_reward_taken"] = True
        return ("TakeConsignedRewardRsp", {
            "retcode": CONSIGN_SUCC,
            "reward_list": granted,
            "reliable_id": int(values.get("reliable_id", 0) or 0),
        }), True

    if name == "GetConsignedRewardLogReq":
        logs = []
        my_uid = int(account.get("uid", 0) or 0)
        req_proto, _ = _reward_row_to_proto(_daily_required_reward_id())
        if cs.get("is_reward_taken") or int(cs.get("my_credit", 0)) > 0:
            logs.append({"uid": my_uid, "reward_list": [req_proto], "credit": int(cs.get("my_credit", 0))})
        for idx, buid in enumerate(_sim_member_uids(account, armada)[:3]):
            logs.append({"uid": buid, "reward_list": [req_proto], "credit": 4 + idx * 2})
        return ("GetConsignedRewardLogRsp", {"retcode": CONSIGN_SUCC, "reward_log_list": logs}), changed

    return (rsp_name, {"retcode": CONSIGN_FAIL}), changed
