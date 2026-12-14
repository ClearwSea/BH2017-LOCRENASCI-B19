"""Rebuild the historical six-batch x86 native library from a 1.9 APK."""
import hashlib
from pathlib import Path
import tempfile
import zipfile

from . import x86_native, x86_story, x86_abyss, x86_stigmata

EXPECTED_SHA256 = "d505b2b68d0faab9a9288c116aa381fef0d1f9f2ddd69a8ee78ca8f66ae9b90a"


def apply(client19, output, zig):
    """Patch the original APK's x86 library and return its measured fingerprint."""
    output = Path(output)
    with zipfile.ZipFile(client19) as archive:
        data = archive.read("lib/x86/libil2cpp.so")
    data = x86_native.apply_bytes(data)
    data = x86_story.daily_quick_notification(data)
    data = x86_story.preserve_face_textures(data)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x86-hooks-", dir=output.parent) as temp:
        temp = Path(temp)
        data = x86_story.full_story_hooks(data, zig, temp / "story.o")
        data = x86_abyss.abyss_hooks(data, zig, temp / "abyss.o")
        data = x86_stigmata.stigmata_hooks(data, zig, temp / "stigmata.o")
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_SHA256:
        raise ValueError("Unexpected x86 six-batch output SHA-256: " + digest)
    output.write_bytes(data)
    return {"sha256": digest, "bytes": len(data)}

