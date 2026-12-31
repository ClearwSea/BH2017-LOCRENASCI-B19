"""Checked 2.4 to 1.9 format projection for the 2017 activity abilities.

Each edit is local to one named record, guarded by input and output SHA-256.
Re-encode action/mixin tags by concrete type. Drop only nil fields absent in
1.9 (CustomBuffID, MaxHpValue, ConsumeWithProperty, Height and the four
Extra*DamageMax fields). All retained fields must decode identically.

The Sin_EX cross's OnRemoved FireEffect uses the shared 1.9 SpiritLance
prefab. Its 2.4 counterpart has the same hierarchy, mesh and material as
the dedicated later effect, but a distinct animation. Keep the original
duration, hit logic, cleanup effect and other users of the string table.
"""
from hashlib import sha256

from .core import BuildError
from .material_training import adapt_ability_data


SOURCE_SHA256 = 'b92a045adcdaa83aae7fd63eb416d6eda783cd1748f7c1c7d863a9b7627c917d'
PROJECTED_SHA256 = '34ad044f57b5603bcee153c59ec0570c07fc481ba61d0b0535743686fb4b7a9e'

# (source digest, projected digest, (start, end, replacement) tuples)
EDITS = {
    'Level_BossRush_Buff_1000': (
        '9253ac55da8916ea5c0215dec69bd1afac76c95fa422065f0c4574cfb5696022',
        '2a3c66d11c69cee7d6b92d7ad5a89aeb5851d95a9227ba0cf982143ae8ad0652',
        (
            (12, 15, b'\xdc\x00\x1d'), (41, 42, b''), (64, 65, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1001': (
        'a6b3141df7bf576e5d13ea662e8149050f3485e34445cd1dd3740ca16f607d2a',
        '2fd933ba7393316b138788329d58c2aef7f51fa67adf1b313cbabd113f5aa4df',
        (
            (12, 15, b'\xdc\x00\x1d'), (41, 42, b''), (64, 65, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1002': (
        '2e43f552aa1971a45cd3fe3d868b94d2f72073cfe0d8c1b8993f858777d8e336',
        'c986cf904a5dd469eacf1ad559927ded5f4e0c6ef2b1a63d2d6f8259ce7e6596',
        (
            (12, 15, b'\xdc\x00\x1d'), (63, 64, b''), (86, 87, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1003': (
        'ced306f7a545b19aab9718b588b0af64f984cffc097d3ef27477b76761e99b49',
        '686bf4b7ef80dfd213fd157ed2cf6d039c042635a4a582c0603c3cc0276c7154',
        (
            (12, 15, b'\xdc\x00\x1d'), (37, 38, b''), (41, 42, b'\r'), (71, 74, b'\xdc\x00\x1d'),
            (98, 99, b''), (102, 103, b'\r'), (132, 133, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1004': (
        'db76048ec8173671a142fe61f81adc4881db40f84fb5c13ae42ebebebec32278',
        '4f1e60057ba7acf9aa561abb252cc681ca7a503f76572e47f328fa67556ce534',
        (
            (21, 24, b'\xdc\x00\x1d'), (34, 36, b'\xcc\x96'), (39, 40, b'\r'), (58, 59, b'\r'),
            (69, 70, b'8'), (91, 92, b'\r'), (102, 103, b'_'), (120, 121, b''),
            (143, 146, b'\xdc\x00\x1d'), (168, 169, b''), (191, 194, b'\xdc\x00\x1d'), (216, 217, b''),
            (219, 220, b'"'), (255, 258, b'\xdc\x00\x1d'), (280, 281, b''), (284, 285, b'\r'),
            (314, 315, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1005': (
        '7b5466fc74f06ba375c98b46b2f4c37b41842826a79fa58d6ed91dba35e4ab0d',
        '07f503b05793e33022eff2f7ba85635fe7bd939368aa866fd808f3b2deba1323',
        (
            (12, 15, b'\xdc\x00\x1d'), (30, 31, b''), (37, 38, b'Y'), (49, 50, b'8'), (71, 72, b'-'),
            (72, 75, b'\xdc\x00\x18'), (76, 77, b''), (124, 125, b'\r'), (135, 136, b'_'),
            (168, 171, b'\xdc\x00\x1d'), (193, 194, b''), (197, 198, b'\r'), (227, 228, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1006': (
        '6c4e9524e4848ddd64b3065293d76e2dd0bfad770a8162310d3a6c9515b81806',
        'dd52c635631fcbf1d940991f1bea27abe24ab50c617dfc9c4724a1bf51d39593',
        (
            (12, 15, b'\xdc\x00\x1d'), (30, 31, b''), (37, 38, b'Y'), (49, 50, b'\x0c'), (76, 77, b'\r'),
            (87, 88, b'_'), (128, 131, b'\xdc\x00\x1d'), (153, 154, b''), (157, 158, b'\r'),
            (187, 188, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1007': (
        '294a75e17fa2fc443dd5a7f520fb288dff39eaef2500b8aa5d3cff1faea294ad',
        '7840c397fa2898888695beab3da9aed87b2635f3d68fecd56ab11fb206d96b47',
        (
            (12, 15, b'\xdc\x00\x1d'), (30, 31, b''), (40, 41, b'8'), (62, 63, b'\r'), (81, 82, b'-'),
            (82, 85, b'\xdc\x00\x18'), (86, 87, b''), (140, 143, b'\xdc\x00\x1d'), (165, 166, b''),
            (188, 189, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1008': (
        '1c45bc2d7c8ff1c4537dd95fb2df8fe502798fb6533f7901ff2ba4590b82f996',
        'de0ed7a6ac65958a1934afdc26ce33c2b80dcbb60a5a8a96b1d44544a51fc82a',
        (
            (12, 15, b'\xdc\x00\x1d'), (25, 26, b'^'), (47, 48, b''), (70, 73, b'\xdc\x00\x1d'),
            (88, 89, b''), (91, 92, b'Y'), (103, 104, b'\r'), (114, 115, b'\r'), (129, 130, b'#'),
            (133, 134, b','), (163, 166, b'\xdc\x00\x1d'), (188, 189, b''), (211, 214, b'\xdc\x00\x1d'),
            (247, 248, b''), (250, 251, b'\x13'), (284, 285, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1009': (
        '558ea4d266cfab97b0bfe75e78a15409276037d75854a7bfa8c4876d21214460',
        '3e60d96b7debb93368cd7c9873d098412de1290a7475b6102eb784a945f9db35',
        (
            (12, 15, b'\xdc\x00\x1d'), (25, 27, b'\xcc\x96'), (30, 31, b'='), (59, 60, b''),
            (82, 83, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1010': (
        '119f1df25fd642adebd30f13af9ce3163cde04035f765a47d23d279289d7df94',
        '9afc455af9941ac3fbb22a613ee0e8cbdaf339ecc45bdc209634068c6265828e',
        (
            (12, 15, b'\xdc\x00\x1d'), (37, 38, b''), (40, 41, b'8'), (62, 63, b'\r'), (82, 83, b'\r'),
            (112, 115, b'\xdc\x00\x1d'), (160, 161, b''), (183, 186, b'\xdc\x00\x1d'), (208, 209, b''),
            (212, 213, b'\r'), (242, 243, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1011': (
        '088bf71456e2156f1f0e6ff2cabcff868b8968fe34584b1d4b2170e2b34774d8',
        '94f76c3e0f64e71beaed5b2ff12b20c1fdce463b016ef36d0026b382d31fc596',
        (
            (12, 15, b'\xdc\x00\x1d'), (30, 31, b''), (37, 38, b'Y'), (49, 50, b'\r'), (60, 61, b'\r'),
            (71, 72, b'_'), (104, 107, b'\xdc\x00\x1d'), (129, 130, b''), (133, 134, b'\r'),
            (163, 166, b'\xdc\x00\x1d'), (188, 189, b''), (211, 212, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1012': (
        'c7bea5f9b5b08f7f453c63ff57c64cb14cd167fa1a7fb681030f52497664f0ad',
        'a01ebebf8b955bba8078706345b5a13256f3307dd64a00531237fbc54652836f',
        (
            (12, 15, b'\xdc\x00\x1d'), (41, 42, b''), (64, 65, b'\r'),
        ),
    ),
    'Level_BossRush_Buff_1013': (
        '746ef1a648ac949486bdb87ca160e5bf60b835b2c039a5d59abe2250742fedde',
        '2fea8d8e37ce603c0be769e374ba0d66625960f44e216bdcc76cd3351562ffed',
        (
            (12, 15, b'\xdc\x00\x1d'), (25, 27, b'\xcc\x96'), (30, 31, b'>'), (31, 32, b'\x9b'),
            (46, 47, b''), (60, 61, b''), (83, 84, b'\r'),
        ),
    ),
    'Level_OpenWorldHuntModeBossEffect': (
        '5d773fda1f12b75c236f097973d77f47212328d29e98513c25cc5c906fc874f1',
        '7c65e9888b55f9226a5972a75c3ee71534a062496e9585eca5cc0ce9f7e85013',
        (
            (12, 15, b'\xdc\x00\x1d'), (30, 31, b''), (33, 34, b'\x13'), (67, 68, b'\r'),
        ),
    ),
    'Level_OpenWorldHuntMode_LightPropCloseKill': (
        '3ae8df497d4aadfcef74bcf21b704d3f8881ce2bae9dc6c4b811844eb435ee90',
        'dfb2f14d12cd8119e4e4df7ff75064a389f8d05df682748d11099053dcc545e3',
        (
            (12, 15, b'\xdc\x00\x1d'), (25, 27, b'\xcc\xa9'), (27, 30, b'\xdc\x00\x1b'), (48, 49, b''),
            (75, 76, b''), (98, 101, b'\xdc\x00\x1d'), (123, 124, b''), (127, 128, b'\r'),
            (157, 160, b'\xdc\x00\x1d'), (175, 176, b''), (178, 179, b';'), (207, 208, b'\r'),
        ),
    ),
    'Levelbuff_Servant_Fox_Attack_AddFire': (
        '5ef6fbe21fe9566673816c9cc0bae4df4a1895102c0b57812baf52b7a0672e6f',
        'b424d0911e9c8cf5b8cf0875d3b5d4b0ad743dce0df0ac1d71d4be16bd85bbcb',
        (
            (12, 15, b'\xdc\x00\x1d'), (25, 26, b'o'), (26, 29, b'\xdc\x00!'), (63, 64, b''),
            (64, 65, b''), (65, 66, b''), (66, 67, b''), (84, 85, b''), (107, 108, b'\r'),
        ),
    ),
    'Levelbuff_Servant_Fox_FireShield': (
        '9134b3a7d116cf0404195cc90a66da66306badbe9ee2cd36688bc674edc66301',
        'ac9ed34e0e9d050f4e85930535ee878e125a7c983e43ff484e46b9814138b43e',
        (
            (12, 15, b'\xdc\x00\x1d'), (37, 38, b''), (40, 41, b'\x13'), (56, 57, b'_'), (70, 71, b'-'),
            (71, 74, b'\xdc\x00\x18'), (75, 76, b''), (131, 134, b'\xdc\x00\x1d'), (144, 145, b'i'),
            (148, 149, b'\r'), (160, 161, b'_'), (177, 178, b''), (200, 201, b'\r'),
        ),
    ),
    'BOSS_080_CrossJudas_PropAbility': (
        'ab988ec5d2560fb236b990af8b17087a6d1da6603794b598ac523e6e2339bf54',
        '58d568eb38942366799980a0112629c9be4ce01a41587ae1472b2d99482feae7',
        (
            (44, 47, b'\xcdO\xd5'),
        ),
    ),
}


def apply(baked):
    stringmap = (baked / 'stringmap.txt').read_bytes()
    strings = stringmap.decode('utf8').split(chr(31))
    if (len(strings) <= 20437 or strings[13299] != 'Kallen_Weapon_Skill_SpiritLance_Fire'
            or strings[20437] != 'Theresa_Weapon_Skill_SpiritLance_Fire'):
        raise BuildError('Cross effect string references changed')
    target = baked / 'bakedabilitydata'
    raw = target.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise BuildError('Unexpected activity ability table')
    converted = adapt_ability_data(raw, stringmap, EDITS)
    if sha256(converted).hexdigest() != PROJECTED_SHA256:
        raise BuildError('Activity ability conversion mismatch')
    target.write_bytes(converted)
    return {'projected': len(EDITS) - 1, 'cross_effect_references': 1}
