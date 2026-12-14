"""Port the final-floor UI and damage selector to the x86 story library."""
import hashlib
from pathlib import Path
import struct
import subprocess

from .x86_story import _story_object


def abyss_hooks(data, zig, object_path):
    expected = "c1f95cfee3804bae86cbe5aa18fa3e99d4e0b51b56891cdfa2787c6b4e758e52"
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unsupported x86 Abyss patch input")
    source = Path(__file__).with_name("x86_abyss_hooks.S")
    subprocess.run([str(zig), "cc", "-target", "x86-freestanding-none",
                    "-c", str(source), "-o", str(object_path)], check=True)
    code, labels = _story_object(object_path.read_bytes())
    phoff, = struct.unpack_from("<I", data, 28)
    segment, writable = phoff + 7 * 32, phoff + 2 * 32
    offset, address, used, start = 0x35DC000, 0x3652000, 0x7AA, 0x7B0
    if (labels["abyss_start"] != 0 or start + len(code) > 0x1000
            or struct.unpack_from("<8I", data, segment) !=
            (1, offset, address, address, used, used, 5, 0x1000)
            or struct.unpack_from("<8I", data, writable) !=
            (1, 0x3373000, 0x3373000, 0x3373000, 0x267D60, 0x2DE984, 6, 0x1000)
            or any(data[offset + used:offset + start + len(code)])):
        raise ValueError("x86 Abyss executable slot differs")
    result = bytearray(data)
    result[offset + start:offset + start + len(code)] = code
    struct.pack_into("<II", result, segment + 16, start + len(code), start + len(code))
    struct.pack_into("<I", result, writable + 20, 0x2DE988)
    hooks = (
        (0x9BB4AC, "e871f5feff", "prepare_progress", 0xE8),
        (0x9BBD27, "e8f6ecfeff", "prepare_progress", 0xE8),
        (0x9BD4F9, "e824d5feff", "prepare_progress", 0xE8),
        (0x9AAE6A, "5589e5535756", "continue_or_exit", 0xE9),
        (0x9B2084, "8d65f45e5f5b5dc3", "keep_prepare", 0xE9),
        (0x971FE3, "c786cc00000002000000", "damage_selector", 0xE9),
    )
    for site, before, label, opcode in hooks:
        before = bytes.fromhex(before)
        if data[site:site + len(before)] != before:
            raise ValueError(f"x86 Abyss instruction preimage differs at {site:#x}")
        target = address + start + labels[label]
        result[site:site + len(before)] = (bytes([opcode]) +
            struct.pack("<i", target - site - 5) + b"\x90" * (len(before) - 5))
    return bytes(result)
