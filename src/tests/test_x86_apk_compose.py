import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile
from packager import apk_format


class ManifestStub:
    def __init__(self, raw): self.strings = [apk_format.NEW]
    def patch(self): pass
    def encode(self): return b"manifest"


class ComposeAbiTests(unittest.TestCase):
    def test_target_filter_and_default_compatibility(self):
        for abi in (None, "armeabi-v7a", "x86"):
            with self.subTest(abi=abi), tempfile.TemporaryDirectory() as temp:
                p = Path(temp)
                with zipfile.ZipFile(p/"game.apk", "w") as z:
                    for n in ("AndroidManifest.xml", "classes.dex", "lib/x86/libil2cpp.so", "lib/armeabi-v7a/libil2cpp.so"):
                        z.writestr(n, b"original")
                with zipfile.ZipFile(p/"host.apk", "w") as z:
                    z.writestr("classes.dex", b"host")
                    z.writestr("lib/x86/libpython.so", b"x86 python")
                    z.writestr("lib/armeabi-v7a/libpython.so", b"arm python")
                (p/"native.so").write_bytes(b"patched")
                with patch.object(apk_format, "Manifest", ManifestStub):
                    apk_format.build(p/"game.apk", p/"host.apk", p/"native.so", p/"out.apk", abi=abi)
                target = abi or "armeabi-v7a"
                with zipfile.ZipFile(p/"out.apk") as z:
                    self.assertEqual(z.read(f"lib/{target}/libil2cpp.so"), b"patched")
                    self.assertEqual(z.read("classes2.dex"), b"host")
                    self.assertEqual(z.read(f"lib/{target}/libpython.so"), (b"x86 python" if abi=="x86" else b"arm python"))
                    self.assertEqual("lib/armeabi-v7a/libil2cpp.so" in z.namelist(), target=="armeabi-v7a")
                    self.assertEqual("lib/x86/libil2cpp.so" in z.namelist(), target=="x86")
