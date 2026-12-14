"""Install the two equipment cap readers on the x86 Abyss candidate."""
import hashlib
from pathlib import Path
import struct
import subprocess

from .x86_story import _story_object


def stigmata_hooks(data, zig, object_path):
    expected = "5b77e657e457cb74a64e8c65732708471d48ecb89331c9bf156bff68734654d4"
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unsupported x86 stigmata patch input")
    source = Path(__file__).with_name("x86_stigmata_hooks.S")
    subprocess.run([str(zig), "cc", "-target", "x86-freestanding-none",
                    "-c", str(source), "-o", str(object_path)], check=True)
    code, labels = _story_object(object_path.read_bytes())
    phoff, = struct.unpack_from("<I", data, 28)
    segment = phoff + 7 * 32
    offset, address, used, start = 0x35DC000, 0x3652000, 0x9F6, 0xA00
    if (labels["stigmata_start"] != 0 or start + len(code) > 0x1000
            or struct.unpack_from("<8I", data, segment) !=
            (1, offset, address, address, used, used, 5, 0x1000)
            or any(data[offset + used:offset + start + len(code)])):
        raise ValueError("x86 stigmata executable slot differs")
    result = bytearray(data)
    result[offset + start:offset + start + len(code)] = code
    struct.pack_into("<II", result, segment + 16, start + len(code), start + len(code))
    for site, before, label in (
        (0x8D1D57, bytes.fromhex("f30f11442404"), "extra_normal_cap"),
        (0xA3B2BC, bytes.fromhex("85c00f84f6000000"), "hp_basis_cap"),
    ):
        if data[site:site + len(before)] != before:
            raise ValueError(f"x86 stigmata instruction preimage differs at {site:#x}")
        target = address + start + labels[label]
        result[site:site + len(before)] = (b"\xe9" + struct.pack("<i", target - site - 5)
                                          + b"\x90" * (len(before) - 5))
    return bytes(result)
