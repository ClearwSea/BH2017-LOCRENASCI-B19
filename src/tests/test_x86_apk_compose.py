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
    def test_display_name_for_app_game_and_inherited_launcher_label(self):
        m = apk_format.Manifest.__new__(apk_format.Manifest)
        m.strings, m.ids = [], []
        game = 'com.miHoYo.overridenativeactivity.OverrideNativeActivity'
        attr = m.attribute
        # Package is an unqualified attribute outside the Android resource IDs.
        m.index('package')
        old_label = attr('label', 0x7f040000, 0x01010001, kind=1)
        activities = m.element('activity', [attr('name', game, 0x01010003), old_label])
        activities += m.element('activity', [attr('name', 'other', 0x01010003),
                                             attr('label', 'Other', 0x01010001)])
        app = m.element('application', [old_label], activities)
        # encode() replaces the string pool and resource map at these positions.
        m.chunks = [bytearray(b'\x01\x00'), bytearray(b'\x80\x01')]
        m.chunks += m.element('manifest', [attr('package', apk_format.OLD, 0)], app)
        m.patch()
        parsed = apk_format.Manifest(m.encode())
        names = {}
        for chunk in parsed.chunks:
            if chunk[:2] != b'\x02\x01':
                continue
            tag = parsed.text(apk_format.u32(chunk, 20))
            attrs = {parsed.text(apk_format.u32(chunk, p+4)): parsed.text(apk_format.u32(chunk, p+16))
                     for p in parsed.attrs(chunk) if chunk[p+15] == 3}
            if tag == 'manifest':
                self.assertEqual(attrs['package'], apk_format.NEW)
            if tag in ('application', 'activity'):
                names[attrs.get('name', tag)] = attrs.get('label')
        self.assertEqual(names['application'], '崩坏·2017')
        self.assertEqual(names[game], '崩坏·2017')
        self.assertEqual(names['other'], 'Other')
        self.assertIsNone(names['local.bh3.server19probe.GmProbeLauncher'])

    def test_target_filter_and_default_compatibility(self):
        for abi in (None, "armeabi-v7a", "x86"):
            with self.subTest(abi=abi), tempfile.TemporaryDirectory() as temp:
                p = Path(temp)
                icons = ['res/drawable' + d + '/app_icon.png' for d in
                         ('', '-ldpi-v4', '-hdpi-v4', '-xhdpi-v4', '-xxhdpi-v4', '-xxxhdpi-v4')]
                with zipfile.ZipFile(p/"game.apk", "w") as z:
                    for path in icons + ['res/drawable/other.png']:
                        z.writestr(path, b'old image')
                    for n in ("AndroidManifest.xml", "classes.dex", "lib/x86/libil2cpp.so", "lib/armeabi-v7a/libil2cpp.so"):
                        z.writestr(n, b"original")
                with zipfile.ZipFile(p/"host.apk", "w") as z:
                    z.writestr("classes.dex", b"host")
                    z.writestr("lib/x86/libpython.so", b"x86 python")
                    z.writestr("lib/armeabi-v7a/libpython.so", b"arm python")
                (p/"native.so").write_bytes(b"patched")
                icon = p / 'app-icon.png'
                icon.write_bytes(b'new image')
                with patch.object(apk_format, "Manifest", ManifestStub):
                    apk_format.build(p/"game.apk", p/"host.apk", p/"native.so", p/"out.apk", abi=abi, icon=icon if abi else None)
                target = abi or "armeabi-v7a"
                with zipfile.ZipFile(p/"out.apk") as z:
                    for path in icons:
                        self.assertEqual(z.read(path), b'new image' if abi else b'old image')
                    self.assertEqual(z.read('res/drawable/other.png'), b'old image')
                    self.assertEqual(z.read(f"lib/{target}/libil2cpp.so"), b"patched")
                    self.assertEqual(z.read("classes2.dex"), b"host")
                    self.assertEqual(z.read(f"lib/{target}/libpython.so"), (b"x86 python" if abi=="x86" else b"arm python"))
                    self.assertEqual("lib/armeabi-v7a/libil2cpp.so" in z.namelist(), target=="armeabi-v7a")
                    self.assertEqual("lib/x86/libil2cpp.so" in z.namelist(), target=="x86")
