"""Build the x86 rotating-supply image bridge after the audited UI layers."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile
from . import x86_ui_gallery as gallery, x86_ui_reward as reward

HOOK = 0x143ebd6
OLD_SUPPLIER = 0x365b000
OUTPUT_SHA256 = 'ec076ab45c62c741120c9db91cea47d9ad288f99de1d2e77ca1a2598217f2f08'

def _align(value):
    return (value + 4095) & ~4095

def _elf(raw):
    h = struct.unpack_from('<16sHHIIIIIHHHHHH', raw)
    if h[0][:7] != b'\x7fELF\x01\x01\x01' or h[2] != 3:
        raise ValueError('Expected ELF32 x86')
    segments = [list(struct.unpack_from('<8I', raw, h[5] + i * h[9])) for i in range(h[10])]
    sections = [struct.unpack_from('<10I', raw, h[6] + i * h[11]) for i in range(h[12])]
    symbols = {}
    for section in sections:
        if section[1] not in (2, 11): continue
        table = sections[section[6]]
        names = raw[table[4]:table[4] + table[5]]
        for p in range(section[4], section[4] + section[5], section[9]):
            name, value, size, info, other, index = struct.unpack_from('<IIIBBH', raw, p)
            if name:
                end = names.index(0, name)
                symbols[names[name:end].decode()] = (value, index)
    return h, segments, sections, symbols

def apply(data, zig, directory):
    if hashlib.sha256(data).hexdigest() != gallery.OUTPUT_SHA256:
        raise ValueError('Unsupported x86 rotation-poster input')
    if data[HOOK:HOOK+5] != reward._branch(b'\xe8', HOOK, OLD_SUPPLIER):
        raise ValueError('x86 event image supplier preimage differs')
    h, segments, _, _ = _elf(data)
    offset = _align(len(data))
    base = _align(max(p[2] + p[5] for p in segments if p[0] == 1))
    linked_base = base + 256
    with tempfile.TemporaryDirectory(dir=directory, prefix='x86-ui-posters-') as temporary:
        d = Path(temporary)
        script = d / 'link.ld'
        script.write_text('ENTRY(rotation_sprite)\nSECTIONS { . = ' + hex(linked_base) + '; .text : { *(.text*) } .rodata : { *(.rodata*) } .got : { *(.got*) } /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) } }\n', encoding='utf-8')
        obj, linked = d / 'poster.o', d / 'poster.elf'
        commands = [[str(zig), 'cc', '-target', 'x86-freestanding-none', '-Os', '-fPIC', '-ffreestanding', '-fno-builtin', '-fno-stack-protector', '-fno-asynchronous-unwind-tables', '-fvisibility=hidden', '-c', str(Path(__file__).with_name('x86_ui_posters.c')), '-o', str(obj)],
                    [str(zig), 'build-exe', str(obj), '-target', 'x86-freestanding-none', '-fno-compiler-rt', '-fno-PIE', '-fno-strip', '--script', str(script), '--name', 'poster', '-femit-bin=' + str(linked)]]
        for command in commands:
            run = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            if run.returncode:
                raise ValueError('x86 rotation-poster compiler failed: ' + run.stdout[-2000:])
        raw = linked.read_bytes()
    _, _, sections, symbols = _elf(raw)
    undefined = [n for n, (_, index) in symbols.items() if index == 0 and n != '_GLOBAL_OFFSET_TABLE_']
    if undefined: raise ValueError('Unresolved x86 poster imports: ' + repr(undefined))
    selected = [s for s in sections if s[2] & 2 and s[5]]
    if not selected or any(s[1] in (4, 8, 9) for s in selected):
        raise ValueError('x86 poster payload has unsupported storage or relocation sections')
    end = max(s[3] + s[5] for s in selected)
    blob = bytearray(end - linked_base)
    for section in selected:
        blob[section[3]-linked_base:section[3]-linked_base+section[5]] = raw[section[4]:section[4]+section[5]]
    helper = symbols['rotation_sprite'][0]
    # Keep EBP unchanged so the historical supplier sees the real caller's
    # Image at [EBP+0x0c]. ESI saves the unaligned stack for restoration.
    code = bytearray.fromhex('53565789e683e4f083ec20')
    for argument in range(4):
        code += bytes.fromhex('8b46') + bytes([16 + argument * 4])
        code += bytes.fromhex('890424') if argument == 0 else bytes.fromhex('894424') + bytes([argument * 4])
    code += reward._branch(b'\xe8', base + len(code), OLD_SUPPLIER)
    code += bytes.fromhex('85c0')
    done_branch = len(code); code += bytes(6)
    code += bytes.fromhex('e80000000058')
    code += b'\x2d' + struct.pack('<I', base + len(code) - 1)
    code += bytes.fromhex('8904248b4614894424048b450c89442408')
    code += reward._branch(b'\xe8', base + len(code), helper)
    done = len(code)
    code += bytes.fromhex('89f45f5e5bc3')
    code[done_branch:done_branch+6] = reward._branch(b'\x0f\x85', base + done_branch, base + done)
    if len(code) > 256: raise ValueError('x86 poster veneer exceeds reservation')
    payload = code + bytes(256 - len(code)) + blob
    phpos = _align(offset + len(payload)); phva = base + phpos - offset
    headers = [p[:] for p in segments]
    size = phpos - offset + (len(headers) + 1) * 32
    for p in headers:
        if p[0] == 6: p[1:6] = [phpos, phva, phva, (len(headers)+1)*32, (len(headers)+1)*32]
    headers.append([1, offset, base, base, size, size, 5, 4096])
    result = bytearray(data) + bytes(offset - len(data)) + payload
    result += bytes(phpos - len(result)) + b''.join(struct.pack('<8I', *p) for p in headers)
    struct.pack_into('<I', result, 28, phpos)
    struct.pack_into('<H', result, 44, len(headers))
    result[HOOK:HOOK+5] = reward._branch(b'\xe8', HOOK, base)
    digest = hashlib.sha256(result).hexdigest()
    if digest != OUTPUT_SHA256:
        raise ValueError('x86 rotation-poster output differs from the audited compiler profile: ' + digest)
    return bytes(result)

