"""Point native emergency-quest previews at the reward used by the local server."""
import json

from .core import BuildError, read_json
from .quick_duty import JSON_TABLES, TSV_TABLES


CATALOG = 'runtime/server19-run/sakura-commissions-20261025/candidate-v3/catalog.json'


def reward_links(catalog):
    # A normal commission may share the old rewardId. Never edit rewarddata
    # or the server catalog, which also governs receipts on existing saves.
    levels = [r for r in catalog['levels'] if r['keyQuestID']]
    targets = {r['keyQuestID']: r['keyQuestReward'] for r in levels}
    quests = catalog['key_quests']
    originals = {r['questId']: r['rewardId'] for r in quests}
    if (len(targets) != len(levels) or len(originals) != len(quests)
            or targets.keys() != originals.keys() or not targets
            or any((q['questType'], q['questArea']) != (3, 101) for q in quests)
            or any(not rid or str(rid) not in catalog['rewards'] for rid in targets.values())):
        raise BuildError('Inconsistent Sakura emergency quest catalog')
    return {qid: (originals[qid], rid) for qid, rid in targets.items()}


def align(row, links, seen):
    qid = int(row['questId'])
    urgent = (int(row['questType']), int(row['questArea'])) == (3, 101)
    if not urgent and qid not in links:
        return None
    if not urgent or qid not in links or qid in seen:
        raise BuildError(f'Unexpected Sakura emergency quest row {qid}')
    old, expected = links[qid]
    if int(row['rewardId']) not in (old, expected):
        raise BuildError(f'Unexpected Sakura reward link for {qid}')
    seen.add(qid)
    return expected


def apply(work):
    links = reward_links(read_json(work / CATALOG))
    resource = work / 'resources'
    metadata = resource / JSON_TABLES / 'openworldquestdata'
    table = resource / TSV_TABLES / 'openworldquestdata'
    expected = {new for _, new in links.values()}
    raw_rewards = table.with_name('rewarddata').read_bytes().splitlines()
    if (not raw_rewards[0].startswith(b'RewardID\t')
            or not expected.issubset(int(line.partition(b'\t')[0]) for line in raw_rewards[1:])
            or not expected.issubset(r['RewardID'] for r in read_json(metadata.with_name('rewarddata')))):
        raise BuildError('Missing Sakura client reward data')

    # Validate both encodings before changing either one. Keep reference-only
    # TSV columns, ordering, trailing tabs and original line endings intact.
    raw = metadata.read_bytes()
    rows = json.loads(raw)
    json_ids, tsv_ids = set(), set()
    for row in rows:
        reward = align(row, links, json_ids)
        if reward is not None:
            row['rewardId'] = reward
    body = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    body += raw[raw.rindex(b']') + 1:]

    lines = table.read_bytes().splitlines(keepends=True)
    header = lines[0].decode('utf-8-sig').rstrip('\r\n').split('\t')
    index = header.index('rewardId')
    for number, line in enumerate(lines[1:], 1):
        cells = line.rstrip(b'\r\n').split(b'\t')
        reward = align(dict(zip(header, cells)), links, tsv_ids)
        if reward is not None:
            cells[index] = str(reward).encode('ascii')
            lines[number] = b'\t'.join(cells) + line[len(line.rstrip(b'\r\n')):]

    if json_ids != links.keys() or tsv_ids != json_ids:
        raise BuildError('Incomplete Sakura emergency quest previews')
    metadata.write_bytes(body)
    table.write_bytes(b''.join(lines))
    return {'emergency_quests': len(links)}
