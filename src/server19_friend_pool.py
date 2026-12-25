"""Deterministic offline virtual friend pool (40 simulated captains).

Uses a separate UID range (800000001..800000040) so friends do not collide
with the fixed starter friends (21001, 21002) or the Abyss/ExBoss leaderboard
range (900000000+). All avatars, weapons, and stigmata are selected from real
1.9 tables when available; the compact fallback constants are real verified
1.9 IDs for standalone unit tests without a mounted table directory.
"""
from copy import deepcopy
import hashlib
import random
import time

POOL_UID_BASE = 800000001
POOL_SIZE = 40
POOL_UID_RANGE = range(POOL_UID_BASE, POOL_UID_BASE + POOL_SIZE)
POOL_UID_SET = frozenset(POOL_UID_RANGE)

# 50 unique 2014-2017 GGZ/HI3/ACG player nicknames (<= 8 UTF-16 code units, disjoint from endless-bot-names.json).
FRIEND_NICKNAMES = (
    # 崩二 / Guns Girl Z（老玩家向）
    "千羽丶月", "蓬莱寺九霄", "耀夜姬酱", "希儿の梦", "诗音酱",
    "里世界居民", "业火魔灵", "GGZ老咸鱼", "学园长丶", "长空市过客",
    "双子希儿", "Kiana_07", "Bronya", "Seele_",
    # 早期崩三（2016-2017）
    "芽衣厨", "板鸭真可爱", "德莉傻qwq", "歪了鬼铠", "冰刀在哪",
    "求一个勿忘", "沉船啦", "非洲舰长", "月卡党", "姬子别喝了",
    "八重樱丶", "卡莲厨", "吼姆之王", "爱酱发水晶", "圣芙蕾雅",
    "犹大发射器", "原罪咸鱼", "白练真爱", "绯红酱", "天命小兵",
    # 2014-2017 二次元 / B站 / 贴吧 & 随性短 ID
    "Sora_97", "Sakura", "Miku39", "Yuki_09", "Kuro",
    "Rin丶", "Saber酱", "夏娜酱", "时崎丶狂三", "折木",
    "澪酱", "红魔馆", "绯色之空", "星屑", "白夜", "夜猫子",
)

SELF_DESCS = (
    "每天清体力，欢迎互赞",
    "休闲咸鱼，家园随便逛",
    "佛系凹深渊，保级就行",
    "缺友情点抽材料啦",
    "周末肝外传，有空互助",
    "常挂主力助战，随意用",
    "凌晨四点准时打卡",
    "正在攒水晶等扩充",
)

# Active window (start_hour, end_hour in Beijing time), accept delay range (seconds).
SCHEDULES = (
    ("morning", 7, 11, 10, 20),
    ("noon", 11, 14, 12, 24),
    ("evening", 18, 23, 10, 18),
    ("night", 21, 24, 15, 28),
    ("casual", 9, 22, 18, 30),
)

# Real 1.9 fallback IDs verified from B19 client-resources.zip.
_FALLBACK_AVATARS = (
    (101, 1, 1), (102, 2, 1), (103, 3, 1), (104, 2, 1),
    (201, 1, 2), (202, 2, 2), (203, 2, 2), (204, 3, 2),
    (301, 1, 3), (302, 2, 3), (303, 2, 3), (304, 3, 3),
    (401, 2, 4), (402, 2, 4), (403, 1, 4), (404, 3, 4),
    (501, 2, 5), (502, 3, 5), (503, 2, 5), (504, 3, 5),
)
_FALLBACK_WEAPONS = {
    1: ((20001, 5), (20003, 15)),
    2: ((20043, 15),),
    3: ((20061, 15),),
    4: ((20091, 15),),
    5: ((20121, 15),),
}
_FALLBACK_STIGMATA = {
    1: ((30001, 5), (30003, 15), (30006, 15)),
    2: ((30056, 15), (30057, 5)),
    3: ((30109, 15), (30111, 10)),
}
_TABLE_CACHE = None


def _seed(*parts):
    digest = hashlib.sha256(":".join(map(str, parts)).encode("utf-8")).hexdigest()
    return int(digest[:16], 16)


def _load_valid_pools():
    global _TABLE_CACHE
    if _TABLE_CACHE is not None:
        return _TABLE_CACHE
    try:
        import server19_stage as stage
        av_rows = stage._table("avatardata")
        wp_rows = stage._table("weapondata")
        st_rows = stage._table("stigmatadata")
        avatars = []
        for row in av_rows:
            aid = row.get("avatarID", 0)
            wtypes = row.get("weaponBaseTypeList") or []
            if isinstance(aid, int) and 100 <= aid <= 504 and wtypes:
                avatars.append((aid, max(1, int(row.get("unlockStar", 1))), int(wtypes[0])))
        weapons = {}
        for row in wp_rows:
            wid = row.get("ID", 0)
            btype = row.get("baseType", 0)
            rarity = row.get("rarity", 0)
            max_lv = int(row.get("maxLv", 5) or 5)
            if isinstance(wid, int) and btype in (1, 2, 3, 4, 5) and 2 <= rarity <= 4 and max_lv >= 1:
                weapons.setdefault(btype, []).append((wid, max_lv))
        stigmata = {1: [], 2: [], 3: []}
        for row in st_rows:
            sid = row.get("ID", 0)
            btype = row.get("baseType", 0)
            rarity = row.get("rarity", 0)
            max_lv = int(row.get("maxLv", 5) or 5)
            if isinstance(sid, int) and btype in (1, 2, 3) and 2 <= rarity <= 4 and max_lv >= 1:
                stigmata[btype].append((sid, max_lv))
        if avatars and all(weapons.get(t) for t in range(1, 6)) and all(stigmata[p] for p in (1, 2, 3)):
            # Sort for deterministic cross-platform sampling.
            avatars.sort()
            for t in weapons:
                weapons[t].sort()
            for p in stigmata:
                stigmata[p].sort()
            _TABLE_CACHE = (tuple(avatars), {t: tuple(v) for t, v in weapons.items()},
                            {p: tuple(v) for p, v in stigmata.items()})
            return _TABLE_CACHE
    except Exception:
        pass
    return _FALLBACK_AVATARS, _FALLBACK_WEAPONS, _FALLBACK_STIGMATA


def accept_delay(player_uid, bot_uid):
    rng = random.Random(_seed(player_uid, bot_uid, "accept"))
    _, _, _, lo, hi = rng.choice(SCHEDULES)
    return rng.randint(lo, hi)


def last_login_time(player_uid, bot_uid, now=None):
    now = int(time.time() if now is None else now)
    rng = random.Random(_seed(player_uid, bot_uid, "schedule"))
    _, start_h, end_h, _, _ = rng.choice(SCHEDULES)
    import server19_business_clock as clock
    dt = clock.local_now(now)
    # Show online-ish login times inside or shortly before the player's window.
    if start_h <= dt.hour < end_h:
        offset = rng.randint(60, 1800)
    else:
        offset = rng.randint(1800, 14400)
    return max(1, now - offset)


def build_profile(player_uid, player_level, bot_uid, *, now=None):
    if bot_uid not in POOL_UID_SET:
        return None
    avatars, weapons, stigmata = _load_valid_pools()
    idx = bot_uid - POOL_UID_BASE
    name_rng = random.Random(_seed(player_uid, "friend-pool-names"))
    chosen_names = name_rng.sample(FRIEND_NICKNAMES, POOL_SIZE)
    nickname = chosen_names[idx]

    rng = random.Random(_seed(player_uid, bot_uid, "profile"))
    base_lv = max(15, min(80, int(player_level or 30)))
    level = max(15, min(80, base_lv + rng.randint(-6, 8)))
    avatar_id, unlock_star, wtype = rng.choice(avatars)
    avatar_star = min(4, max(unlock_star, unlock_star + (1 if level >= 45 and rng.random() < 0.4 else 0)))
    avatar_level = max(1, min(level, level - rng.randint(0, 3)))
    dress_id = avatar_id

    wp_pool = weapons.get(wtype) or weapons.get(1) or _FALLBACK_WEAPONS[1]
    wp_id, wp_max = rng.choice(wp_pool)
    wp_level = max(1, min(wp_max, level if level < wp_max else wp_max))

    stigs = {}
    for pos in (1, 2, 3):
        st_pool = stigmata.get(pos) or _FALLBACK_STIGMATA[pos]
        sid, smax = rng.choice(st_pool)
        stigs[f"stigmata_{pos}"] = {
            "unique_id": 20000 + pos,
            "id": sid,
            "level": max(1, min(smax, level if level < smax else smax)),
        }

    combat = 180 + avatar_level * 22 + avatar_star * 65 + wp_level * 5
    desc = rng.choice(SELF_DESCS)
    login_ts = last_login_time(player_uid, bot_uid, now=now)

    brief = {
        "uid": bot_uid,
        "nickname": nickname,
        "level": level,
        "avatar_id": avatar_id,
        "avatar_star": avatar_star,
        "avatar_combat": combat,
        "avatar_level": avatar_level,
        "dress_id": dress_id,
        "last_login_time": login_ts,
        "bond": 0,
        "armada_id": 0,
        "armada_name": "",
        "on_medal_id": 0,
        "main_sub_skill_list": [],
    }
    leader = {
        "avatar_id": avatar_id,
        "avatar_star": avatar_star,
        "avatar_level": avatar_level,
        "dress_id": dress_id,
        "avatar_combat": combat,
        "skill_list": [],
        "weapon": {"unique_id": 1, "id": wp_id, "level": wp_level},
        **stigs,
    }
    detail = {
        "uid": bot_uid,
        "nickname": nickname,
        "level": level,
        "leader_avatar": leader,
        "self_desc": desc,
        "armada_id": 0,
        "armada_name": "",
        "mp_level": 0,
        "on_medal_id": 0,
        "is_newbie": False,
        "is_goback": False,
        "mp_like_num": 0,
    }
    return {"brief": brief, "detail": detail}


def pool_uids():
    return list(POOL_UID_RANGE)


def profile_like_base(player_uid, bot_uid, level):
    rng = random.Random(_seed(player_uid, bot_uid, "like-base"))
    return max(10, int(level) * 2 + rng.randint(5, 60))


def daily_incoming_asks(player_uid, day_key, candidate_uids):
    """Deterministically pick 1..3 simulated captains asking to add the player."""
    pool = sorted(set(candidate_uids))
    if not pool:
        return []
    rng = random.Random(_seed(player_uid, day_key, "daily-asks"))
    count = min(len(pool), rng.randint(1, 3))
    return rng.sample(pool, count)
