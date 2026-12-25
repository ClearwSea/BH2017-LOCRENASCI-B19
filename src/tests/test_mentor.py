import sys
import unittest
from pathlib import Path

SRC = Path(r"G:\Temp-Plat\b7\19src\app\src")
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import server19_mentor as mentor
import server19_protocol as proto


class MentorGuardTest(unittest.TestCase):
    def test_all_mentor_queries_encode_cleanly(self):
        acc = {"uid": 10001}
        for req in (
            "GetMasterPupilDataReq",
            "GetMasterPupilMainDataReq",
            "GetMasterPupilCardReq",
            "GetMasterPupilApplyReq",
            "GetPupilMissionReq",
            "GetPupilEvalDataReq",
            "GetRecommendMasterPupilReq",
        ):
            pkt = mentor.response(req, acc, {"type": 1, "uid": 10001})
            self.assertIsNotNone(pkt)
            self.assertEqual(pkt[1]["retcode"], 0)
            proto.encode_message(*pkt)

    def test_card_save_and_offline_actions(self):
        acc = {"uid": 10001}
        pkt = mentor.response("AsMasterPupilCardReq", acc, {"declaration": "离线测试"})
        self.assertEqual(pkt[1]["retcode"], 0)
        proto.encode_message(*pkt)
        got = mentor.response("GetMasterPupilCardReq", acc, {})
        self.assertEqual(got[1]["card"]["declaration"], "离线测试")
        proto.encode_message(*got)

        for req in ("AskForMasterOrPupilReq", "DealMasterPupilReq", "GetMasterFameRewardReq", "MasterPupilEvalReq"):
            p = mentor.response(req, acc, {"type": 1, "uid": 21001, "ask_uid": 21001, "op": 1, "level": 1})
            self.assertEqual(p[1]["retcode"], 1)
            proto.encode_message(*p)
        self.assertIsNone(mentor.response("MasterPupilCardReportReq", acc, {}))


if __name__ == "__main__":
    unittest.main()
