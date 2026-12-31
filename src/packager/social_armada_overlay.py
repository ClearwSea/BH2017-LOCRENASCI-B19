"""Install B19-V0.5.3 social, armada, boss rush, mentor, and terminal overlays.

Applies the production patches without any MagicHand observation hooks:
  - prepare_resources(work) runs right before resource-packs.
  - install(work) runs right after extra-story-modes and before runtime-capabilities.
"""
import json
from pathlib import Path
import shutil

from .core import ROOT, BuildError

ASSETS_DIR = Path(__file__).with_name('social_armada_assets')

ARMADA_SHOP_ID = 9
ARMADA_SHOP_TYPE = 5  # Native proto.ShopType.SHOP_ARMADA (6 is SHOP_GACHATICKET)
ARMADA_DAILY_LIMIT = 99
ARMADA_9101_GOODS = (
    9104, 9106, 9201, 9202, 9203, 9205, 9206, 9207, 9208, 9209,
    9210, 9211, 9212, 9213, 9214, 9216, 9220, 9221, 9222, 9223,
    9225, 9226, 9227, 9228,
)

RUNTIME_MODULES = (
    'server19_friend_pool.py',
    'server19_armada.py',
    'server19_armada_boss.py',
    'server19_armada_rogue.py',
    'server19_armada_economy.py',
    'server19_armada_chat.py',
    'server19_bossrush.py',
    'server19_bossrush_practice.py',
    'server19_social_missions.py',
    'server19_mentor.py',
    'server19_missions.py',
    'server19_portable.py',
    'server19_stage_display.py',
    'server19_friends.py',
    'server19_cabin.py',
    'server19_endless_bots.py',
)

ROGUE_NORMAL_FILES = (
    'lua/levels/roguelikeendless/rogue-database-tutorial.lua',
    'lua/levels/roguelikeendless/rogue-database-hard-01.lua',
    'lua/levels/roguelikeendless/rogue-chiyou-hard-01.lua',
)
ROGUE_BOSS_FILES = (
    'lua/levels/roguelikeendless/roguebossstage01.lua',
    'lua/levels/roguelikeendless/roguebossstage02.lua',
    'lua/levels/roguelikeendless/roguebossstage03.lua',
    'lua/levels/roguelikeendless/roguebossstage04.lua',
    'lua/levels/roguelikeendless/roguebossstage05.lua',
    'lua/levels/roguelikeendless/roguebossstage06.lua',
    'lua/levels/roguelikeendless/roguebossstage_xuanyuan.lua',
    'lua/levels/roguelikeendless/roguebossstage_sakura.lua',
    'lua/levels/roguelikeendless/roguebossstagetinyboss.lua',
)
BOSSRUSH_LUA_FILES = {
    'lua/levels/alpha01/activity_annual_bossrush_1.lua': 'activity_annual_bossrush_1.lua',
    'lua/levels/alpha01/activity_annual_bossrush_2.lua': 'activity_annual_bossrush_2.lua',
    'lua/levels/alpha01/activity_annual_bossrush_3.lua': 'activity_annual_bossrush_3.lua',
}

ARMADA_STAGE_BOSS_JSON = json.dumps([
    {'BossID': 100, 'Name': 'UniqueMonsterName01', 'Weight': 10, 'BaseHP': 300000, 'UniqueID': 29, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_19'},
    {'BossID': 101, 'Name': 'UniqueMonsterName02', 'Weight': 10, 'BaseHP': 300000, 'UniqueID': 36, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_36'},
    {'BossID': 102, 'Name': 'UniqueMonsterName03', 'Weight': 10, 'BaseHP': 300000, 'UniqueID': 53, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_53'},
    {'BossID': 103, 'Name': 'UniqueMonsterName04', 'Weight': 10, 'BaseHP': 300000, 'UniqueID': 97, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_97'},
    {'BossID': 104, 'Name': 'UniqueMonsterName05', 'Weight': 5, 'BaseHP': 300000, 'UniqueID': 122, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_Sakura'},
    {'BossID': 105, 'Name': 'UniqueMonsterName05', 'Weight': 5, 'BaseHP': 300000, 'UniqueID': 122, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_Sakura'},
    {'BossID': 106, 'Name': 'UniqueMonsterName06', 'Weight': 0, 'BaseHP': 300000, 'UniqueID': 123, 'ImagePath': 'SpriteOutput/ArmadaBossFigures/BossIcon_XuanYuan'},
], ensure_ascii=False).encode('utf-8')


def _replace_once(text, old, new, label):
    count = text.count(old)
    if count != 1:
        raise BuildError(f'Social/Armada patch anchor {label!r} matched {count} times (expected 1)')
    return text.replace(old, new, 1)


def _convert_roguestagedata_tsv(raw_tsv):
    lines = raw_tsv.decode('utf-8', 'replace').splitlines()
    if not lines:
        return b'[]'
    rows = []
    for ln in lines[1:]:
        if not ln.strip():
            continue
        cols = ln.split('\t')
        if len(cols) < 9:
            continue

        def _ints(s):
            return [int(x) for x in s.split(',') if x.strip().isdigit()]

        rows.append({
            'rogueHard': int(cols[0]),
            'level': int(cols[1]),
            'npcHardLevel': int(cols[2]),
            'displayDropList': _ints(cols[3]),
            'dropList': _ints(cols[4]),
            'luaIDList': _ints(cols[5]),
            'repeatRatio': int(cols[6] or 0),
            'discoverValue': int(cols[7] or 10),
            'EliteAbilityTypeID': int(cols[8] or 1),
        })
    return json.dumps(rows, ensure_ascii=False).encode('utf-8')


def _patch_shopgoodsdata(raw):
    rows = json.loads(raw.decode('utf-8-sig'))
    targets = set(ARMADA_9101_GOODS)
    changed = 0
    for r in rows:
        if r.get('ID') in targets:
            r['MaxBuyTimes'] = ARMADA_DAILY_LIMIT
            changed += 1
    if changed != len(targets):
        raise BuildError(f'Expected {len(targets)} 9101 goods in shopgoodsdata, got {changed}')
    return json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _patch_avatartrialdata(raw):
    """Replace 4 gear IDs missing from deployed B19 _exceloutputasset tables."""
    rows = json.loads(raw.decode('utf-8-sig'))
    fixes = {
        11013: {'stigmataID1': 30395},
        11014: {'weaponID': 20295},
        11021: {'weaponID': 20482, 'stigmataID3': 30310},
    }
    hit = 0
    for r in rows:
        f = fixes.get(r.get('ID'))
        if f:
            r.update(f)
            hit += 1
    if hit != len(fixes):
        raise BuildError(f'Expected {len(fixes)} avatartrialdata fixes, got {hit}')
    return json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _patch_stagedata_main(raw):
    """Append Boss Rush stages 150001..150003 using real 45001 schema template."""
    rows = json.loads(raw.decode('utf-8-sig'))
    existing = {r.get('levelId') for r in rows}
    if all(sid in existing for sid in (150001, 150002, 150003)):
        return raw
    tmpl = next(r for r in rows if r.get('levelId') == 45001)
    br_specs = (
        (150001, 'StageName_BossRush_01', 'StageTitle_BossRush_01', 'StageDetail_BossRush_01',
         'Lua/Levels/ALPHA01/Activity_Annual_BossRush_1.lua', [3007, 3006],
         'SpriteOutput/LevelBriefPic/ActPicVallige18', 'SpriteOutput/LevelDetailPic/ScenePicVallige18'),
        (150002, 'StageName_BossRush_02', 'StageTitle_BossRush_02', 'StageDetail_BossRush_02',
         'Lua/Levels/ALPHA01/Activity_Annual_BossRush_2.lua', [3003, 3002],
         'SpriteOutput/LevelBriefPic/ActPicHimekoRelic01', 'SpriteOutput/LevelDetailPic/ScenePicHimekoRelic01'),
        (150003, 'StageName_BossRush_03', 'StageTitle_BossRush_03', 'StageDetail_BossRush_03',
         'Lua/Levels/ALPHA01/Activity_Annual_BossRush_3.lua', [3007, 3006],
         'SpriteOutput/LevelBriefPic/ActPicMEStreet19', 'SpriteOutput/LevelDetailPic/ScenePicMEStreet19'),
    )
    for sid, nm, title, detail, lua_f, drops, brief_pic, detail_pic in br_specs:
        if sid in existing:
            continue
        row = dict(tmpl)
        row.update({
            'levelId': sid,
            'name': nm,
            'chapterId': 0,
            'actId': 0,
            'sectionId': 1,
            'difficulty': 1,
            'type': 2,
            'tag': [139],
            'battleType': 1,
            'enterTimes': 3,
            'staminaCost': 10,
            'playerExpReward': 10,
            'avatarExpReward': 0,
            'scoinReward': 1700,
            'maxAvatarExpReward': 0,
            'maxScoinReward': 1700,
            'maxProgress': 1,
            'displayDropList': drops,
            'firstDisplayDropList': [],
            'recommendPlayerLevel': 25,
            'unlockPlayerLevel': 15,
            'preLevelID': [0],
            'displayTitle': title,
            'RecordLevelType': 2,  # 1.9 LevelRecordType.FastTime, per stagedata_activity
            'displayDetail': detail,
            'briefPicPath': brief_pic,
            'detailPicPath': detail_pic,
            'luaFile': lua_f,
            'challengeList': [
                {'challengeId': 6002, 'rewardId': 1},
                {'challengeId': 9005, 'rewardId': 1},
                {'challengeId': 5009, 'rewardId': 1},
            ],
            'fastBonusTime': 300,
            'sonicBonusTime': 240,
            'hardLevel': 65,
            'reviveTimes': 65535,
            'teamNum': 1,
            'maxNumList': [3],
            'restrictList': [0],
            'dropList': '',
            'firstDropList': '',
        })
        rows.append(row)
    return json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def _patch_shop_config(raw):
    cfg = json.loads(raw.decode('utf-8-sig'))
    cfg = [s for s in cfg if s.get('shop_id') != ARMADA_SHOP_ID]
    for s in cfg:
        if s.get('shop_id') == 2 and s.get('shop_type') == ARMADA_SHOP_TYPE:
            s['shop_type'] = 10  # SHOP_EXBOSS (frees native SHOP_ARMADA=5)
    cfg.append({
        'shop_id': ARMADA_SHOP_ID,
        'shop_type': ARMADA_SHOP_TYPE,
        'shop_name': '舰团终端',
        'text_map_name': 'ShopName6',
        'shop_icon_path': 'SpriteOutput/MaterialIcons/9101',
        'currency_list': [9101],
        'is_refreshable': False,
        'armada_daily_limit': ARMADA_DAILY_LIMIT,
        'goods_pool': list(ARMADA_9101_GOODS),
    })
    return json.dumps(cfg, ensure_ascii=False, indent=2).encode('utf-8')


def _patch_gm_catalog(raw_cat, raw_sg):
    cat = json.loads(raw_cat.decode('utf-8-sig'))
    sg_map = {r['ID']: r for r in json.loads(raw_sg.decode('utf-8-sig'))}
    items_meta = cat['items']
    choices = {}
    for gid in ARMADA_9101_GOODS:
        row = sg_map[gid]
        iid = row['ItemID']
        num = row.get('ItemNum', 1)
        cost = row.get('CostItemNum1', 0)
        nm = items_meta.get(str(iid), {}).get('name', f'ID {iid}')
        choices[f'g{gid}'] = {
            'title': f'{nm} ×{num} ({cost}声望)',
            'goods': [gid],
            'items': [iid],
            'prices': [{'coins': 0, 'crystals': 0}],
        }
    for _, ch in cat.get('choices', {}).get('置换空间', {}).items():
        glist = ch.get('goods', [])
        if not glist:
            continue
        gid = glist[0]
        key = f'g{gid}'
        if key in choices or gid not in sg_map:
            continue
        row = sg_map[gid]
        sc_cost = row.get('SCoinCost', 0)
        hc_cost = row.get('HCoinCost', 0)
        tag = f'{hc_cost}水晶' if hc_cost else (f'{sc_cost}金币' if sc_cost else '原价')
        choices[key] = {
            'title': f"{ch.get('title', gid)} ({tag})",
            'goods': [gid],
            'items': ch.get('items', [row['ItemID']]),
            'prices': [{'coins': sc_cost, 'crystals': hc_cost}],
        }
    cat.setdefault('choices', {})['舰团终端'] = choices
    cat['slots'] = [s for s in cat.get('slots', []) if s.get('shop') != ARMADA_SHOP_ID]
    for idx, gid in enumerate(ARMADA_9101_GOODS, 1):
        cat['slots'].append({
            'key': f'a{idx}',
            'title': f'终端 {idx}',
            'group': '舰团终端',
            'default': f'g{gid}',
            'shop': ARMADA_SHOP_ID,
        })
    return json.dumps(cat, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def prepare_resources(work):
    """Apply client resource edits before resource-packs hashes them."""
    work = Path(work)
    res_root = work / 'resources/private/data/bh3-server19-resources'
    meta_root = work / 'resources/private/data/bh3-server19-metadata/_exceloutputasset'

    ui_lua = res_root / 'lua/ui/uiluadesign.lua'
    data = ui_lua.read_bytes()
    idx = data.rfind(b'return UITable')
    if idx == -1:
        raise BuildError('return UITable not found in uiluadesign.lua')
    guard = (ASSETS_DIR / 'b19_topbar_guard.lua').read_bytes()
    ui_lua.write_bytes(data[:idx] + b'\n' + guard + b'\n' + data[idx:])

    sg_path = meta_root / 'shopgoodsdata'
    sg_path.write_bytes(_patch_shopgoodsdata(sg_path.read_bytes()))
    (meta_root / 'armadastagebossdata').write_bytes(ARMADA_STAGE_BOSS_JSON)

    rs_tsv = res_root / 'data/_exceloutput/roguestagedata'
    rs_json = _convert_roguestagedata_tsv(rs_tsv.read_bytes())
    (meta_root / 'roguestagedata').write_bytes(rs_json)
    (work / 'roguestagedata.json').write_bytes(rs_json)

    sm_path = meta_root / 'stagedata_main'
    sm_path.write_bytes(_patch_stagedata_main(sm_path.read_bytes()))

    at_path = meta_root / 'avatartrialdata'
    at_path.write_bytes(_patch_avatartrialdata(at_path.read_bytes()))

    lua_written = 0
    boss_lua = (ASSETS_DIR / 'armada-bossstage.lua').read_bytes()
    norm_lua = (ASSETS_DIR / 'rogue-floor-normal.lua').read_bytes()
    rboss_lua = (ASSETS_DIR / 'rogue-floor-boss.lua').read_bytes()

    targets = {
        'lua/levels/roguelikeendless/armada-bossstage.lua': boss_lua,
        **{p: norm_lua for p in ROGUE_NORMAL_FILES},
        **{p: rboss_lua for p in ROGUE_BOSS_FILES},
        **{dst: (ASSETS_DIR / src_name).read_bytes() for dst, src_name in BOSSRUSH_LUA_FILES.items()},
    }
    for rel, payload in targets.items():
        dest = res_root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        lua_written += 1

    return {'lua_files': lua_written, 'bossrush_stages': 3, 'armada_goods': len(ARMADA_9101_GOODS)}


def _patch_server19(raw):
    t = raw.decode('utf-8').replace('\r\n', '\n')
    t = _replace_once(
        t,
        'import server19_cabin\n',
        'import server19_cabin\nimport server19_armada\nimport server19_armada_chat\n'
        'import server19_bossrush\nimport server19_mentor\n',
        'import_armada',
    )
    t = _replace_once(
        t,
        '    friends = server19_friends.response(name, account, request_values)\n',
        '    friends = server19_friends.response(name, account, request_values,\n'
        '                                        account_path=account_path)\n',
        'friends_account_path',
    )
    t = _replace_once(
        t,
        '    cabin_result = server19_cabin.response(name, account, request_values,\n'
        '                                           account_path=account_path)\n'
        '    if cabin_result is not None:\n'
        '        return cabin_result\n',
        '    cabin_result = server19_cabin.response(name, account, request_values,\n'
        '                                           account_path=account_path)\n'
        '    if cabin_result is not None:\n'
        '        return cabin_result\n'
        '    armada_result = server19_armada.response(name, account, request_values,\n'
        '                                             account_path=account_path)\n'
        '    if armada_result is not None:\n'
        '        return armada_result\n'
        '    chat_result = server19_armada_chat.response(name, account, request_values,\n'
        '                                                account_path=account_path)\n'
        '    if chat_result is not None:\n'
        '        return chat_result\n'
        '    br_result = server19_bossrush.response(name, account, request_values,\n'
        '                                           account_path=account_path)\n'
        '    if br_result is not None:\n'
        '        return br_result\n'
        '    mentor_result = server19_mentor.response(name, account, request_values,\n'
        '                                             account_path=account_path)\n'
        '    if mentor_result is not None:\n'
        '        return mentor_result\n',
        'armada_dispatch',
    )
    t = _replace_once(
        t,
        '                "day_time_offset": 14400, "max_friend_num": 100,\n',
        '                "day_time_offset": 14400, "max_friend_num": 100,\n'
        '                "island_visit_max_help_num": 5, "friend_assistant_add_bond": 10,\n'
        '                "friend_bond_level_config_list": [\n'
        '                    {"level": 0, "min_bond": 0, "assist_cd_reduce_rate": 0, "invite_add_friends_point": 10, "extra_add_mp_exp_rate": 0, "extra_mp_add_friends_point": 0, "extra_campwar_score": 0},\n'
        '                    {"level": 1, "min_bond": 100, "assist_cd_reduce_rate": 10, "invite_add_friends_point": 15, "extra_add_mp_exp_rate": 5, "extra_mp_add_friends_point": 5, "extra_campwar_score": 5},\n'
        '                    {"level": 2, "min_bond": 300, "assist_cd_reduce_rate": 20, "invite_add_friends_point": 20, "extra_add_mp_exp_rate": 10, "extra_mp_add_friends_point": 10, "extra_campwar_score": 10},\n'
        '                    {"level": 3, "min_bond": 600, "assist_cd_reduce_rate": 30, "invite_add_friends_point": 30, "extra_add_mp_exp_rate": 15, "extra_mp_add_friends_point": 15, "extra_campwar_score": 15},\n'
        '                ],\n'
        '                "armada_manage_mail_length": 100, "armada_contact_length": 30,\n'
        '                "armada_bulletin_length": 120, "armada_manage_mail_cd": 60,\n'
        '                "rogue_stage_cost_item_id": 9008, "rogue_stage_max_progress": 200,\n'
        '                "rogue_stage_open_level": 20,\n'
        '                "armada_discovery_reward_list": [\n'
        '                    {"discovery": 100, "reward_id": 931001},\n'
        '                    {"discovery": 300, "reward_id": 932001},\n'
        '                    {"discovery": 600, "reward_id": 933001},\n'
        '                ],\n',
        'config_fields',
    )
    anchor_notify = '                        if name in server19_cabin.MUTATION_REQUESTS and values.get("retcode") == 0:\n'
    insert_notify = (
        '                        if name in server19_friends.MUTATION_REQUESTS and values.get("retcode") == 0:\n'
        '                            packets.extend(server19_friends.notification_snapshot(account, command=name))\n'
        '                            event("game_friends_committed", command=name,\n'
        '                                  friend_count=len(account.get("friend_list", [])))\n'
        '                        if name in server19_armada.MUTATION_REQUESTS and values.get("retcode") == 0:\n'
        '                            packets.extend(server19_armada.notification_snapshot(account, command=name))\n'
        '                            if name in ("FinishConsignedOrderReq", "RogueStageEndReq", "ArmadaStageEndReq"):\n'
        '                                packets.append(server19_missions.mission_snapshot(account))\n'
        '                            event("game_armada_committed", command=name,\n'
        '                                  status=(account.get("armada_data") or {}).get("status", 0))\n'
        '                        if name == "GetIslandReq" and values.get("retcode") == 0:\n'
        '                            packets.append(("GetOfflineIslandNotify", {\n'
        '                                "reward_list": [],\n'
        '                                "be_liked_num": int(account.get("island_like_num", 0) or 0),\n'
        '                            }))\n'
    )
    t = _replace_once(t, anchor_notify, insert_notify + anchor_notify, 'mutation_notify')
    t = _replace_once(
        t,
        '                        if rsp_name is None or values is None:\n'
        '                            event("game_unsupported", command=name)\n'
        '                            continue\n',
        '                        if rsp_name is None or values is None:\n'
        '                            if name not in ("SendArmadaChatMsgNotify", "SendWorldChatMsgNotify", "SendFriendChatMsgNotify", "LeaveChatroomNotify", "MasterPupilCardReportReq"):\n'
        '                                event("game_unsupported", command=name)\n'
        '                            continue\n',
        'silence_chat_notify_unsupported',
    )
    t = _replace_once(
        t,
        '                        import server19_material_training as training\n'
        '                        if name == "StageEndReq" and values.get("retcode") == 0 and (server19_stage.is_befall_stage(values.get("stage_id")) or values.get(\'stage_id\') in training.STAGE_ACTIVITY):\n'
        '                            packets.append(server19_initialization.response("GetWeekDayActivityDataReq", account))\n',
        '                        import server19_material_training as training\n'
        '                        if name == "StageEndReq" and values.get("retcode") == 0 and (server19_stage.is_befall_stage(values.get("stage_id")) or values.get(\'stage_id\') in training.STAGE_ACTIVITY or values.get("stage_id") in server19_bossrush.STAGE_ACTIVITY):\n'
        '                            packets.append(server19_initialization.response("GetWeekDayActivityDataReq", account))\n'
        '                        if name == "StageEndReq" and values.get("retcode") == 0:\n'
        '                            packets.append(server19_missions.mission_snapshot(account))\n',
        'bossrush_stage_end_refresh',
    )
    t = _replace_once(
        t,
        '                            event("gm_overlay_command", ok=result["ok"], updates=[p[0] for p in updates])\n',
        '                            event("gm_overlay_command", ok=result["ok"], updates=[p[0] for p in updates])\n'
        '                        server19_armada_chat.set_event_callback(RUN / "account.json", event)\n'
        '                        for c_name, c_vals in server19_armada_chat.take_outgoing(account, RUN / "account.json"):\n'
        '                            c_body = proto.encode_message(c_name, c_vals)\n'
        '                            packet_id += 1\n'
        '                            self.request.sendall(proto.encode_frame(c_name, c_body, user_id=account["uid"],\n'
        '                                                                    client_version=client_version, time=packet_id))\n'
        '                            event("armada_chat_pushed", command=c_name, body_size=len(c_body))\n',
        'armada_chat_push_loop',
    )
    return t.encode('utf-8')


def _patch_gm_overlay(raw):
    t = raw.decode('utf-8').replace('\r\n', '\n')
    t = _replace_once(
        t,
        "        elif action == 'supply_switch':\n"
        "            supply.switch(current, request.get('channel'), request.get('target'), request.get('expected'))\n"
        "        elif action not in ('state', 'supply_state', 'supply_history'):\n"
        "            raise ValueError('GM 操作不存在')\n",
        "        elif action == 'supply_switch':\n"
        "            supply.switch(current, request.get('channel'), request.get('target'), request.get('expected'))\n"
        "        elif action in ('bossrush_state', 'bossrush_op'):\n"
        "            import server19_bossrush as br\n"
        "            br_state = br.gm_command(current, request) if action == 'bossrush_op' else br.gm_describe(current)\n"
        "            extra['bossrush'] = br_state\n"
        "        elif action in ('chat_ai_state', 'chat_ai_save', 'chat_ai_clear', 'chat_ai_test', 'chat_ai_test_poll'):\n"
        "            import server19_armada_chat as chat_ai\n"
        "            if action == 'chat_ai_save':\n"
        "                chat_ai.save_config(path, request)\n"
        "            elif action == 'chat_ai_clear':\n"
        "                chat_ai.clear_history(current, path)\n"
        "            elif action == 'chat_ai_test':\n"
        "                extra['chat_ai_test'] = chat_ai.start_test(current, path)\n"
        "            elif action == 'chat_ai_test_poll':\n"
        "                extra['chat_ai_test'] = chat_ai.get_test_status(path)\n"
        "            extra['chat_ai'] = chat_ai.describe_state(current, path)\n"
        "        elif action not in ('state', 'supply_state', 'supply_history'):\n"
        "            raise ValueError('GM 操作不存在')\n",
        'gm_overlay_chat_ai_actions',
    )
    t = _replace_once(
        t,
        "    if action in ('replace', 'grant', 'grant_template'):\n",
        "    if action == 'bossrush_op':\n"
        "        packets.append(initialization.response('GetWeekDayActivityDataReq', current))\n"
        "        packets.append(initialization.response('GetStageDataReq', current))\n"
        "    if action in ('replace', 'grant', 'grant_template'):\n",
        'gm_overlay_bossrush_push',
    )
    t = _replace_once(
        t,
        "            'gameplay': {**gameplay.describe(path.parent, now),\n"
        "                         'current_exboss': practice.describe(exboss, current, path, now)}, **extra}, packets\n",
        "            'gameplay': {**gameplay.describe(path.parent, now),\n"
        "                         'current_exboss': practice.describe(exboss, current, path, now),\n"
        "                         'bossrush': __import__('server19_bossrush').gm_describe(current)}, **extra}, packets\n",
        'gm_overlay_bossrush_gameplay',
    )
    t = _replace_once(
        t,
        "        if action != 'exboss_practice':\n"
        "            stage._save(path, before, current)\n",
        "        if action not in ('exboss_practice', 'bossrush_state', 'chat_ai_state', 'chat_ai_save', 'chat_ai_test', 'chat_ai_test_poll'):\n"
        "            stage._save(path, before, current)\n",
        'gm_overlay_chat_ai_no_save',
    )
    return t.encode('utf-8')


def _patch_initialization(raw):
    t = raw.decode('utf-8').replace('\r\n', '\n')
    t = _replace_once(
        t,
        '                + server19_befall.stage_snapshots(account)\n',
        '                + server19_befall.stage_snapshots(account)\n'
        "                + __import__('server19_bossrush').stage_snapshots(account)\n",
        'init_bossrush_stages',
    )
    t = _replace_once(
        t,
        '        server19_material_training.update_activity_list(activity, account)\n',
        '        server19_material_training.update_activity_list(activity, account)\n'
        '        import server19_bossrush\n'
        '        server19_bossrush.update_activity_list(activity, account)\n',
        'init_bossrush_activity',
    )
    return t.encode('utf-8')


def _patch_stage(raw):
    t = raw.decode('utf-8').replace('\r\n', '\n')
    t = _replace_once(
        t,
        '    if request.get("avatar_trial_id_list", []):\n'
        '        return name, {"retcode": 5}\n',
        '    _trial_ids = request.get("avatar_trial_id_list", [])\n'
        '    import server19_bossrush as _br_t\n'
        '    if _trial_ids:\n'
        '        _allowed_t = _br_t.allowed_trial_ids(stage_id) if stage_id in _br_t.STAGE_ACTIVITY else set()\n'
        '        if any(type(_v) is not int or (_v != 0 and _v not in _allowed_t) for _v in _trial_ids):\n'
        '            return name, {"retcode": 5}\n',
        'stage_bossrush_trials',
    )
    t = _replace_once(
        t,
        '    if not set(occupied) <= owned | set(prescribed or ()):\n',
        '    _extra_t = _br_t.trial_base_avatars(stage_id) if (_trial_ids and stage_id in _br_t.STAGE_ACTIVITY) else set()\n'
        '    if not set(occupied) <= owned | set(prescribed or ()) | _extra_t:\n',
        'stage_bossrush_trial_owned',
    )
    t = _replace_once(
        t,
        '    if assistant_uid:\n'
        '        import server19_friends\n'
        '        if server19_friends.assistant(assistant_uid) is None:\n'
        '            return name, {"retcode": 5}\n',
        '    if assistant_uid:\n'
        '        import server19_friends\n'
        '        if server19_friends.assistant(assistant_uid, account=account) is None:\n'
        '            return name, {"retcode": 5}\n'
        '        if server19_friends.is_assistant_frozen(account, assistant_uid):\n'
        '            return name, {"retcode": 5}\n',
        'stage_assistant_check',
    )
    t = _replace_once(
        t,
        '        if active.get("assistant_uid"):\n'
        '            server19_duty.note_event(account, "stage_win_assist")\n',
        '        if active.get("assistant_uid"):\n'
        '            server19_duty.note_event(account, "stage_win_assist")\n'
        '            import server19_social_missions\n'
        '            server19_social_missions.note_event(account, "stage_win_assist")\n'
        '            import server19_friends\n'
        '            server19_friends.add_bond(account, active["assistant_uid"], 10)\n'
        '            server19_friends.freeze_assistant(account, active["assistant_uid"])\n',
        'stage_assistant_settle',
    )
    t = _replace_once(
        t,
        '    if active.get("drop_policy") == "befall_55001_compat_v1":\n'
        '        import server19_befall\n'
        '        return server19_befall.validate_active(active, config)\n',
        '    if active.get("drop_policy") == "befall_55001_compat_v1":\n'
        '        import server19_befall\n'
        '        return server19_befall.validate_active(active, config)\n'
        '    if active.get("drop_policy") == "bossrush_compat_v1":\n'
        '        import server19_bossrush\n'
        '        return server19_bossrush.validate_active(active, config)\n',
        'stage_bossrush_validate',
    )
    t = _replace_once(
        t,
        '    if is_befall_stage(stage_id):\n'
        '        import server19_befall\n'
        '        if not server19_befall.is_open(server19_befall.STAGE_ACTIVITY[stage_id]):\n'
        '            return name, {"retcode": 7}\n'
        '        if server19_befall.completed_today(account, activity_id=server19_befall.STAGE_ACTIVITY[stage_id]) >= server19_befall.DAILY_SUCCESS_LIMIT:\n'
        '            return name, {"retcode": 7}\n',
        '    if is_befall_stage(stage_id):\n'
        '        import server19_befall\n'
        '        if not server19_befall.is_open(server19_befall.STAGE_ACTIVITY[stage_id]):\n'
        '            return name, {"retcode": 7}\n'
        '        if server19_befall.completed_today(account, activity_id=server19_befall.STAGE_ACTIVITY[stage_id]) >= server19_befall.DAILY_SUCCESS_LIMIT:\n'
        '            return name, {"retcode": 7}\n'
        '    import server19_bossrush as _br\n'
        '    if stage_id in _br.STAGE_ACTIVITY:\n'
        '        if _br.completed_today(account, _br.STAGE_ACTIVITY[stage_id]) >= _br.DAILY_LIMIT:\n'
        '            return name, {"retcode": 7}\n',
        'stage_bossrush_limit',
    )
    t = _replace_once(
        t,
        '    elif is_befall_stage(stage_id):\n'
        '        import server19_befall\n'
        '        plan, drop_audit = server19_befall.draw(progress, stage_id)\n'
        '        drop_policy = server19_befall.DROP_POLICY\n',
        '    elif is_befall_stage(stage_id):\n'
        '        import server19_befall\n'
        '        plan, drop_audit = server19_befall.draw(progress, stage_id)\n'
        '        drop_policy = server19_befall.DROP_POLICY\n'
        '    elif stage_id in _br.STAGE_ACTIVITY:\n'
        '        plan = _br.drop_plan(stage_id, progress)\n'
        '        drop_policy = _br.DROP_POLICY\n',
        'stage_bossrush_drops',
    )
    t = _replace_once(
        t,
        '        if stage_id in training.STAGE_ACTIVITY:\n'
        '            training.record_win(account, stage_id)\n',
        '        if stage_id in training.STAGE_ACTIVITY:\n'
        '            training.record_win(account, stage_id)\n'
        '        import server19_bossrush as _br\n'
        '        if stage_id in _br.STAGE_ACTIVITY:\n'
        '            _br.record_win(account, stage_id)\n',
        'stage_bossrush_record_win',
    )
    return _patch_bossrush_stage(t).encode("utf-8")


def _patch_bossrush_stage(t):
    # Formal Boss Rush charges stamina at Begin, but spends a daily slot only
    # on a committed win. Native activity and Stage packets must agree even
    # when a returning player has a stale lifetime Begin count.
    t = _replace_once(
        t, '    return spaces.visible_rows(rows)\n',
        '    import server19_bossrush\n'
        '    server19_bossrush.sync_stage_counts(account, rows)\n'
        '    return spaces.visible_rows(rows)\n', 'bossrush_stage_list')
    t = _replace_once(
        t, '    spaces.refresh_attempts(account, now)\n',
        '    spaces.refresh_attempts(account, now)\n'
        '    import server19_bossrush\n'
        '    server19_bossrush.sync_stage_counts(account, account.get("stage_list", []), now)\n',
        'bossrush_day_rollover')
    t = _replace_once(
        t, '    if level.get("enter_times", 0) >= config["enterTimes"]:\n',
        '    if stage_id not in _br.STAGE_ACTIVITY and level.get("enter_times", 0) >= config["enterTimes"]:\n',
        'bossrush_skip_lifetime_limit')
    t = _replace_once(
        t, '    level["enter_times"] = _u32(level.get("enter_times", 0) + 1, "enter_times")\n',
        '    if stage_id in _br.STAGE_ACTIVITY:\n'
        '        _br.sync_stage_counts(account, [level])\n'
        '    else:\n'
        '        level["enter_times"] = _u32(level.get("enter_times", 0) + 1, "enter_times")\n',
        'bossrush_begin_quota')
    if 'def _grant_drops(account, totals, *, signin=False):' not in t:
        raise BuildError('V0.5.0 _grant_drops(..., *, signin=False) missing')
    return t


def _patch_shop_py(raw):
    t = raw.decode('utf-8').replace('\r\n', '\n')
    t = _replace_once(
        t,
        '        if sid in (3, 4):\n'
        '            from server19_gm_overlay import shelf_goods\n'
        '            goods_pool = shelf_goods(sid, account)\n',
        '        if sid in (3, 4, 9):\n'
        '            from server19_gm_overlay import shelf_goods\n'
        '            goods_pool = shelf_goods(sid, account)\n',
        'shop_list_shelf_goods',
    )
    t = _replace_once(
        t,
        '            elif is_refreshable:\n'
        '                buy_cnt = runtime.get("buy_records", {}).get(str(gid), 0)\n',
        '            elif is_refreshable or sid == 9:\n'
        '                buy_cnt = runtime.get("buy_records", {}).get(str(gid), 0)\n',
        'shop_list_buy_cnt',
    )
    t = _replace_once(
        t,
        '            "next_auto_refresh_time": clock.day_bounds(now)[1] if is_refreshable else 0,\n',
        '            "next_auto_refresh_time": clock.day_bounds(now)[1] if (is_refreshable or sid == 9) else 0,\n',
        'shop_list_refresh_time',
    )
    t = _replace_once(
        t,
        '            if sid in (3, 4):\n'
        '                from server19_gm_overlay import shelf_goods\n'
        '                active = shelf_goods(sid, current)\n',
        '            if sid in (3, 4, 9):\n'
        '                from server19_gm_overlay import shelf_goods\n'
        '                active = shelf_goods(sid, current)\n',
        'shop_buy_shelf_goods',
    )
    t = _replace_once(
        t,
        '            if limited and (str(item_id) in runtime.get("lifetime_purchases", {})\n'
        '                            or (item_id in DRESSES_TABLE and _owns_dress(current, item_id))):\n'
        '                return "BuyGoodsRsp", {"retcode": 1}\n',
        '            if limited and (str(item_id) in runtime.get("lifetime_purchases", {})\n'
        '                            or (item_id in DRESSES_TABLE and _owns_dress(current, item_id))):\n'
        '                return "BuyGoodsRsp", {"retcode": 1}\n'
        '            daily_limit = target_shop.get("armada_daily_limit", 0) if sid == 9 else 0\n'
        '            if daily_limit and runtime.get("buy_records", {}).get(str(gid), 0) >= daily_limit:\n'
        '                return "BuyGoodsRsp", {"retcode": 1}\n',
        'shop_buy_daily_limit',
    )
    t = _replace_once(
        t,
        '            elif sid == 6:\n'
        '                buy_records = runtime.setdefault("buy_records", {})\n'
        '                buy_records[str(gid)] = buy_records.get(str(gid), 0) + 1\n'
        '                curr_buy_times = buy_records[str(gid)]\n',
        '            elif sid in (6, 9):\n'
        '                buy_records = runtime.setdefault("buy_records", {})\n'
        '                buy_records[str(gid)] = buy_records.get(str(gid), 0) + 1\n'
        '                curr_buy_times = buy_records[str(gid)]\n',
        'shop_buy_record_daily',
    )
    return t.encode('utf-8')


def install(work):
    """Apply runtime module copies and surgical overlay edits before runtime-capabilities."""
    work = Path(work)
    runtime = work / 'runtime'
    for mod in RUNTIME_MODULES:
        shutil.copyfile(ROOT / mod, runtime / mod)

    patches = {
        'server19.py': _patch_server19,
        'server19_initialization.py': _patch_initialization,
        'server19_stage.py': _patch_stage,
        'server19_shop.py': _patch_shop_py,
        'server19_gm_overlay.py': _patch_gm_overlay,
    }
    for name, fn in patches.items():
        path = runtime / name
        updated = fn(path.read_bytes())
        compile(updated.decode('utf-8'), name, 'exec')
        path.write_bytes(updated)

    from . import bossrush_modes
    bossrush_modes.install(runtime)

    sc_path = runtime / 'server19_shop_config.json'
    sc_path.write_bytes(_patch_shop_config(sc_path.read_bytes()))

    sg_path = runtime / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset/shopgoodsdata'
    new_sg = _patch_shopgoodsdata(sg_path.read_bytes())
    sg_path.write_bytes(new_sg)

    ab_path = runtime / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset/armadastagebossdata'
    if ab_path.is_file():
        ab_path.write_bytes(ARMADA_STAGE_BOSS_JSON)

    rs_cached = work / 'roguestagedata.json'
    if not rs_cached.is_file():
        rs_tsv = work / 'resources/private/data/bh3-server19-resources/data/_exceloutput/roguestagedata'
        rs_cached.write_bytes(_convert_roguestagedata_tsv(rs_tsv.read_bytes()))
    rs_path = runtime / '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset/roguestagedata'
    if rs_path.is_file():
        rs_path.write_bytes(rs_cached.read_bytes())

    for rel in (
        '.local-baseline/server19-dev/metadata-cg-icons-corrected/_exceloutputasset/avatartrialdata',
        'server19-run/razer-migration-20261025/trial-policy/avatartrialdata',
    ):
        at_path = runtime / rel
        if at_path.is_file():
            at_path.write_bytes(_patch_avatartrialdata(at_path.read_bytes()))

    cat_path = runtime / 'gm-catalog.json'
    cat_path.write_bytes(_patch_gm_catalog(cat_path.read_bytes(), new_sg))

    return {'modules': len(RUNTIME_MODULES), 'patched_py': len(patches), 'armada_goods': len(ARMADA_9101_GOODS)}
