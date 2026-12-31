"""Guards for the Lua resources shipped with all three live challenges."""
from pathlib import Path
import re
import unittest


ASSETS = Path(__file__).resolve().parents[1] / "packager" / "social_armada_assets"


def script(index):
    return (ASSETS / f"activity_annual_bossrush_{index}.lua").read_text(encoding="utf-8")


class ArenaTests(unittest.TestCase):
    def test_only_the_mechanical_theme_uses_the_giant(self):
        for index in (1, 2):
            self.assertNotIn('"BossTitan"', script(index))
        self.assertEqual(script(3).count('"BossTitan"'), 1)

    def test_mechanical_section_transition(self):
        source = script(3)
        first, final = re.split(r'\bsection_2\s*=\s*\{', source)
        self.assertIn('stage = "Memory_MainDatabase_MP_01_Raid_06"', first)
        self.assertIn('stage = "ME_Inside_Platform_Boss"', final)
        self.assertIn('born = "Spawn12"', final)
        self.assertNotIn('"BossTitan"', first)
        self.assertNotIn('AreaD_P', final)
        self.assertIn('nextSectionName = "section_2"', first)
        self.assertEqual(source.count('"count_down"'), 1)
        self.assertEqual(source.count('"count_begin"'), 2)
        self.assertEqual(source.count('result = "win"'), 1)
        order = ('"count_down", 300', '"count_begin"', '"RobotLauncher"', '"wait_die"',
                 '"RobotTitan"', '"wait_die"', '"count_pause"', '"remove_all_barrier"',
                 '"force_section_end"', '"BossTitan", 1, "BossBorn", uniqueID = 25',
                 'checkOutsideWall = false', '"set_camera_focus", target = "BossFinal"',
                 '"count_begin"', '"wait_die"', '"count_stop"', 'result = "win"')
        position = 0
        for step in order:
            position = source.index(step, position) + len(step)
        self.assertEqual(final.count('target_point = "Spawn10"'), 2)
        self.assertNotIn('target_monster = "BossFinal"', final)
