"""A persisted UP deadline must remain reachable despite a full rare cap."""
import unittest
from unittest.mock import patch

import server19_gacha_policy as policy


class UpCapTests(unittest.TestCase):
    def themes(self):
        # The source policy predates the rotation overlay installed during build.
        if not hasattr(policy, 'rotation'):
            yield 3, None, ('weapon', 20464, 1, 1)
            yield 5, None, ('avatar_card', policy.UP_CARD, 1, 1)
            return
        for key, theme in policy.rotation.THEMES.items():
            kind, item_id, _ = theme['items'][0]  # featured weapon or S-rank card
            yield theme['channel'], key, (kind, item_id, 1, 1)

    def test_due_up_wins_but_ordinary_draw_stays_capped(self):
        for channel, theme, up in self.themes():
            with self.subTest(channel=channel, theme=theme):
                rare, common = ('S', 'A') if channel == 5 else ('GEAR5', 'GEAR4')
                account = {'gacha_runtime': {'rotation': {str(channel): theme}}} if theme else {}
                state = dict(since_up=199, since_rare=4, since_common=2,
                             recent=[rare, rare])
                pools = {rare: [up], common: [('material', 1, 0, 1)]}
                with patch.object(policy, 'state', return_value=state), \
                     patch.object(policy, 'choices', return_value=pools), \
                     patch.object(policy, 'catalog', return_value=({}, {}, {}, {})):
                    self.assertEqual(policy.select(account, channel), up)
                    state['since_up'] = 0
                    self.assertEqual(policy.select(account, channel), pools[common][0])


if __name__ == '__main__':
    unittest.main()
