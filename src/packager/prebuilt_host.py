"""Assemble Android host APKs from verified prebuilt ABI bundles without Gradle."""
import hashlib
import json
from pathlib import Path
import re
import zipfile

from .core import ROOT, BuildError, digest, write_json

PREBUILT_DIR = Path(__file__).with_name('prebuilt')
MANIFEST_PATH = PREBUILT_DIR / 'hosts.json'
STATIC_ASSETS = ('artwork.zip', 'prototype-data.json', 'story-data.json')


def load_manifest():
    if not MANIFEST_PATH.is_file():
        return None
    data = json.loads(MANIFEST_PATH.read_text(encoding='utf-8'))
    if data.get('schema') != 1 or not isinstance(data.get('hosts'), dict):
        raise BuildError('Invalid prebuilt host manifest: ' + str(MANIFEST_PATH))
    return data


def available(abi=None):
    """Return True when verified prebuilt host bundles are present for the target ABI."""
    data = load_manifest()
    if not data:
        return False
    hosts = data['hosts']
    targets = (abi,) if abi in ('armeabi-v7a', 'x86') else ('armeabi-v7a', 'x86')
    for target in targets:
        row = hosts.get(target)
        if not isinstance(row, dict):
            return False
        archive = PREBUILT_DIR / row.get('file', '')
        if not archive.is_file():
            return False
    return True


def verify_bundle(abi):
    data = load_manifest()
    if not data or abi not in data['hosts']:
        raise BuildError('Missing prebuilt host bundle for ABI: ' + str(abi))
    row = data['hosts'][abi]
    archive = PREBUILT_DIR / row['file']
    if not archive.is_file() or archive.stat().st_size != row['size'] or digest(archive) != row['sha256']:
        raise BuildError(f'Prebuilt host checksum mismatch for {abi}: {archive.name}')
    return archive, row


def assemble(work, abi, launcher_art=None):
    """Create work/prebuilt-host.apk containing prebuilt dex/chaquopy/libs + dynamic assets."""
    work = Path(work)
    archive, row = verify_bundle(abi)
    runtime_zip = work / 'runtime.zip'
    if not runtime_zip.is_file():
        raise BuildError('Missing runtime.zip before prebuilt host assembly')
    out_apk = work / 'prebuilt-host.apk'
    if out_apk.exists():
        out_apk.unlink()
    assets_src = ROOT / 'android-server-probe/app/src/main/assets'
    written = set()
    with zipfile.ZipFile(archive, 'r') as src, zipfile.ZipFile(out_apk, 'w', compression=zipfile.ZIP_STORED) as dst:
        for info in src.infolist():
            name = info.filename
            if info.is_dir():
                continue
            if not (re.fullmatch(r'classes\d*\.dex', name)
                    or name.startswith(f'lib/{abi}/')
                    or name.startswith('assets/chaquopy/')):
                raise BuildError('Unexpected entry in prebuilt host bundle: ' + name)
            dst.writestr(name, src.read(info))
            written.add(name)
        for asset_name in STATIC_ASSETS:
            src_file = assets_src / asset_name
            if not src_file.is_file():
                raise BuildError('Missing static host asset: ' + str(src_file))
            dst.write(src_file, 'assets/' + asset_name)
            written.add('assets/' + asset_name)
        dst.write(runtime_zip, 'assets/runtime.zip')
        written.add('assets/runtime.zip')
        gm_page = work / 'gm2017.html'
        if gm_page.is_file():
            dst.write(gm_page, 'assets/gm2017.html')
            written.add('assets/gm2017.html')
        if launcher_art is not None and Path(launcher_art).is_file():
            dst.write(launcher_art, 'assets/launcher-hero-bg.png')
            written.add('assets/launcher-hero-bg.png')
    return {
        'host': str(out_apk),
        'abi': abi,
        'mode': 'prebuilt',
        'bundle': row['file'],
        'bundle_sha256': row['sha256'],
        'version': row.get('version'),
        'entries': len(written),
    }


def extract_bundle(source_apk, abi, output_zip, version):
    """Developer helper: extract clean ABI-only host bundle from a Gradle-built debug APK."""
    source_apk = Path(source_apk)
    output_zip = Path(output_zip)
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    kept_prefixes = (f'lib/{abi}/', 'assets/chaquopy/')
    allowed_libs = (
        'libserver19paths.so', 'libchaquopy_java.so',
        'libcrypto_chaquopy.so', 'libcrypto_python.so',
        'libpython3.11.so', 'libpython3.so',
        'libsqlite3_chaquopy.so', 'libsqlite3_python.so',
        'libssl_chaquopy.so', 'libssl_python.so',
    )
    count = 0
    with zipfile.ZipFile(source_apk, 'r') as zin, zipfile.ZipFile(
        output_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as zout:
        for info in sorted(zin.infolist(), key=lambda i: i.filename):
            name = info.filename
            if info.is_dir():
                continue
            is_dex = bool(re.fullmatch(r'classes\d*\.dex', name))
            is_lib = name.startswith(f'lib/{abi}/') and Path(name).name in allowed_libs
            is_chq = name.startswith('assets/chaquopy/')
            if not (is_dex or is_lib or is_chq):
                continue
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 25, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, zin.read(info))
            count += 1
    if count < 20:
        raise BuildError(f'Extracted prebuilt host looks incomplete ({count} entries)')
    return {
        'file': output_zip.name,
        'abi': abi,
        'version': version,
        'entries': count,
        'size': output_zip.stat().st_size,
        'sha256': digest(output_zip),
    }


def write_manifest(entries, version):
    write_json(MANIFEST_PATH, {
        'schema': 1,
        'version': version,
        'hosts': {row['abi']: row for row in entries},
    })
