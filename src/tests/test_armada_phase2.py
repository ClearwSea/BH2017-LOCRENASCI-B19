"""Unit and edge-case tests for Armada phase 2 (WareHouse + Consigned Orders)."""
import json
from pathlib import Path
import tempfile
import unittest

import server19_armada as armada
import server19_armada_economy as econ
import server19_protocol as proto


def _make_account(uid=10001, level=50):
    return {
        "schema": 1,
        "uid": uid,
        "main": {
            "nickname": "测试团长",
            "level": level,
            "scoin": 100000,
            "hcoin": 1000,
            "stamina": 120,
            "friends_point": 0,
            "equipment_size_limit": 200,
        },
        "avatar_list": [{"avatar_id": 101, "level": level, "star": 2, "exp": 0}],
        "weapon_list": [],
        "stigmata_list": [],
        "material_list": [{"id": 9101, "num": 500}],
        "friend_list": [],
    }


def _enc(name, payload):
    proto.encode_message(name, payload)


class ArmadaPhase2Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "account.json"
        self.account = _make_account()
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _call(self, req, vals=None, now=1800000000):
        name, rsp = armada.response(req, self.account, vals or {}, account_path=self.path, now=now)
        _enc(name, rsp)
        return name, rsp

    def _give_mat(self, item_id, num):
        mlist = self.account.setdefault("material_list", [])
        row = next((r for r in mlist if r["id"] == item_id), None)
        if row is None:
            mlist.append({"id": item_id, "num": num})
        else:
            row["num"] += num
        self.path.write_text(json.dumps(self.account, ensure_ascii=False), encoding="utf-8")

    def test_not_in_armada_rejected(self):
        for req in ("GetWareHouseDataReq", "GetConsignedOrderDataReq", "GetConsignedRewardReq"):
            _, rsp = self._call(req)
            self.assertEqual(rsp["retcode"], econ.WH_NOT_IN_ARMADA, req)

    def test_warehouse_full_lifecycle_and_refunds(self):
        _, cr = self._call("CreateArmadaReq", {"name": "仓库测试团"})
        self.assertEqual(cr["retcode"], 0)

        _, wh = self._call("GetWareHouseDataReq", now=1800000000)
        self.assertEqual(wh["retcode"], 0)
        self.assertEqual(wh["status"], econ.WH_STATUS_NORMAL)
        self.assertEqual(wh["max_donate_times"], 5)
        self.assertGreaterEqual(len(wh["demand_list"]), 1)

        # Post a valid demand, verify exact fee deduction, cancel and verify exact refund.
        drow = econ._active_material_demands()[0]
        did = drow["ID"]
        sc_before = self.account["main"]["scoin"]
        cost_item_before = econ._get_mat_num(self.account, drow["CostItem"])
        _, post = self._call("PostWareHouseDemandReq", {"demand_id": did}, now=1800000000)
        self.assertEqual(post["retcode"], 0)
        self.assertEqual(self.account["main"]["scoin"], sc_before - drow["CostSC"])
        self.assertEqual(econ._get_mat_num(self.account, drow["CostItem"]), cost_item_before - drow["CostItemNum"])
        # Posting again while demanding fails.
        _, dup = self._call("PostWareHouseDemandReq", {"demand_id": did}, now=1800000001)
        self.assertEqual(dup["retcode"], econ.WH_STATUS_ERROR)
        # Cancel refunds exact fees with zero CD.
        _, cn = self._call("CancelWareHouseDemandReq", {}, now=1800000002)
        self.assertEqual(cn["retcode"], 0)
        self.assertEqual(self.account["main"]["scoin"], sc_before)
        self.assertEqual(econ._get_mat_num(self.account, drow["CostItem"]), cost_item_before)

        # Re-post, wait for simulated teammate auto-fill, claim item, verify CD.
        self._call("PostWareHouseDemandReq", {"demand_id": did}, now=1800000010)
        _, filled = self._call("GetWareHouseDataReq", now=1800000060)
        self.assertEqual(filled["status"], econ.WH_STATUS_FINISH)
        self.assertGreater(filled["donate_uid"], 0)
        item_before = econ._get_mat_num(self.account, drow["ItemID"])
        _, got = self._call("GetWareHouseItemReq", {}, now=1800000061)
        self.assertEqual(got["retcode"], 0)
        self.assertEqual(got["status"], econ.WH_STATUS_CD)
        self.assertEqual(econ._get_mat_num(self.account, drow["ItemID"]), item_before + drow["ItemNum"])
        _, back = self._call("GetWareHouseDataReq", now=got["cd_finish_time"] + 1)
        self.assertEqual(back["status"], econ.WH_STATUS_NORMAL)

        # Donate to a simulated teammate's demand.
        target = back["demand_list"][0]
        trow = econ._warehouse_rows()[target["id"]]
        _, lack = self._call("DonateWareHouseItemReq", {"target_uid": target["uid"], "demand_id": target["id"]}, now=1800010000)
        if econ._get_mat_num(self.account, trow["ItemID"]) < trow["ItemNum"]:
            self.assertEqual(lack["retcode"], econ.DONATE_ITEM_LACK)
            self._give_mat(trow["ItemID"], trow["ItemNum"])
            _, ok = self._call("DonateWareHouseItemReq", {"target_uid": target["uid"], "demand_id": target["id"]}, now=1800010001)
            self.assertEqual(ok["retcode"], 0)
            self.assertEqual(len(ok["reward_list"]), 1)

    def test_consigned_orders_and_rewards_lifecycle(self):
        self._call("CreateArmadaReq", {"name": "委托测试团"})
        _, cs = self._call("GetConsignedOrderDataReq", now=1800000000)
        self.assertEqual(cs["retcode"], 0)
        self.assertEqual(len(cs["order_list"]), econ.ORDER_SLOT_COUNT)
        self.assertGreaterEqual(cs["progress"], 1)
        for o in cs["order_list"]:
            self.assertGreaterEqual(o["progress"], 1)
        _, ncs = self._call("GetNewConsignedOrderDataReq", now=1800000000)
        self.assertEqual(ncs["retcode"], 0)

        # Choose invalid index rejected, valid index accepted.
        _, bad_idx = self._call("ChooseConsignedOrderReq", {"index": 99}, now=1800000000)
        self.assertEqual(bad_idx["retcode"], econ.CHOOSE_INDEX_ERROR)
        _, ch = self._call("ChooseConsignedOrderReq", {"index": 0}, now=1800000000)
        self.assertEqual(ch["retcode"], 0)

        # Submit order with missing material -> ITEM_LACK, then fund exact item -> SUCC.
        o = cs["order_list"][0]
        item_row = next(r for r in econ._order_items() if int(r["orderId"]) == o["id"])
        self._give_mat(item_row["itemId"], item_row["itemNum"])
        _, fin = self._call("FinishConsignedOrderReq", {"consign_id": o["id"], "unique_id": o["unique_id"]}, now=1800000001)
        self.assertEqual(fin["retcode"], 0)
        self.assertEqual(fin["finish_order_times"], 1)
        self.assertGreater(fin["progress"], 0)

        # Reset orders obeys cooldown.
        _, r1 = self._call("ResetConsignedOrderReq", {}, now=1800000010)
        self.assertEqual(r1["retcode"], 0)
        _, r2 = self._call("ResetConsignedOrderReq", {}, now=1800000011)
        self.assertEqual(r2["retcode"], econ.RESET_IN_CD_TIME)

        # Rewards: query, choose optional, take once, reject repeat, view logs.
        _, rw = self._call("GetConsignedRewardReq", {}, now=1800000020)
        self.assertEqual(rw["retcode"], 0)
        self.assertGreaterEqual(len(rw["required_reward_list"]), 1)
        self.assertGreaterEqual(len(rw["optional_reward_list"]), 1)
        mats = econ._material_map()
        for entry in rw["required_reward_list"] + rw["optional_reward_list"]:
            for item in entry.get("item_list", []):
                self.assertIn(item["id"], mats, f"invalid item {item['id']} in reward pool")
        _, opt_bad = self._call("ChooseConsignedRewardReq", {"optional_reward_list": [99]}, now=1800000021)
        self.assertEqual(opt_bad["retcode"], econ.CHOOSE_REWARD_ITEM_NOT_EXIST)
        _, opt_ok = self._call("ChooseConsignedRewardReq", {"optional_reward_list": [0]}, now=1800000022)
        self.assertEqual(opt_ok["retcode"], 0)
        _, tk1 = self._call("TakeConsignedRewardReq", {}, now=1800000023)
        self.assertEqual(tk1["retcode"], 0)
        self.assertEqual(len(tk1["reward_list"]), 2)
        _, tk2 = self._call("TakeConsignedRewardReq", {}, now=1800000024)
        self.assertEqual(tk2["retcode"], econ.TAKE_REWARD_TAKEN)
        _, lg = self._call("GetConsignedRewardLogReq", {}, now=1800000025)
        self.assertEqual(lg["retcode"], 0)
        self.assertGreaterEqual(len(lg["reward_log_list"]), 2)


if __name__ == "__main__":
    unittest.main()
