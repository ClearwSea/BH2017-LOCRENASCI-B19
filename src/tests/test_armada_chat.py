"""Unit tests for Armada chatroom backend (debounce, stale discard, personas, privacy)."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

SRC = Path(__file__).resolve().parents[1]
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import server19_armada_chat as chat


def _make_account(tmp_dir: Path) -> tuple[dict, Path]:
    acc = {
        "schema": 1,
        "uid": 1024,
        "main": {"nickname": "测试舰长", "level": 50, "assistant_avatar_id": 201},
        "avatar_list": [{"avatar_id": 201, "star": 2, "level": 40, "dress_id": 201}],
        "armada_data": {
            "status": 4,
            "armada": {
                "brief": {"id": 9001, "name": "测试舰团"},
                "member_list": [
                    {"uid": 1024, "brief_data": {"nickname": "测试舰长", "avatar_id": 201, "dress_id": 201}},
                    {"uid": 800000001, "brief_data": {"nickname": "阿琳", "avatar_id": 101, "dress_id": 101}},
                    {"uid": 800000002, "brief_data": {"nickname": "小白", "avatar_id": 301, "dress_id": 301}},
                ],
            },
        },
    }
    p = tmp_dir / "account.json"
    p.write_text(json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
    return acc, p


class ArmadaChatTests(unittest.TestCase):
    def test_config_privacy_and_redaction(self):
        with tempfile.TemporaryDirectory() as td:
            acc, p = _make_account(Path(td))
            cfg = chat.save_config(p, {
                "enabled": True,
                "base_url": "https://api.example.com",
                "model": "test-flash",
                "api_key": "sk-secret-value-9876",
                "reasoning_effort": "medium",
                "persona_mode": "members",
                "debounce_quiet_sec": 0.6,
                "debounce_max_wait_sec": 2.0,
            })
            self.assertEqual(cfg["api_key"], "sk-secret-value-9876")
            red = chat.redact_config(cfg)
            self.assertTrue(red["has_api_key"])
            self.assertEqual(red["api_key_hint"], "****9876")
            self.assertNotIn("api_key", red)
            self.assertNotIn("sk-secret-value-9876", p.read_text(encoding="utf-8"))

            # Empty api_key patch keeps existing key.
            cfg2 = chat.save_config(p, {"model": "test-flash-2", "api_key": ""})
            self.assertEqual(cfg2["api_key"], "sk-secret-value-9876")
            self.assertEqual(cfg2["model"], "test-flash-2")

            # Explicit clear removes key.
            cfg3 = chat.save_config(p, {"clear_api_key": True})
            self.assertEqual(cfg3["api_key"], "")

    def test_enter_send_and_offline_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            acc, p = _make_account(Path(td))
            chat.save_config(p, {"enabled": False, "debounce_quiet_sec": 0.5, "debounce_max_wait_sec": 1.0})
            rsp_name, vals = chat.response("EnterArmadaChatroomReq", acc, {}, account_path=p)
            self.assertEqual(rsp_name, "EnterArmadaChatroomRsp")
            self.assertEqual(vals["retcode"], 0)
            self.assertEqual(vals["his_chat_msg_list"], [])

            res = chat.response("SendArmadaChatMsgNotify", acc, {"msg": "大家早安呀"}, account_path=p, now=1700000000)
            self.assertIsNone(res, "Sender bubble is rendered optimistically by 1.9 client")
            self.assertEqual(acc["armada_chat_history"][-1]["msg"], "大家早安呀")
            self.assertEqual(acc["armada_chat_history"][-1]["channel"], chat.CHANNEL_ARMADA)

            # Rich content share (single-dict `items` as returned by server19_protocol.decode_message)
            res_rich = chat.response("SendArmadaChatMsgNotify", acc, {
                "chat_msg": {"content": {"items": {"type": 4, "avatar": {"id": 101}}}},
            }, account_path=p, now=1700000001)
            self.assertIsNone(res_rich)
            self.assertIn("领域装·白练", acc["armada_chat_history"][-1]["msg"])
            self.assertIn("content", acc["armada_chat_history"][-1])

            # Wait for debounce + offline fallback reply.
            pushed = []
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and not pushed:
                pushed.extend(chat.take_outgoing(acc, p))
                time.sleep(0.08)
            self.assertGreaterEqual(len(pushed), 1)
            self.assertEqual(pushed[0][0], "RecvArmadaChatMsgNotify")
            self.assertEqual(pushed[0][1]["chat_msg"]["content"]["items"][0]["type"], chat.CHAT_ITEM_STR)
            self.assertTrue(pushed[0][1]["chat_msg"]["content"]["items"][0]["msg_str"])
            self.assertIn("早", pushed[0][1]["chat_msg"]["msg"])

            # History persists both player messages + AI/fallback message, and
            # incomplete share items are downgraded to readable text summaries on replay.
            _, enter2 = chat.response("EnterArmadaChatroomReq", acc, {}, account_path=p)
            self.assertEqual(len(enter2["his_chat_msg_list"]), 3)
            replayed_share = enter2["his_chat_msg_list"][1]
            self.assertEqual(replayed_share["content"]["items"][0]["type"], chat.CHAT_ITEM_STR)
            self.assertIn("领域装·白练", replayed_share["content"]["items"][0]["msg_str"])

            # Clear cancels queue and history.
            chat.clear_history(acc, p)
            self.assertEqual(acc["armada_chat_history"], [])

    def test_multi_message_debounce_merges_into_one_turn(self):
        with tempfile.TemporaryDirectory() as td:
            acc, p = _make_account(Path(td))
            chat.save_config(p, {
                "enabled": True,
                "api_key": "sk-dummy-123456",
                "debounce_quiet_sec": 0.5,
                "debounce_max_wait_sec": 2.5,
                "persona_mode": "members",
            })
            calls = []
            orig = chat._call_openai_compat

            def fake_llm(cfg, messages, timeout=25.0):
                calls.append(messages)
                return '[{"name":"阿琳","text":"一起冲！"},{"name":"小白","text":"我带辅助"}]'

            chat._call_openai_compat = fake_llm
            try:
                chat.response("SendArmadaChatMsgNotify", acc, {"msg": "今晚有人打boss吗"}, account_path=p, now=1700000100)
                time.sleep(0.15)
                chat.response("SendArmadaChatMsgNotify", acc, {"msg": "我山吹刚升S"}, account_path=p, now=1700000101)
                time.sleep(0.15)
                chat.response("SendArmadaChatMsgNotify", acc, {"msg": "顺便声望换啥"}, account_path=p, now=1700000102)

                # Wait for merged reply push (up to 4s because jitter spacing).
                pushed = []
                deadline = time.monotonic() + 4.5
                while time.monotonic() < deadline and len(pushed) < 2:
                    pushed.extend(chat.take_outgoing(acc, p))
                    time.sleep(0.08)

                self.assertEqual(len(calls), 1, "Three rapid messages must merge into a single LLM turn")
                last_user = calls[0][-1]["content"]
                self.assertIn("今晚有人打boss吗", last_user)
                self.assertIn("我山吹刚升S", last_user)
                self.assertIn("顺便声望换啥", last_user)
                self.assertEqual(len(pushed), 2)
                self.assertEqual([m[1]["chat_msg"]["nickname"] for m in pushed], ["阿琳", "小白"])
            finally:
                chat._call_openai_compat = orig

    def test_stale_inflight_reply_discarded_and_remerged(self):
        with tempfile.TemporaryDirectory() as td:
            acc, p = _make_account(Path(td))
            chat.save_config(p, {
                "enabled": True,
                "api_key": "sk-dummy-654321",
                "debounce_quiet_sec": 0.5,
                "debounce_max_wait_sec": 2.0,
                "persona_mode": "mascot",
            })
            entered_first = threading.Event()
            release_first = threading.Event()
            calls = []
            orig = chat._call_openai_compat

            def fake_llm(cfg, messages, timeout=25.0):
                idx = len(calls)
                calls.append(messages[-1]["content"])
                if idx == 0:
                    entered_first.set()
                    release_first.wait(timeout=2.0)
                    return '[{"name":"芽衣","text":"STALE_REPLY"}]'
                return '[{"name":"芽衣","text":"FRESH_COMBINED_REPLY"}]'

            chat._call_openai_compat = fake_llm
            try:
                chat.response("SendArmadaChatMsgNotify", acc, {"msg": "第一句"}, account_path=p, now=1700000200)
                self.assertTrue(entered_first.wait(timeout=2.0))
                # Send follow-up WHILE first LLM call is still in flight!
                chat.response("SendArmadaChatMsgNotify", acc, {"msg": "第二句补充"}, account_path=p, now=1700000201)
                release_first.set()

                pushed = []
                deadline = time.monotonic() + 4.0
                while time.monotonic() < deadline and not pushed:
                    pushed.extend(chat.take_outgoing(acc, p))
                    time.sleep(0.08)

                self.assertEqual(len(calls), 2)
                self.assertIn("第一句", calls[1])
                self.assertIn("第二句补充", calls[1])
                self.assertEqual(len(pushed), 1)
                self.assertEqual(pushed[0][1]["chat_msg"]["msg"], "FRESH_COMBINED_REPLY")
                self.assertEqual(pushed[0][1]["chat_msg"]["nickname"], "芽衣")
            finally:
                chat._call_openai_compat = orig

    def test_parse_fenced_json_and_plaintext_fallback(self):
        speakers = [
            {"uid": 1, "nickname": "阿琳", "avatar_id": 101, "dress_id": 101},
            {"uid": 2, "nickname": "小白", "avatar_id": 301, "dress_id": 301},
        ]
        res = chat._parse_replies('```json\n[{"name":"小白","text":"你好"}]\n```', speakers)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0][0]["nickname"], "小白")
        res2 = chat._parse_replies("阿琳：第一行\n小白：第二行", speakers)
        self.assertEqual(len(res2), 2)

    def test_world_rooms_and_friend_private_chat(self):
        with tempfile.TemporaryDirectory() as td:
            acc, p = _make_account(Path(td))
            acc["friend_list"] = [
                {"uid": 21001, "nickname": "默认好友甲", "avatar_id": 102, "dress_id": 102},
            ]
            p.write_text(json.dumps(acc, ensure_ascii=False, indent=2), encoding="utf-8")
            chat.save_config(p, {"enabled": False, "debounce_quiet_sec": 0.5, "debounce_max_wait_sec": 1.0})

            # Enter World Room 7, send msg, verify isolated room history & RecvWorldChatMsgNotify
            rn, r7 = chat.response("EnterWorldChatroomReq", acc, {"chatroom_id": 7}, account_path=p)
            self.assertEqual(rn, "EnterWorldChatroomRsp")
            self.assertEqual(r7["chatroom_id"], 7)
            self.assertEqual(r7["his_chat_msg_list"], [])
            chat.response("SendWorldChatMsgNotify", acc, {"msg": "7号房早安"}, account_path=p, now=1700000300)

            pushed = []
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and not pushed:
                pushed.extend(chat.take_outgoing(acc, p))
                time.sleep(0.08)
            self.assertGreaterEqual(len(pushed), 1)
            self.assertEqual(pushed[0][0], "RecvWorldChatMsgNotify")
            self.assertEqual(pushed[0][1]["chat_msg"]["channel"], chat.CHANNEL_WORLD)

            # Room 8 must be isolated from Room 7!
            _, r8 = chat.response("EnterWorldChatroomReq", acc, {"chatroom_id": 8}, account_path=p)
            self.assertEqual(r8["his_chat_msg_list"], [])
            _, r7b = chat.response("EnterWorldChatroomReq", acc, {"chatroom_id": 7}, account_path=p)
            self.assertEqual(len(r7b["his_chat_msg_list"]), 2)

            # Friend 1-on-1 private chat must use target friend's exact nickname & avatar
            chat.response("SendFriendChatMsgNotify", acc, {"target_uid": 21001, "msg": "你好呀"}, account_path=p, now=1700000310)
            fpushed = []
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and not fpushed:
                fpushed.extend(chat.take_outgoing(acc, p))
                time.sleep(0.08)
            self.assertGreaterEqual(len(fpushed), 1)
            self.assertEqual(fpushed[0][0], "RecvFriendChatMsgNotify")
            self.assertEqual(fpushed[0][1]["chat_msg"]["channel"], chat.CHANNEL_FRIEND)
            self.assertEqual(fpushed[0][1]["chat_msg"]["uid"], 21001)
            self.assertEqual(fpushed[0][1]["chat_msg"]["nickname"], "默认好友甲")

            # Verify different world rooms get distinct deterministic resident pools
            s7 = {s["uid"] for s in chat._world_room_speakers(acc, 7)}
            s8 = {s["uid"] for s in chat._world_room_speakers(acc, 8)}
            self.assertNotEqual(s7, s8)

    def test_protocol_wire_roundtrip_real_runtime(self):
        import io, zipfile
        apk = Path(r"G:\Platform\Hot-Repo\bh3 2017\release-v0.2.1\work\b19-v050-20261220\device\B19-X86.apk")
        if not apk.is_file():
            self.skipTest("B19-X86.apk not present")
        with tempfile.TemporaryDirectory() as td:
            tdir = Path(td)
            with zipfile.ZipFile(apk) as z:
                with zipfile.ZipFile(io.BytesIO(z.read("assets/runtime.zip"))) as rz:
                    for fn in ("server19_protocol.py", "server19_protocol_schema.json"):
                        (tdir / fn).write_bytes(rz.read(fn))
            sys.path.insert(0, str(tdir))
            try:
                import server19_protocol as proto
                msg = {
                    "uid": 800000001, "nickname": "阿琳", "time": 1700000000,
                    "msg": "测试消息", "avatar_id": 101, "dress_id": 101,
                    "channel": chat.CHANNEL_ARMADA, "frame_id": 0,
                }
                b1 = proto.encode_message("EnterArmadaChatroomRsp", {
                    "retcode": 0, "his_chat_msg_list": [msg], "his_system_chat_msg_list": [],
                })
                d1 = proto.decode_message("EnterArmadaChatroomRsp", b1)
                self.assertEqual(d1["retcode"], 0)
                self.assertEqual(d1["his_chat_msg_list"][0]["msg"], "测试消息")
                b2 = proto.encode_message("RecvArmadaChatMsgNotify", {"chat_msg": msg})
                d2 = proto.decode_message("RecvArmadaChatMsgNotify", b2)
                self.assertEqual(d2["chat_msg"]["channel"], 3)
            finally:
                sys.path.remove(str(tdir))
                sys.modules.pop("server19_protocol", None)


if __name__ == "__main__":
    unittest.main()
