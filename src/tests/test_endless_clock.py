import unittest
from datetime import datetime
from zoneinfo import ZoneInfoNotFoundError

from server19_endless_clock import calendar, effective_now, reset_group, tick


def ts(value):
    return int(datetime.fromisoformat(value + '+08:00').timestamp())


class EndlessClockTests(unittest.TestCase):
    def test_calendar_changes_at_shanghai_0400(self):
        thursday = ts('2026-12-10T04:00:00')
        monday = ts('2026-12-14T04:00:00')
        next_thursday = ts('2026-12-17T04:00:00')
        next_monday = ts('2026-12-21T04:00:00')
        try:
            calendar(monday)
        except ZoneInfoNotFoundError:
            self.skipTest('requires Asia/Shanghai timezone data')
        for now, expected in (
            (monday - 1, (thursday, monday)),
            (monday, (monday, next_thursday)),
            (next_thursday - 1, (monday, next_thursday)),
            (next_thursday, (next_thursday, next_monday)),
        ):
            with self.subTest(now=now):
                self.assertEqual(calendar(now), expected)

    def test_legacy_season_prevents_reentry_after_rollback(self):
        now = ts('2026-12-10T13:00:00')
        begin = ts('2026-12-14T04:00:00')
        end = ts('2026-12-17T04:00:00')
        account = {'endless_runtime': {'begin': begin, 'end': end}}
        self.assertEqual(effective_now(account, now), begin)

    def test_future_world_sample_outside_saved_season_is_discarded(self):
        now = ts('2026-12-17T12:00:00')
        begin = ts('2026-12-14T04:00:00')
        end = ts('2026-12-17T04:00:00')
        for world_time in (None, end, end + 100 * 86400):
            with self.subTest(world_time=world_time):
                state = {'begin': begin, 'end': end, 'world_time': world_time}
                self.assertEqual(effective_now({'endless_runtime': state}, now), now)
        self.assertEqual(effective_now({}, now), now)

    def test_tick_advances_world_time_independently_of_player_activity(self):
        state = {'begin': 100, 'end': 2000}
        self.assertEqual(tick(state, 200, 'first'), 0)
        self.assertEqual(tick(state, 320, 'first'), 120)
        self.assertEqual(tick(state, 441, 'first'), 120)
        self.assertEqual(tick(state, 451, 'first'), 130)
        self.assertEqual(tick(state, 500), 130)
        self.assertEqual(state['world_time'], 500)
        self.assertEqual(tick(state, 550, 'first'), 130)
        self.assertEqual(tick(state, 560, 'second'), 130)
        self.assertEqual(tick(state, 570, 'second'), 140)

    def test_rollback_preserves_both_clocks_without_recounting(self):
        state = {'begin': 100, 'end': 2000}
        tick(state, 200, 'session')
        self.assertEqual(tick(state, 220, 'session'), 20)
        self.assertEqual(effective_now({'endless_runtime': state}, 210), 220)
        self.assertEqual(tick(state, 210, 'session'), 20)
        self.assertEqual(state['world_time'], 220)
        self.assertEqual(tick(state, 220, 'session'), 20)
        self.assertEqual(tick(state, 230, 'session'), 30)

    def test_group_reset_keeps_player_and_season_clock_records(self):
        preserved = {
            'begin': 100, 'end': 2000, 'group': 4, 'progress': 33,
            'max_progress': 33, 'items': {'70001': 1}, 'claimed_floors': [33],
            'top_floor_reached': True, 'world_time': 800, 'interaction_time': 20,
            'interaction_session_id': 'session', 'interaction_sample_time': 800,
        }
        state = dict(
            preserved, bots=[{'progress': 10}], wars=[{'item_id': 70001}],
            bombs=[{'bot': 1}], bot_penalties={'1': 1}, cooldowns={'900000001': 900},
            progress_time=700, best_floor33_seconds=30, last_end={'digest': 'old'},
            display_temperature=12345, climate_opponents=[{}], simulated_war_sequence=3,
            next_simulated_war=900, entry_war_count=1,
        )

        reset_group(state)

        self.assertEqual(state, dict(preserved, bots=[], wars=[], bombs=[], bot_penalties={},
                                     cooldowns={}, progress_time=800, last_end=None))
        self.assertEqual(tick(state, 805, 'session'), 25)


if __name__ == '__main__':
    unittest.main()
