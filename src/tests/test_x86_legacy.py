import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zipfile

from packager import x86_legacy


class LegacyNativeTests(unittest.TestCase):
    def test_rejects_wrong_original_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apk, output = root / "input.apk", root / "out.so"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("lib/x86/libil2cpp.so", b"unsupported")
            with self.assertRaisesRegex(ValueError, "Unsupported original x86"):
                x86_legacy.apply(apk, output, "zig")
            self.assertFalse(output.exists())

    def test_rejects_unexpected_final_library_without_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            apk, output = root / "input.apk", root / "out.so"
            with zipfile.ZipFile(apk, "w") as archive:
                archive.writestr("lib/x86/libil2cpp.so", b"input")
            identity = lambda data, *args: data
            with patch.object(x86_legacy.x86_native, "apply_bytes", identity), \
                 patch.object(x86_legacy.x86_story, "daily_quick_notification", identity), \
                 patch.object(x86_legacy.x86_story, "preserve_face_textures", identity), \
                 patch.object(x86_legacy.x86_story, "full_story_hooks", identity), \
                 patch.object(x86_legacy.x86_abyss, "abyss_hooks", identity), \
                 patch.object(x86_legacy.x86_stigmata, "stigmata_hooks", identity):
                with self.assertRaisesRegex(ValueError, "Unexpected x86 six-batch"):
                    x86_legacy.apply(apk, output, "zig")
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
