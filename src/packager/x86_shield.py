from pathlib import Path
import struct,subprocess,tempfile
from .x86_story import _story_object
from .core import BuildError

def extend(data, zig):
    data=bytearray(data)
    site=0xa445f0
    if data[site:site+6]!=bytes.fromhex('5589e5535756'):
        raise BuildError('Unexpected B19 shield handler')
    ph=struct.unpack_from('<I',data,28)[0]
    stride,count=struct.unpack_from('<HH',data,42)
    header=ph+stride*(count-1)
    kind,off,va,_,size,mem,flags,align=struct.unpack_from('<8I',data,header)
    if (kind,flags,align)!=(1,5,4096) or mem!=size or off+size!=len(data):
        raise BuildError('Bad x86 shield load map')
    with tempfile.TemporaryDirectory() as temp:
        obj=Path(temp)/'shield.o'
        subprocess.run([str(zig),'cc','-target','x86-freestanding-none','-DSHIELD_VA='+str(va+size),
                        '-c',str(Path(__file__).with_suffix('.S')),'-o',str(obj)],check=True)
        code,symbols=_story_object(obj.read_bytes())
    if symbols['shield_start']!=0 or not code.endswith('BH3Issue24OrdinaryShieldOff'.encode('utf-16le')):
        raise BuildError('Unexpected x86 shield object')
    data[site:site+6]=b'\xe9'+struct.pack('<i',va+size-site-5)+b'\x90'
    data.extend(code)
    struct.pack_into('<II',data,header+16,size+len(code),size+len(code))
    return bytes(data)
