import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from packager import windows_paths as paths


class WindowsPathsTests(unittest.TestCase):
    def test_length_warning(self):
        self.assertFalse(paths.path_notice(Path('C:/B/tools/android')))
        self.assertIn(r'C:\B\构建器.exe', paths.path_notice(Path('C:/bbb/BH-LOCRENASCI-Builder/tools/android')))
        self.assertEqual(paths.units('测🎮'), 3)

    def test_immutable_source_and_per_build_recovery(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            tools = root / 'tools/android'
            cache = tools / 'gradle-user'
            cache.mkdir(parents=True)
            broken = cache / 'index.bin'
            broken.write_bytes(b'wrong')
            payload = {'index.bin': b'original', 'lost.jar': b'dependency'}
            hashes = {k: hashlib.sha256(v).hexdigest() for k, v in payload.items()}
            recovery = root / 'test.zip'
            with patch.object(paths, 'inventory', return_value=hashes), \
                    patch.object(paths, 'RECOVERY', recovery), patch.object(paths, 'BASE_NAME', 'fixture-only.zip'):
                with self.assertRaisesRegex(paths.BuildError, '短目录'):
                    paths.prepare(tools)
                with zipfile.ZipFile(recovery, 'w') as archive:
                    for name, data in payload.items():
                        archive.writestr(hashes[name], data)
                self.assertEqual(paths.prepare(tools), 2)
                with paths.workspace(tools) as temp:
                    for name, data in payload.items():
                        self.assertEqual((temp / 'g' / name).read_bytes(), data)
                self.assertFalse(temp.exists())
                self.assertEqual(broken.read_bytes(), b'wrong')
                self.assertFalse((cache / 'lost.jar').exists())
                with zipfile.ZipFile(recovery, 'w') as archive:
                    archive.writestr(hashes['lost.jar'], b'bad')
                with self.assertRaises(paths.BuildError):
                    paths.prepare(tools)
                with zipfile.ZipFile(root / paths.BASE_NAME, 'w') as archive:
                    for name, data in payload.items():
                        archive.writestr(paths.BASE_MEMBER + name, data)
                self.assertEqual(paths.prepare(tools), 2)

    @unittest.skipUnless(paths.os.name == 'nt', 'Windows paths')
    def test_long_job_keeps_diagnostics_after_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder) / ('目录' * 32) / 'work'
            work.parent.mkdir()
            with self.assertRaisesRegex(ValueError, 'test failure'):
                with paths.build_path(work) as staged:
                    self.assertLess(paths.units(staged), 80)
                    staged.mkdir()
                    (staged / 'log').write_bytes(b'test')
                    raise ValueError('test failure')
            self.assertEqual((work / 'log').read_bytes(), b'test')
            self.assertFalse(staged.parent.exists())
