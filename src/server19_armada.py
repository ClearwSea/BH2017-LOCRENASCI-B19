"""Offline single-player Armada phase 1 backend (native 1.9 protocol).

Covers discovery, search, join/apply/cancel/create/quit/dissolve, member
management, simulated applicant/member pool (reusing server19_friend_pool),
bulletin/apply settings, build ownership, and cabin build/upgrade/cancel/move.

Does not fabricate Armada Boss combat, Matrix exploration, or Armada War data;
Consigned Orders remain phase 2.
"""
from copy import deepcopy
import hashlib
from pathlib import Path
import random
import time

import server19_armada_boss as armada_boss
import server19_armada_economy as economy
import server19_armada_rogue as armada_rogue
import server19_business_clock as clock
import server19_friend_pool as friend_pool
import server19_friends as friends
import server19_stage as stage

# Native 1.9 proto.ArmadaPlayerStatus (verified from client19 global-metadata.dat).
STATUS_NOT_JOIN = 1
STATUS_APPLY = 2
STATUS_CHOOSE_CONTACT = 3
STATUS_JOINED = 4

# Native 1.9 proto.ArmadaPosition.
POS_NONE = 0
POS_LEADER = 1
POS_VICELEADER = 2
POS_MEMBER = 3

# Native 1.9 proto.ArmadaCabinType.
CABIN_NONE = 0
CABIN_MAIN = 1
CABIN_CONTACT = 2
CABIN_HANGAR = 3
CABIN_WORKSHOP = 4
CABIN_EXCHEQUER = 5
CABIN_BOSS = 6

# Native 1.9 Retcodes.
CREATE_SUCC = 0
CREATE_FAIL = 1
CREATE_LEVEL_LACK = 2
CREATE_SCOIN_LACK = 3
CREATE_HCOIN_LACK = 4
CREATE_IN_ARMADA = 5
CREATE_IN_APPLYING = 6
CREATE_NAME_REPEAT = 7
CREATE_NAME_FORMAT_ERROR = 8

APPLY_SUCC = 0
APPLY_FAIL = 1
APPLY_STATUS_ERROR = 2
APPLY_NOT_EXIST = 3
APPLY_LEVEL_LACK = 4
APPLY_HAS_APPLIED = 9

QUIT_SUCC = 0
QUIT_FAIL = 1
QUIT_NOT_IN_ARMADA = 3
QUIT_IS_LEADER = 4

BULLETIN_SUCC = 0
BULLETIN_FAIL = 1
BULLETIN_NOT_GRANTED = 2
BULLETIN_FORMAT_ERROR = 3
BULLETIN_NOT_IN_ARMADA = 5

CABIN_UP_SUCC = 0
CABIN_UP_FAIL = 1
CABIN_UP_ARMADA_LEVEL_LACK = 2
CABIN_UP_FUND_LACK = 3
CABIN_UP_POPL_LACK = 4
CABIN_UP_BUSY = 5
CABIN_UP_LEVEL_LACK = 6
CABIN_UP_NOT_EXIST = 7
CABIN_UP_FULL = 8
CABIN_UP_GRID_ERROR = 9
CABIN_UP_NOT_GRANTED = 10
CABIN_UP_NOT_IN_ARMADA = 11

MOVE_SUCC = 0
MOVE_FAIL = 1
MOVE_NOT_IN_ARMADA = 2
MOVE_NOT_GRANTED = 3
MOVE_DATA_ERROR = 4

CREATE_MIN_LEVEL = 30
CREATE_HCOIN_COST = 200
CREATE_SCOIN_COST = 10000
MAX_NAME_UNITS = 10
MAX_BULLETIN_UNITS = 120
MAX_CONTACT_UNITS = 30
MAX_MAIL_UNITS = 100
MAIL_CD_SECONDS = 60
MAX_MAIL_HISTORY = 30
MAIL_TYPE_NOTICE = 3  # 1-based proto.MailType: MAIL_INNER=1, MAIL_OUTER=2, MAIL_NOTICE=3.
DEFAULT_START_FUND = 12000
DEFAULT_START_POPL = 1000
DEFAULT_START_AP = 1000
DISSOLVE_DELAY_SECONDS = 86400
BUILD_OWNERSHIP_SECONDS = 600

# Offline simulated Armada catalog (local fixtures, disjoint from player-created IDs).
SIMULATED_ARMADAS = (
    {
        "id": 50001,
        "name": "休伯利安二队",
        "level": 2,
        "bulletin": "欢迎佛系舰长，每天上线清体即可。",
        "contact": "本地模拟舰团",
        "apply_level": 15,
        "auto_pass": True,
        "auto_pass_level": 15,
        "fund": 18000,
        "ap": 800,
        "popl": 1600,
        "leader_uid": 800000001,
    },
    {
        "id": 50002,
        "name": "圣芙蕾雅互助团",
        "level": 1,
        "bulletin": "新人友好，申请后很快会通过哦。",
        "contact": "本地模拟舰团",
        "apply_level": 15,
        "auto_pass": False,
        "auto_pass_level": 80,
        "fund": 8000,
        "ap": 600,
        "popl": 900,
        "leader_uid": 800000002,
    },
    {
        "id": 50003,
        "name": "逆熵宿舍委员会",
        "level": 3,
        "bulletin": "熬夜凹深渊分部，欢迎常驻。",
        "contact": "本地模拟舰团",
        "apply_level": 25,
        "auto_pass": True,
        "auto_pass_level": 25,
        "fund": 26000,
        "ap": 1000,
        "popl": 2400,
        "leader_uid": 800000003,
    },
)

HANDLED_REQUESTS = frozenset((
    "GetArmadaDataReq",
    "GetRecommendArmadaReq",
    "SearchArmadaReq",
    "CreateArmadaReq",
    "ApplyJoinArmadaReq",
    "CancelApplyArmadaReq",
    "QuitArmadaReq",
    "GetArmadaManageDataReq",
    "DealArmadaApplyReq",
    "KickArmadaMemberReq",
    "SetArmadaPositionReq",
    "SetArmadaBulletinReq",
    "SetArmadaApplyReq",
    "TransferArmadaLeaderReq",
    "DissolveArmadaReq",
    "CancelDissolveArmadaReq",
    "GetArmadaBuildOwnershipReq",
    "ReleaseArmadaBuildOwnershipReq",
    "LevelUpArmadaCabinReq",
    "CancelLevelUpArmadaCabinReq",
    "MoveArmadaCabinReq",
    "ArmadaSendMailReq",
    "GetMailDataReq",
)) | economy.ECONOMY_REQUESTS | armada_boss.BOSS_REQUESTS | armada_rogue.ROGUE_REQUESTS

MUTATION_REQUESTS = frozenset((
    "CreateArmadaReq",
    "ApplyJoinArmadaReq",
    "CancelApplyArmadaReq",
    "QuitArmadaReq",
    "DealArmadaApplyReq",
    "KickArmadaMemberReq",
    "SetArmadaPositionReq",
    "SetArmadaBulletinReq",
    "SetArmadaApplyReq",
    "TransferArmadaLeaderReq",
    "DissolveArmadaReq",
    "CancelDissolveArmadaReq",
    "LevelUpArmadaCabinReq",
    "CancelLevelUpArmadaCabinReq",
    "MoveArmadaCabinReq",
    "ArmadaSendMailReq",
)) | economy.ECONOMY_MUTATION_REQUESTS | armada_boss.BOSS_MUTATION_REQUESTS | armada_rogue.ROGUE_MUTATION_REQUESTS

# Verified compact fallbacks from B19 client-resources.zip.
_FALLBACK_ARMADA_DATA = {
    1: {"level": 1, "grids": 10, "fundCap": 1000, "apCap": 1000, "poplCap": 1000, "officerNum": 2, "ContactNum": 4, "HangarNum": 1, "BossNum": 1, "workshopNum": 1, "exchequerNum": 2, "costFund": 0, "requirePopl": 0, "costTime": 0},
    2: {"level": 2, "grids": 16, "fundCap": 1000, "apCap": 1000, "poplCap": 1000, "officerNum": 3, "ContactNum": 6, "HangarNum": 1, "BossNum": 1, "workshopNum": 1, "exchequerNum": 4, "costFund": 12000, "requirePopl": 6000, "costTime": 10800},
    3: {"level": 3, "grids": 22, "fundCap": 1000, "apCap": 1000, "poplCap": 1000, "officerNum": 4, "ContactNum": 8, "HangarNum": 1, "BossNum": 1, "workshopNum": 1, "exchequerNum": 6, "costFund": 30000, "requirePopl": 18000, "costTime": 21600},
}


def _now(now=None):
    return int(time.time() if now is None else now)


def _u32(val):
    if type(val) is not int or not 0 < val <= 0xFFFFFFFF:
        return None
    return val


def _table_rows(name):
    try:
        rows = stage._table(name)
        if rows:
            return rows
    except Exception:
        pass
    return []


def _armada_row(level):
    for row in _table_rows("armadadata"):
        if int(row.get("level", 0) or 0) == int(level):
            return row
    return _FALLBACK_ARMADA_DATA.get(int(level), _FALLBACK_ARMADA_DATA[1])


def _cabin_table_name(cabin_type):
    return {
        CABIN_CONTACT: "armadacontactdata",
        CABIN_HANGAR: "armadahangardata",
        CABIN_WORKSHOP: "armadaworkshopdata",
        CABIN_EXCHEQUER: "armadaexchequerdata",
        CABIN_BOSS: "armadabossdata",
    }.get(cabin_type)


def _cabin_row(cabin_type, level):
    if cabin_type == CABIN_MAIN:
        return _armada_row(level)
    tname = _cabin_table_name(cabin_type)
    if not tname:
        return None
    for row in _table_rows(tname):
        if int(row.get("level", 0) or 0) == int(level):
            return row
    # Minimal fallback for level 1 when table is absent in bare unit tests.
    if level == 1:
        return {"level": 1, "armadaLevel": 1, "costFund": 2000 if cabin_type != CABIN_CONTACT else 4000,
                "costTime": 60 if cabin_type in (CABIN_CONTACT, CABIN_EXCHEQUER) else 900,
                "capacity": 4, "poplCap": 1000, "fundCap": 5000, "apCap": 20}
    return None


def _valid_grid_ids():
    rows = _table_rows("armadagriddata")
    if rows:
        return {int(r["gridID"]) for r in rows if isinstance(r.get("gridID"), int)}
    return set(range(35))


def _cabin_list_key(cabin_type):
    return {
        CABIN_CONTACT: "contact_list",
        CABIN_HANGAR: "hangar_list",
        CABIN_WORKSHOP: "workshop_list",
        CABIN_EXCHEQUER: "exchequer_list",
        CABIN_BOSS: "bossroom_list",
    }.get(cabin_type)


def _cabin_limit_field(cabin_type):
    return {
        CABIN_CONTACT: "ContactNum",
        CABIN_HANGAR: "HangarNum",
        CABIN_WORKSHOP: "workshopNum",
        CABIN_EXCHEQUER: "exchequerNum",
        CABIN_BOSS: "BossNum",
    }.get(cabin_type)


def _recalc_caps(armada):
    arow = _armada_row(armada["brief"]["level"])
    fund_cap = int(arow.get("fundCap", 1000) or 1000)
    ap_cap = int(arow.get("apCap", 1000) or 1000)
    popl_cap = int(arow.get("poplCap", 1000) or 1000)
    member_cap = 0
    for c in armada.get("contact_list", []):
        row = _cabin_row(CABIN_CONTACT, c["level"]) or {}
        member_cap += int(row.get("capacity", 4) or 4)
        popl_cap += int(row.get("poplCap", 1000) or 1000)
    for c in armada.get("exchequer_list", []):
        row = _cabin_row(CABIN_EXCHEQUER, c["level"]) or {}
        fund_cap += int(row.get("fundCap", 5000) or 5000)
    for c in armada.get("hangar_list", []):
        row = _cabin_row(CABIN_HANGAR, c["level"]) or {}
        ap_cap += int(row.get("apCap", 20) or 20)
    for c in armada.get("bossroom_list", []):
        row = _cabin_row(CABIN_BOSS, c["level"]) or {}
        ap_cap += int(row.get("apCap", 20) or 20)
    brief = armada["brief"]
    brief["fund_cap"] = fund_cap
    brief["ap_cap"] = ap_cap
    brief["popl_cap"] = popl_cap
    brief["member_cap"] = max(member_cap, len(armada.get("member_list", [])))
    brief["member_num"] = len(armada.get("member_list", []))
    brief["fund"] = min(int(brief.get("fund", 0) or 0), fund_cap)
    brief["ap"] = min(int(brief.get("ap", 0) or 0), ap_cap)
    brief["popl"] = min(int(brief.get("popl", 0) or 0), popl_cap)


def _player_brief(account, armada_id=0, armada_name="", *, now=None):
    main = account.get("main", {})
    aid = int(main.get("assistant_avatar_id", 101) or 101)
    av = next((a for a in account.get("avatar_list", []) if a.get("avatar_id") == aid), None)
    if av is None and account.get("avatar_list"):
        av = account["avatar_list"][0]
        aid = int(av.get("avatar_id", 101) or 101)
    lv = int((av or {}).get("level", 1) or 1)
    star = int((av or {}).get("star", 1) or 1)
    wid = int((av or {}).get("weapon_unique_id", 0) or 0)
    w_lv = next((int(w.get("level", 1) or 1) for w in account.get("weapon_list", []) if w.get("unique_id") == wid), 0)
    s_lv = 0
    for sk in ("stigmata_unique_id_1", "stigmata_unique_id_2", "stigmata_unique_id_3"):
        sid = int((av or {}).get(sk, 0) or 0)
        if sid:
            s_lv += next((int(s.get("level", 1) or 1) for s in account.get("stigmata_list", []) if s.get("unique_id") == sid), 0)
    est_combat = lv * 12 + star * 180 + w_lv * 8 + s_lv * 4
    return {
        "uid": int(account.get("uid", 0) or 0),
        "nickname": str(main.get("nickname", "舰长")),
        "level": int(main.get("level", 1) or 1),
        "avatar_id": aid,
        "avatar_star": star,
        "avatar_combat": est_combat,
        "avatar_level": lv,
        "dress_id": int((av or {}).get("dress_id", aid) or aid),
        "last_login_time": _now(now),
        "armada_id": int(armada_id),
        "armada_name": str(armada_name),
        "bond": 0,
        "on_medal_id": int(main.get("on_medal_id", 0) or 0),
        "main_sub_skill_list": [],
    }


def _sim_member_brief(account, bot_uid, armada_id=0, armada_name="", *, now=None):
    prof = friend_pool.build_profile(int(account.get("uid", 0) or 0),
                                     int(account.get("main", {}).get("level", 40) or 40),
                                     bot_uid, now=now)
    if prof is None:
        return None
    brief = deepcopy(prof["brief"])
    brief["armada_id"] = int(armada_id)
    brief["armada_name"] = str(armada_name)
    return brief


def _build_initial_armada(account, *, armada_id, name, level=1, bulletin="", contact="本地模拟舰团",
                          apply_level=15, auto_pass=False, auto_pass_level=80,
                          leader_uid=None, fund=DEFAULT_START_FUND, ap=DEFAULT_START_AP,
                          popl=DEFAULT_START_POPL, player_pos=POS_LEADER, now=None):
    now = _now(now)
    p_uid = int(account.get("uid", 0) or 0)
    if leader_uid is None:
        leader_uid = p_uid
    member_list = [{
        "uid": p_uid,
        "position": player_pos,
        "brief_data": _player_brief(account, armada_id, name, now=now),
        "week_popl": 100,
        "total_popl": 300,
        "week_fund": 500,
        "total_fund": 1500,
    }]
    # Seed 3 simulated members from the existing friend pool for a lively roster.
    rng = random.Random(int(hashlib.sha256(f"{p_uid}:{armada_id}:members".encode()).hexdigest()[:16], 16))
    pool_candidates = [u for u in friend_pool.pool_uids() if u != leader_uid]
    sim_uids = ([leader_uid] if leader_uid != p_uid else []) + rng.sample(pool_candidates, 2 if leader_uid != p_uid else 3)
    for idx, buid in enumerate(sim_uids):
        mb = _sim_member_brief(account, buid, armada_id, name, now=now)
        if mb is None:
            continue
        pos = POS_LEADER if buid == leader_uid else (POS_VICELEADER if idx == 1 else POS_MEMBER)
        member_list.append({
            "uid": buid,
            "position": pos,
            "brief_data": mb,
            "week_popl": rng.randint(50, 400),
            "total_popl": rng.randint(300, 2000),
            "week_fund": rng.randint(200, 1200),
            "total_fund": rng.randint(1000, 8000),
        })
    leader_row = next((m for m in member_list if m["uid"] == leader_uid), member_list[0])
    contact_members = [m["uid"] for m in member_list[:4]]
    contact_lv = max(1, min(3, int(level)))
    armada = {
        "brief": {
            "id": int(armada_id),
            "name": str(name),
            "level": int(level),
            "bulletin": bulletin or "欢迎各位舰长加入本地模拟舰团！",
            "apply_level": int(apply_level),
            "auto_pass": bool(auto_pass),
            "auto_pass_level": int(auto_pass_level),
            "fund": int(fund),
            "fund_cap": 1000,
            "ap": int(ap),
            "ap_cap": 1000,
            "popl": int(popl),
            "popl_cap": 1000,
            "member_num": len(member_list),
            "member_cap": 4,
            "leader_id": leader_row["uid"],
            "leader_name": leader_row["brief_data"]["nickname"],
            "contact": str(contact),
        },
        "member_list": member_list,
        "position": player_pos,
        "grid_list": [
            {"id": 0, "type": CABIN_MAIN, "cabin_id": 1},
            {"id": 1, "type": CABIN_CONTACT, "cabin_id": 1},
            {"id": 2, "type": CABIN_EXCHEQUER, "cabin_id": 1},
        ],
        "contact_list": [{"id": 1, "level": contact_lv, "member_list": contact_members}],
        "hangar_list": [],
        "workshop_list": [],
        "exchequer_list": [{"id": 1, "level": max(1, min(3, int(level)))}],
        "bossroom_list": [],
        "level_up_cabin_type": CABIN_NONE,
        "level_up_cabin_id": 0,
        "level_up_end_time": 0,
        "dissolve_time": 0,
    }
    _recalc_caps(armada)
    return armada


def _sim_armada_brief(account, entry, *, now=None):
    armada = _build_initial_armada(
        account,
        armada_id=entry["id"],
        name=entry["name"],
        level=entry["level"],
        bulletin=entry["bulletin"],
        contact=entry["contact"],
        apply_level=entry["apply_level"],
        auto_pass=entry["auto_pass"],
        auto_pass_level=entry["auto_pass_level"],
        leader_uid=entry["leader_uid"],
        fund=entry["fund"],
        ap=entry["ap"],
        popl=entry["popl"],
        player_pos=POS_NONE,
        now=now,
    )
    # Exclude the player themselves from recommended Armada member counts.
    p_uid = int(account.get("uid", 0) or 0)
    armada["member_list"] = [m for m in armada["member_list"] if m["uid"] != p_uid]
    _recalc_caps(armada)
    return deepcopy(armada["brief"])


def _state(account):
    state = account.setdefault("armada_data", {})
    if not isinstance(state, dict):
        state = {}
        account["armada_data"] = state
    state.setdefault("status", STATUS_NOT_JOIN)
    state.setdefault("apply_list", [])
    return state


def _settle_timers(account, *, now=None):
    now = _now(now)
    state = _state(account)
    changed = False
    # Auto-approve pending player join application after a short simulated delay.
    pending_join = state.get("pending_apply")
    if state["status"] == STATUS_APPLY and isinstance(pending_join, dict):
        if int(pending_join.get("accept_at", 0) or 0) <= now:
            aid = int(pending_join.get("armada_id", 0) or 0)
            entry = next((e for e in SIMULATED_ARMADAS if e["id"] == aid), None)
            if entry is not None:
                state["armada"] = _build_initial_armada(
                    account, armada_id=entry["id"], name=entry["name"], level=entry["level"],
                    bulletin=entry["bulletin"], contact=entry["contact"],
                    apply_level=entry["apply_level"], auto_pass=entry["auto_pass"],
                    auto_pass_level=entry["auto_pass_level"], leader_uid=entry["leader_uid"],
                    fund=entry["fund"], ap=entry["ap"], popl=entry["popl"],
                    player_pos=POS_MEMBER, now=now,
                )
                state["status"] = STATUS_JOINED
                state["apply_list"] = []
                state.pop("pending_apply", None)
                changed = True
    armada = state.get("armada")
    if state["status"] in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) and isinstance(armada, dict):
        # Complete cabin build/level-up timer if elapsed.
        end_time = int(armada.get("level_up_end_time", 0) or 0)
        ctype = int(armada.get("level_up_cabin_type", CABIN_NONE) or CABIN_NONE)
        cid = int(armada.get("level_up_cabin_id", 0) or 0)
        if end_time > 0 and end_time <= now and ctype != CABIN_NONE:
            if ctype == CABIN_MAIN:
                armada["brief"]["level"] = int(armada["brief"]["level"]) + 1
            else:
                key = _cabin_list_key(ctype)
                if key:
                    clist = armada.setdefault(key, [])
                    target = next((c for c in clist if c.get("id") == cid), None)
                    if target is not None:
                        target["level"] = int(target.get("level", 1)) + 1
            armada["level_up_cabin_type"] = CABIN_NONE
            armada["level_up_cabin_id"] = 0
            armada["level_up_end_time"] = 0
            _recalc_caps(armada)
            changed = True
        # Complete dissolution if countdown expired.
        dissolve_time = int(armada.get("dissolve_time", 0) or 0)
        if dissolve_time > 0 and dissolve_time <= now:
            state.pop("armada", None)
            state["status"] = STATUS_NOT_JOIN
            state["apply_list"] = []
            changed = True
        # Release expired build ownership.
        if int(state.get("build_ownership_time", 0) or 0) <= now and state.get("build_owner"):
            state["build_owner"] = 0
            state["build_ownership_time"] = 0
            changed = True
        # Refresh player's combat (legacy 0) and simulated member nicknames from friend pool.
        p_uid = int(account.get("uid", 0) or 0)
        pool_names = set(friend_pool.FRIEND_NICKNAMES)
        for m in armada.get("member_list", []):
            muid = m.get("uid")
            old_brief = m.get("brief_data") or {}
            if muid == p_uid:
                if int(old_brief.get("avatar_combat", 0) or 0) <= 0:
                    m["brief_data"] = _player_brief(
                        account, armada["brief"]["id"], armada["brief"]["name"], now=now,
                    )
                    changed = True
            elif muid in friend_pool.POOL_UID_SET and old_brief.get("nickname") not in pool_names:
                fresh = _sim_member_brief(
                    account, muid, armada["brief"]["id"], armada["brief"]["name"], now=now,
                )
                if fresh is not None:
                    m["brief_data"] = fresh
                    if armada["brief"].get("leader_id") == muid:
                        armada["brief"]["leader_name"] = fresh["nickname"]
                    changed = True
    return changed


def _daily_manage_applies(account, state, *, now=None):
    armada = state.get("armada")
    if not isinstance(armada, dict):
        return []
    day = clock.day_key(now)
    members = {m["uid"] for m in armada.get("member_list", [])}
    stored = state.get("daily_member_applies")
    if not isinstance(stored, dict) or stored.get("day") != day or not isinstance(stored.get("uids"), list):
        candidates = [u for u in friend_pool.pool_uids() if u not in members]
        rng = random.Random(int(hashlib.sha256(f"{account.get('uid')}:{armada['brief']['id']}:{day}:armada-ask".encode()).hexdigest()[:16], 16))
        drawn = rng.sample(candidates, min(len(candidates), rng.randint(1, 2))) if candidates else []
        state["daily_member_applies"] = {"day": day, "uids": drawn, "handled": []}
        stored = state["daily_member_applies"]
    handled = set(stored.get("handled", []))
    return [u for u in stored["uids"] if u not in handled and u not in members]


def _is_manager(armada):
    return isinstance(armada, dict) and armada.get("position") in (POS_LEADER, POS_VICELEADER)


def _valid_armada_name(name):
    if not isinstance(name, str):
        return False
    cleaned = name.strip()
    if not cleaned or any(ch.isspace() for ch in cleaned) or cleaned.isdigit():
        return False
    return 1 <= len(cleaned.encode("utf-16-le")) // 2 <= MAX_NAME_UNITS


def _armada_data_packet(account, *, now=None):
    state = _state(account)
    status = int(state.get("status", STATUS_NOT_JOIN))
    payload = {
        "retcode": 0,
        "status": status,
        "apply_list": deepcopy(state.get("apply_list", [])),
        "join_cd_finish_time": 0,
        "is_need_recommend": status == STATUS_NOT_JOIN,
        "last_mail_time": int(state.get("last_mail_time", 0) or 0),
    }
    if status in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) and isinstance(state.get("armada"), dict):
        armada_copy = deepcopy(state["armada"])
        armada_copy.pop("boss_state", None)
        payload["armada"] = armada_copy
    return "GetArmadaDataRsp", payload


def _manage_packet(account, *, now=None):
    state = _state(account)
    armada = state.get("armada")
    if state.get("status") not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not isinstance(armada, dict):
        return "GetArmadaManageDataRsp", {"retcode": 1}
    aid = armada["brief"]["id"]
    aname = armada["brief"]["name"]
    applies = []
    for buid in _daily_manage_applies(account, state, now=now):
        mb = _sim_member_brief(account, buid, 0, "", now=now)
        if mb is not None:
            applies.append({"uid": buid, "brief_data": mb})
    brief = armada["brief"]
    return "GetArmadaManageDataRsp", {
        "retcode": 0,
        "apply_list": applies,
        "apply_result_list": deepcopy(state.get("apply_result_list", [])[-10:]),
        "apply_level": int(brief.get("apply_level", 15)),
        "auto_pass": bool(brief.get("auto_pass", False)),
        "auto_pass_level": int(brief.get("auto_pass_level", 80)),
        "build_owner": int(state.get("build_owner", 0) or 0),
        "build_ownership_time": int(state.get("build_ownership_time", 0) or 0),
    }


def _mail_list_packet(account):
    rows = list(account.get("armada_mail_history") or [])[-MAX_MAIL_HISTORY:]
    mail_list = []
    for row in rows:
        mail_list.append({
            "id": int(row["id"]),
            "type": int(row.get("type", MAIL_TYPE_NOTICE)),
            "title": str(row.get("title") or "舰团通知"),
            "content": str(row.get("content") or ""),
            "sender": str(row.get("sender") or "舰团管理"),
            "time": int(row.get("time", 0) or 0),
            "is_attachment_got": True,
            "expire_time": int(row.get("expire_time", 0) or 0),
            "content_param_list": [],
        })
    return "GetMailDataRsp", {"retcode": 0, "mail_list": mail_list}


def notification_snapshot(account, command=None, *, now=None):
    if command in armada_rogue.ROGUE_MUTATION_REQUESTS:
        state = _state(account)
        r = armada_rogue._rogue_state(state, now=now)
        packets = [
            ("GetRogueStageDataRsp", armada_rogue._stage_data_packet(r)),
            ("GetArmadaDiscoveryRsp", armada_rogue._discovery_packet(r, now=now)),
        ]
        if command == "RogueStageEndReq":
            packets.append(("GetEquipmentDataRsp", {
                "retcode": 0,
                "material_list": deepcopy(account.get("material_list", [])),
                "weapon_list": deepcopy(account.get("weapon_list", [])),
                "stigmata_list": deepcopy(account.get("stigmata_list", [])),
            }))
        return packets
    if command in armada_boss.BOSS_MUTATION_REQUESTS:
        state = _state(account)
        armada = state.get("armada")
        packets = [_armada_data_packet(account, now=now)]
        if isinstance(armada, dict):
            packets.append(("GetArmadaStageRsp", armada_boss._stage_packet(state, now=now)))
        packets.append(("GetMainDataRsp", {"retcode": 0, **deepcopy(account.get("main", {}))}))
        packets.append(("GetEquipmentDataRsp", {
            "retcode": 0,
            "material_list": deepcopy(account.get("material_list", [])),
            "weapon_list": deepcopy(account.get("weapon_list", [])),
            "stigmata_list": deepcopy(account.get("stigmata_list", [])),
        }))
        return packets
    if command in economy.ECONOMY_MUTATION_REQUESTS:
        state = _state(account)
        packets = [_armada_data_packet(account, now=now)]
        packets.extend(economy.notification_snapshot(account, state, command=command))
        return packets
    if command in MUTATION_REQUESTS:
        packets = [_armada_data_packet(account, now=now)]
        if command == "CreateArmadaReq":
            packets.append(("GetMainDataRsp", {"retcode": 0, **deepcopy(account.get("main", {}))}))
        if command in ("DealArmadaApplyReq", "SetArmadaApplyReq"):
            packets.append(_manage_packet(account, now=now))
        if command == "ArmadaSendMailReq":
            packets.append(_mail_list_packet(account))
        return packets
    return []


def _handle(name, account, values, *, now=None):
    now = _now(now)
    state = _state(account)
    changed = _settle_timers(account, now=now)
    status = int(state.get("status", STATUS_NOT_JOIN))
    armada = state.get("armada")

    if name in economy.ECONOMY_REQUESTS:
        return economy.handle(name, account, state, values, now=now)

    if name in armada_boss.BOSS_REQUESTS:
        return armada_boss.handle(name, account, state, values, is_manager=_is_manager(armada), now=now)

    if name in armada_rogue.ROGUE_REQUESTS:
        return armada_rogue.handle(name, account, state, values, now=now)

    if name == "GetArmadaDataReq":
        return _armada_data_packet(account, now=now), changed

    if name == "GetRecommendArmadaReq":
        rows = [_sim_armada_brief(account, e, now=now) for e in SIMULATED_ARMADAS]
        return ("GetRecommendArmadaRsp", {"retcode": 0, "armada_list": rows}), changed

    if name == "SearchArmadaReq":
        q = values.get("name", "")
        if not isinstance(q, str) or not q.strip():
            return ("SearchArmadaRsp", {"retcode": 0, "armada_list": []}), changed
        q = q.strip()
        rows = [
            _sim_armada_brief(account, e, now=now)
            for e in SIMULATED_ARMADAS
            if q in e["name"] or q == str(e["id"])
        ]
        return ("SearchArmadaRsp", {"retcode": 0, "armada_list": rows}), changed

    if name == "CreateArmadaReq":
        armada_name = values.get("name")
        if status in (STATUS_CHOOSE_CONTACT, STATUS_JOINED):
            return ("CreateArmadaRsp", {"retcode": CREATE_IN_ARMADA}), changed
        if status == STATUS_APPLY:
            return ("CreateArmadaRsp", {"retcode": CREATE_IN_APPLYING}), changed
        if int(account.get("main", {}).get("level", 0) or 0) < CREATE_MIN_LEVEL:
            return ("CreateArmadaRsp", {"retcode": CREATE_LEVEL_LACK}), changed
        if not _valid_armada_name(armada_name):
            return ("CreateArmadaRsp", {"retcode": CREATE_NAME_FORMAT_ERROR}), changed
        clean_name = armada_name.strip()
        if any(e["name"] == clean_name for e in SIMULATED_ARMADAS):
            return ("CreateArmadaRsp", {"retcode": CREATE_NAME_REPEAT}), changed
        main = account.setdefault("main", {})
        hcoin = int(main.get("hcoin", 0) or 0)
        scoin = int(main.get("scoin", 0) or 0)
        if hcoin < CREATE_HCOIN_COST:
            return ("CreateArmadaRsp", {"retcode": CREATE_HCOIN_LACK}), changed
        if scoin < CREATE_SCOIN_COST:
            return ("CreateArmadaRsp", {"retcode": CREATE_SCOIN_LACK}), changed
        main["hcoin"] = hcoin - CREATE_HCOIN_COST
        main["scoin"] = scoin - CREATE_SCOIN_COST
        aid = 10000 + (int(account.get("uid", 0) or 0) % 10000)
        state["armada"] = _build_initial_armada(account, armada_id=aid, name=clean_name, level=1,
                                                player_pos=POS_LEADER, now=now)
        state["status"] = STATUS_JOINED
        state["apply_list"] = []
        state.pop("pending_apply", None)
        return ("CreateArmadaRsp", {"retcode": CREATE_SUCC, "armada_id": aid, "armada_name": clean_name}), True

    if name == "ApplyJoinArmadaReq":
        aid = _u32(values.get("armada_id"))
        if status in (STATUS_CHOOSE_CONTACT, STATUS_JOINED):
            return ("ApplyJoinArmadaRsp", {"retcode": APPLY_STATUS_ERROR}), changed
        if aid is None:
            return ("ApplyJoinArmadaRsp", {"retcode": APPLY_NOT_EXIST}), changed
        entry = next((e for e in SIMULATED_ARMADAS if e["id"] == aid), None)
        if entry is None:
            return ("ApplyJoinArmadaRsp", {"retcode": APPLY_NOT_EXIST}), changed
        lv = int(account.get("main", {}).get("level", 0) or 0)
        if lv < entry["apply_level"]:
            return ("ApplyJoinArmadaRsp", {"retcode": APPLY_LEVEL_LACK}), changed
        if any(r.get("id") == aid for r in state.get("apply_list", [])):
            return ("ApplyJoinArmadaRsp", {"retcode": APPLY_HAS_APPLIED}), changed
        if entry["auto_pass"] and lv >= entry["auto_pass_level"]:
            state["armada"] = _build_initial_armada(
                account, armada_id=entry["id"], name=entry["name"], level=entry["level"],
                bulletin=entry["bulletin"], contact=entry["contact"],
                apply_level=entry["apply_level"], auto_pass=entry["auto_pass"],
                auto_pass_level=entry["auto_pass_level"], leader_uid=entry["leader_uid"],
                fund=entry["fund"], ap=entry["ap"], popl=entry["popl"],
                player_pos=POS_MEMBER, now=now,
            )
            state["status"] = STATUS_JOINED
            state["apply_list"] = []
            state.pop("pending_apply", None)
        else:
            brief = _sim_armada_brief(account, entry, now=now)
            state["apply_list"].append(brief)
            state["status"] = STATUS_APPLY
            state["pending_apply"] = {"armada_id": aid, "accept_at": now + 15}
        return ("ApplyJoinArmadaRsp", {"retcode": APPLY_SUCC}), True

    if name == "CancelApplyArmadaReq":
        aid = _u32(values.get("armada_id"))
        if aid is None:
            return ("CancelApplyArmadaRsp", {"retcode": 1}), changed
        old = state.get("apply_list", [])
        new_list = [r for r in old if r.get("id") != aid]
        if len(new_list) == len(old):
            return ("CancelApplyArmadaRsp", {"retcode": 1}), changed
        state["apply_list"] = new_list
        if not new_list and state.get("status") == STATUS_APPLY:
            state["status"] = STATUS_NOT_JOIN
            state.pop("pending_apply", None)
        return ("CancelApplyArmadaRsp", {"retcode": 0}), True

    if name == "QuitArmadaReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not isinstance(armada, dict):
            return ("QuitArmadaRsp", {"retcode": QUIT_NOT_IN_ARMADA}), changed
        if armada.get("position") == POS_LEADER:
            return ("QuitArmadaRsp", {"retcode": QUIT_IS_LEADER}), changed
        state.pop("armada", None)
        state["status"] = STATUS_NOT_JOIN
        state["apply_list"] = []
        state["build_owner"] = 0
        state["build_ownership_time"] = 0
        return ("QuitArmadaRsp", {"retcode": QUIT_SUCC}), True

    if name == "GetArmadaManageDataReq":
        prev = deepcopy(state.get("daily_member_applies"))
        pkt = _manage_packet(account, now=now)
        return pkt, (changed or state.get("daily_member_applies") != prev)

    if name == "DealArmadaApplyReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("DealArmadaApplyRsp", {"retcode": 1}), changed
        target = _u32(values.get("target_uid"))
        agree = values.get("agree")
        if target is None or type(agree) is not bool:
            return ("DealArmadaApplyRsp", {"retcode": 1}), changed
        pending = _daily_manage_applies(account, state, now=now)
        if target not in pending:
            return ("DealArmadaApplyRsp", {"retcode": 1}), changed
        state["daily_member_applies"].setdefault("handled", []).append(target)
        mb = _sim_member_brief(account, target, armada["brief"]["id"], armada["brief"]["name"], now=now)
        if agree and mb is not None:
            if len(armada["member_list"]) >= armada["brief"]["member_cap"]:
                return ("DealArmadaApplyRsp", {"retcode": 1}), changed
            armada["member_list"].append({
                "uid": target, "position": POS_MEMBER, "brief_data": mb,
                "week_popl": 0, "total_popl": 0, "week_fund": 0, "total_fund": 0,
            })
            _recalc_caps(armada)
        if mb is not None:
            res_list = state.setdefault("apply_result_list", [])
            res_list.append({"uid": target, "brief_data": mb, "agree": agree})
            del res_list[:-10]
        return ("DealArmadaApplyRsp", {"retcode": 0, "target_uid": target, "agree": agree}), True

    if name == "KickArmadaMemberReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("KickArmadaMemberRsp", {"retcode": 1}), changed
        target = _u32(values.get("target_uid"))
        if target is None or target == int(account.get("uid", 0) or 0):
            return ("KickArmadaMemberRsp", {"retcode": 1}), changed
        members = armada.get("member_list", [])
        victim = next((m for m in members if m.get("uid") == target), None)
        if victim is None or victim.get("position") == POS_LEADER:
            return ("KickArmadaMemberRsp", {"retcode": 1}), changed
        if armada.get("position") == POS_VICELEADER and victim.get("position") == POS_VICELEADER:
            return ("KickArmadaMemberRsp", {"retcode": 1}), changed
        armada["member_list"] = [m for m in members if m.get("uid") != target]
        _recalc_caps(armada)
        return ("KickArmadaMemberRsp", {"retcode": 0}), True

    if name == "SetArmadaPositionReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or armada.get("position") != POS_LEADER:
            return ("SetArmadaPositionRsp", {"retcode": 1}), changed
        target = _u32(values.get("target_uid"))
        pos = values.get("position")
        if target is None or type(pos) is not int or pos not in (POS_VICELEADER, POS_MEMBER):
            return ("SetArmadaPositionRsp", {"retcode": 1}), changed
        member = next((m for m in armada["member_list"] if m.get("uid") == target), None)
        if member is None or target == int(account.get("uid", 0) or 0):
            return ("SetArmadaPositionRsp", {"retcode": 1}), changed
        if pos == POS_VICELEADER:
            limit = int(_armada_row(armada["brief"]["level"]).get("officerNum", 2) or 2)
            cur = sum(1 for m in armada["member_list"] if m.get("position") == POS_VICELEADER and m.get("uid") != target)
            if cur >= limit:
                return ("SetArmadaPositionRsp", {"retcode": 1}), changed
        member["position"] = pos
        return ("SetArmadaPositionRsp", {"retcode": 0}), True

    if name == "SetArmadaBulletinReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED):
            return ("SetArmadaBulletinRsp", {"retcode": BULLETIN_NOT_IN_ARMADA}), changed
        if not _is_manager(armada):
            return ("SetArmadaBulletinRsp", {"retcode": BULLETIN_NOT_GRANTED}), changed
        bulletin = values.get("bulletin")
        contact = values.get("contact")
        if bulletin is not None:
            if not isinstance(bulletin, str) or len(bulletin.encode("utf-16-le")) // 2 > MAX_BULLETIN_UNITS:
                return ("SetArmadaBulletinRsp", {"retcode": BULLETIN_FORMAT_ERROR}), changed
            armada["brief"]["bulletin"] = bulletin.strip()
        if contact is not None:
            if not isinstance(contact, str) or len(contact.encode("utf-16-le")) // 2 > MAX_CONTACT_UNITS:
                return ("SetArmadaBulletinRsp", {"retcode": BULLETIN_FORMAT_ERROR}), changed
            armada["brief"]["contact"] = contact.strip()
        return ("SetArmadaBulletinRsp", {"retcode": BULLETIN_SUCC}), True

    if name == "SetArmadaApplyReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("SetArmadaApplyRsp", {"retcode": 1}), changed
        ap_lv = values.get("apply_level")
        auto_pass = values.get("auto_pass")
        auto_lv = values.get("auto_pass_level")
        if type(ap_lv) is int and 1 <= ap_lv <= 80:
            armada["brief"]["apply_level"] = ap_lv
        if type(auto_pass) is bool:
            armada["brief"]["auto_pass"] = auto_pass
        if type(auto_lv) is int and 1 <= auto_lv <= 80:
            armada["brief"]["auto_pass_level"] = auto_lv
        return ("SetArmadaApplyRsp", {"retcode": 0}), True

    if name == "TransferArmadaLeaderReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or armada.get("position") != POS_LEADER:
            return ("TransferArmadaLeaderRsp", {"retcode": 1}), changed
        target = _u32(values.get("target_uid"))
        member = next((m for m in armada["member_list"] if m.get("uid") == target), None)
        if member is None or target == int(account.get("uid", 0) or 0):
            return ("TransferArmadaLeaderRsp", {"retcode": 1}), changed
        me = next(m for m in armada["member_list"] if m.get("uid") == int(account.get("uid", 0) or 0))
        me["position"] = POS_MEMBER
        member["position"] = POS_LEADER
        armada["position"] = POS_MEMBER
        armada["brief"]["leader_id"] = target
        armada["brief"]["leader_name"] = member["brief_data"]["nickname"]
        return ("TransferArmadaLeaderRsp", {"retcode": 0}), True

    if name == "DissolveArmadaReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or armada.get("position") != POS_LEADER:
            return ("DissolveArmadaRsp", {"retcode": 1}), changed
        armada["dissolve_time"] = now + DISSOLVE_DELAY_SECONDS
        return ("DissolveArmadaRsp", {"retcode": 0}), True

    if name == "CancelDissolveArmadaReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or armada.get("position") != POS_LEADER:
            return ("CancelDissolveArmadaRsp", {"retcode": 1}), changed
        armada["dissolve_time"] = 0
        return ("CancelDissolveArmadaRsp", {"retcode": 0}), True

    if name == "GetArmadaBuildOwnershipReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("GetArmadaBuildOwnershipRsp", {"retcode": 1}), changed
        state["build_owner"] = int(account.get("uid", 0) or 0)
        state["build_ownership_time"] = now + BUILD_OWNERSHIP_SECONDS
        return ("GetArmadaBuildOwnershipRsp", {
            "retcode": 0,
            "build_owner": state["build_owner"],
            "build_ownership_time": state["build_ownership_time"],
        }), True

    if name == "ReleaseArmadaBuildOwnershipReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED):
            return ("ReleaseArmadaBuildOwnershipRsp", {"retcode": 1}), changed
        state["build_owner"] = 0
        state["build_ownership_time"] = 0
        return ("ReleaseArmadaBuildOwnershipRsp", {"retcode": 0}), True

    if name == "LevelUpArmadaCabinReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not isinstance(armada, dict):
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_NOT_IN_ARMADA}), changed
        if not _is_manager(armada):
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_NOT_GRANTED}), changed
        if int(armada.get("level_up_end_time", 0) or 0) > now:
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_BUSY}), changed
        ctype = values.get("type")
        cid = values.get("cabin_id", 0)
        gid = values.get("grid_id", 0)
        if type(ctype) is not int or ctype not in (CABIN_MAIN, CABIN_CONTACT, CABIN_HANGAR, CABIN_WORKSHOP, CABIN_EXCHEQUER, CABIN_BOSS):
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_FAIL}), changed
        if type(cid) is not int or cid < 0 or type(gid) is not int or gid < 0:
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_GRID_ERROR}), changed
        arow = _armada_row(armada["brief"]["level"])
        # Build new cabin when cabin_id == 0 (non-main types).
        if ctype != CABIN_MAIN and cid == 0:
            if gid not in _valid_grid_ids() or any(g.get("id") == gid for g in armada.get("grid_list", [])):
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_GRID_ERROR}), changed
            key = _cabin_list_key(ctype)
            clist = armada.setdefault(key, [])
            limit_key = _cabin_limit_field(ctype)
            if len(clist) >= int(arow.get(limit_key, 1) or 1):
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_FULL}), changed
            row = _cabin_row(ctype, 1)
            if row is None:
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_LEVEL_LACK}), changed
            cost_fund = int(row.get("costFund", 0) or 0)
            if armada["brief"]["fund"] < cost_fund:
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_FUND_LACK}), changed
            armada["brief"]["fund"] -= cost_fund
            new_cid = max((int(c.get("id", 0)) for c in clist), default=0) + 1
            entry = {"id": new_cid, "level": 1}
            if ctype == CABIN_CONTACT:
                entry["member_list"] = []
            clist.append(entry)
            armada.setdefault("grid_list", []).append({"id": gid, "type": ctype, "cabin_id": new_cid})
            end_time = now + int(row.get("costTime", 60) or 60)
            _recalc_caps(armada)
            return ("LevelUpArmadaCabinRsp", {
                "retcode": CABIN_UP_SUCC, "type": ctype, "cabin_id": new_cid,
                "grid_id": gid, "level_up_end_time": end_time,
            }), True
        # Upgrade existing cabin (or main hub).
        if ctype == CABIN_MAIN:
            next_lv = int(armada["brief"]["level"]) + 1
            row = _cabin_row(CABIN_MAIN, next_lv)
            if row is None:
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_LEVEL_LACK}), changed
            if armada["brief"]["fund"] < int(row.get("costFund", 0) or 0):
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_FUND_LACK}), changed
            if armada["brief"]["popl"] < int(row.get("requirePopl", 0) or 0):
                return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_POPL_LACK}), changed
            armada["brief"]["fund"] -= int(row.get("costFund", 0) or 0)
            end_time = now + int(row.get("costTime", 60) or 60)
            armada.update(level_up_cabin_type=CABIN_MAIN, level_up_cabin_id=1, level_up_end_time=end_time)
            return ("LevelUpArmadaCabinRsp", {
                "retcode": CABIN_UP_SUCC, "type": CABIN_MAIN, "cabin_id": 1,
                "grid_id": 0, "level_up_end_time": end_time,
            }), True
        key = _cabin_list_key(ctype)
        target = next((c for c in armada.get(key, []) if c.get("id") == cid), None)
        if target is None:
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_NOT_EXIST}), changed
        next_lv = int(target.get("level", 1)) + 1
        row = _cabin_row(ctype, next_lv)
        if row is None:
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_LEVEL_LACK}), changed
        if int(armada["brief"]["level"]) < int(row.get("armadaLevel", 1) or 1):
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_ARMADA_LEVEL_LACK}), changed
        cost_fund = int(row.get("costFund", 0) or 0)
        if armada["brief"]["fund"] < cost_fund:
            return ("LevelUpArmadaCabinRsp", {"retcode": CABIN_UP_FUND_LACK}), changed
        armada["brief"]["fund"] -= cost_fund
        end_time = now + int(row.get("costTime", 60) or 60)
        armada.update(level_up_cabin_type=ctype, level_up_cabin_id=cid, level_up_end_time=end_time)
        grid = next((g["id"] for g in armada.get("grid_list", []) if g.get("type") == ctype and g.get("cabin_id") == cid), gid)
        return ("LevelUpArmadaCabinRsp", {
            "retcode": CABIN_UP_SUCC, "type": ctype, "cabin_id": cid,
            "grid_id": grid, "level_up_end_time": end_time,
        }), True

    if name == "CancelLevelUpArmadaCabinReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("CancelLevelUpArmadaCabinRsp", {"retcode": 1}), changed
        if not int(armada.get("level_up_end_time", 0) or 0):
            return ("CancelLevelUpArmadaCabinRsp", {"retcode": 1}), changed
        armada.update(level_up_cabin_type=CABIN_NONE, level_up_cabin_id=0, level_up_end_time=0)
        return ("CancelLevelUpArmadaCabinRsp", {"retcode": 0}), True

    if name == "GetMailDataReq":
        return _mail_list_packet(account), changed

    if name == "ArmadaSendMailReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not _is_manager(armada):
            return ("ArmadaSendMailRsp", {"retcode": 1}), changed
        last_t = int(state.get("last_mail_time", 0) or 0)
        if last_t > 0 and now - last_t < MAIL_CD_SECONDS:
            return ("ArmadaSendMailRsp", {"retcode": 2}), changed
        raw_content = values.get("content")
        if not isinstance(raw_content, str):
            return ("ArmadaSendMailRsp", {"retcode": 1}), changed
        content = raw_content.strip()
        if not content or len(content.encode("utf-16-le")) // 2 > MAX_MAIL_UNITS:
            return ("ArmadaSendMailRsp", {"retcode": 1}), changed
        sender = str(values.get("sender") or (account.get("main") or {}).get("nickname") or "舰团管理").strip()[:30]
        hist = account.setdefault("armada_mail_history", [])
        next_id = max((int(r.get("id", 0) or 0) for r in hist), default=0) + 1
        hist.append({
            "id": next_id,
            "type": MAIL_TYPE_NOTICE,
            "title": f"舰团通知·{armada['brief']['name']}",
            "content": content,
            "sender": sender,
            "time": now,
            "expire_time": now + 30 * 86400,
        })
        if len(hist) > MAX_MAIL_HISTORY:
            del hist[:-MAX_MAIL_HISTORY]
        state["last_mail_time"] = now
        return ("ArmadaSendMailRsp", {"retcode": 0}), True

    if name == "MoveArmadaCabinReq":
        if status not in (STATUS_CHOOSE_CONTACT, STATUS_JOINED) or not isinstance(armada, dict):
            return ("MoveArmadaCabinRsp", {"retcode": MOVE_NOT_IN_ARMADA}), changed
        if not _is_manager(armada):
            return ("MoveArmadaCabinRsp", {"retcode": MOVE_NOT_GRANTED}), changed
        grids = values.get("grid_list")
        if not isinstance(grids, list) or not grids:
            return ("MoveArmadaCabinRsp", {"retcode": MOVE_DATA_ERROR}), changed
        valid_ids = _valid_grid_ids()
        seen_grid = set()
        seen_cabin = set()
        existing_cabins = {(g["type"], g["cabin_id"]) for g in armada.get("grid_list", [])}
        cleaned = []
        for g in grids:
            if not isinstance(g, dict):
                return ("MoveArmadaCabinRsp", {"retcode": MOVE_DATA_ERROR}), changed
            gid, ctype, cid = g.get("id"), g.get("type"), g.get("cabin_id")
            if (type(gid) is not int or gid not in valid_ids or gid in seen_grid
                    or type(ctype) is not int or type(cid) is not int
                    or (ctype, cid) not in existing_cabins or (ctype, cid) in seen_cabin):
                return ("MoveArmadaCabinRsp", {"retcode": MOVE_DATA_ERROR}), changed
            seen_grid.add(gid)
            seen_cabin.add((ctype, cid))
            cleaned.append({"id": gid, "type": ctype, "cabin_id": cid})
        if seen_cabin != existing_cabins:
            return ("MoveArmadaCabinRsp", {"retcode": MOVE_DATA_ERROR}), changed
        armada["grid_list"] = cleaned
        return ("MoveArmadaCabinRsp", {"retcode": MOVE_SUCC}), True

    return None, changed


def response(request_name, account, values=None, *, account_path=None, now=None):
    if request_name not in HANDLED_REQUESTS:
        return None
    values = values or {}
    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve() if account_path is not None else None
    if path is None:
        packet, _ = _handle(request_name, account, values, now=now)
        return packet
    with stage._transaction_lock(path):
        before = stage._read(path, account)
        current = deepcopy(before)
        packet, dirty = _handle(request_name, current, values, now=now)
        if dirty or current != before:
            stage._save(path, before, current)
        stage._sync(account, current)
        return packet
