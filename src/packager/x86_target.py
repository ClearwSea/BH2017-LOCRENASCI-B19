"""B19 x86 build target. Never infer compatibility from the emulator's advertised ABI."""
from pathlib import Path
import hashlib
import io
import json
import os
import struct
import tempfile
import zipfile

from .core import BuildError
from . import x86_legacy, x86_ui, x86_equip, x86_shield, x86_training


from . import fast_mode

EXPECTED_SHA256 = fast_mode.X86


def sha(data):
    return hashlib.sha256(data).hexdigest()


def _expect(data, offset, expected):
    expected = bytes.fromhex(expected)
    if data[offset:offset + len(expected)] != expected:
        raise BuildError('x86 compatibility preimage differs at ' + hex(offset))


def _relative(op, site, target):
    return op + struct.pack('<i', target - (site + len(op) + 4))


def _current(data):
    """Inclusive Memorial Arena levels, null AI parameters and weapon-root visibility."""
    data = bytearray(data)
    _expect(data, 0x12ec4f0, '3b470c0f9fc0eb02')
    _expect(data, 0x12ec59b, '3b410c7e16c7442404')
    # Change only the player-level comparison, keeping time and availability checks.
    data[0x12ec4f4] = 0x9d  # setge
    data[0x12ec59e] = 0x7c  # jl
    # A missing attack configuration or SharedFloat skips its assignment only.
    _expect(data, 0x7d740c, '8b403485c00f84a100000085f60f8499000000')
    _expect(data, 0x7d7460, '8b450889c6893424')
    for site in (0x7d7411, 0x7d7419):
        data[site:site + 6] = _relative(b'\x0f\x84', site, 0x7d7460)

    # Existing i386 function frame has 32 bytes of aligned outgoing space.
    # Keep the GameObject at +28 while querying the weapon Transform at +20.
    site = 0x13637d2
    _expect(data, site, '0fb64d0c894c2404890424c744240800000000e8d953ef00')
    _expect(data, 0x1363878, '8b442414')
    ph = struct.unpack_from('<I', data, 28)[0]
    stride, count = struct.unpack_from('<HH', data, 42)
    if stride != 32 or count < 8 or data[18:20] != b'\x03\0':
        raise BuildError('Expected ELF32 i386 load map')
    header = ph + (count - 1) * stride
    kind, start, virtual, _, size, memory, flags, alignment = struct.unpack_from('<8I', data, header)
    if (kind, flags, alignment) != (1, 5, 4096) or size != memory or start + size != len(data):
        raise BuildError('Unexpected final x86 executable segment')
    pos = virtual + size
    code = bytearray.fromhex('8944241c 8b4c2414 890c24 c744240400000000')
    code += _relative(b'\xe8', pos + len(code), 0x22b8f5e)  # Transform.get_parent
    code += b'\x85\xc0'
    code += _relative(b'\x0f\x84', pos + len(code), 0x13637ea)  # skip root
    code += bytes.fromhex('8b44241c 0fb64d0c 894c2404')
    code += _relative(b'\xe9', pos + len(code), site + 8)
    data[site:site + 8] = _relative(b'\xe9', site, pos) + b'\x90' * 3
    data.extend(code)
    struct.pack_into('<II', data, header + 16, size + len(code), size + len(code))
    return bytes(data)


def apply(native, zig):
    native = Path(native)
    if sha(native.read_bytes()) != x86_legacy.EXPECTED_SHA256:
        raise BuildError('The x86 target requires the verified six-batch chain')
    with tempfile.TemporaryDirectory(dir=native.parent) as folder:
        staged = Path(folder) / native.name
        staged.write_bytes(native.read_bytes())
        ui = x86_ui.apply(staged, zig)
        equip = x86_equip.apply(staged, zig)
        training = x86_training.apply(staged, zig)
        data = _current(x86_shield.extend(staged.read_bytes(), zig))
        from . import x86_cabin, x86_story_extra, x86_pages, x86_dialog
        layers = {}
        for layer in (x86_cabin, x86_story_extra, x86_pages, x86_dialog):
            data = layer.apply(data, zig)
            layers[layer.__name__.split('.')[-1]] = sha(data)
        data = fast_mode.patch(data, EXPECTED_SHA256)
        layers['fast_mode'] = sha(data)
        if sha(data) != EXPECTED_SHA256:
            raise BuildError('x86 final native output does not match reviewed image')
        staged.write_bytes(data)
        os.replace(staged, native)
    return dict(sha256=sha(data), ui=ui, equipment=equip, training=training, layers=layers, experimental=True,
                applied=['ordinary-shield', 'memorial-levels', 'fuka-root-visibility', 'fuka-ai-null',
                         'empty-disjoin-reset', 'cook-gold', 'face-material-preload', 'defend-shield-cap',
                         'extra-story-entry', 'dialog-voice-stop', 'weather', 'profile-refresh',
                         'signin-null-fallback', 'deferred-general-dialog'],
                pending=['training-gameplay', 'stigmata-gameplay', 'device-gameplay'])


def verify_apk(path, report):
    with zipfile.ZipFile(path) as z:
        libs = {n for n in z.namelist() if n.startswith('lib/') and n.endswith('.so')}
        expected = {'lib/x86/' + name + '.so' for name in (
            'libil2cpp', 'libunity', 'libmain', 'libserver19paths', 'libpython3.11', 'libchaquopy_java')}
        if not expected <= libs or any(not n.startswith('lib/x86/') for n in libs):
            raise BuildError('Wrong Android ABI or missing x86 libraries')
        for n in libs:
            with z.open(n) as stream:
                header = stream.read(20)
            if header[:6] != b'\x7fELF\x01\x01' or header[18:20] != b'\x03\x00':
                raise BuildError('Not an i386 library: ' + n)
        if 'assets/chaquopy/requirements-x86.imy' not in z.namelist():
            raise BuildError('Missing x86 Python requirements')
        signature = sha(z.read('lib/x86/libil2cpp.so'))
        with zipfile.ZipFile(io.BytesIO(z.read('assets/runtime.zip'))) as rt:
            cap = json.loads(rt.read('build-capabilities.json'))
        if (signature != EXPECTED_SHA256 or signature != report['sha256'] or cap['native_sha256'] != signature or
                cap['resource_manifest_sha256'] != sha(z.read('assets/client-resources.json')) or
                set(cap['records']) != {'chapter1', 'story', 'equipment', 'extra_story'}):
            raise BuildError('Inconsistent x86 runtime, native library or resources')
        return signature



