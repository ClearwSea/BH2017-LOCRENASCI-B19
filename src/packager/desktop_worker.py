"""Build in a child process; passwords arrive on stdin, never in command lines."""
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import traceback
from .core import write_json
from .desktop_runtime import check
from .windows_paths import build_path


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--abi', choices=('armeabi-v7a', 'x86', 'all'))
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args()
    settings = json.load(sys.stdin)
    if args.abi:
        settings['abi'] = args.abi
    paths = check(settings)
    abi = settings.get('abi', 'armeabi-v7a')
    targets = ('armeabi-v7a', 'x86') if abi == 'all' else (abi,)
    if args.probe:
        import importlib.metadata, UnityPy, tkinter
        from .original import build
        print(json.dumps({'status': 'PASS', 'python': sys.version.split()[0],
                          'capstone': importlib.metadata.version('capstone'), 'UnityPy': UnityPy.__version__,
                          'tk': tkinter.TkVersion, 'checks': 'local paths and imports; no build performed'}))
        return 0
    base = Path(settings['base']).resolve()
    job = paths['output'] / datetime.now().strftime('B19-%Y%m%d-%H%M%S-%f')
    job.mkdir(parents=True, exist_ok=False)
    print('@@BUILDER ' + json.dumps({'job': str(job)}, ensure_ascii=False), flush=True)
    key = Path(settings['keystore']) if settings.get('keystore') else base / 'user-data/keys/local-build.jks'
    alias = settings.get('key_alias') or 'builder'
    store_password = settings.get('store_password') or 'android'
    key_password = settings.get('key_password') or store_password
    os.environ.update(BH3_KEYSTORE_PASSWORD=store_password, BH3_KEY_PASSWORD=key_password,
                      PIP_NO_INDEX='1', PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1',
                      ZIG_GLOBAL_CACHE_DIR=str(base / 'user-data/cache/zig'))
    if not key.exists():
        key.parent.mkdir(parents=True, exist_ok=True)
        keytool = next((paths['tools_root'] / 'jdk').glob('*/bin/keytool.exe'))
        subprocess.run([str(keytool), '-genkeypair', '-noprompt', '-storetype', 'JKS',
            '-keystore', str(key), '-alias', alias, '-keyalg', 'RSA', '-keysize', '2048',
            '-validity', '10000', '-dname', 'CN=Offline Local Build',
            '-storepass:env', 'BH3_KEYSTORE_PASSWORD', '-keypass:env', 'BH3_KEY_PASSWORD'],
            check=True, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    from .original import build, load_config
    from .core import digest
    results = {}
    data = None
    for target in targets:
        print('@@BUILDER ' + json.dumps({'abi':target}), flush=True)
        label = 'X86' if target == 'x86' else 'A32'
        directory = job / label
        directory.mkdir()
        try:
            config_keys = ('client19', 'client24', 'resources7x', 'supplements',
                           'tools_root', 'zig', 'ffmpeg', 'voice_decoder')
            config = {k: str(paths[k]) for k in config_keys}
            if paths['wheelhouse'].is_dir():
                config['wheelhouse'] = str(paths['wheelhouse'])
            work = directory / 'work'
            config.update(abi=target, schema=1, mode='original-inputs', work_dir=str(work),
                          keystore=str(key), key_alias=alias)
            config_path = directory / 'build-config.local.json'
            write_json(config_path, config)
            loaded = load_config(config_path)
            with build_path(work) as staged:
                loaded['work_dir'] = staged
                receipt = build(loaded, reuse_data=data)
            if data is None:
                data = work / 'data'
            apk = job / ('B19-' + label + '.apk')
            video = job / 'client-videos.zip'
            source = work / 'embedded/client-videos.zip'
            if video.exists() and digest(video) != digest(source):
                raise ValueError('两份视频包摘要不同，已保留工作目录供核对')
            if not video.exists():
                shutil.move(source, video)
            else:
                source.unlink()
            shutil.move(work / 'candidate.apk', apk)
            receipt.update(apk='../../' + apk.name, external_pack='../../' + video.name)
            write_json(work / 'original-build.json', receipt)
            results[target] = dict(status='success', apk=apk.name, sha256=digest(apk),
                                   external_pack=video.name, video_sha256=digest(video))
            for name in ('unsigned.apk', 'aligned.apk'):
                (work / name).unlink(missing_ok=True)
        except Exception as exc:
            results[target] = dict(status='failed', error=str(exc))
            traceback.print_exc()
        success = all(row['status']=='success' for row in results.values())
        status = ('success' if len(results)==len(targets) else 'running') if success else 'failed'
        summary = dict(status=status, abi=abi, targets=results, mode='original-inputs',
                       human_gameplay='pending', uses_reference_runtime_or_patched_library_as_input=False)
        if len(targets)==1:
            summary.update(results[target])
        write_json(job / 'build-result.json', summary)
    if not success:
        return 1
    print('@@BUILDER ' + json.dumps({'success': True, 'job': str(job)}, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except Exception as error:
        print('构建失败：' + str(error), flush=True)
        traceback.print_exc()
        raise SystemExit(1)
