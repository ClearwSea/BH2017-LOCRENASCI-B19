"""Bind the original fast-mode switch to StageBeginReq field 4 on both ABIs."""
import hashlib
from .core import BuildError

ARM = 'f29bd19a4029f56fa0897926f98ec15779cd1355fd14cb1b79aa06cc7827eba7'
X86 = 'd44dbd951d9f0cef264595bf09ee3c1b6a52e756de64f61798aec235888a722e'
BASE_ARM = '9fd407f8d4188bb8afa8df513c4e8fc97346cdf51001b73926de5fe61297a58f'
BASE_X86 = '179a7054a7feed042288bbd7ae2021561db340e9a29101dbaa3623e21abe773e'

# NetworkManager.RequestLevelBeginReq (73003). Inline the already validated
# LevelDataItem metadata read, test type 1 or 7, keep the original singleton
# lookup and switch getter. Skip the optional setter when off. The UI clears
# the switch for unsupported chapters. The server independently checks them.
# ARM reloads 'this' from its spill at send time. x86 retains it in ESI.
EDITS = {
    ARM: (
        (0x128ed50, '24009de50010a0e3b10be7eb08409de5010050e31a00001a',
                    '24009de5780090e5200090e5010050e3070050131a00001a'),
        (0x128edc4, '0010a0e10700a0e10020a0e305ec2eeb', '0010b0e10700a0110020a01305ec2e1b'),
        (0x128edec, '0400a0e1', '08009de5'),
    ),
    X86: (
        (0x1157737, '89f78b450c890424c744240400000000e88648a4ff83f8018b75087562',
                    '89f78b75088b450c8b4070837820017406837820077568909090909090'),
        (0x115779f, '0fb6c089442404893c24c744240800000000', '84c0741389442404893c2483642408009090'),
    ),
}


def patch(data, target):
    current = hashlib.sha256(data).hexdigest()
    if current == target and target in EDITS:
        return data
    if current != {ARM: BASE_ARM, X86: BASE_X86}[target]:
        raise BuildError('Unexpected fast mode input library')
    result = bytearray(data)
    for offset, old, new in EDITS[target]:
        before, after = bytes.fromhex(old), bytes.fromhex(new)
        if len(before) != len(after) or result[offset:offset+len(before)] != before:
            raise BuildError('Unexpected StageBegin code at '+hex(offset))
        result[offset:offset+len(before)] = after
    if hashlib.sha256(result).hexdigest() != target:
        raise BuildError('Unexpected fast mode output library')
    return bytes(result)


def install_arm(path):
    data = patch(path.read_bytes(), ARM)
    tmp = path.with_suffix('.fast.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)
    return ARM
