"""Build Android hosts in a fresh short directory, never in the shared Gradle cache."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import tempfile
import zipfile

from .core import BuildError

HERE = Path(__file__).parent
RECOVERY = HERE / 'gradle-recovery.zip'
BASE_NAME = 'BH-LOCRENASCI-Builder-Base-Windows-x64.zip'
BASE_MEMBER = 'BH-LOCRENASCI-Builder/tools/android/gradle-user/'
HINT = (r'请保留 user-data（含签名密钥），将原底座 ZIP 完整解压到新的短目录，'
        r'例如 C:\B\构建器.exe，避免再套一层文件夹。仅移动残缺的目录可能无效。')


def units(path):
    return len(str(path).encode('utf-16-le')) // 2


def inventory():
    return json.loads((HERE / 'gradle-files.json').read_bytes())


def path_notice(tools):
    longest = max(units(tools / 'gradle-user' / rel) for rel in inventory())
    if longest >= 260:
        return f'底座路径较长（最长 {longest} 字符），部分解压工具可能漏文件。' + HINT
    return ''


def extended(path):
    text = str(path.absolute())
    if os.name != 'nt' or text.startswith(('\\\\?\\', '\\\\.\\')):
        return Path(text)
    return Path('\\\\?\\UNC\\' + text[2:] if text.startswith('\\\\') else '\\\\?\\' + text)


def _read(path):
    try:
        return extended(path).read_bytes()
    except OSError:
        return b''


def _member(stack, opened, archive, name):
    if archive not in opened:
        try:
            opened[archive] = stack.enter_context(zipfile.ZipFile(extended(archive)))
        except (OSError, zipfile.BadZipFile):
            opened[archive] = None
    z = opened[archive]
    if z is not None:
        try:
            if z.getinfo(name).file_size <= 128 * 1024 * 1024:
                return z.read(name)
        except (KeyError, OSError, RuntimeError, zipfile.BadZipFile):
            pass
    return b''


def prepare(tools, destination=None):
    """Preflight and staging use the same checks. Only verified bytes reach Gradle."""
    source = tools / 'gradle-user'
    base = tools.parent.parent
    archives = [folder / BASE_NAME for folder in (base, base.parent, Path.home() / 'Downloads')]
    missing, recovered = [], 0
    with ExitStack() as stack:
        opened = {}
        for rel, expected in inventory().items():
            data = _read(source / rel)
            if hashlib.sha256(data).hexdigest() != expected:
                for archive, name in [(RECOVERY, expected)] + [(p, BASE_MEMBER + rel) for p in archives]:
                    data = _member(stack, opened, archive, name)
                    if hashlib.sha256(data).hexdigest() == expected:
                        recovered += 1
                        break
                else:
                    missing.append(rel)
                    continue
            if destination is not None:
                target = destination / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
    if missing:
        raise BuildError(f'底座有 {len(missing)} 个离线依赖缺失或损坏（如 {Path(missing[0]).name}）。'
                         f'可将原版 {BASE_NAME} 放在构建器.exe 旁重试。' + HINT)
    return recovered


@contextmanager
def workspace(tools):
    # The longest pinned Gradle path is 215 UTF-16 units, relative to GRADLE_USER_HOME.
    longest = max(map(units, inventory()))
    parents = [Path(tempfile.gettempdir()), Path.home(), tools.parents[1], Path(tools.anchor)]
    for parent in dict.fromkeys(parents):
        if not parent.is_absolute() or units(parent / 'b19xxxxxxxx' / 'g') + 1 + longest >= 260:
            continue
        try:
            tmp = tempfile.TemporaryDirectory(prefix='b19', dir=parent, ignore_cleanup_errors=True)
        except OSError:
            continue
        with tmp as folder:
            root = Path(folder)
            count = prepare(tools, root / 'g')
            if count:
                print(f'已在临时目录恢复 {count} 个 Gradle 离线依赖或索引，未修改底座。', flush=True)
            yield root
            return
    raise BuildError('无法创建可写的短路径临时目录。可把 TEMP 设为有写入权限的短目录。' + HINT)


@contextmanager
def build_path(work):
    """Keep Windows tools away from deep output paths. Return all logs to the job."""
    if os.name != 'nt' or (units(work) <= 80 and str(work).isascii()):
        yield work
        return
    # Stay on the output volume so restoring the directory needs no second copy.
    for parent in work.parents:
        if units(parent) > 55 or not str(parent).isascii():
            continue
        try:
            folder = Path(tempfile.mkdtemp(prefix='b19-', dir=parent))
        except OSError:
            continue
        staged = folder / 'w'
        try:
            print(f'使用短路径构建，临时目录 {folder}', flush=True)
            yield staged
        finally:
            try:
                if staged.exists():
                    os.rename(extended(staged), extended(work))
                folder.rmdir()
            except OSError as error:
                raise BuildError(f'无法将临时构建记录移回输出目录，文件保留在 {folder}。' + HINT) from error
        return
    raise BuildError('无法在输出盘创建可写的短目录。请选择较短的英文输出路径。' + HINT)
