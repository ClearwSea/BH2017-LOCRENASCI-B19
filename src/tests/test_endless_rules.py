import unittest

import server19_endless_rules as rules


class EndlessRulesTests(unittest.TestCase):
    def setUp(self):
        self.ids = [70016, 70001, 70002, 70003, 70008, 70013, 70014, 70015]
        self.catalog = {'item_ids': self.ids[:3] + [70017] + self.ids[3:]}

    def test_eight_floor_cycle_and_initial_inventory(self):
        self.assertEqual(rules.eligible_ids(self.catalog), self.ids)
        self.assertEqual(rules.initial_items(self.catalog), {str(i): 1 for i in self.ids})
        drops = [rules.drop_id(self.catalog, floor) for floor in range(1, 34)]
        self.assertEqual(drops, self.ids * 4 + self.ids[:1])

    def test_retired_item_migration_moves_existing_stock_once(self):
        state = {'items': {'70017': 5, '70015': 2, '70001': 0, '99999': 8}}
        rules.migrate_items(state, self.catalog)
        expected = {'70015': 7, '70001': 0, '99999': 8}
        self.assertEqual(state['items'], expected)
        rules.migrate_items(state, self.catalog)
        self.assertEqual(state['items'], expected)

    def test_no_retired_stock_does_not_add_any_items(self):
        for items in ({'70001': 0}, {'70001': 0, '70017': 0}):
            with self.subTest(items=items):
                state = {'items': items}
                rules.migrate_items(state, self.catalog)
                self.assertEqual(state['items'], {'70001': 0})

    def test_summit_awards_temporary_invisibility_once(self):
        state = {'items': {'70015': 2}}
        self.assertTrue(rules.grant_summit(state, 1000))
        self.assertEqual(state, {'items': {'70015': 2}, 'hidden_until': 1300,
                                 'hidden_item': 70017, 'summit_granted': True})
        self.assertFalse(rules.grant_summit(state, 2000))
        self.assertEqual(state['hidden_until'], 1300)

    def test_summit_keeps_active_longer_invisibility(self):
        state = {'hidden_until': 1700, 'hidden_item': 70015}
        self.assertTrue(rules.grant_summit(state, 1000))
        self.assertEqual((state['hidden_until'], state['hidden_item']), (1700, 70015))
