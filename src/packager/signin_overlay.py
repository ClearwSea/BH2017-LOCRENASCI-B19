from pathlib import Path
import hashlib
from .core import BuildError


def replace(s, a, b):
    if s.count(a) != 1:
        raise BuildError('Unexpected sign-in patch anchor: ' + a)
    return s.replace(a, b, 1)


def change(name, text):
    if name in ('server19_signin.py', 'server19_newbie.py'):
        return (Path(__file__).with_name('signin_runtime') / name).read_text(encoding='utf8')
    for before, after in PATCHES[name]:
        text = replace(text, before, after)
    return text


def apply(work):
    runtime = Path(work) / 'runtime'
    edits = {}
    for name, expected in INPUTS.items():
        target = runtime / name
        if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise BuildError('Sign-in runtime input changed: ' + name)
        updated = change(name, target.read_text(encoding='utf8'))
        compile(updated, name, 'exec')
        edits[target] = updated.encode('utf8')
    for path, data in edits.items():
        path.write_bytes(data)
    return {path.name: hashlib.sha256(data).hexdigest() for path, data in edits.items()}



INPUTS = {
    "server19_signin.py": "0e922a8c2b9f099afcefd4090507f6422f39437b13116656b2364ddb847e2efc",
    "server19_newbie.py": "5f70af91d98a2da94187c62eac3331ca8c154a5be7a64124ba876f28671aa132",
    "server19_stage.py": "259e2df727e1138bc2ce854902f01c8896ced1a43c9708be30aaa8b340f4bade",
    "server19_gacha.py": "e37146eaff453567b9981e73536dd10898233d34c44498e88c0f487e82f2f5ed",
    "server19.py": "e62f76d60f938c982f327f3a689f18fed03e0c91c6056469d3bd5b98419f5ebc"
}

PATCHES = {
    'server19_stage.py': [
        (
            (
                '\n'
                'def _grant_drops(account, totals):\n'
                '    for (item_id, level), count in totals.items():\n'
            ),
            (
                '\n'
                'def _grant_drops(account, totals, *, signin=False):\n'
                '    for (item_id, level), count in totals.items():\n'
            ),
        ),
        (
            (
                '            for _ in range(count):\n'
                '                if unique_id >= uid_limit or unique_id in all_uids:\n'
            ),
            (
                '            for _ in range(count):\n'
                '                if signin and unique_id >= uid_limit:\n'
                '                    used = set(all_uids)\n'
                '                    unique_id = next((i for i in range(uid_begin + 1, uid_limit) if i not in used), uid_limit)\n'
                '                if unique_id >= uid_limit or unique_id in all_uids:\n'
            ),
        ),
    ],
    'server19_gacha.py': [
        (
            (
                '\n'
                'def _grant_card(account, card_id):\n'
                '    """One avatar card: unlock the valkyrie, or convert a repeat.\n'
            ),
            (
                '\n'
                'def _grant_card(account, card_id, *, signin=False):\n'
                '    """One avatar card: unlock the valkyrie, or convert a repeat.\n'
            ),
        ),
        (
            (
                '    uid = max([value for value in all_uids if value < 20000], default=0) + 1\n'
                '    if uid >= 20000 or uid in all_uids:\n'
            ),
            (
                '    uid = max([value for value in all_uids if value < 20000], default=0) + 1\n'
                '    if signin and uid >= 20000:\n'
                '        used = set(all_uids)\n'
                '        uid = next((i for i in range(1, 20000) if i not in used), 20000)\n'
                '    if uid >= 20000 or uid in all_uids:\n'
            ),
        ),
    ],
    'server19.py': [
        (
            (
                '                                    "material_list": materials,\n'
                '                                }),\n'
                '                            ] + packets\n'
                '                            event("game_signin_reward_committed",\n'
            ),
            (
                '                                    "material_list": materials,\n'
                '                                }),\n'
                '                                ("GetAvatarDataRsp", {"retcode": 0, "avatar_list": deepcopy(account.get("avatar_list", []))}),\n'
                '                            ] + packets\n'
                '                            event("game_signin_reward_committed",\n'
            ),
        ),
        (
            (
                '                        if name in ("TakeNewbieLoginRewardReq", "TakeNewbieLevelRewardReq") and values.get("retcode") == 0:\n'
                '                            materials = [m for m in account.get("material_list", []) if m.get("num", 0) > 0]\n'
                '                            packets = [\n'
                '                                ("GetMainDataRsp", {"retcode": 0, **account["main"]}),\n'
                '                                ("GetAvatarDataRsp", {"retcode": 0, "avatar_list": deepcopy(account.get("avatar_list", []))}),\n'
                '                                ("GetEquipmentDataRsp", {\n'
                '                                    "retcode": 0,\n'
                '                                    "weapon_list": account.get("weapon_list", []),\n'
                '                                    "stigmata_list": account.get("stigmata_list", []),\n'
            ),
            (
                '                        if name in ("TakeNewbieLoginRewardReq", "TakeNewbieLevelRewardReq") and values.get("retcode") == 0:\n'
                '                            materials = [m for m in account.get("material_list", []) if m.get("num", 0) > 0]\n'
                '                            packets = [\n'
                '                                ("GetMainDataRsp", {"retcode": 0, **account["main"]}),\n'
                '                                ("GetEquipmentDataRsp", {\n'
                '                                    "retcode": 0,\n'
                '                                    "weapon_list": account.get("weapon_list", []),\n'
                '                                    "stigmata_list": account.get("stigmata_list", []),\n'
            ),
        ),
        (
            (
                '                                    "material_list": materials,\n'
                '                                }),\n'
                '                            ] + packets\n'
                '                            event("game_newbie_reward_committed",\n'
            ),
            (
                '                                    "material_list": materials,\n'
                '                                }),\n'
                '                                ("GetAvatarDataRsp", {"retcode": 0, "avatar_list": deepcopy(account.get("avatar_list", []))}),\n'
                '                            ] + packets\n'
                '                            event("game_newbie_reward_committed",\n'
            ),
        ),
    ],
}
