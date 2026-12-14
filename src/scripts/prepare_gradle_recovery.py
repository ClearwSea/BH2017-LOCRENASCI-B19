"""Generate the B19 offline cache inventory and optional release recovery ZIP."""
from hashlib import sha256, file_digest
from pathlib import Path
import json
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

BASE = '14180255c565751298e5fba041329c39fef657f7c1300bbeae6b91dd56c42605'
PREFIX = 'BH-LOCRENASCI-Builder/tools/android/gradle-user/'


def generate(base, dest):
    with base.open('rb') as stream:
        if file_digest(stream, 'sha256').hexdigest() != BASE:
            raise ValueError('Expected the published V1.1.1 Windows x64 base')
    inventory = {}
    with ZipFile(base) as source, ZipFile(dest / 'gradle-recovery.zip', 'w') as recovery:
        def include(name, data):
            recovery.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)

        include('Apache-2.0.txt', source.read('BH-LOCRENASCI-Builder/LICENSES/Apache-2.0.txt'))
        include('NOTICE.txt', b'Unmodified Android build dependencies and Gradle cache metadata from '
                b'BH-LOCRENASCI-Builder V1.1.1. See the base LICENSES and THIRD-PARTY-INVENTORY.json.')
        for name in sorted(source.namelist()):
            if not name.startswith(PREFIX) or name.endswith('/') or name.endswith('/gc.properties'):
                continue
            rel = name[len(PREFIX):]
            data = source.read(name)
            inventory[rel] = sha256(data).hexdigest()
            # Keep the long tail and mutable indexes in a flat archive, outside Git.
            if len(rel) >= 170 or rel.endswith('.bin'):
                if inventory[rel] not in recovery.NameToInfo:
                    include(inventory[rel], data)
    (dest / 'gradle-files.json').write_bytes((json.dumps(inventory, indent=2) + '\n').encode())


if __name__ == '__main__':
    generate(Path(sys.argv[1]), Path(sys.argv[2]))
