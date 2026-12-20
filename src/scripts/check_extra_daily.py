"""Validate deployed difficulties in memory only. Pass runtime, native library and a level 80 test save."""
import json
import os
import sys
import tempfile
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch


def main():
    if len(sys.argv) != 4 or not __debug__:
        raise SystemExit("check_extra_daily.py RUNTIME NATIVE SAVE (without -O)")
    root = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(root))
    os.environ["BH3_PACKAGED_NATIVE_LIBRARY"] = str(Path(sys.argv[2]).resolve())
    import server19_portable
    with tempfile.TemporaryDirectory() as temp:
        server19_portable.configure(Path(temp) / "save")
        run(root, Path(temp) / "account.json")


def run(root, path):
    import server19_extra_story as extra
    import server19_spaces as sp
    import server19_stage as s
    import server19_stage_display as display
    import server19_repeat_drops as repeat
    import server19_protocol as proto
    from server19_business_clock import day_bounds
    catalog = extra._CONFIG["directory"]
    source = root / ".local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset"
    areas = {r["areaId"] for r in extra._CONFIG["areas"] if r["chapterId"] in (1, 2, 4) and r["areaId"] != 204}
    ids = {i for r in json.loads((source/"extrastoryact").read_bytes()) if r["areaId"] in areas
           for i in r["stageIdList"] if i} - {i for r in extra._CONFIG["acts"] if r["actType"] in (1,3) for i in r["stageIdList"] if i < 220000}
    levels = {r["levelId"]: r for r in json.loads((catalog/"stagedata_main").read_bytes()) if r["levelId"] in ids}
    assert len(levels) == len(ids) == 278 and len(ids.intersection(s.supported_stage_ids())) == 278
    policy = repeat.policy_snapshot()
    for i, row in levels.items():
        sp.validate_level(row)
        assert set(row["preLevelID"]) - {0} <= ids | extra._CONFIG["ids"]
        display._record(row)
        s.first_clear_drop_plan(row)
        repeat.candidates(row, policy)
        for c in row["challengeList"]:
            s._reward(c["rewardId"])
    limited = {i for i, r in levels.items() if r["enterTimes"] < 65535}
    assert len(limited) == 212
    print("278 extra configs, 212 quotas, display, first and repeat rewards OK", flush=True)
    selected = (220101, 230101, 221101, 224101, 224102, 224103, 224104, 224105)
    config = s.stage_config
    a = json.loads(Path(sys.argv[3]).read_bytes())
    a.pop("stage_runtime", None)
    a.pop("kallen_challenge", None)
    a["stage_list"] = []
    a["main"].update(stamina=160, hcoin=1000)
    team = [v["avatar_id"] for v in a["avatar_list"] if v["level"] >= 65][:3]
    def call(name, request, code=0):
        path.write_text(json.dumps(a))
        result = s.response(name, a, request, account_path=path)[1]
        assert result["retcode"] == code, (name, request.get("stage_id"), code, result)
        return result
    start = day_bounds()[0]
    t = 220101
    req = dict(stage_id=t, avatar_id_list=team)
    call("StageBeginReq", req, 34)
    for i in selected:
        for j in levels[i]["preLevelID"]:
            if j:
                s._stage(a, j, create=True).update(progress=1, is_done=True)
    a["stage_list"] = [r for r in a["stage_list"] if r["id"] not in selected]
    assert t in {r["id"] for r in s.available_stage_list(a)}
    def reset(code=0):
        return call("ResetStageEnterTimesReq", dict(stage_id=t), code)
    def win(i, first, count=3):
        a["main"]["stamina"] = 160
        request = dict(stage_id=i, avatar_id_list=team)
        b = call("StageBeginReq", request)
        assert call("StageBeginReq", request) == b
        level = config(i)
        challenges = level["challengeList"][:count]
        body = dict(stage_id=i, end_status=1, stage_pass_time=40, scoin_reward=level["scoinReward"],
                    avatar_exp_reward=level["avatarExpReward"], challenge_index_list=list(range(len(challenges))),
                    drop_item_list=b["drop_item_list"], avatar_list=[dict(avatar_id=j, hp_percent=80) for j in team])
        raw = proto.encode_message("StageEndReqBody", body)
        end = dict(body=raw, sign=s.stage_end_signature(raw, b["sign_key"]))
        h = a["main"]["hcoin"]
        result = call("StageEndReq", end)
        assert call("StageEndReq", end) == result
        assert a["main"]["hcoin"] - h == (sum(s._reward(c["rewardId"])["hcoin"] for c in challenges) if first else 0)
    for n in range(3):
        win(t, n == 0)
        if n == 0:
            reset(4)
    call("StageBeginReq", req, 7)
    h = a["main"]["hcoin"]
    a["main"]["hcoin"] = 0
    reset(2)
    a["main"]["hcoin"] = h
    reset()
    reset(4)
    assert a["main"]["hcoin"] == h - 50
    win(t, False)
    for i in selected[1:]:
        if i == 224104:
            win(i, True, 0)
            assert 224105 not in {r["id"] for r in s.available_stage_list(a)}
            call("StageBeginReq", dict(stage_id=224105, avatar_id_list=team), 14)
            win(i, True, 1)
            assert 224105 in {r["id"] for r in s.available_stage_list(a)}
            continue
        win(i, True)
        if config(i)["enterTimes"] > 1:
            win(i, False)
    # An attempt belongs to its Begin day. Its End must not consume a new
    # day's quota or hand out first-clear rewards a second time.
    a["main"]["stamina"] = 160
    active = call("StageBeginReq", req)
    row = s._stage(a, t)
    row.update(assist_enter_times=1)
    saved = deepcopy(row)
    s.rollover_stage_attempts(a, start + 86399)
    assert row == saved
    s.rollover_stage_attempts(a, start + 86400)
    assert row == dict(saved, enter_times=0, reset_times=0, assist_enter_times=0)
    assert call("StageBeginReq", req) == active
    h = a["main"]["hcoin"]
    raw = proto.encode_message("StageEndReqBody", dict(stage_id=t, end_status=3))
    failed = dict(body=raw, sign=s.stage_end_signature(raw, active["sign_key"]))
    result = call("StageEndReq", failed)
    assert not result["challenge_list"] and not result["scoin_reward"]
    assert s._stage(a, t)["enter_times"] == 0 and a["main"]["hcoin"] == h
    row = s._stage(a, t)
    row["enter_times"] = 1
    for now in (start, start + 86400):
        s.rollover_stage_attempts(a, now)
        assert row["enter_times"] == 1
    win(t, False)
    row = s._stage(a, t)
    row.update(enter_times=3, reset_times=4)
    h = a["main"]["hcoin"]
    reset(3)
    assert a["main"]["hcoin"] == h
    call("ResetStageEnterTimesReq", dict(stage_id=224105), 5)
    off_week = next(i for i in sorted(sp.TRIALS) if i // 10000 == 23 and
                    31001 + (i % 100 - 31) // 5 != sp.trial_act())
    s._stage(a, off_week, create=True).update(enter_times=2)
    call("ResetStageEnterTimesReq", dict(stage_id=off_week), 5)
    assert a["main"]["hcoin"] == h
    # A rotating battle started before 04:00 can finish after the switch.
    # Replaying its requests must not charge again, or expose the retired slot.
    with patch("time.time", return_value=start + 86399):
        rotating = next(i for i in sorted(sp.ROTATING_STAGE) if sp.is_current(i) and i//10000==22)
        gate, = levels[rotating]["preLevelID"]
        s._stage(a, gate, create=True).update(progress=1,is_done=True)
        a["main"]["stamina"] = 160
        request = dict(stage_id=rotating, avatar_id_list=team)
        initial = call("StageBeginReq", request)
    with patch("time.time", return_value=start + 86400):
        assert not sp.is_current(rotating)
        stamina = a["main"]["stamina"]
        assert call("StageBeginReq", request) == initial
        assert a["main"]["stamina"] == stamina
        win(rotating, True)
        assert s._stage(a, rotating)["is_done"]
        assert rotating not in {r["id"] for r in s.available_stage_list(a)}
        call("StageBeginReq", request, 7)
        h = a["main"]["hcoin"]
        call("ResetStageEnterTimesReq", dict(stage_id=rotating), 5)
        assert a["main"]["hcoin"] == h
    print("rotation boundary, retry, settlement and off-day rejection OK")
    print("difficulty, entry, duplicate begin/end, refill, cross-day exit and reward persistence OK")


if __name__ == "__main__":
    main()
