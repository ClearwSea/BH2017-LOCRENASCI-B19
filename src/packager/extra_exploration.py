"""Build hidden, daily exploration and EX maps from the supplied client."""
import re
import zipfile
from .core import BuildError, read_json, write_json
from .extra_difficulties import achievements, install_achievements

ACTS = {402, 404, 406, 408, *range(10001, 10007), *range(20001, 20034), *range(21001, 21022)}
FINALS = {101: 107, 102: 112, 103: 117, 201: 1105, 202: 1110, 203: 1115}


def scripts(client, mapping, resources, entries):
    import server19_resources as res
    pending, seen = set(entries), set()
    previous = None
    with zipfile.ZipFile(client) as package:
        while pending:
            name = min(pending)
            pending.remove(name)
            if name in seen:
                continue
            if not re.fullmatch(r'lua/[a-z0-9_ /-]+\.lua', name):
                raise BuildError('Unsafe Lua path: '+name)
            target = resources/name
            if target.is_file() and name not in entries:
                continue  # Keep the local 1.9 implementation of shared modules.
            record = mapping.get(name)
            if not record:
                raise BuildError('Missing Lua dependency: '+name)
            if record['file'] != previous:
                previous = record['file']
                data = package.read('assets/bin/Data/'+previous)
                objects = res.serialized(data)['objects']
            obj = objects[record['path_id']]
            script = res.text_asset(data[obj['offset']:obj['offset']+obj['size']])[1]
            if not script or (target.exists() and target.read_bytes() != script):
                raise BuildError('Invalid exploration script: '+name)
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(script)
            seen.add(name)
            for dep in re.findall(rb"""require\s*\(?['"]([^'"]+)""", script):
                pending.add('lua/'+dep.decode().lower()+'.lua')
    return len(seen)


def extend(catalog, metadata, source, resources, ready, client, mapping):
    from . import extra_baked
    extra_baked.apply(resources.parent/'bh3-server19-baked/_baked')
    acts = [r for r in read_json(source/'extrastoryact') if r['actId'] in ACTS]
    areas = {i:r['areaId'] for r in acts for i in r['stageIdList']}
    fixed = {i:areas[i] for r in acts if r['actType'] == 2 for i in r['stageIdList']}
    if (len(acts), len(areas), len(fixed)) != (64, 184, 22):
        raise BuildError('Unexpected exploration catalog')
    enabled = set(ready['stage_ids']) | areas.keys()
    for folder in (catalog, metadata):
        rows = read_json(folder/'stagedata_main')
        levels = {r['levelId']:r for r in rows if r['levelId'] in areas}
        if levels.keys() != areas.keys():
            raise BuildError('Incomplete exploration levels')
        for i, row in levels.items():
            if areas[i] in FINALS:
                expected = i//10000 * 10000 + FINALS[areas[i]]
                if i%10000 in (191,192,193) and row['preLevelID'] == [0]:
                    row['preLevelID'] = [expected]
                if row['preLevelID'] != [expected]:
                    raise BuildError('Incorrect exploration gate '+str(i))
            if row['type'] != 7 or row['difficulty'] != i//10000-20 or set(row['preLevelID']) - enabled:
                raise BuildError('Invalid exploration level '+str(i))
        write_json(folder/'stagedata_main', rows)
        old = [r for r in read_json(folder/'extrastoryact') if r['actId'] not in ACTS]
        write_json(folder/'extrastoryact', old + acts)
    entries = {r['luaFile'].lower() for r in levels.values()}
    groups, rewards, missions = achievements(source, fixed, levels)
    if len(entries) != 64 or len(missions) != 22 or {m['finishParaInt'] for m in missions} != fixed.keys():
        raise BuildError('Incomplete exploration scripts or rewards')
    count = scripts(client, mapping, resources, entries)
    install_achievements(catalog, metadata, source, groups, rewards, append=True)
    ready['stage_ids'] = sorted(enabled)
    return dict(levels=len(areas), acts=len(acts), achievements=len(missions), scripts=count)
