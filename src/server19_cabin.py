"""Cabin and Island base operations, building level-up, extension, and persistence."""
from copy import deepcopy
import secrets
import json
from pathlib import Path
import time

import server19_business_clock as clock
import server19_stage as stage

HANDLED_REQUESTS = frozenset((
    "GetIslandReq",
    "GetIslandVentureReq",
    "RefreshIslandVentureReq",
    "SpeedUpIslandVentureReq",
    "LevelUpCabinReq",
    "FinishCabinLevelUpReq",
    "SpeedUpIslandCabinReq",
    "ExtendCabinReq",
    "AddCabinTechReq",
    "ResetCabinTechReq",
    "IslandCollectReq",
    "GetCollectCabinReq",
    "DispatchIslandVentureReq",
    "CancelDispatchIslandVentureReq",
    "GetIslandVentureRewardReq",
    "GetIslandVisitRecordReq",
    "GetFriendIslandReq",
    "LikeFriendIslandReq",
    "HelpFriendIslandReq",
    "GetIslandEventReq",
    "FinishIslandEventReq",
    "GetRefreshIslandVentureInfoReq",
    "GetGuideRewardReq",
))

DEFAULT_INITIAL_CABINS = [
    {
        "type": cabin_type,
        "level": 1,
        "extend_grade": 1,
        "level_up_end_time": 0,
        "tech_list": [],
    }
    for cabin_type in range(1, 10)
]


def _ensure_cabin_list(account):
    player_level = account.get("main", {}).get("level", 39)
    if "cabin_list" not in account or not account["cabin_list"]:
        account["cabin_list"] = deepcopy(DEFAULT_INITIAL_CABINS)

    existing_types = {c["type"] for c in account["cabin_list"]}
    for ctype in range(1, 10):
        if ctype not in existing_types:
            account["cabin_list"].append({
                "type": ctype,
                "level": 1,
                "extend_grade": 1,
                "level_up_end_time": 0,
                "tech_list": [],
            })

    levels = _load_cabin_level_data()
    for cabin in account["cabin_list"]:
        ctype = cabin.get("type")
        if cabin.get("level", 0) < 1:
            row = next((r for r in levels if r.get("cabinType") == ctype and r.get("level") == 1), None)
            need_lvl = row.get("playerLevelNeed", 1) if row else 1
            if player_level >= need_lvl:
                cabin["level"] = 1

    return account["cabin_list"]


def _load_cabin_level_data():
    try:
        path = stage.TABLE_DIRECTORY / "cabinleveldata"
        if not path.exists():
            path = Path(__file__).resolve().parent / ".local-baseline/server19-dev/sony-arm-supply/v1/bh3-server19-metadata/_exceloutputasset/cabinleveldata"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return []


def _get_guide_reward(guide_id):
    try:
        tutorials = stage._table("tutorialdata")
        guide_row = next((r for r in tutorials if r.get("id") == guide_id), None)
        if not guide_row:
            return 0, 0, []
        reward_id = guide_row.get("Reward", 0)
        if not reward_id:
            return 0, 0, []
        rewards = stage._table("rewarddata")
        reward_row = next((r for r in rewards if r.get("RewardID") == reward_id), None)
        if not reward_row:
            return 0, 0, []
        scoin = reward_row.get("RewardSCoin", 0)
        hcoin = reward_row.get("RewardHCoin", 0)
        items = []
        for i in range(1, 6):
            item_id = reward_row.get(f"RewardItem{i}ID", 0)
            item_num = reward_row.get(f"RewardItem{i}Num", 0)
            item_level = reward_row.get(f"RewardItem{i}Level", 0) or 1
            if item_id and item_num:
                items.append({"id": item_id, "level": item_level, "num": item_num})
        return scoin, hcoin, items
    except Exception:
        return 0, 0, []


MUTATION_REQUESTS = frozenset((
    "LevelUpCabinReq",
    "FinishCabinLevelUpReq",
    "SpeedUpIslandCabinReq",
    "ExtendCabinReq",
    "AddCabinTechReq",
    "ResetCabinTechReq",
    "IslandCollectReq",
    "DispatchIslandVentureReq",
    "RefreshIslandVentureReq",
    "SpeedUpIslandVentureReq",
    "CancelDispatchIslandVentureReq",
    "GetIslandVentureRewardReq",
    "GetGuideRewardReq",
    "LikeFriendIslandReq",
    "HelpFriendIslandReq",
))

# Native 1.9 proto.IslandVisitRecordType values (verified from client19 global-metadata.dat).
ISLAND_RECORD_HELP_FRIEND = 1
ISLAND_RECORD_BE_HELPED = 2
ISLAND_RECORD_LIKE = 3
ISLAND_RECORD_BE_LIKED = 4

# Native 1.9 proto.GetFriendIslandRsp / LikeFriendIslandRsp / HelpFriendIslandRsp retcodes.
FRIEND_ISLAND_SUCC = 0
FRIEND_ISLAND_FAIL = 1
FRIEND_ISLAND_NOT_FRIEND = 2
LIKE_NUM_LIMIT = 3
HELP_NUM_LIMIT = 2
HELP_SCOIN_LACK = 3
HELP_HCOIN_LACK = 4
HELP_STAMINA_LACK = 5
HELP_MATERIAL_LACK = 6

DAILY_HELP_NUM = 5
MAX_VISIT_RECORDS = 30
SCOIN_LIMIT = 100000000
FRIENDS_POINT_LIMIT = 100000

# Verified fallback rows from B19 client-resources.zip islandvisiteventdata (1.4).
_FALLBACK_VISIT_EVENTS = (
    {"visitEventID": 10000, "cabinType": 0, "weight": 64, "costScoin": 0, "costStamina": 0, "costHcoin": 0, "costMaterial": ["0"], "reward": 0},
    {"visitEventID": 10010, "cabinType": 1, "weight": 20, "costScoin": 0, "costStamina": 0, "costHcoin": 0, "costMaterial": ["4001:1"], "reward": 310001},
    {"visitEventID": 10030, "cabinType": 3, "weight": 20, "costScoin": 0, "costStamina": 0, "costHcoin": 0, "costMaterial": ["4002:1"], "reward": 310001},
    {"visitEventID": 10040, "cabinType": 4, "weight": 20, "costScoin": 0, "costStamina": 0, "costHcoin": 0, "costMaterial": ["4003:1"], "reward": 310001},
    {"visitEventID": 10050, "cabinType": 5, "weight": 20, "costScoin": 0, "costStamina": 0, "costHcoin": 0, "costMaterial": ["4004:1"], "reward": 310001},
    {"visitEventID": 20010, "cabinType": 2, "weight": 15, "costScoin": 0, "costStamina": 2, "costHcoin": 0, "costMaterial": ["0"], "reward": 310002},
)


def _visit_events_table():
    try:
        rows = stage._table("islandvisiteventdata")
        if rows:
            return rows
    except Exception:
        pass
    return list(_FALLBACK_VISIT_EVENTS)


def _reward_row(reward_id):
    if not reward_id:
        return {"scoin": 0, "hcoin": 0, "friends_point": 0}
    try:
        rows = stage._table("rewarddata", field="RewardID", identities=(int(reward_id),))
        if len(rows) == 1:
            r = rows[0]
            return {
                "scoin": int(r.get("RewardSCoin", 0) or 0),
                "hcoin": int(r.get("RewardHCoin", 0) or 0),
                "friends_point": int(r.get("RewardFriendPoint", 0) or 0),
            }
    except Exception:
        pass
    if int(reward_id) == 310001:
        return {"scoin": 0, "hcoin": 0, "friends_point": 20}
    if int(reward_id) == 310002:
        return {"scoin": 2000, "hcoin": 0, "friends_point": 20}
    return {"scoin": 0, "hcoin": 0, "friends_point": 0}


def _grant_social_reward(account, reward_id):
    """Apply visit/help currency rewards clamped to native 1.9 caps."""
    raw = _reward_row(reward_id)
    main = account.setdefault("main", {})
    add_scoin = min(raw["scoin"], max(0, SCOIN_LIMIT - int(main.get("scoin", 0) or 0)))
    add_fp = min(raw["friends_point"], max(0, FRIENDS_POINT_LIMIT - int(main.get("friends_point", 0) or 0)))
    if add_scoin:
        main["scoin"] = int(main.get("scoin", 0) or 0) + add_scoin
    if add_fp:
        main["friends_point"] = int(main.get("friends_point", 0) or 0) + add_fp
    if raw["hcoin"]:
        main["hcoin"] = int(main.get("hcoin", 0) or 0) + raw["hcoin"]
    return {
        "exp": 0,
        "scoin": add_scoin,
        "hcoin": raw["hcoin"],
        "stamina": 0,
        "skill_point": 0,
        "friends_point": add_fp,
        "duty_point": 0,
        "item_list": [],
    }


def _safe_u32(value):
    if type(value) is not int or not 0 < value <= 0xFFFFFFFF:
        return None
    return value


def _ensure_daily_help_num(account, *, now=None):
    """Track daily USED help count (0..DAILY_HELP_NUM).

    Native 1.9 client computes remaining permits as:
        GetConfigRsp.island_visit_max_help_num - help_num
    """
    day = clock.day_key(now)
    if account.get("island_help_day") != day:
        account["island_help_day"] = day
        account["island_help_used"] = 0
        account["island_likes_today"] = []
        account["island_helps_today"] = []
        return True
    if "island_help_used" not in account:
        # Migrate legacy remaining-count key if present.
        legacy_left = account.pop("island_help_num", None)
        if isinstance(legacy_left, int) and 0 <= legacy_left <= DAILY_HELP_NUM:
            account["island_help_used"] = max(0, DAILY_HELP_NUM - legacy_left)
        else:
            account["island_help_used"] = 0
        return True
    return False


def _load_cabin_extend_data():
    try:
        rows = stage._table("cabinextendgradedata")
        if rows:
            return rows
    except Exception:
        pass
    return []


def _friend_cabin_list(friend_level):
    """Derive 1..9 cabin levels and valid extend_grade matching cabinLevelMax."""
    levels_table = _load_cabin_level_data()
    needs = {}
    for row in levels_table:
        if row.get("level") == 1 and isinstance(row.get("cabinType"), int):
            needs[row["cabinType"]] = int(row.get("playerLevelNeed", 1) or 1)
    if not needs:
        needs = {1: 23, 2: 33, 3: 23, 4: 23, 5: 23, 6: 36, 7: 39, 8: 39, 9: 39}
    ext_by_type = {}
    for row in _load_cabin_extend_data():
        ct = row.get("cabinType")
        if isinstance(ct, int):
            ext_by_type.setdefault(ct, []).append((int(row.get("extendGrade", 1)), int(row.get("cabinLevelMax", 99))))
    cabins = []
    for ctype in range(1, 10):
        need = needs.get(ctype, 23)
        if friend_level < need and ctype not in (1, 3, 4, 5):
            continue
        lv = 1 + max(0, (int(friend_level) - need) // 3)
        cap = 45 if ctype == 1 else (48 if ctype in (3, 4) else (34 if ctype == 5 else 25))
        lv = max(1, min(cap, lv))
        ext_rows = sorted(ext_by_type.get(ctype, ()))
        if ext_rows:
            extend_grade = next((g for g, max_lv in ext_rows if lv <= max_lv), ext_rows[-1][0])
            max_allowed = next((max_lv for g, max_lv in ext_rows if g == extend_grade), cap)
            lv = min(lv, max_allowed)
        else:
            # Conservative fallback matching 1.9 tiers when table is absent.
            extend_grade = 1 if lv <= 8 else (2 if lv <= 12 else (3 if lv <= 18 else 4))
        cabins.append({
            "type": ctype,
            "level": lv,
            "extend_grade": extend_grade,
        })
    return cabins


def _pick_friend_visit_event(player_uid, target_uid, day, cabins):
    import hashlib, random
    cabin_types = {c["type"] for c in cabins}
    candidates = [
        r for r in _visit_events_table()
        if int(r.get("weight", 0) or 0) > 0 and (
            int(r.get("cabinType", 0) or 0) == 0 or int(r.get("cabinType", 0) or 0) in cabin_types
        )
    ]
    if not candidates:
        return None
    total = sum(int(r["weight"]) for r in candidates)
    digest = hashlib.sha256(f"{player_uid}:{target_uid}:{day}:island-visit".encode("utf-8")).hexdigest()
    roll = random.Random(int(digest[:16], 16)).randrange(total)
    for row in candidates:
        roll -= int(row["weight"])
        if roll < 0:
            return row
    return candidates[0]


def _append_visit_record(account, *, record_type, visit_uid, visit_event_id=0, reward=None, visit_time=None, dedupe_key=None):
    records = account.setdefault("island_visit_records", [])
    if not isinstance(records, list):
        records = []
        account["island_visit_records"] = records
    if dedupe_key is not None:
        if any(r.get("_key") == dedupe_key for r in records if isinstance(r, dict)):
            return False
    entry = {
        "record_type": int(record_type),
        "visit_time": int(time.time() if visit_time is None else visit_time),
        "visit_uid": int(visit_uid),
        "visit_event_id": int(visit_event_id),
        "reward_list": [reward] if reward else [],
    }
    if dedupe_key is not None:
        entry["_key"] = dedupe_key
    records.append(entry)
    if len(records) > MAX_VISIT_RECORDS:
        del records[:-MAX_VISIT_RECORDS]
    return True


def _public_visit_records(account):
    rows = []
    for entry in reversed(account.get("island_visit_records", [])):
        if not isinstance(entry, dict):
            continue
        rows.append({
            "record_type": int(entry.get("record_type", 0)),
            "visit_time": int(entry.get("visit_time", 0)),
            "visit_uid": int(entry.get("visit_uid", 0)),
            "visit_event_id": int(entry.get("visit_event_id", 0)),
            "reward_list": deepcopy(entry.get("reward_list", [])),
        })
    return rows


def _sync_visit_records(account, *, now=None):
    """Deterministically simulate 1..3 daily incoming visits from current friends."""
    import hashlib, random
    import server19_friends as friends_mod
    now = int(time.time() if now is None else now)
    day = clock.day_key(now)
    changed = _ensure_daily_help_num(account, now=now)
    if account.get("island_incoming_visit_day") == day:
        return changed
    f_uids = friends_mod.friend_uids(account)
    if not f_uids:
        account["island_incoming_visit_day"] = day
        return True
    player_uid = int(account.get("uid", 0) or 0)
    digest = hashlib.sha256(f"{player_uid}:{day}:incoming-island".encode("utf-8")).hexdigest()
    rng = random.Random(int(digest[:16], 16))
    visitors = rng.sample(sorted(f_uids), min(len(f_uids), rng.randint(1, 3)))
    active_events = [r for r in _visit_events_table() if int(r.get("visitEventID", 0) or 0) > 10000]
    day_start, _ = clock.day_bounds(now)
    for idx, vuid in enumerate(visitors):
        visit_time = min(now, day_start + 300 + idx * 900 + rng.randint(0, 600))
        if rng.random() < 0.5 or not active_events:
            key = f"{day}:like:{vuid}"
            if _append_visit_record(
                account,
                record_type=ISLAND_RECORD_BE_LIKED,
                visit_uid=vuid,
                visit_event_id=0,
                reward=None,
                visit_time=visit_time,
                dedupe_key=key,
            ):
                account["island_like_num"] = int(account.get("island_like_num", 0) or 0) + 1
                card = account.setdefault("player_card", {})
                if isinstance(card, dict):
                    card["island_like_num"] = int(account["island_like_num"])
                changed = True
        else:
            ev = rng.choice(active_events)
            eid = int(ev["visitEventID"])
            key = f"{day}:help:{vuid}:{eid}"
            reward_id = int(ev.get("reward", 0) or 0)
            if not any(r.get("_key") == key for r in account.get("island_visit_records", []) if isinstance(r, dict)):
                reward = _grant_social_reward(account, reward_id)
                _append_visit_record(
                    account,
                    record_type=ISLAND_RECORD_BE_HELPED,
                    visit_uid=vuid,
                    visit_event_id=eid,
                    reward=reward,
                    visit_time=visit_time,
                    dedupe_key=key,
                )
                changed = True
    account["island_incoming_visit_day"] = day
    return True


def _parse_material_costs(cost_list):
    parsed = []
    for raw in cost_list or ():
        text = str(raw).strip()
        if not text or text == "0":
            continue
        if ":" in text:
            item_s, num_s = text.split(":", 1)
            item_id, num = int(item_s), int(num_s)
            if item_id > 0 and num > 0:
                parsed.append((item_id, num))
    return parsed


def _get_speed_up_price(remain_seconds):
    if remain_seconds <= 0:
        return 0
    if remain_seconds <= 60:
        return 1
    if remain_seconds <= 3600:
        return 12
    if remain_seconds <= 86400:
        return 162
    if remain_seconds <= 604800:
        return 497
    return 1740


def _calc_collect_scoin(collect_data, collect_level=1, now=None):
    now = now or int(time.time())
    last_time = collect_data.get("last_collect_time", now)
    elapsed = max(0, now - last_time)

    # 18,000 scoin per hour base (5 scoin/sec) for offline single-player comfort
    rate = 5.0 * (1.0 + 0.1 * max(0, collect_level - 1))
    max_storage = 5000 + max(0, collect_level - 1) * 1000
    min_interval = 30

    if elapsed < min_interval:
        scoin = 0
        next_add = last_time + min_interval
    else:
        scoin = min(max_storage, int(elapsed * rate))
        next_add = now + min_interval

    return scoin, next_add


def _get_collect_data(account):
    now = int(time.time())
    data = account.setdefault("collect_cabin", {})
    if "last_collect_time" not in data:
        data["last_collect_time"] = now - 3600
        data["scoin"] = 5000
        data["next_add_time"] = now + 30
    return data


def _venture_level(account):
    cabin = next((c for c in account.get("cabin_list", []) if c["type"] == 5), None)
    unlock = next(r for r in stage._table("cabinleveldata")
                  if r["cabinType"] == 5 and r["level"] == 1)
    if not cabin or not cabin.get("level") or account["main"]["level"] < unlock["playerLevelNeed"]:
        return None
    return next((r for r in stage._table("venturecabinbasedata")
                 if r["level"] == cabin["level"]), None)


def _venture_refresh_count(account):
    if account.get("venture_refresh_day") != clock.game_date().isoformat():
        return 0
    return account.get("venture_refresh_times", 0)


def _venture_refresh_price(level, count):
    prices = stage._table("cabinventurerefreshdata", field="level", identities=(count + 1,))
    return prices[0][f'Type{level["refreshType"]}'][0] if prices else None


def _venture_tech_bonuses(account):
    """Return (max_offer_bonus, max_in_progress_bonus, extra_unlocks) from Cabin 5 tech_list."""
    cabin = next((c for c in account.get("cabin_list", []) if c.get("type") == 5), None)
    if not cabin:
        return 0, 0, set()
    cabin_level = cabin.get("level", 0)
    by_pos = {
        (row.get("X"), row.get("Y")): row
        for row in stage._table("cabintechtreedata")
        if row.get("Cabin") == 5
    }
    max_offer_bonus = 0
    max_in_progress_bonus = 0
    extra_unlocks = set()
    for tech in cabin.get("tech_list", []):
        node = by_pos.get((tech.get("pos_x"), tech.get("pos_y")))
        if not node or cabin_level < node.get("UnlockLevel", 0):
            continue
        ability = node.get("AbilityType")
        if ability == 2:
            max_offer_bonus += node.get("Argument1", 0)
        elif ability == 3:
            max_in_progress_bonus += node.get("Argument1", 0)
        elif ability == 4:
            extra_unlocks.add((node.get("Argument1", 0), node.get("Argument2", 0)))
    return max_offer_bonus, max_in_progress_bonus, extra_unlocks


def _venture_pool(level, extra_unlocks):
    unlocked = {(r["level"], r["difficulty"]) for r in level["UnlockVentureList"]} | extra_unlocks
    return sorted(r["ID"] for r in stage._table("cabindispatchventuredata")
                  if (r["level"], r["difficulty"]) in unlocked)


def _ensure_venture_offers(account, *, force_refresh=False):
    level = _venture_level(account)
    if level is None:
        return []
    max_offer_bonus, _, extra_unlocks = _venture_tech_bonuses(account)
    max_offers = level["maxVentureNumBase"] + max_offer_bonus
    pool = _venture_pool(level, extra_unlocks)
    pool_set = set(pool)
    today = clock.game_date().isoformat()
    existing_active = {r["id"]: r for r in account.get("venture_list", []) if r.get("end_time")}
    rng = secrets.SystemRandom()

    if account.get("venture_offer_day") != today:
        account["venture_offer_day"] = today
        account["venture_completed_ids"] = []
        account["venture_offer_ids"] = []
        force_refresh = True

    if force_refresh:
        prev_offers = set(account.get("venture_offer_ids", []))
        account["venture_completed_ids"] = []
        slots = max(0, max_offers - len(existing_active))
        fresh = [vid for vid in pool if vid not in existing_active and vid not in prev_offers]
        rng.shuffle(fresh)
        chosen = fresh[:slots]
        if len(chosen) < slots:
            fallback = [vid for vid in pool if vid not in existing_active and vid not in chosen]
            rng.shuffle(fallback)
            chosen.extend(fallback[:slots - len(chosen)])
        account["venture_offer_ids"] = chosen
    else:
        completed = set(account.get("venture_completed_ids", []))
        current_offers = [
            vid for vid in account.get("venture_offer_ids", [])
            if vid in pool_set and vid not in existing_active and vid not in completed
        ]
        target_unclaimed = max(0, max_offers - len(existing_active) - len(completed))
        if len(current_offers) < target_unclaimed:
            candidates = [
                vid for vid in pool
                if vid not in existing_active and vid not in completed and vid not in current_offers
            ]
            rng.shuffle(candidates)
            current_offers.extend(candidates[:target_unclaimed - len(current_offers)])
        account["venture_offer_ids"] = current_offers[:max(0, max_offers - len(existing_active))]

    rows = [dict(row) for row in existing_active.values()]
    rows.extend({"id": vid, "end_time": 0} for vid in account["venture_offer_ids"])
    return rows


def _venture_offers(account):
    """Send table identities. The native client owns display and status."""
    return _ensure_venture_offers(account)


def _venture_snapshot(account):
    return "GetIslandVentureRsp", {
        "retcode": 0, "venture_list": _venture_offers(account),
        "is_all": True, "refresh_times": _venture_refresh_count(account),
    }


def _sync_cabin4_skill_limit(before_account, current_account):
    import server19_avatar_skills as skills
    prev_bonus = skills.cabin4_skill_point_bonus(before_account)
    new_bonus = skills.cabin4_skill_point_bonus(current_account)
    main = current_account["main"]
    custom_base = max(
        skills.BASE_SKILL_POINT_LIMIT,
        main.get("skill_point_limit", skills.BASE_SKILL_POINT_LIMIT) - prev_bonus,
    )
    main["skill_point_limit"] = custom_base + new_bonus
    skills.synchronize_skill_point(current_account)


def notification_snapshot(account, command=None):
    cabins = _ensure_cabin_list(account)
    if command == "LikeFriendIslandReq":
        return [
            ("GetIslandRsp", {
                "retcode": 0,
                "cabin_list": deepcopy(cabins),
                "help_num": int(account.get("island_help_used", 0) or 0),
            }),
            ("GetMainDataRsp", {"retcode": 0, **deepcopy(account["main"])}),
        ]
    materials = [deepcopy(m) for m in account.get("material_list", []) if m.get("num", 0) > 0]
    snapshots = [
        ("GetIslandRsp", {
            "retcode": 0,
            "cabin_list": deepcopy(cabins),
            "help_num": int(account.get("island_help_used", 0) or 0),
        }),
        ("GetMainDataRsp", {"retcode": 0, **deepcopy(account["main"])}),
        ("GetEquipmentDataRsp", {
            "retcode": 0,
            "weapon_list": deepcopy(account.get("weapon_list", [])),
            "stigmata_list": deepcopy(account.get("stigmata_list", [])),
            "material_list": materials,
        }),
    ]
    if command in ("DispatchIslandVentureReq", "CancelDispatchIslandVentureReq",
                   "RefreshIslandVentureReq", "SpeedUpIslandVentureReq", "GetIslandVentureRewardReq"):
        snapshots.append(_venture_snapshot(account))
    if command == "IslandCollectReq" or "collect_cabin" in account:
        collect_cabin = next((c for c in cabins if c.get("type") == 3), None)
        collect_level = collect_cabin.get("level", 1) if collect_cabin else 1
        collect_data = account.get("collect_cabin", {})
        scoin, next_add = _calc_collect_scoin(collect_data, collect_level)
        snapshots.append(("GetCollectCabinRsp", {
            "retcode": 0,
            "add_scoin": scoin,
            "next_add_time": next_add,
            "drop_item_list": [],
        }))
    return snapshots


def response(request_name, account, request_values=None, *, account_path=None):
    if request_name not in HANDLED_REQUESTS:
        return None
    request_values = request_values or {}
    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve()

    if request_name == "GetIslandVentureReq":
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            packet = _venture_snapshot(current)
            if current != before:
                stage._save(path, before, current)
            stage._sync(account, current)
            return packet

    if request_name == "GetCollectCabinReq":
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            cabins = _ensure_cabin_list(current)
            collect_cabin = next((c for c in cabins if c.get("type") == 3), None)
            collect_level = collect_cabin.get("level", 0) if collect_cabin else 0
            if collect_level >= 1:
                collect_data = current.setdefault("collect_cabin", {})
                if "last_collect_time" not in collect_data:
                    collect_data["last_collect_time"] = int(time.time()) - 3600
                scoin, next_add = _calc_collect_scoin(collect_data, collect_level)
                collect_data["scoin"] = scoin
                collect_data["next_add_time"] = next_add
                stage._save(path, before, current)
                stage._sync(account, current)
                return "GetCollectCabinRsp", {
                    "retcode": 0,
                    "add_scoin": scoin,
                    "next_add_time": next_add,
                    "drop_item_list": [],
                }
            stage._sync(account, before)
            return "GetCollectCabinRsp", {
                "retcode": 0,
                "add_scoin": 0,
                "drop_item_list": [],
            }

    if request_name == "GetIslandVisitRecordReq":
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            changed = _sync_visit_records(current)
            if changed or current != before:
                stage._save(path, before, current)
            stage._sync(account, current)
            return "GetIslandVisitRecordRsp", {
                "retcode": 0,
                "record_list": _public_visit_records(current),
            }

    if request_name == "GetFriendIslandReq":
        import server19_friends as friends_mod
        import server19_friend_pool as friend_pool
        target_uid = _safe_u32(request_values.get("target_uid"))
        if target_uid is None:
            return "GetFriendIslandRsp", {"retcode": FRIEND_ISLAND_NOT_FRIEND, "target_uid": 0}
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            changed = _ensure_daily_help_num(current)
            changed |= friends_mod.ensure_locked_friends(current)
            if not friends_mod.is_friend(current, target_uid):
                if changed:
                    stage._save(path, before, current)
                stage._sync(account, current)
                return "GetFriendIslandRsp", {
                    "retcode": FRIEND_ISLAND_NOT_FRIEND,
                    "target_uid": target_uid,
                }
            profile = friends_mod.lookup_profile(target_uid, current)
            f_level = int((profile["brief"]["level"] if profile else current.get("main", {}).get("level", 16)) or 16)
            cabins = _friend_cabin_list(f_level)
            day = clock.day_key()
            ev = _pick_friend_visit_event(int(current.get("uid", 0) or 0), target_uid, day, cabins)
            raw_eid = int(ev.get("visitEventID", 0) or 0) if ev else 0
            event_id = 0 if raw_eid == 10000 else raw_eid
            likes_today = current.get("island_likes_today", [])
            helps_today = current.get("island_helps_today", [])
            help_used = int(current.get("island_help_used", 0) or 0)
            base_likes = (
                friend_pool.profile_like_base(int(current.get("uid", 0) or 0), target_uid, f_level)
                if target_uid in friend_pool.POOL_UID_SET else 10
            )
            extra_likes = int(current.get("friend_like_totals", {}).get(str(target_uid), 0) or 0)
            if changed:
                stage._save(path, before, current)
            stage._sync(account, current)
            return "GetFriendIslandRsp", {
                "retcode": FRIEND_ISLAND_SUCC,
                "target_uid": target_uid,
                "target_cabin_list": cabins,
                "target_like_num": base_likes + extra_likes,
                "is_can_like": target_uid not in likes_today,
                "event_id": event_id if target_uid not in helps_today else 0,
                "help_num": help_used,
                "is_can_be_help": bool(event_id and target_uid not in helps_today and help_used < DAILY_HELP_NUM),
            }

    if request_name == "LikeFriendIslandReq":
        import server19_friends as friends_mod
        target_uid = _safe_u32(request_values.get("target_uid"))
        if target_uid is None:
            return "LikeFriendIslandRsp", {"retcode": FRIEND_ISLAND_NOT_FRIEND, "target_uid": 0}
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            _ensure_daily_help_num(current)
            friends_mod.ensure_locked_friends(current)
            if not friends_mod.is_friend(current, target_uid):
                stage._sync(account, before)
                return "LikeFriendIslandRsp", {"retcode": FRIEND_ISLAND_NOT_FRIEND, "target_uid": target_uid}
            likes_today = current.setdefault("island_likes_today", [])
            if target_uid in likes_today:
                stage._sync(account, before)
                return "LikeFriendIslandRsp", {"retcode": LIKE_NUM_LIMIT, "target_uid": target_uid}
            likes_today.append(target_uid)
            totals = current.setdefault("friend_like_totals", {})
            totals[str(target_uid)] = int(totals.get(str(target_uid), 0) or 0) + 1
            friends_mod.add_bond(current, target_uid, 5)
            _append_visit_record(
                current,
                record_type=ISLAND_RECORD_LIKE,
                visit_uid=target_uid,
                visit_event_id=0,
                reward=None,
            )
            stage._save(path, before, current)
            stage._sync(account, current)
            return "LikeFriendIslandRsp", {"retcode": FRIEND_ISLAND_SUCC, "target_uid": target_uid}

    if request_name == "HelpFriendIslandReq":
        import server19_friends as friends_mod
        target_uid = _safe_u32(request_values.get("target_uid"))
        req_event_id = _safe_u32(request_values.get("event_id"))
        if target_uid is None or req_event_id is None:
            return "HelpFriendIslandRsp", {"retcode": FRIEND_ISLAND_FAIL, "target_uid": target_uid or 0, "event_id": req_event_id or 0}
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            current = deepcopy(before)
            _ensure_daily_help_num(current)
            friends_mod.ensure_locked_friends(current)
            if not friends_mod.is_friend(current, target_uid):
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": FRIEND_ISLAND_FAIL, "target_uid": target_uid, "event_id": req_event_id}
            help_used = int(current.get("island_help_used", 0) or 0)
            if help_used >= DAILY_HELP_NUM:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": HELP_NUM_LIMIT, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            helps_today = current.setdefault("island_helps_today", [])
            if target_uid in helps_today:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": FRIEND_ISLAND_FAIL, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            profile = friends_mod.lookup_profile(target_uid, current)
            f_level = int((profile["brief"]["level"] if profile else current.get("main", {}).get("level", 16)) or 16)
            cabins = _friend_cabin_list(f_level)
            ev = _pick_friend_visit_event(int(current.get("uid", 0) or 0), target_uid, clock.day_key(), cabins)
            actual_eid = int(ev.get("visitEventID", 0) or 0) if ev else 0
            if not ev or actual_eid == 10000 or req_event_id != actual_eid:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": FRIEND_ISLAND_FAIL, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            main = current.setdefault("main", {})
            cost_scoin = int(ev.get("costScoin", 0) or 0)
            cost_hcoin = int(ev.get("costHcoin", 0) or 0)
            cost_stamina = int(ev.get("costStamina", 0) or 0)
            mat_costs = _parse_material_costs(ev.get("costMaterial"))
            if int(main.get("scoin", 0) or 0) < cost_scoin:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": HELP_SCOIN_LACK, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            if int(main.get("hcoin", 0) or 0) < cost_hcoin:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": HELP_HCOIN_LACK, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            if int(main.get("stamina", 0) or 0) < cost_stamina:
                stage._sync(account, before)
                return "HelpFriendIslandRsp", {"retcode": HELP_STAMINA_LACK, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            materials = current.setdefault("material_list", [])
            for item_id, qty in mat_costs:
                mat = next((m for m in materials if m.get("id") == item_id), None)
                if not mat or int(mat.get("num", 0) or 0) < qty:
                    stage._sync(account, before)
                    return "HelpFriendIslandRsp", {"retcode": HELP_MATERIAL_LACK, "help_num": help_used, "target_uid": target_uid, "event_id": req_event_id}
            # Deduct exact configured costs.
            if cost_scoin:
                main["scoin"] -= cost_scoin
            if cost_hcoin:
                main["hcoin"] -= cost_hcoin
            if cost_stamina:
                main["stamina"] -= cost_stamina
            for item_id, qty in mat_costs:
                mat = next(m for m in materials if m.get("id") == item_id)
                mat["num"] -= qty
            reward = _grant_social_reward(current, ev.get("reward", 0))
            new_help_used = help_used + 1
            current["island_help_used"] = new_help_used
            helps_today.append(target_uid)
            friends_mod.add_bond(current, target_uid, 10)
            _append_visit_record(
                current,
                record_type=ISLAND_RECORD_HELP_FRIEND,
                visit_uid=target_uid,
                visit_event_id=actual_eid,
                reward=reward,
            )
            stage._save(path, before, current)
            stage._sync(account, current)
            return "HelpFriendIslandRsp", {
                "retcode": FRIEND_ISLAND_SUCC,
                "reward_list": [reward],
                "drop_item_list": [],
                "help_num": new_help_used,
                "target_uid": target_uid,
                "event_id": actual_eid,
            }

    if request_name == "GetIslandEventReq":
        # Verified: neither client19.apk nor client24.apk contains IslandEventData /
        # IslandEventDialogData tables; never fabricate nonexistent event IDs.
        return "GetIslandEventRsp", {
            "retcode": 0,
            "avatar_pos_list": [],
        }

    if request_name == "FinishIslandEventReq":
        # Reject unknown/unissued local island events rather than faking rewards.
        return "FinishIslandEventRsp", {"retcode": 1, "reward_list": []}

    if request_name == "GetRefreshIslandVentureInfoReq":
        with stage._transaction_lock(path):
            current = stage._read(path, account)
            level = _venture_level(current)
            price = _venture_refresh_price(level, _venture_refresh_count(current)) if level else None
            return "GetRefreshIslandVentureInfoRsp", ({"retcode": 1} if price is None else
                                                      {"retcode": 0, "refresh_price": price})

    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        cabins = _ensure_cabin_list(current)

        if request_name == "GetIslandReq":
            changed = _sync_visit_records(current)
            if changed or before.get("cabin_list") != current.get("cabin_list") or current != before:
                stage._save(path, before, current)
            stage._sync(account, current)
            return "GetIslandRsp", {
                "retcode": 0,
                "cabin_list": deepcopy(cabins),
                "help_num": int(current.get("island_help_used", 0) or 0),
            }

        if request_name == "GetGuideRewardReq":
            guide_id = request_values.get("guide_id", 0)
            guide_list = current.setdefault("guide_id_list", [])
            already_done = guide_id in guide_list

            scoin, hcoin, items = _get_guide_reward(guide_id)

            if not already_done:
                guide_list.append(guide_id)
                if guide_id == 9083:
                    for gid in (9081, 9082, 9083):
                        if gid not in guide_list:
                            guide_list.append(gid)
                guide_list.sort()

                if scoin:
                    main_data = current.setdefault("main", {})
                    main_data["scoin"] = main_data.get("scoin", 0) + scoin
                if hcoin:
                    main_data = current.setdefault("main", {})
                    main_data["hcoin"] = main_data.get("hcoin", 0) + hcoin
                if items:
                    materials = current.setdefault("material_list", [])
                    for it in items:
                        mat = next((m for m in materials if m.get("id") == it["id"]), None)
                        if mat:
                            mat["num"] = mat.get("num", 0) + it["num"]
                        else:
                            materials.append({"id": it["id"], "num": it["num"]})

                stage._save(path, before, current)
                stage._sync(account, current)

            reward_list = []
            if (scoin or hcoin or items) and not already_done:
                reward_list.append({
                    "exp": 0,
                    "scoin": scoin,
                    "hcoin": hcoin,
                    "stamina": 0,
                    "skill_point": 0,
                    "friends_point": 0,
                    "item_list": items,
                    "duty_point": 0,
                })
            return "GetGuideRewardRsp", {"retcode": 0, "reward_list": reward_list}

        if request_name == "LevelUpCabinReq":
            cabin_type = request_values.get("cabin_type")
            target = next((c for c in cabins if c.get("type") == cabin_type), None)
            if target is None:
                stage._sync(account, before)
                return "LevelUpCabinRsp", {"retcode": 1}

            next_level = target.get("level", 0) + 1
            levels = _load_cabin_level_data()
            row = next((r for r in levels if r.get("cabinType") == cabin_type and r.get("level") == next_level), None)
            up_time = row.get("upLevelTimeNeed", 0) if row else 3
            scoin_need = row.get("scoinNeed", 0) if row else 0
            items_need = row.get("itemListNeed", []) if row else []

            main_data = current.setdefault("main", {})
            current_scoin = main_data.get("scoin", 0)
            if current_scoin < scoin_need:
                stage._sync(account, before)
                return "LevelUpCabinRsp", {"retcode": 1}

            materials = current.setdefault("material_list", [])
            for req_item in items_need:
                item_id = req_item.get("itemMetaID", 0)
                item_num = req_item.get("itemNum", 0)
                if item_id and item_num > 0:
                    mat = next((m for m in materials if m.get("id") == item_id), None)
                    if mat and mat.get("num", 0) >= item_num:
                        mat["num"] -= item_num

            main_data["scoin"] = current_scoin - scoin_need
            target["level_up_end_time"] = int(time.time()) + up_time

            stage._save(path, before, current)
            stage._sync(account, current)
            return "LevelUpCabinRsp", {"retcode": 0}

        if request_name == "FinishCabinLevelUpReq":
            cabin_type = request_values.get("cabin_type")
            target = next((c for c in cabins if c.get("type") == cabin_type), None)
            if target is None:
                stage._sync(account, before)
                return "FinishCabinLevelUpRsp", {"retcode": 1}

            now = int(time.time())
            end_time = target.get("level_up_end_time", 0)
            if end_time > now:
                remain_seconds = end_time - now
                price = _get_speed_up_price(remain_seconds)
                main_data = current.setdefault("main", {})
                current_hcoin = main_data.get("hcoin", 0)
                main_data["hcoin"] = max(0, current_hcoin - price)

            target["level"] = target.get("level", 0) + 1
            target["level_up_end_time"] = 0

            stage._save(path, before, current)
            stage._sync(account, current)
            return "FinishCabinLevelUpRsp", {"retcode": 0}

        if request_name == "SpeedUpIslandCabinReq":
            cabin_id = request_values.get("cabin_id")
            material_id = request_values.get("material_id", 0)
            num = request_values.get("num", 1)
            target = next((c for c in cabins if c.get("type") == cabin_id), None)
            if target is not None:
                now = int(time.time())
                end_time = target.get("level_up_end_time", now)
                if material_id:
                    materials = current.setdefault("material_list", [])
                    mat = next((m for m in materials if m.get("id") == material_id), None)
                    if mat and mat.get("num", 0) >= num:
                        mat["num"] -= num
                    target["level_up_end_time"] = max(now, end_time - num * 1800)
                else:
                    remain_seconds = max(0, end_time - now)
                    price = _get_speed_up_price(remain_seconds)
                    main_data = current.setdefault("main", {})
                    main_data["hcoin"] = max(0, main_data.get("hcoin", 0) - price)
                    target["level_up_end_time"] = now

            stage._save(path, before, current)
            stage._sync(account, current)
            return "SpeedUpIslandCabinRsp", {"retcode": 0}

        if request_name == "ExtendCabinReq":
            cabin_type = request_values.get("cabin_type")
            target = next((c for c in cabins if c.get("type") == cabin_type), None)
            if target is None:
                stage._sync(account, before)
                return "ExtendCabinRsp", {"retcode": 1}

            target["extend_grade"] = target.get("extend_grade", 1) + 1

            stage._save(path, before, current)
            stage._sync(account, current)
            return "ExtendCabinRsp", {"retcode": 0}

        if request_name == "AddCabinTechReq":
            cabin_type = request_values.get("cabin_type")
            pos_x = request_values.get("pos_x", 0)
            pos_y = request_values.get("pos_y", 0)
            target = next((c for c in cabins if c.get("type") == cabin_type), None)
            if target is None:
                stage._sync(account, before)
                return "AddCabinTechRsp", {"retcode": 1}

            tech_list = target.setdefault("tech_list", [])
            if not any(t.get("pos_x") == pos_x and t.get("pos_y") == pos_y for t in tech_list):
                tech_list.append({"pos_x": pos_x, "pos_y": pos_y})
            if cabin_type == 4:
                _sync_cabin4_skill_limit(before, current)

            stage._save(path, before, current)
            stage._sync(account, current)
            return "AddCabinTechRsp", {"retcode": 0}

        if request_name == "ResetCabinTechReq":
            cabin_type = request_values.get("cabin_type")
            target = next((c for c in cabins if c.get("type") == cabin_type), None)
            if target is None:
                stage._sync(account, before)
                return "ResetCabinTechRsp", {"retcode": 1}

            target["tech_list"] = []
            if cabin_type == 4:
                _sync_cabin4_skill_limit(before, current)

            stage._save(path, before, current)
            stage._sync(account, current)
            return "ResetCabinTechRsp", {"retcode": 0}

        if request_name == "IslandCollectReq":
            cabins = _ensure_cabin_list(current)
            collect_cabin = next((c for c in cabins if c.get("type") == 3), None)
            collect_level = collect_cabin.get("level", 0) if collect_cabin else 0
            if collect_level < 1:
                stage._sync(account, before)
                return "IslandCollectRsp", {"retcode": 1}

            collect_data = current.setdefault("collect_cabin", {})
            if "last_collect_time" not in collect_data:
                collect_data["last_collect_time"] = int(time.time()) - 3600

            scoin, _ = _calc_collect_scoin(collect_data, collect_level)
            add_scoin = scoin
            now = int(time.time())
            collect_data["last_collect_time"] = now
            collect_data["scoin"] = 0
            collect_data["next_add_time"] = now + 30

            main_data = current.setdefault("main", {})
            main_data["scoin"] = main_data.get("scoin", 0) + add_scoin

            stage._save(path, before, current)
            stage._sync(account, current)
            return "IslandCollectRsp", {
                "retcode": 0,
                "add_scoin": add_scoin,
                "is_extra": False,
                "drop_item_list": [],
            }

        if request_name in ("DispatchIslandVentureReq", "CancelDispatchIslandVentureReq"):
            response_name = request_name[:-3] + "Rsp"
            rejected = response_name, {"retcode": 1}
            level = _venture_level(current)
            if level is None:
                return rejected
            venture_id = request_values.get("venture_id")
            if type(venture_id) is not int:
                return rejected
            meta = next((r for r in stage._table("cabindispatchventuredata")
                         if r["ID"] == venture_id), None)
            if meta is None:
                return rejected
            ventures = current.setdefault("venture_list", [])
            existing = next((v for v in ventures if v["id"] == venture_id and v.get("end_time")), None)
            stamina = current["main"]["stamina"]
            now = int(time.time())
            result = {"retcode": 0}
            if request_name == "DispatchIslandVentureReq":
                if existing or venture_id not in {v["id"] for v in _venture_offers(current)}:
                    return rejected
                _, max_in_progress_bonus, _ = _venture_tech_bonuses(current)
                if sum(v.get("end_time", 0) > now for v in ventures) >= level["maxVentureInProgressNumBase"] + max_in_progress_bonus:
                    return rejected
                avatars = request_values.get("avatar_id_list", [])
                owned = {a["avatar_id"] for a in current["avatar_list"] if a.get("star", 0) > 0}
                if (not isinstance(avatars, list) or not 1 <= len(avatars) <= meta["avatarMaxNum"]
                        or any(type(i) is not int or i not in owned for i in avatars)
                        or len(avatars) != len(set(avatars)) or stamina < meta["staminaCost"]):
                    return rejected
                busy = set()
                for row in ventures:
                    if row.get("end_time", 0) > now:
                        assigned = row.get("avatar_id", [])
                        busy.update(assigned if isinstance(assigned, list) else [assigned])
                if busy.intersection(avatars):
                    return rejected
                ventures[:] = [row for row in ventures if row["id"] != venture_id]
                ventures.append({"id": venture_id, "avatar_id": avatars,
                                 "end_time": now + meta["timeCost"]})
                offer_ids = current.get("venture_offer_ids")
                if isinstance(offer_ids, list):
                    current["venture_offer_ids"] = [vid for vid in offer_ids if vid != venture_id]
                current["main"]["stamina"] -= meta["staminaCost"]
                current.get("venture_claim_receipts", {}).pop(str(venture_id), None)
            else:
                if not existing or existing["end_time"] <= now:
                    return rejected
                from server19_exchange import STAMINA_SYSTEM_LIMIT
                # Native GetStaminaReturnOnCancel uses floor(cost * remaining / duration).
                remaining = min(existing["end_time"] - now, meta["timeCost"])
                refund = meta["staminaCost"] * remaining // meta["timeCost"]
                refund = min(refund, max(0, STAMINA_SYSTEM_LIMIT - stamina))
                ventures.remove(existing)
                offer_ids = current.setdefault("venture_offer_ids", [])
                if venture_id not in offer_ids:
                    offer_ids.append(venture_id)
                current["main"]["stamina"] += refund
                result["add_stamina"] = refund
            import server19_protocol as proto
            proto.encode_message(response_name, result)
            proto.encode_message(*_venture_snapshot(current))
            stage._save(path, before, current)
            stage._sync(account, current)
            return response_name, result

        if request_name in ("RefreshIslandVentureReq", "SpeedUpIslandVentureReq",
                            "GetIslandVentureRewardReq"):
            response_name = request_name[:-3] + "Rsp"
            try:
                result = _venture_finish_action(current, request_name, request_values)
                if result is None:
                    return response_name, {"retcode": 1}
                import server19_protocol as proto
                proto.encode_message(response_name, result)
                for packet in notification_snapshot(current, command=request_name):
                    proto.encode_message(*packet)
                stage._save(path, before, current)
            except (ValueError, TypeError, KeyError, IndexError, OSError):
                return response_name, {"retcode": 1}
            stage._sync(account, current)
            return response_name, result

    return None


def _venture_finish_action(account, command, values):
    level = _venture_level(account)
    if level is None:
        return None
    main = account["main"]
    if command == "RefreshIslandVentureReq":
        count = _venture_refresh_count(account)
        price = _venture_refresh_price(level, count)
        if price is None or main["hcoin"] < price:
            return None
        main["hcoin"] -= price
        account["venture_refresh_day"] = clock.game_date().isoformat()
        account["venture_refresh_times"] = count + 1
        _ensure_venture_offers(account, force_refresh=True)
        return {"retcode": 0}

    identity = stage._u32(values.get("venture_id"), "venture id")
    ventures = account.get("venture_list", [])
    active = next((row for row in ventures if row["id"] == identity and row.get("end_time")), None)
    if active is None:
        if command == "GetIslandVentureRewardReq":
            return deepcopy(account.get("venture_claim_receipts", {}).get(str(identity)))
        return None
    now = int(time.time())
    if command == "SpeedUpIslandVentureReq":
        item = stage._u32(values.get("material_id"), "speed-up material")
        count = stage._u32(values.get("num"), "speed-up quantity")
        rows = stage._table("materialventurespeedupdata", field="MaterialID", identities=(item,))
        stacks = [row for row in account.get("material_list", []) if row["id"] == item]
        if active["end_time"] <= now or len(rows) != 1 or len(stacks) != 1 or not 0 < count <= stacks[0]["num"]:
            return None
        stacks[0]["num"] -= count
        active["end_time"] = max(now - 1, active["end_time"] - count * rows[0]["SpeedUpTime"])
        return {"retcode": 0}

    if active["end_time"] > now:
        return None
    meta, = stage._table("cabindispatchventuredata", field="ID", identities=(identity,))
    reward, = stage._table("rewarddata", field="RewardID", identities=(meta["rewardId"],))
    exp = stage._u32(reward["RewardExp"], "venture experience")
    coins = stage._u32(reward["RewardSCoin"], "venture coins")
    if any(value for key, value in reward.items() if key not in ("RewardID", "RewardExp", "RewardSCoin")):
        return None
    main["scoin"] = stage._u32(main["scoin"] + coins, "venture coin balance")
    import server19_player_progression
    progression = server19_player_progression.grant_player_exp(main, exp)
    coins += progression.get("cap_exp_conversion", {}).get("scoin", 0)
    # Local compatibility policy: one uniformly chosen material from the
    # task preview. Learning chips are items, distinct from captain EXP.
    candidates = []
    for item in dict.fromkeys(meta["rewardItemShowList"]):
        rows = stage._table("materialdata", field="ID", identities=(item,))
        if not rows:
            continue
        row, = rows
        candidates.append((item, row["rarity"]))
    drops = []
    if candidates:
        item, rarity = secrets.choice(candidates)
        stage._grant_drops(account, {(item, 0): 1})
        drops.append({"item_id": item, "level": 0, "num": 1, "rarity": rarity})
    ventures.remove(active)
    completed = account.setdefault("venture_completed_ids", [])
    if identity not in completed:
        completed.append(identity)
    offer_ids = account.get("venture_offer_ids")
    if isinstance(offer_ids, list):
        account["venture_offer_ids"] = [vid for vid in offer_ids if vid != identity]
    result = {"retcode": 0, "reward_list": [{"exp": exp, "scoin": coins}],
              "drop_item_list": drops, "succ_type": 0}
    account.setdefault("venture_claim_receipts", {})[str(identity)] = deepcopy(result)
    return result
