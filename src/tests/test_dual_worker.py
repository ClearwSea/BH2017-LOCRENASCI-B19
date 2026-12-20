"""Test the same entry point used by Tk and automation with isolated fake stages."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from packager import desktop_worker, original


class BatchWorkerTests(unittest.TestCase):
    def test_default_explicit_and_batch(self):
        for flag, targets in ((None, ['armeabi-v7a']), ('x86', ['x86']), ('all', ['armeabi-v7a', 'x86'])):
            with self.subTest(flag=flag), tempfile.TemporaryDirectory() as td:
                root = Path(td)
                key = root / 'test.jks'
                key.touch()
                settings = dict(base=td, keystore=str(key))
                paths = dict.fromkeys(('client19', 'client24', 'resources7x', 'supplements', 'output',
                                       'tools_root', 'zig', 'ffmpeg', 'voice_decoder', 'wheelhouse'), root)
                calls = []

                def fake(config, reuse_data):
                    target = config['abi']
                    work = Path(config['work_dir'])
                    if calls:
                        # On Windows the second build may run in a temporary short path.
                        # The first one's data must already be back under the original job.
                        job, = (p for p in root.glob('B19-*') if (p / 'A32/work/data').is_dir())
                        self.assertEqual(reuse_data, job / 'A32/work/data')
                        self.assertEqual((reuse_data / 'source').read_text(), calls[0])
                    else:
                        self.assertIsNone(reuse_data)
                    (work / 'data').mkdir(parents=True)
                    (work / 'data/source').write_text(target)
                    calls.append(target)
                    (work / 'embedded').mkdir(parents=True)
                    (work / 'candidate.apk').write_text(target)
                    (work / 'embedded/client-videos.zip').write_bytes(b'video')
                    return {}

                args = ['worker'] + (['--abi', flag] if flag else [])
                with patch.dict(os.environ), patch.object(sys, 'argv', args), \
                        patch.object(sys, 'stdin', io.StringIO(json.dumps(settings))), \
                        patch.object(desktop_worker, 'check', return_value=paths), \
                        patch.object(original, 'load_config', side_effect=lambda p: json.loads(p.read_bytes())), \
                        patch.object(original, 'build', side_effect=fake), redirect_stdout(io.StringIO()):
                    self.assertEqual(desktop_worker.main(), 0)
                self.assertEqual(calls, targets)
                job, = root.glob('B19-*')
                self.assertEqual(len(list(job.glob('*.apk'))), len(targets))
                self.assertEqual(len(list(job.rglob('client-videos.zip'))), 1)
                summary = json.loads((job / 'build-result.json').read_bytes())
                self.assertEqual(summary['status'], 'success')
                self.assertEqual(list(summary['targets']), targets)

