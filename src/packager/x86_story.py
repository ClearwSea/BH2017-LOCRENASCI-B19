"""Native changes for the x86 story preview."""
import hashlib
from pathlib import Path
import struct
import subprocess


def daily_quick_notification(data):
    """Port ARM's 30099 exception at the DailyMissionNeedNotify call site."""
    site = 0xd3b393
    is_daily_mission = 0xd3aaec
    # Use the zero-filled tail of the existing first appended executable load.
    segment_offset, segment_address, used = 0x35dc000, 0x3652000, 0x208
    offset, address = segment_offset + used, segment_address + used
    phoff, = struct.unpack_from("<I", data, 28)
    segment = phoff + 7 * 32
    before = b"\xe8" + struct.pack("<i", is_daily_mission - site - 5)
    if (data[site:site + 5] != before
            or data[site - 4:site] != bytes.fromhex("894c2404")
            or struct.unpack_from("<8I", data, segment) !=
            (1, segment_offset, segment_address, segment_address, used, used, 5, 0x1000)):
        raise ValueError("x86 daily-notification preimage differs")

    # ECX holds the non-null MissionDataItem. The original stack arguments
    # remain available when tail-jumping to IsDailyMission for every other ID.
    helper = bytes.fromhex("81790893750000750331c0c3")
    helper += b"\xe9" + struct.pack("<i", is_daily_mission - address - len(helper) - 5)
    if data[offset:offset + len(helper)] != bytes(len(helper)):
        raise ValueError("x86 daily-notification helper slot is occupied")
    patched = bytearray(data)
    patched[site:site + 5] = b"\xe8" + struct.pack("<i", address - site - 5)
    patched[offset:offset + len(helper)] = helper
    size = used + len(helper)
    struct.pack_into("<II", patched, segment + 16, size, size)
    return bytes(patched)


def preserve_face_textures(data):
    """Keep face atlas textures until Unity's normal unused-asset cleanup."""
    site = 0x1090096
    # AtlasMatInfoProvider.ClearTextureCache calls Resources.UnloadAsset here.
    # The subsequent loop and cache clearing remain intact.
    before = bytes.fromhex("e806d12001")
    if data[site:site + len(before)] != before:
        raise ValueError("x86 face texture cleanup preimage differs")
    return data[:site] + b"\x90" * len(before) + data[site + len(before):]


def _story_object(raw):
    header = struct.unpack_from("<16sHHIIIIIHHHHHH", raw)
    assert header[0][:7] == b"\x7fELF\x01\x01\x01" and header[1:3] == (1, 3)
    sections = [struct.unpack_from("<10I", raw, header[6] + i * header[11])
                for i in range(header[12])]
    names = sections[header[13]][4]
    text_index = next(i for i, row in enumerate(sections)
                      if raw[names + row[0]:].split(b"\0", 1)[0] == b".text")
    assert not any(row[1] in (4, 9) and row[7] == text_index for row in sections)
    text = sections[text_index]
    symbols = next(row for row in sections if row[1] == 2)
    strings = sections[symbols[6]][4]
    hooks = {}
    for name, value, _, _, _, section in struct.iter_unpack(
            "<IIIBBH", raw[symbols[4]:symbols[4] + symbols[5]]):
        if section == text_index and name:
            label = raw[strings + name:].split(b"\0", 1)[0].decode()
            hooks[label] = value
    return raw[text[4]:text[4] + text[5]], hooks


def full_story_hooks(data, zig, object_path):
    """Install three original-method bridges on the verified batch 4 library."""
    expected = "8393a0047bfa957b83f57970d4f23cda86cfd3fc45eb87b8c7de3c27e2d69792"
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError("Unsupported x86 story patch input")
    source = Path(__file__).with_name("x86_story_hooks.S")
    subprocess.run([str(zig), "cc", "-target", "x86-freestanding-none",
                    "-c", str(source), "-o", str(object_path)], check=True)
    code, labels = _story_object(object_path.read_bytes())
    assert labels["story_start"] == 0
    phoff, = struct.unpack_from("<I", data, 28)
    rw, rx = phoff + 2 * 32, phoff + 7 * 32
    offset, address, delta = 0x35dc000, 0x3652000, 0x240
    old_size = 0x219  # Includes the earlier daily-mission hook.
    assert struct.unpack_from("<8I", data, rx) == (1, offset, address, address, old_size, old_size, 5, 0x1000)
    assert struct.unpack_from("<8I", data, rw) == (
        1, 0x3373000, 0x3373000, 0x3373000, 0x267d60, 0x2de980, 6, 0x1000)
    assert delta + len(code) <= 0x1000
    assert data[offset + old_size:offset + delta + len(code)] == bytes(delta + len(code) - old_size)
    patched = bytearray(data)
    patched[offset + delta:offset + delta + len(code)] = code
    struct.pack_into("<II", patched, rx + 16, delta + len(code), delta + len(code))
    # Extend only the zero-filled RW range for the process-local voice-bank state.
    struct.pack_into("<I", patched, rw + 20, 0x2de984)
    hooks = (
        (0x8b8261, "f30f114628", "shield_clamp"),
        (0x8cf64b, "f30f104c242c0f57c0", "lock_core"),
        (0x8cf1f5, "5589e55356", "lock_added"),
        (0x148b117, "5589e5535756", "story_voice"),
    )
    for site, expected_hex, label in hooks:
        before = bytes.fromhex(expected_hex)
        assert data[site:site + len(before)] == before
        target = address + delta + labels[label]
        patched[site:site + len(before)] = b"\xe9" + struct.pack("<i", target - site - 5) + b"\x90" * (len(before) - 5)
    return bytes(patched)
