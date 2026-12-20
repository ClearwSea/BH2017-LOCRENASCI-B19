"""Check B19 skill purchases and the editor catalog in each signed build."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

# avatar, parent skill, subskill, number of purchasable levels, shared partner
PURCHASES = ((203, 76, 713, 30, 2502), (213, 256, 2502, 30, 713),
             (401, 131, 1301, 20, None), (502, 201, 2015, 17, None))


def check_editor(prototype, story, avatars, subskills):
    owners = {skill: row['avatarID'] for row in avatars for skill in row['skillList']}
    expected = {s['avatarSubSkillId']: (owners[s['skillId']], s['skillId'], s['maxLv'])
                for s in subskills}
    listed = {}
    groups = dict(prototype['skills'])
    if '601' in groups:
        raise ValueError('Duplicate editor roster for 601')
    groups['601'] = story['skills601']
    for avatar, skills in groups.items():
        for skill in skills:
            for sub in skill['subs']:
                key = sub['id']
                if key in listed or not sub['name'].strip():
                    raise ValueError(f'Duplicate or unnamed editor skill {key}')
                listed[key] = int(avatar), skill['id'], sub['max']
    changed = sorted(i for i in expected.keys() | listed.keys() if expected.get(i) != listed.get(i))
    if changed or len(expected) != len(subskills) or len(expected) < 391:
        raise ValueError(f'Editor/runtime skill mismatch ({len(listed)}/{len(expected)}): {changed}')
    return len(listed)


def _purchases(server, folder):
    import server19_avatar_skills as skills
    _, subs, levels = skills.skill_catalog()
    path = folder / 'account.json'
    counts = {}
    for avatar, skill, sub, maximum, partner in PURCHASES:
        meta = subs[sub]
        if meta['maxLv'] != maximum or meta['skillId'] != skill:
            raise ValueError(f'Unexpected B19 skill metadata for {sub}')
        account = dict(schema=1, uid=1024, main=dict(level=80, skill_point_limit=50),
                       weapon_list=[], stigmata_list=[], material_list=[],
                       avatar_list=[dict(avatar_id=a, level=80, star=5, skill_list=[])
                                    for a, *_ in PURCHASES])
        req = dict(avatar_id=avatar, skill_id=skill, sub_skill_id=sub)
        name = 'AvatarSubSkillLevelUpReq'
        server.proto.encode_message(name, req)
        for level in range(maximum + 1):
            account['main'].update(scoin=5000000, skill_point=50)
            account.pop('skill_point_runtime', None)
            costs = skills.material_cost(meta, levels, level) if level < maximum else {}
            account['material_list'] = [dict(id=k, num=n + 1) for k, n in costs.items()]
            before = json.dumps(account).encode()
            path.write_bytes(before)
            response = server.response(name, account, req, account_path=path)
            server.proto.encode_message(*response)
            code = response[1]['retcode']
            if level == maximum:
                if code != 10 or path.read_bytes() != before:
                    raise ValueError(f'Max-level skill {sub} was not rejected cleanly')
                break
            if response[0] != 'AvatarSubSkillLevelUpRsp' or code:
                raise ValueError(f'Skill {sub} at level {level} returned {code}')
            account = json.loads(path.read_bytes())
            learned = {(a['avatar_id'], s['skill_id'], r['sub_skill_id']): r['level']
                       for a in account['avatar_list'] for s in a['skill_list']
                       for r in s['sub_skill_list']}
            expected = {(a, s, i): level + 1 for a, s, i, *_ in PURCHASES if i in (sub, partner)}
            if learned != expected:
                raise ValueError(f'Incorrect saved/shared level for skill {sub} at {level + 1}')
            required = meta['unlockLv'] + level * meta['unlockLvAdd']
            coins = levels[required]['SCoin_1'][meta['lvUpScoinType']] if level else meta['unlockScoin']
            points = meta['preLvPoint'] if level else meta['unlockPoint']
            if (account['main']['scoin'] != 5000000 - coins or account['main']['skill_point'] != 50 - points
                    or {r['id']: r['num'] for r in account['material_list']} != dict.fromkeys(costs, 1)):
                raise ValueError(f'Incorrect cost for skill {sub} at {level + 1}')
        counts[str(sub)] = maximum
    return counts


def _check_build(work):
    # Use the builder's own runtime only after matching it to the signed archive.
    # Never import code from an arbitrary APK or a player's save.
    runtime = work / 'runtime'
    native = work / 'native/libil2cpp.so'
    with zipfile.ZipFile(work / 'candidate.apk') as apk:
        raw = apk.read('assets/runtime.zip')
        with (work / 'runtime.zip').open('rb') as built:
            if hashlib.sha256(raw).digest() != hashlib.file_digest(built, 'sha256').digest():
                raise ValueError('Runtime ZIP in signed APK changed')
        with zipfile.ZipFile(io.BytesIO(raw)) as packed:
            for row in packed.infolist():
                if row.is_dir():
                    continue
                file = (runtime / row.filename).resolve()
                file.relative_to(runtime.resolve())
                if file.read_bytes() != packed.read(row):
                    raise ValueError('Runtime file in signed APK changed: ' + row.filename)
        prototype = json.loads(apk.read('assets/prototype-data.json'))
        story = json.loads(apk.read('assets/story-data.json'))
    os.environ['BH3_PACKAGED_NATIVE_LIBRARY'] = str(native)
    sys.path.insert(0, str(runtime))
    import server19_portable as portable
    with tempfile.TemporaryDirectory(prefix='skill-', dir=work) as tmp:
        server, _ = portable.configure(tmp)
        import server19_stage as stage
        count = check_editor(prototype, story, stage._table('avatardata'), stage._table('avatarsubskilldata'))
        return {'editor_subskills': count, 'purchases': _purchases(server, Path(tmp))}


def verify_build(work):
    """Separate process for each ABI so Python import and table caches cannot leak."""
    from .core import BuildError
    env = {k: v for k, v in os.environ.items() if k not in ('BH3_KEYSTORE_PASSWORD', 'BH3_KEY_PASSWORD')}
    result = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', str(Path(__file__).resolve()),
                             str(Path(work).resolve())], capture_output=True, encoding='utf-8',
                            env=env, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        raise BuildError('B19 技能回归检查失败\n' + result.stderr.strip())
    return json.loads(result.stdout)


if __name__ == '__main__':
    print(json.dumps(_check_build(Path(sys.argv[1]))))
