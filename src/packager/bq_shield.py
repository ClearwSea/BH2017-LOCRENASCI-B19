"""B19 dress 50015: keep the ordinary BQ shield impact on both ABIs."""
from .core import BuildError
from .material_training import adapt_ability_data

ROOT = 'Bronya_BQ_DefaultAvatarAbility'
BEFORE = 'd340e30714cb8ef97e55e5c15216fd99c25712ca36f9d0e38d92d5a529063299'
AFTER = 'b6312a71592e23be8f58d22d9a3109df916199a14a145f38652031e90642e0a3'
SYMBOLS = {6644: ROOT, 6658: 'Bronya_BQ_ProtectShield_Hit',
           3450: 'Avatar_Bronya_BQ_ProtectShield_Hit_Blue',
           9397: 'EffectOverrideBlueModifier', 22358: '__DEFAULT_MODIFIER'}


def project(payload, stringmap):
    names = stringmap.decode('utf-8').split('\x1f')
    if any(i >= len(names) or names[i] != name for i, name in SYMBOLS.items()):
        raise BuildError('Unexpected BQ shield effect symbols')
    # Keep the full serialized action and its trailing fields. The dress
    # predicate stores a big-endian float32. Match an unused ID outside
    # the 1.9 dress table (50001..50046), leaving the default impact active.
    return adapt_ability_data(payload, stringmap, {
        ROOT: (BEFORE, AFTER, ((193, 197, b'\x47\x7f\xff\x00'),))
    })


def apply(work):
    baked = work / 'resources/private/data/bh3-server19-baked/_baked'
    target = baked / 'bakedabilitydata'
    data = project(target.read_bytes(), (baked / 'stringmap.txt').read_bytes())
    target.write_bytes(data)
    return {'ability': ROOT, 'dress': 50015, 'root_sha256': AFTER}
