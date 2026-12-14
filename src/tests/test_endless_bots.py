import hashlib
import json
import random
import unittest

from server19_endless_bots import advance
from server19_endless_rules import SUMMIT_SECONDS, drop_id, initial_items


class EndlessBotTests(unittest.TestCase):
    begin = 1_900_000_000
    end = begin + 3 * 86400
    leaders = ("第二名别凹了？", "差一秒你不凹？", "没第一我睡不着啊！！")
    account = {"uid": 1024}
    catalog = {
        "floors": 33,
        "bot_names": [f"舰长{i}" for i in range(25)],
        "item_ids": [70001, 70002, 70003, 70015, 70016, 70017],
    }

    def period(self, *, group=1, legacy=False):
        s = {
            "begin": self.begin,
            "end": self.end,
            "group": group,
            "items": {"70001": 9},
            "climate_opponents": [
                {"goal": 33 if index == 0 else index, "pace": 0.35 + index / 30}
                for index in range(19)
            ],
        }
        if not legacy:
            s["bots"] = []
        return s

    def advance(self, s, now, catalog=None):
        advance(self.account, s, now, self.catalog if catalog is None else catalog, self.leaders)

    def test_seeded_identity_and_climate_targets(self):
        s = self.period()
        self.advance(s, self.begin)
        digest = hashlib.sha256(f"1024:{self.begin}:1:names".encode()).hexdigest()
        expected = random.Random(int(digest[:12], 16)).sample(self.catalog["bot_names"], 19)
        self.assertEqual([bot["nickname"] for bot in s["bots"]], expected)
        self.assertEqual([bot["uid"] for bot in s["bots"]], list(range(900000000, 900000019)))
        self.assertTrue(all(bot["avatar_id"] == 101 for bot in s["bots"]))
        for bot, opponent in zip(s["bots"], s["climate_opponents"]):
            self.assertEqual((bot["goal"], bot["pace"]), (opponent["goal"], opponent["pace"]))
            self.assertEqual(bot["items"], initial_items(self.catalog))
        self.assertIsNot(s["bots"][0]["items"], s["bots"][1]["items"])

    def test_jump_and_repeated_queries_match_after_json_reload(self):
        direct = self.period()
        stepped = self.period()
        self.advance(direct, self.end)
        for now in range(self.begin, self.end, 2333):
            self.advance(stepped, now)
            stepped = json.loads(json.dumps(stepped))
        self.advance(stepped, self.end)
        self.assertEqual(stepped, direct)
        self.advance(stepped, self.end)
        self.advance(stepped, self.begin)
        self.assertEqual(stepped, direct)

    def test_first_login_floor_events_and_drops_are_fixed(self):
        s = self.period()
        self.advance(s, self.begin)
        bot = s["bots"][0]
        login = bot["first_login_time"]
        first_clear = bot["floor_schedule"][0]
        self.advance(s, login - 1)
        self.assertEqual(bot["last_login_time"], 0)
        self.assertEqual(bot["status"], "waiting")
        self.advance(s, login)
        self.assertEqual(bot["last_login_time"], login)
        self.advance(s, first_clear - 1)
        self.assertEqual(bot["progress"], 0)
        self.advance(s, first_clear)
        self.assertEqual(bot["progress"], 1)
        self.assertEqual(bot["floor_times"], [first_clear])
        self.assertEqual(bot["progress_time"], first_clear)
        self.assertEqual(bot["items"]["70001"], 2)
        self.advance(s, self.end)
        self.assertEqual(bot["progress"], 33)
        self.assertEqual(bot["floor_times"], bot["floor_schedule"])
        self.assertEqual(bot["claimed_floors"], list(range(1, 34)))
        expected_items = initial_items(self.catalog)
        for floor in range(1, 34):
            expected_items[str(drop_id(self.catalog, floor))] += 1
        self.assertEqual(bot["items"], expected_items)
        self.assertEqual(bot["progress_time"], self.begin + round(180 * bot["pace"]))
        self.assertEqual(bot["hidden_until"], bot["floor_times"][-1] + SUMMIT_SECONDS)
        self.assertEqual(s["items"], {"70001": 9})
        self.assertNotIn("hidden_until", s)

    def test_special_leaders_start_at_the_top_and_keep_their_score(self):
        s = self.period(group=7)
        self.advance(s, self.begin)
        leaders = s["bots"][:3]
        self.assertEqual(tuple(bot["nickname"] for bot in leaders), self.leaders)
        self.assertEqual([bot["progress"] for bot in leaders], [33, 33, 33])
        self.assertEqual([bot["floor_times"][0] for bot in leaders], [self.begin] * 3)
        self.assertTrue(all(bot["progress_time"] > self.begin + 50 for bot in leaders))
        self.assertTrue(all(bot["hidden_until"] == self.begin + SUMMIT_SECONDS for bot in leaders))
        settled = json.loads(json.dumps(leaders))
        self.advance(s, self.end)
        self.assertEqual(s["bots"][:3], settled)

        leaders[0]["progress"] = leaders[2]["progress"] = 32
        leaders[1]["progress_time"] = self.begin + 71
        self.advance(s, self.end)
        self.assertEqual(leaders[0]["progress"], 33)
        self.assertEqual(leaders[2]["progress"], 32)
        self.assertEqual(leaders[0]["max_progress"], 33)
        self.assertEqual(leaders[1]["progress_time"], self.begin + 89)

    def test_legacy_progress_matches_or_exceeds_previous_projection(self):
        now = self.begin + (self.end - self.begin) // 2
        late = self.period(legacy=True)
        early = self.period(legacy=True)
        self.advance(early, self.begin)
        self.advance(early, now)
        self.advance(late, now)
        self.assertEqual(late, early)
        for bot, opponent in zip(late["bots"], late["climate_opponents"]):
            old_floor = int(opponent["goal"] * min(1, 0.5 / opponent["pace"]))
            self.assertGreaterEqual(bot["progress"], old_floor)

    def test_legacy_catalog_stops_at_25_without_a_floor_33_reward(self):
        s = self.period()
        self.advance(s, self.end, dict(self.catalog, floors=25))
        bot = s["bots"][0]
        self.assertEqual(bot["max_progress"], 25)
        self.assertEqual(bot["progress_time"], bot["floor_times"][-1])
        self.assertNotIn("summit_granted", bot)

    def test_personalities_distinguish_schedules_with_equal_goals_and_pace(self):
        s = self.period()
        s["climate_opponents"] = [{"goal": 30, "pace": 0.8}] * 19
        self.advance(s, self.begin)
        schedules = {
            bot["personality"]: (bot["first_login_time"], bot["floor_schedule"][14])
            for bot in s["bots"]
        }
        self.assertEqual(len(schedules), 6)
        self.assertEqual(len(set(schedules.values())), 6)
        self.assertLess(schedules["冲榜"], schedules["偷榜"])
        for bot in s["bots"]:
            finish = bot["floor_schedule"][-1]
            if bot["personality"] == "偷榜":
                self.assertGreater(finish, self.begin + (self.end - self.begin) * 9 // 10)
                self.assertLessEqual(finish, self.end)
            else:
                self.assertEqual(finish, self.begin + (self.end - self.begin) * 4 // 5)


if __name__ == "__main__":
    unittest.main()
