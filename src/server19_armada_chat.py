"""Local 1.9 multi-channel chat backend (Armada, World/Rooms, Friend private).

Features:
- Native 1.9 commands:
  * Armada: EnterArmadaChatroomReq/Rsp, SendArmadaChatMsgNotify, RecvArmadaChatMsgNotify (channel=3)
  * World / Room ID: EnterWorldChatroomReq/Rsp, SendWorldChatMsgNotify, RecvWorldChatMsgNotify (channel=1)
  * Friend private: SendFriendChatMsgNotify, RecvFriendChatMsgNotify (channel=2)
  * LeaveChatroomNotify
- Private LLM config stored outside account.json (armada-chat-llm.json), so
  save exports never leak API keys. API keys are never logged or echoed back.
- Per-channel sliding debounce + max batch wait + stale-generation discard:
  follow-up player messages sent before debounce expires OR while an LLM call
  is in flight invalidate the stale draft and merge into a single turn.
- Random jitter spacing (0.6-1.8s) between pushed AI replies via server19.py's
  existing 0.2s select loop (take_outgoing).
- Two selectable persona modes: 'mascot' (bridge Valkyrie) and 'members'
  (rotating simulated armada / room crowd; friend private chat always uses the
  target friend's own 1-on-1 profile).
- Seamless offline rule fallback when disabled, unconfigured, rate-limited, or
  when HTTP fails.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import random
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import server19_business_clock as clock
import server19_friend_pool as friend_pool
import server19_stage as stage

# Verified from client19 global-metadata.dat: DEFAULT=0, WORLD=1, FRIEND=2, ARMADA=3.
CHANNEL_WORLD = 1
CHANNEL_FRIEND = 2
CHANNEL_ARMADA = 3
# Verified from client19 wire capture (AVATAR_MSG=4): 1-based enum STR=1, WEAPON=2, STIGMATA=3, AVATAR=4, LOBBY=5.
CHAT_ITEM_STR = 1

MAX_HISTORY_STORED = 40
MAX_MSG_LEN = 200
MAX_REPLY_LINES = 3
MAX_REPLY_LEN = 120
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai"
DEFAULT_MODEL = "gemini-2.5-flash"
VALID_EFFORTS = ("off", "low", "medium", "high")
VALID_PERSONAS = ("mascot", "members")

CONFIG_FILENAME = "armada-chat-llm.json"
USAGE_FILENAME = "armada-chat-llm-usage.json"

HANDLED_REQUESTS = frozenset((
    "EnterArmadaChatroomReq",
    "SendArmadaChatMsgNotify",
    "EnterWorldChatroomReq",
    "SendWorldChatMsgNotify",
    "SendFriendChatMsgNotify",
    "LeaveChatroomNotify",
))

SILENT_NOTIFY_COMMANDS = frozenset((
    "SendArmadaChatMsgNotify",
    "SendWorldChatMsgNotify",
    "SendFriendChatMsgNotify",
    "LeaveChatroomNotify",
))

DEFAULT_CONFIG = {
    "enabled": False,
    "base_url": DEFAULT_BASE_URL,
    "model": DEFAULT_MODEL,
    "api_key": "",
    "reasoning_effort": "medium",
    "persona_mode": "members",
    "debounce_quiet_sec": 3.0,
    "debounce_max_wait_sec": 9.0,
    "history_limit": 20,
    "daily_limit": 120,
}

# Exact B19 Valkyrie short names from runtime.zip textmap + avatardata.
_AVATAR_SHORT_NAMES = {
    101: "领域装·白练", 102: "女武神·游侠", 103: "白骑士·月光", 104: "圣女祈祷", 112: "圣仪装·今样",
    201: "脉冲装·绯红", 202: "影舞冲击", 203: "女武神·强袭", 204: "雷电女王的鬼铠", 211: "逆神巫女", 212: "御神装·勿忘", 213: "真炎幸魂",
    301: "女武神·战车", 302: "驱动装·山吹", 303: "雪地狙击", 304: "次元边界突破", 311: "银狼的黎明", 312: "异度黑核侵蚀",
    401: "女武神·凯旋", 402: "融核装·深红", 403: "战场疾风", 404: "血色玫瑰",
    501: "女武神·誓约", 502: "处刑装·紫苑", 503: "樱火轮舞", 504: "神恩颂歌",
}

# Coarse avatar family mapping for bridge mascot mode (B19 1.9 roster).
_MASCOT_NAMES = {
    1: "琪亚娜",
    2: "芽衣",
    3: "布洛妮娅",
    4: "姬子",
    5: "德丽莎",
    6: "八重樱",
}

_FALLBACK_LINES_BY_KEYWORD = (
    (("早安", "早上好", "早啊"), ("早安呀舰长！今天体力记得清哦~", "早！先去把委托交了吧。")),
    (("晚安", "睡了", "睡觉"), ("晚安舰长，明天休伯利安见！", "早点休息，熬夜头发会掉的~")),
    (("深渊", "苦痛", "红莲", "无限"), ("深渊加油！记得多备几个药剂稳一点。", "这期深渊挺刺激的，舰长打到第几层了？")),
    (("抽卡", "补给", "保底", "出货", "歪了"), ("吸一口欧气，下一发肯定金光！", "保底也是稳赚不亏啦，心态放平~")),
    (("保税", "仓库", "需求", "donate"), ("保税仓库挂着就好，大家看到会顺手补的~", "有缺的材料直接发需求，互助很快！")),
    (("委托", "回收", "奖池", "声望"), ("每天八次委托尽量拉满，奖池贡献涨得可快了。", "声望留着去舰团终端淘需要的东西最划算~")),
    (("boss", "Boss", "BOSS", "舰团boss", "探索"), ("舰团Boss和探索还在整备中，先一起把基建拉起来吧！", "等休伯利安指挥室开放通知就能冲了。")),
    (("谢谢", "多谢", "感谢"), ("不客气呀，都是一个舰团的嘛！", "小事小事，互相照应应该的~")),
    (("你好", "哈喽", "在吗", "有人吗", "嗨"), ("在呢在呢！舰长今天想聊点啥？", "嗨嗨~刚从舰桥溜达过来。")),
)

_FALLBACK_GENERIC = (
    "收到舰长！休伯利安频道信号良好~",
    "刚清完日常体力，正摸鱼呢。",
    "哈哈，今天频道里还挺热闹的嘛。",
    "嗯嗯，说得很有道理，先给你点个赞！",
    "刚刚顺手刷了一把材料本，手气一般般。",
)


def _clamp_float(val, lo, hi, default):
    try:
        x = float(val)
    except (TypeError, ValueError):
        return default
    if x != x:  # NaN guard
        return default
    return max(lo, min(hi, round(x, 2)))


def _clamp_int(val, lo, hi, default):
    try:
        x = int(val)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, x))


def _atomic_write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def config_path(account_path: Path | str) -> Path:
    return Path(account_path).resolve().parent / CONFIG_FILENAME


def usage_path(account_path: Path | str) -> Path:
    return Path(account_path).resolve().parent / USAGE_FILENAME


def normalize_config(raw: dict | None) -> dict:
    src = raw if isinstance(raw, dict) else {}
    cfg = dict(DEFAULT_CONFIG)
    cfg["enabled"] = bool(src.get("enabled", False))
    base_url = str(src.get("base_url") or DEFAULT_BASE_URL).strip()
    if base_url and not re.match(r"^https?://", base_url, re.I):
        base_url = "https://" + base_url
    cfg["base_url"] = base_url.rstrip("/") or DEFAULT_BASE_URL
    cfg["model"] = str(src.get("model") or DEFAULT_MODEL).strip()[:120] or DEFAULT_MODEL
    cfg["api_key"] = str(src.get("api_key") or "").strip()
    effort = str(src.get("reasoning_effort") or "medium").strip().lower()
    cfg["reasoning_effort"] = effort if effort in VALID_EFFORTS else "medium"
    persona = str(src.get("persona_mode") or "members").strip().lower()
    cfg["persona_mode"] = persona if persona in VALID_PERSONAS else "members"
    quiet = _clamp_float(src.get("debounce_quiet_sec"), 0.5, 15.0, 3.0)
    max_wait = _clamp_float(src.get("debounce_max_wait_sec"), quiet, 30.0, max(9.0, quiet))
    cfg["debounce_quiet_sec"] = quiet
    cfg["debounce_max_wait_sec"] = max_wait
    cfg["history_limit"] = _clamp_int(src.get("history_limit"), 4, 40, 20)
    cfg["daily_limit"] = _clamp_int(src.get("daily_limit"), 1, 1000, 120)
    return cfg


def load_config(account_path: Path | str) -> dict:
    p = config_path(account_path)
    if not p.is_file():
        return dict(DEFAULT_CONFIG)
    try:
        return normalize_config(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return dict(DEFAULT_CONFIG)


def redact_config(cfg: dict) -> dict:
    key = str(cfg.get("api_key") or "")
    hint = f"****{key[-4:]}" if len(key) >= 6 else ("已配置" if key else "")
    return {
        "enabled": bool(cfg.get("enabled")),
        "base_url": cfg.get("base_url", DEFAULT_BASE_URL),
        "model": cfg.get("model", DEFAULT_MODEL),
        "has_api_key": bool(key),
        "api_key_hint": hint,
        "reasoning_effort": cfg.get("reasoning_effort", "medium"),
        "persona_mode": cfg.get("persona_mode", "members"),
        "debounce_quiet_sec": cfg.get("debounce_quiet_sec", 3.0),
        "debounce_max_wait_sec": cfg.get("debounce_max_wait_sec", 9.0),
        "history_limit": cfg.get("history_limit", 20),
        "daily_limit": cfg.get("daily_limit", 120),
    }


def save_config(account_path: Path | str, patch: dict) -> dict:
    existing = load_config(account_path)
    merged = dict(existing)
    for k in (
        "enabled", "base_url", "model", "reasoning_effort", "persona_mode",
        "debounce_quiet_sec", "debounce_max_wait_sec", "history_limit", "daily_limit",
    ):
        if k in patch and patch[k] is not None:
            merged[k] = patch[k]
    if patch.get("clear_api_key"):
        merged["api_key"] = ""
    elif isinstance(patch.get("api_key"), str) and patch["api_key"].strip():
        merged["api_key"] = patch["api_key"].strip()
    cfg = normalize_config(merged)
    _atomic_write_json(config_path(account_path), cfg)
    return cfg


def _today_key(now: float | None = None) -> str:
    ts = int(time.time() if now is None else now)
    start, _ = clock.day_bounds(ts)
    return str(start)


def _read_usage(account_path: Path | str, now: float | None = None) -> dict:
    day = _today_key(now)
    p = usage_path(account_path)
    if not p.is_file():
        return {"day": day, "calls": 0}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if str(data.get("day")) != day:
            return {"day": day, "calls": 0}
        return {"day": day, "calls": max(0, int(data.get("calls", 0) or 0))}
    except (OSError, ValueError):
        return {"day": day, "calls": 0}


def _bump_usage(account_path: Path | str, now: float | None = None) -> int:
    u = _read_usage(account_path, now=now)
    u["calls"] += 1
    try:
        _atomic_write_json(usage_path(account_path), u)
    except OSError:
        pass
    return u["calls"]


def _player_avatar_info(account: dict) -> tuple[int, int]:
    main = account.get("main") or {}
    aid = int(main.get("assistant_avatar_id", 101) or 101)
    av = next((a for a in account.get("avatar_list", []) if a.get("avatar_id") == aid), None)
    if av is None and account.get("avatar_list"):
        av = account["avatar_list"][0]
        aid = int(av.get("avatar_id", 101) or 101)
    dress_id = int((av or {}).get("dress_id", aid) or aid)
    return aid, dress_id


def _mascot_speaker(account: dict) -> dict:
    aid, dress_id = _player_avatar_info(account)
    name = _MASCOT_NAMES.get(aid // 100, "爱酱")
    return {
        "uid": 899900000 + aid,
        "nickname": name,
        "avatar_id": aid,
        "dress_id": dress_id,
    }


def _member_speakers(account: dict) -> list[dict]:
    my_uid = int(account.get("uid", 0) or 0)
    armada = (account.get("armada_data") or {}).get("armada") or {}
    out: list[dict] = []
    for m in armada.get("member_list") or []:
        muid = int(m.get("uid", 0) or 0)
        if not muid or muid == my_uid:
            continue
        bd = m.get("brief_data") or {}
        aid = int(bd.get("avatar_id", 101) or 101)
        out.append({
            "uid": muid,
            "nickname": str(bd.get("nickname") or f"舰长{muid % 1000}"),
            "avatar_id": aid,
            "dress_id": int(bd.get("dress_id", aid) or aid),
        })
    if not out:
        out = [
            {"uid": 800000001, "nickname": "休伯利安二号", "avatar_id": 101, "dress_id": 101},
            {"uid": 800000002, "nickname": "芽衣的便当盒", "avatar_id": 201, "dress_id": 201},
            {"uid": 800000003, "nickname": "布洛妮娅酱", "avatar_id": 301, "dress_id": 301},
        ]
    return out


def _world_room_speakers(account: dict, room_id: int) -> list[dict]:
    my_uid = int(account.get("uid", 0) or 0)
    my_lv = int((account.get("main") or {}).get("level", 40) or 40)
    seed = int(hashlib.sha256(f"world-room:{room_id}".encode()).hexdigest()[:16], 16)
    rng = random.Random(seed)
    pool = list(friend_pool.pool_uids())
    chosen = rng.sample(pool, min(4, len(pool))) if pool else []
    out: list[dict] = []
    for buid in chosen:
        prof = friend_pool.build_profile(my_uid, my_lv, buid)
        if prof is None:
            continue
        bd = prof["brief"]
        aid = int(bd.get("avatar_id", 101) or 101)
        out.append({
            "uid": buid,
            "nickname": str(bd.get("nickname") or f"舰长{buid % 1000}"),
            "avatar_id": aid,
            "dress_id": int(bd.get("dress_id", aid) or aid),
        })
    if not out:
        return _member_speakers(account)
    return out


def _friend_speaker(account: dict, target_uid: int) -> dict:
    for f in account.get("friend_list") or []:
        if int(f.get("uid", 0) or 0) == target_uid:
            aid = int(f.get("avatar_id", 101) or 101)
            return {
                "uid": target_uid,
                "nickname": str(f.get("nickname") or f"好友{target_uid}"),
                "avatar_id": aid,
                "dress_id": int(f.get("dress_id", aid) or aid),
            }
    prof = friend_pool.build_profile(
        int(account.get("uid", 0) or 0),
        int((account.get("main") or {}).get("level", 40) or 40),
        target_uid,
    )
    if prof is not None:
        bd = prof["brief"]
        aid = int(bd.get("avatar_id", 101) or 101)
        return {
            "uid": target_uid,
            "nickname": str(bd.get("nickname") or f"好友{target_uid}"),
            "avatar_id": aid,
            "dress_id": int(bd.get("dress_id", aid) or aid),
        }
    return {
        "uid": target_uid or 21001,
        "nickname": f"舰长{target_uid or 21001}",
        "avatar_id": 101,
        "dress_id": 101,
    }


def _extract_content_text(values: dict) -> tuple[str, dict | None]:
    raw_msg = values.get("msg")
    chat_msg = values.get("chat_msg") if isinstance(values.get("chat_msg"), dict) else {}
    if not raw_msg and chat_msg.get("msg"):
        raw_msg = chat_msg.get("msg")
    content = chat_msg.get("content") if isinstance(chat_msg.get("content"), dict) else None
    parts: list[str] = []
    if raw_msg and str(raw_msg).strip():
        parts.append(str(raw_msg).strip())
    elif content:
        raw_items = content.get("items")
        items_list = raw_items if isinstance(raw_items, list) else ([raw_items] if isinstance(raw_items, dict) else [])
        for item in items_list:
            if not isinstance(item, dict):
                continue
            if item.get("msg_str"):
                parts.append(str(item["msg_str"]))
            elif isinstance(item.get("avatar"), dict):
                aid = item["avatar"].get("id") or 0
                if isinstance(aid, int) and aid in _AVATAR_SHORT_NAMES:
                    parts.append(f"[分享了女武神：{_AVATAR_SHORT_NAMES[aid]}]")
                else:
                    fam = _MASCOT_NAMES.get(int(aid) // 100, "女武神") if isinstance(aid, int) else "女武神"
                    parts.append(f"[分享了女武神：{fam}]")
            elif isinstance(item.get("weapon"), dict):
                parts.append("[分享了一把武器]")
            elif isinstance(item.get("stigmata"), dict):
                parts.append("[分享了一件圣痕]")
            elif isinstance(item.get("lobby"), dict):
                parts.append("[分享了联机房间]")
    return "".join(parts).strip()[:MAX_MSG_LEN], deepcopy(content) if content else None


def _ensure_chat_content(msg: dict) -> dict:
    out = deepcopy(msg)
    content = out.get("content")
    if not isinstance(content, dict) or not content.get("items"):
        out["content"] = {"items": [{"type": CHAT_ITEM_STR, "msg_str": str(out.get("msg") or "")}]}
        return out
    raw_items = content.get("items")
    items_list = raw_items if isinstance(raw_items, list) else ([raw_items] if isinstance(raw_items, dict) else [])
    has_incomplete_share = False
    for it in items_list:
        if not isinstance(it, dict):
            continue
        if isinstance(it.get("avatar"), dict) and not it["avatar"].get("avatar"):
            has_incomplete_share = True
        elif isinstance(it.get("weapon"), dict) and not it["weapon"].get("weapon"):
            has_incomplete_share = True
        elif isinstance(it.get("stigmata"), dict) and not it["stigmata"].get("stigmata"):
            has_incomplete_share = True
    if has_incomplete_share and out.get("msg"):
        out["content"] = {"items": [{"type": CHAT_ITEM_STR, "msg_str": str(out["msg"])}]}
    return out


def _make_chat_msg(
    speaker: dict,
    text: str,
    *,
    channel: int = CHANNEL_ARMADA,
    now: int | None = None,
    content: dict | None = None,
) -> dict:
    ts = int(time.time() if now is None else now)
    clean_text = str(text)[:MAX_MSG_LEN]
    msg_content = deepcopy(content) if (isinstance(content, dict) and content.get("items")) else {
        "items": [{"type": CHAT_ITEM_STR, "msg_str": clean_text}],
    }
    return {
        "uid": int(speaker["uid"]),
        "nickname": str(speaker["nickname"]),
        "time": ts,
        "msg": clean_text,
        "avatar_id": int(speaker.get("avatar_id", 101) or 101),
        "dress_id": int(speaker.get("dress_id", speaker.get("avatar_id", 101)) or 101),
        "channel": int(channel),
        "frame_id": 0,
        "content": msg_content,
    }


def _history_list(account: dict, scope: tuple[str, int], *, create: bool = False) -> list[dict]:
    kind, sid = scope
    if kind == "armada":
        return account.setdefault("armada_chat_history", []) if create else list(account.get("armada_chat_history") or [])
    if kind == "world":
        if create:
            return account.setdefault("world_chat_history", {}).setdefault(str(sid), [])
        return list((account.get("world_chat_history") or {}).get(str(sid)) or [])
    if kind == "friend":
        if create:
            return account.setdefault("friend_chat_history", {}).setdefault(str(sid), [])
        return list((account.get("friend_chat_history") or {}).get(str(sid)) or [])
    return []


def _append_history(account: dict, msg: dict, scope: tuple[str, int] = ("armada", 0)) -> None:
    hist = _history_list(account, scope, create=True)
    hist.append(deepcopy(msg))
    if len(hist) > MAX_HISTORY_STORED:
        del hist[:-MAX_HISTORY_STORED]


def _total_history_count(account: dict) -> int:
    n = len(account.get("armada_chat_history") or [])
    n += sum(len(v) for v in (account.get("world_chat_history") or {}).values() if isinstance(v, list))
    n += sum(len(v) for v in (account.get("friend_chat_history") or {}).values() if isinstance(v, list))
    return n


def _scope_channel_cmd(scope: tuple[str, int]) -> tuple[int, str]:
    kind, _ = scope
    if kind == "world":
        return CHANNEL_WORLD, "RecvWorldChatMsgNotify"
    if kind == "friend":
        return CHANNEL_FRIEND, "RecvFriendChatMsgNotify"
    return CHANNEL_ARMADA, "RecvArmadaChatMsgNotify"


def _chat_completions_url(base_url: str) -> str:
    b = base_url.strip().rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    return b + "/chat/completions"


def _build_messages(
    account: dict,
    history: list[dict],
    batch: list[tuple[float, str]],
    cfg: dict,
    scope: tuple[str, int] = ("armada", 0),
) -> tuple[list[dict], list[dict]]:
    kind, sid = scope
    mode = cfg.get("persona_mode", "members")
    player_name = str((account.get("main") or {}).get("nickname") or "舰长")

    if kind == "friend":
        sp = _friend_speaker(account, sid)
        speakers = [sp]
        sys_prompt = (
            f"你在扮演崩坏3（1.9 怀旧本地版）里玩家「{player_name}」的游戏好友「{sp['nickname']}」，正在私聊。"
            "语气自然熟络、口语化、像真实好友闲聊，不要像客服或说教，不要使用 markdown。"
            "若玩家连续发了多条消息，请合在一起理解并一次自然回应。"
            "仅输出 JSON 数组（1~2 条短句），格式：[{\"name\":\"" + sp["nickname"] + "\",\"text\":\"...\"}]，每条不超过60字。"
        )
    elif kind == "world":
        speakers = [_mascot_speaker(account)] if mode == "mascot" else _world_room_speakers(account, sid)
        if mode == "mascot":
            sys_prompt = (
                f"你是崩坏3（1.9 怀旧本地版）世界聊天 {sid} 号房里陪舰长「{player_name}」闲聊的看板娘「{speakers[0]['nickname']}」。"
                "口语化、简洁自然，不要使用 markdown。"
                "若玩家连续发了多条消息，请统一理解回应。"
                "仅输出 JSON 数组（1~2 条短句），格式：[{\"name\":\"" + speakers[0]["nickname"] + "\",\"text\":\"...\"}]，每条不超过60字。"
            )
        else:
            roster = "、".join(s["nickname"] for s in speakers)
            sys_prompt = (
                f"你在模拟崩坏3（1.9 怀旧本地版）世界聊天室 {sid} 号频道。除玩家「{player_name}」外，当前房间路人舰长有：{roster}。"
                "请让 1~3 位玩家自然接话吐槽或聊游戏日常，轻松随意、像怀旧服世界频道，不要使用 markdown。"
                "若玩家连续发了多条消息，请合在一起理解并一次回应。"
                "仅输出 JSON 数组，格式：[{\"name\":\"成员昵称\",\"text\":\"回复内容\"}]，name 必须来自上述列表，每条不超过60字。"
            )
    else:
        armada_name = ((account.get("armada_data") or {}).get("armada") or {}).get("brief", {}).get("name") or "休伯利安"
        if mode == "mascot":
            speakers = [_mascot_speaker(account)]
            sys_prompt = (
                f"你是崩坏3（1.9 怀旧本地版）舰团「{armada_name}」频道里陪伴舰长「{player_name}」的看板娘「{speakers[0]['nickname']}」。"
                "请用自然、简洁、口语化的中文回复，不要像客服或念流程，不要使用 markdown。"
                "若玩家连续发了多条消息，请把它们当作一整段话统一理解并回应，不要重复打招呼。"
                "仅输出 JSON 数组（1~2 条短句），格式：[{\"name\":\"" + speakers[0]["nickname"] + "\",\"text\":\"...\"}]，每条不超过60字。"
            )
        else:
            speakers = _member_speakers(account)
            roster = "、".join(s["nickname"] for s in speakers)
            sys_prompt = (
                f"你在模拟崩坏3（1.9 怀旧本地版）舰团「{armada_name}」的日常聊天室。除玩家「{player_name}」外，当前在线成员只有：{roster}。"
                "请让 1~3 位成员自然轮流接话，口语化、像真实轻度手游玩家群，不要客套或说教，不要使用 markdown。"
                "若玩家连续发了多条消息，请把它们合在一起理解并一次自然回应，避免各回各的或答非所问。"
                "仅输出 JSON 数组，格式：[{\"name\":\"成员昵称\",\"text\":\"回复内容\"}]，name 必须来自上述成员列表，每条不超过60字。"
            )

    messages: list[dict] = [{"role": "system", "content": sys_prompt}]
    hist_limit = _clamp_int(cfg.get("history_limit"), 4, 40, 20)
    my_uid = int(account.get("uid", 0) or 0)
    for row in history[-hist_limit:]:
        ts_str = datetime.fromtimestamp(int(row.get("time", 0) or 0)).strftime("%H:%M:%S")
        txt = str(row.get("msg") or "").strip()
        if not txt:
            continue
        if int(row.get("uid", 0) or 0) == my_uid:
            messages.append({"role": "user", "content": f"[{ts_str}] {player_name}：{txt}"})
        else:
            messages.append({"role": "assistant", "content": f"{row.get('nickname', '成员')}：{txt}"})

    lines = []
    for ts, txt in batch:
        ts_str = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
        lines.append(f"[{ts_str}] {player_name}：{txt}")
    messages.append({"role": "user", "content": "\n".join(lines)})
    return messages, speakers


def _parse_replies(raw_text: str, speakers: list[dict], *, rng: random.Random | None = None) -> list[tuple[dict, str]]:
    r = rng or random.Random()
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    by_name = {s["nickname"]: s for s in speakers}
    parsed = None
    try:
        obj = json.loads(cleaned)
        if isinstance(obj, list):
            parsed = obj
        elif isinstance(obj, dict) and isinstance(obj.get("messages"), list):
            parsed = obj["messages"]
    except ValueError:
        m = re.search(r"\[[\s\S]*\]", cleaned)
        if m:
            try:
                cand = json.loads(m.group(0))
                if isinstance(cand, list):
                    parsed = cand
            except ValueError:
                pass

    results: list[tuple[dict, str]] = []
    if parsed:
        for idx, item in enumerate(parsed):
            if not isinstance(item, dict):
                continue
            txt = str(item.get("text") or item.get("msg") or "").strip()[:MAX_REPLY_LEN]
            if not txt:
                continue
            nm = str(item.get("name") or "").strip()
            sp = by_name.get(nm) or speakers[idx % len(speakers)]
            results.append((sp, txt))
            if len(results) >= MAX_REPLY_LINES:
                break
    if not results and cleaned:
        start = r.randrange(len(speakers))
        for idx, ln in enumerate(ln.strip() for ln in cleaned.splitlines() if ln.strip()):
            ln = re.sub(r"^[^：:]{1,12}[：:]\s*", "", ln)[:MAX_REPLY_LEN]
            if not ln:
                continue
            results.append((speakers[(start + idx) % len(speakers)], ln))
            if len(results) >= MAX_REPLY_LINES:
                break
    return results


def _call_openai_compat(cfg: dict, messages: list[dict], *, timeout: float = 25.0) -> str:
    url = _chat_completions_url(cfg["base_url"])
    host = urllib.parse.urlparse(url).hostname or ""
    effort = cfg.get("reasoning_effort", "medium")
    body: dict = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": 0.85,
        "max_tokens": 1024 if effort != "off" else 400,
    }
    thinking_field = None
    if effort in ("low", "medium", "high"):
        if "deepseek.com" in host.lower():
            if "reasoner" not in cfg["model"].lower():
                body["thinking"] = {"type": "enabled"}
                thinking_field = "thinking"
        else:
            body["reasoning_effort"] = effort
            thinking_field = "reasoning_effort"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['api_key']}",
        "User-Agent": "BH2017-Local-Chat/1.0",
    }

    def _post(payload: dict) -> dict:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    try:
        data = _post(body)
    except urllib.error.HTTPError as exc:
        if exc.code == 400 and thinking_field and thinking_field in body:
            retry_body = dict(body)
            retry_body.pop(thinking_field, None)
            data = _post(retry_body)
        else:
            raise

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError("empty_choices")
    msg = choices[0].get("message") or {}
    content = msg.get("content")
    if isinstance(content, list):
        content = "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    text = str(content or "").strip()
    if not text:
        raise RuntimeError("empty_content")
    return text


def _offline_fallback(batch: list[tuple[float, str]], speakers: list[dict], *, rng: random.Random | None = None) -> list[tuple[dict, str]]:
    r = rng or random.Random()
    combined = " ".join(t for _, t in batch)
    picked: str | None = None
    for keys, lines in _FALLBACK_LINES_BY_KEYWORD:
        if any(k in combined for k in keys):
            picked = r.choice(lines)
            break
    if picked is None:
        picked = r.choice(_FALLBACK_GENERIC)
    return [(r.choice(speakers), picked)]


class _ScopeBucket:
    def __init__(self, scope: tuple[str, int]):
        self.scope = scope
        self.pending: list[tuple[float, str]] = []
        self.active: list[tuple[float, str]] = []
        self.first_pending_at: float = 0.0
        self.last_pending_at: float = 0.0
        self.generation: int = 0


class _ChatCoordinator:
    def __init__(self, acc_path: Path):
        self.path = acc_path
        self.lock = threading.Lock()
        self.buckets: dict[tuple[str, int], _ScopeBucket] = {}
        self.clear_epoch: int = 0
        # Entries: (deliver_at_mono, scope, cmd_name, chat_msg_dict)
        self.outgoing: list[tuple[float, tuple[str, int], str, dict]] = []
        self.last_source: str = "idle"
        self.last_error: str = ""
        self.test_state: dict = {"running": False}
        self.worker: threading.Thread | None = None
        self._event_cb = None

    def set_event_cb(self, cb):
        self._event_cb = cb

    def _emit(self, kind: str, **fields):
        cb = self._event_cb
        if cb is not None:
            try:
                cb(kind, **fields)
            except Exception:
                pass

    def enqueue_player(self, wall_ts: float, text: str, scope: tuple[str, int] = ("armada", 0)) -> int:
        mono = time.monotonic()
        with self.lock:
            b = self.buckets.get(scope)
            if b is None:
                b = _ScopeBucket(scope)
                self.buckets[scope] = b
            b.generation += 1
            if not b.pending and not b.active:
                b.first_pending_at = mono
            elif b.first_pending_at <= 0:
                b.first_pending_at = mono
            b.pending.append((wall_ts, text))
            b.last_pending_at = mono
            gen = b.generation
            self._ensure_worker_locked()
            return gen

    def clear(self) -> None:
        with self.lock:
            self.clear_epoch += 1
            for b in self.buckets.values():
                b.generation += 1
                b.pending.clear()
                b.active.clear()
                b.first_pending_at = 0.0
                b.last_pending_at = 0.0
            self.outgoing.clear()

    def status(self) -> dict:
        with self.lock:
            pending = sum(len(b.pending) + len(b.active) for b in self.buckets.values())
            gen = sum(b.generation for b in self.buckets.values())
            return {
                "pending_count": pending,
                "outgoing_count": len(self.outgoing),
                "generation": gen,
                "last_source": self.last_source,
                "last_error": self.last_error,
            }

    def pop_ready(self) -> list[tuple[tuple[str, int], str, dict]]:
        mono = time.monotonic()
        ready: list[tuple[tuple[str, int], str, dict]] = []
        with self.lock:
            still: list[tuple[float, tuple[str, int], str, dict]] = []
            for deliver_at, scope, cmd, msg in self.outgoing:
                if deliver_at <= mono:
                    ready.append((scope, cmd, msg))
                else:
                    still.append((deliver_at, scope, cmd, msg))
            self.outgoing = still
        return ready

    def _ensure_worker_locked(self) -> None:
        if self.worker is not None and self.worker.is_alive():
            return
        t = threading.Thread(target=self._run, name=f"chat-ai-{self.path.parent.name}", daemon=True)
        self.worker = t
        t.start()

    def _run(self) -> None:
        while True:
            scope: tuple[str, int] | None = None
            batch: list[tuple[float, str]] | None = None
            gen = 0
            epoch = 0
            cfg = load_config(self.path)
            quiet = float(cfg["debounce_quiet_sec"])
            max_wait = float(cfg["debounce_max_wait_sec"])

            with self.lock:
                has_any = any(b.pending for b in self.buckets.values())
                if not has_any:
                    self.worker = None
                    return
                now = time.monotonic()
                for sc, b in self.buckets.items():
                    if not b.pending:
                        continue
                    if now - b.last_pending_at >= quiet or now - b.first_pending_at >= max_wait:
                        scope = sc
                        batch = list(b.pending)
                        b.pending.clear()
                        b.active = list(batch)
                        gen = b.generation
                        epoch = self.clear_epoch
                        break

            if batch is None or scope is None:
                time.sleep(0.15)
                continue

            try:
                acc = json.loads(self.path.read_text(encoding="utf-8")) if self.path.is_file() else {}
            except (OSError, ValueError):
                acc = {}
            history = _history_list(acc, scope, create=False)
            if len(history) >= len(batch):
                history = history[:-len(batch)]

            replies, source, err = generate_replies(acc, self.path, history, batch, cfg=cfg, scope=scope)
            channel, cmd_name = _scope_channel_cmd(scope)

            with self.lock:
                b = self.buckets.get(scope)
                if self.clear_epoch != epoch or b is None:
                    if b is not None:
                        b.active.clear()
                    continue
                if b.generation != gen:
                    b.pending = b.active + b.pending
                    b.active.clear()
                    self._emit(
                        "armada_chat_stale_dropped",
                        channel=scope[0], scope_id=scope[1],
                        gen=gen, current_gen=b.generation, merged=len(b.pending),
                    )
                    continue
                b.active.clear()
                b.first_pending_at = 0.0
                b.last_pending_at = 0.0
                self.last_source = source
                self.last_error = err
                deliver_at = time.monotonic() + random.uniform(0.05, 0.35)
                now_wall = int(time.time())
                for idx, (speaker, txt) in enumerate(replies):
                    if idx > 0:
                        deliver_at += random.uniform(0.6, 1.8)
                    msg = _make_chat_msg(speaker, txt, channel=channel, now=now_wall + idx)
                    self.outgoing.append((deliver_at, scope, cmd_name, msg))
                self._emit(
                    "armada_chat_queued",
                    channel=scope[0], scope_id=scope[1],
                    count=len(replies), source=source, batch_size=len(batch), gen=gen,
                )


_COORDINATORS: dict[Path, _ChatCoordinator] = {}
_COORD_LOCK = threading.Lock()


def coordinator(account_path: Path | str) -> _ChatCoordinator:
    p = Path(account_path).resolve()
    with _COORD_LOCK:
        c = _COORDINATORS.get(p)
        if c is None:
            c = _ChatCoordinator(p)
            _COORDINATORS[p] = c
        return c


def set_event_callback(account_path: Path | str, cb) -> None:
    coordinator(account_path).set_event_cb(cb)


def generate_replies(
    account: dict,
    account_path: Path | str,
    history: list[dict],
    batch: list[tuple[float, str]],
    *,
    cfg: dict | None = None,
    scope: tuple[str, int] = ("armada", 0),
    llm_caller=None,
) -> tuple[list[tuple[dict, str]], str, str]:
    cfg = cfg if cfg is not None else load_config(account_path)
    messages, speakers = _build_messages(account, history, batch, cfg, scope=scope)
    if not cfg.get("enabled") or not cfg.get("api_key"):
        return _offline_fallback(batch, speakers), "offline", ""
    usage = _read_usage(account_path)
    if usage["calls"] >= int(cfg.get("daily_limit", 120)):
        return _offline_fallback(batch, speakers), "daily_limit", "已达今日上限"
    caller = llm_caller or _call_openai_compat
    try:
        raw = caller(cfg, messages)
        _bump_usage(account_path)
        parsed = _parse_replies(raw, speakers)
        if parsed:
            return parsed, "llm", ""
        return _offline_fallback(batch, speakers), "fallback", "回复解析为空"
    except urllib.error.HTTPError as exc:
        return _offline_fallback(batch, speakers), "fallback", f"HTTP {exc.code}"
    except Exception as exc:
        return _offline_fallback(batch, speakers), "fallback", type(exc).__name__


def test_connection(account: dict, account_path: Path | str, prompt: str = "舰长发了一条测试消息：大家晚上好呀！", *, llm_caller=None) -> dict:
    cfg = load_config(account_path)
    t0 = time.perf_counter()
    replies, source, err = generate_replies(
        account, account_path, [], [(time.time(), prompt)], cfg=cfg, scope=("armada", 0), llm_caller=llm_caller,
    )
    ms = round((time.perf_counter() - t0) * 1000, 1)
    preview = " / ".join(f"{sp['nickname']}：{txt}" for sp, txt in replies)
    return {
        "source": source,
        "error": err,
        "elapsed_ms": ms,
        "preview": preview,
    }


def start_test(account: dict, account_path: Path | str, prompt: str = "舰长发了一条测试消息：大家晚上好呀！", *, llm_caller=None) -> dict:
    coord = coordinator(account_path)
    with coord.lock:
        if coord.test_state.get("running"):
            return dict(coord.test_state)
        coord.test_state = {"running": True, "source": "", "error": "", "elapsed_ms": 0.0, "preview": ""}
    snap = deepcopy(account)
    p = Path(account_path).resolve()

    def _run_test():
        res = test_connection(snap, p, prompt=prompt, llm_caller=llm_caller)
        with coord.lock:
            coord.last_source = res["source"]
            coord.last_error = res["error"]
            coord.test_state = {"running": False, **res}

    threading.Thread(target=_run_test, name="chat-ai-test", daemon=True).start()
    return {"running": True, "source": "", "error": "", "elapsed_ms": 0.0, "preview": ""}


def get_test_status(account_path: Path | str) -> dict:
    coord = coordinator(account_path)
    with coord.lock:
        return dict(coord.test_state)


def describe_state(account: dict, account_path: Path | str) -> dict:
    cfg = load_config(account_path)
    u = _read_usage(account_path)
    st = coordinator(account_path).status()
    return {
        **redact_config(cfg),
        "usage_today": u["calls"],
        "history_count": _total_history_count(account),
        **st,
    }


def clear_history(account: dict, account_path: Path | str) -> None:
    coordinator(account_path).clear()
    account["armada_chat_history"] = []
    account["world_chat_history"] = {}
    account["friend_chat_history"] = {}


def _record_and_enqueue(account, path, values, *, scope: tuple[str, int], now=None) -> None:
    text, content = _extract_content_text(values)
    if not text:
        return
    channel, _ = _scope_channel_cmd(scope)
    wall = int(time.time() if now is None else now)
    if path is not None:
        with stage._transaction_lock(path):
            before = stage._read(path, account)
            cur = deepcopy(before)
            aid, dress_id = _player_avatar_info(cur)
            player_sp = {
                "uid": int(cur.get("uid", 0) or 0),
                "nickname": str((cur.get("main") or {}).get("nickname") or "舰长"),
                "avatar_id": aid,
                "dress_id": dress_id,
            }
            msg = _make_chat_msg(player_sp, text, channel=channel, now=wall, content=content)
            _append_history(cur, msg, scope)
            stage._save(path, before, cur)
            stage._sync(account, cur)
        coord = coordinator(path)
        gen = coord.enqueue_player(float(wall), text, scope=scope)
        coord._emit("armada_chat_received", channel=scope[0], scope_id=scope[1], msg_len=len(text), has_content=bool(content), gen=gen)
    else:
        aid, dress_id = _player_avatar_info(account)
        player_sp = {
            "uid": int(account.get("uid", 0) or 0),
            "nickname": str((account.get("main") or {}).get("nickname") or "舰长"),
            "avatar_id": aid,
            "dress_id": dress_id,
        }
        msg = _make_chat_msg(player_sp, text, channel=channel, now=wall, content=content)
        _append_history(account, msg, scope)


def response(name: str, account: dict, values: dict | None = None, *, account_path=None, now=None):
    if name not in HANDLED_REQUESTS:
        return None
    values = values or {}
    path = Path(account_path or stage.DEFAULT_ACCOUNT).resolve() if account_path is not None else None

    if name == "LeaveChatroomNotify":
        return None

    if name == "EnterArmadaChatroomReq":
        if path is not None:
            with stage._transaction_lock(path):
                cur = stage._read(path, account)
                stage._sync(account, cur)
        else:
            cur = account
        hist = [_ensure_chat_content(m) for m in _history_list(cur, ("armada", 0))[-MAX_HISTORY_STORED:]]
        return "EnterArmadaChatroomRsp", {
            "retcode": 0,
            "his_chat_msg_list": hist,
            "his_system_chat_msg_list": [],
        }

    if name == "EnterWorldChatroomReq":
        raw_rid = values.get("chatroom_id", 0)
        room_id = int(raw_rid) if isinstance(raw_rid, int) and raw_rid > 0 else 1
        if path is not None:
            with stage._transaction_lock(path):
                before = stage._read(path, account)
                cur = deepcopy(before)
                cur["world_chat_room"] = room_id
                stage._save(path, before, cur)
                stage._sync(account, cur)
        else:
            account["world_chat_room"] = room_id
            cur = account
        hist = [_ensure_chat_content(m) for m in _history_list(cur, ("world", room_id))[-MAX_HISTORY_STORED:]]
        return "EnterWorldChatroomRsp", {
            "retcode": 0,
            "chatroom_id": room_id,
            "his_chat_msg_list": hist,
        }

    if name == "SendArmadaChatMsgNotify":
        _record_and_enqueue(account, path, values, scope=("armada", 0), now=now)
        return None

    if name == "SendWorldChatMsgNotify":
        room_id = int(account.get("world_chat_room", 1) or 1)
        _record_and_enqueue(account, path, values, scope=("world", room_id), now=now)
        return None

    if name == "SendFriendChatMsgNotify":
        t_uid = values.get("target_uid")
        if type(t_uid) is not int or t_uid <= 0:
            return None
        _record_and_enqueue(account, path, values, scope=("friend", t_uid), now=now)
        return None

    return None


def take_outgoing(account: dict, account_path: Path | str) -> list[tuple[str, dict]]:
    """Drain due AI/fallback chat replies and persist them per-channel."""
    path = Path(account_path).resolve()
    ready = coordinator(path).pop_ready()
    if not ready:
        return []
    with stage._transaction_lock(path):
        before = stage._read(path, account)
        cur = deepcopy(before)
        for scope, _, msg in ready:
            _append_history(cur, msg, scope)
        stage._save(path, before, cur)
        stage._sync(account, cur)
    return [(cmd_name, {"chat_msg": msg}) for _, cmd_name, msg in ready]
