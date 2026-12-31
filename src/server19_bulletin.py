"""Bulletin and holographic bridge banner service for Server 19.

Delivers holographic bridge banner bulletins (type=2) to activate
BeamProjectorBanner on the bridge and allow control panel switching.
Keeps bridge banners separate from the two native announcement tabs.
"""
import time

HANDLED_REQUESTS = frozenset(("GetBulletinReq",))

ANNOUNCEMENT_CONTENT = (
    "本游戏所展示内容为个人研究、学习及怀旧记录用途下进行的"
    "<color=#FFD78AFF>非官方本地化恢复版本</color>，版权归属米哈游。\n\n"
    "<color=#00C3FFFF>版本说明：</color>\n"
    "<color=#FF4040FF>1.详见左侧更新公告</color>\n\n"
    "——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n"
    "鸣谢 Hssssssssi，以及各位AI。"
)


UPDATE_CONTENT = '<color=#FF4040FF>该公告面向V0.1.2</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>游玩提示</color>\n如果<color=#FF4040FF>深渊/剧情关卡/外传</color>出现<color=#FF4040FF>无法进入、持续加载或反复提示 fail</color>，尤其是在上一次对局异常退出后，请<color=#FF4040FF>彻底退出游戏、从后台划掉应用，再重新启动</color>。\n\n<color=#00C3FFFF>本次修复与改进</color>\n1.\u00a0修复部分圣痕打开详情时出现报错的问题。\n2.\u00a0修复新号引导要求进入尚未解锁的樱色轮回，导致无法继续操作的问题。\n3.\u00a0修复新手第二关无法正常进入，以及武器升级引导报错、卡住的问题。\n4.\u00a0修复新手补给引导漏发补给卡，以及抽卡后补给卡数量未及时刷新的问题。\n5.\u00a0修复武器解锁、装备出售、分解及作为强化材料使用时的相关问题；修复分解后装备仍留在列表、再次点击报错的问题。\n6.\u00a0修复樱火轮舞进入主线或深渊时卡在加载界面的问题。\n7.\u00a0<color=#FF4040FF>兼容化</color>修复血色玫瑰释放大招时卡死的问题。\n8.\u00a0修复银狼的黎明进场、切换及释放大招时卡死的问题，并补齐相关召唤依赖。\n<color=#FF4040FF>9.\u00a0修复登录时需要反复点击才能进入游戏的问题。</color>\n10.\u00a0修复无助战好友问题。\n11.\u00a0修复商店购买角色碎片后数量未正确到账的问题；再次购买同种碎片时，补回旧版误存的碎片数量。\n12.\u00a0完善商店商品有效性与货架校验，避免无效商品上架或购买后错误发放。\n13.\u00a0修复轩辕篇 3-1、5-2、8-1 配置三支队伍后无法进入关卡的问题。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi，以及各位AI。'

UPDATE_CONTENT_V013 = '<color=#FF4040FF>该公告面向V0.1.3</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>游玩提示</color>\n如果<color=#FF4040FF>深渊/剧情关卡/外传</color>出现<color=#FF4040FF>无法进入、持续加载或反复提示 fail</color>，尤其是在上一次对局异常退出后，请<color=#FF4040FF>彻底退出游戏、从后台划掉应用，再重新启动</color>。\n<color=#00C3FFFF>本次修复与改进</color>\n1.\u00a0修复使用角色碎片解锁女武神时出现报错、无法解锁的问题。\n2.\u00a0修复指挥官达到9级后，女武神·战车未自动解锁的问题\n3.\u00a0修复战场疾风教学关黑屏、报错的问题。\n4.\u00a0补齐布洛妮娅相关教学关脚本，修复教学关依赖问题\n5.\u00a0修复角色在进出关卡、结算切换场景时面部模型变黑的问题。\n6.\u00a0修复新手1-6编队引导过程中出现报错的问题。\n7.\u00a0为方便购买，角色碎片商品调整为<b>每次购买20片</b>\n8.\u00a0活动公告、游戏公告新增按版本区分的更新公告，保留历史版本内容。\n9.\u00a0修改部分启动前页面的公告信息\n10.\u00a0修复新账号引导流程的错乱以及首次登录状态失效的问题\n11.\u00a0兼容修复部分女武神推荐装备数据异常，导致角色详情报错、技能及换装页面无法正常使用的问题。\n12.\u00a0修复登录时剧情章节数据尚未初始化，导致进入舰桥出现报错的问题。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi，以及各位AI。'

UPDATE_CONTENT_V014 = '<color=#FF4040FF>该公告面向V0.1.4</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>本次修复与改进</color>\n1.\u00a0开放主线第1—6章困难与噩梦关卡，<b>未做完全测试</b>。\n2.\u00a0修复困难难度介绍引导无法正常继续的问题。\n<color=#FF4040FF>3.\u00a0修复深渊主动退出后，更换角色或调整队伍顺序再次挑战时提示 fail 的问题。</color>\n4.\u00a0修复装备穿戴成功后页面未及时刷新，再次点击出现异常提示的问题。\n5.\u00a0<color=#FF4040FF>兼容恢复</color>女武神战斗力显示。\n6.\u00a0修复影舞冲击背刺技能无法正常升级的问题。\n7.\u00a0修复部分大剑主动技能动作及触发异常，补齐相关能力依赖。\n8.\u00a0<color=#FF4040FF>兼容修复</color>仿灵刀·冰昙天、11th圣遗物等部分武器导致的进场或战斗异常。\n9.\u00a0修复独眼巨人初型三层蓄力攻击后卡死的问题。\n10.\u00a0<color=#FF4040FF>兼容修复</color>轩辕剑连招异常的问题。\n11.\u00a0补齐部分装备技能信息，修复相关详情页面报错的问题。\n12.\u00a0修复精准与扩充补给中，200抽 UP 保底可能无法正常触发的问题。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi，以及各位AI。'

UPDATE_CONTENT_V015 = '<color=#FF4040FF>该公告面向V0.1.5</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>本次修复与改进</color>\n1.\u00a0<color=#FF4040FF>兼容修复</color>八重樱封印罐子无法正常开启/出售的问题。\n2.\u00a0修复宝藏、体力药水无法使用/出售的问题。\n<color=#FF4040FF>3.修复舰长升至20级时，降临活动解锁引导卡住、\n活动入口消失及关卡列表为空的问题。</color>\n4.\u00a0<color=#FF4040FF>兼容开放</color>崩坏降临活动关，<color=#FF4040FF>未做完全测试</color>。\n5.\u00a0<color=#FF4040FF>兼容修复</color>崩坏降临活动关卡掉落异常的问题。\n6.\u00a0降临活动兼容规则：\n\u3000\u30001. 兼容调整为<b>每周开放两个、四周循环</b>，每周一循环更换。\n\u3000\u30002. <b>每个活动每日可成功通关3次</b>。\n\u3000\u30003.失败或退出不扣成功次数，开战仍正常消耗体力；\n\u3000\u3000活动换期前已开始的战斗可正常结算。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi，以及各位AI。'

UPDATE_CONTENT_V016 = '<color=#FF4040FF>该公告面向V0.1.6</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>本次修复与改进</color>\n1.\u00a0修复雷天使等装备强化、进化报错，以及部分降临武器进化配方和同名装备素材消耗异常的问题。\n2.\u00a0修复金币道具错误提示仓库上限，以及装备强化、进化、技能升级和补给后任务进度未及时刷新的问题。\n3.\u00a0<color=#FF4040FF>兼容修复</color>薛定谔（上）等部分圣痕技能配置导致的关卡加载异常；修复女武神·强袭「连段保持」、真炎幸魂「梦稽古」无法解锁的问题。\n<color=#FF4040FF>4.\u00a0修复轩辕篇、蚩尤篇、永世回忆领奖后红点残留、一键领取故障问题；</color>\n5.\u00a0修复部分成就领奖报错和空白奖励弹窗。\n6.\u00a0修复商店部分材料、活动礼盒详情打开异常及图片缺失的问题。\n7.\u00a0修复武器、圣痕及材料图鉴中的图片错误、串图和碎片图标显示异常；<color=#FF4040FF>暂无资源的条目使用文字占位显示</color>。\n8.\u00a0修复「糖果恶魔」服装图片；紫苑无名换色服装兼容命名为「处刑装·红苑」，使用默认服装图片。\n9.\u00a0开放所有46套服装的列表显示，可配合存档编辑器V0.8.2调整解锁。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi，以及各位AI。'

UPDATE_CONTENT_V017 = '<color=#FF4040FF>该公告面向V0.1.7（含 r1–r4）</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n<color=#00C3FFFF>V0.1.7 修复与改进</color>\n1.\u00a0修复女武神达到当前等级上限、经验条已满后，提升舰长等级仍无法继续使用经验芯片升级的问题。\n2.\u00a0修复崩坏碎片等部分物品点击「获取」时出现报错，并导致后续界面显示异常的问题。\n3.\u00a0按本地实际商店、关卡掉落及任务奖励修正物品获取列表，修正商店名称并合并重复途径；移除当前不存在或不产出该物品的入口，没有有效途径的物品不再显示「获取」按钮。\n4.\u00a0构建器改为<b>基础包＋构建主包</b>分开提供。首次使用需准备基础包和主包；后续工具链未变更时，只需下载新版主包并导入构建器，补充资源包继续独立提供。\n\n<color=#00C3FFFF>V0.1.7-r1 修复与改进</color>\n1.\u00a0修复舰长升至10级解锁家园时，因引导步骤缺失导致进入舰桥报错、黑屏卡死无法操作的问题。\n2.\u00a0补齐其余多条功能解锁与新手引导链中缺失的步骤数据，避免同类引导断链引发界面报错或卡死。\n3.\u00a0改进构建器对游戏内引导数据表的修补方式，由原先仅修补个别已知步骤调整为自动遍历整张引导链并补齐缺失节点。\n\n<color=#00C3FFFF>V0.1.7-r2 修复与改进</color>\n1.\u00a0<color=#FF4040FF>兼容修复</color>次元边界突破装备合金·吞噬火炮和奥吉尔三件套后，进入关卡时卡在加载界面的问题。\n2.\u00a0修复白骑士·月光「时空余震」开关无法保存的问题，重新登录后保留上次设置。\n3.\u00a0修复白极计划军备箱无法正常开启的问题。\n4.\u00a0修复崩坏世界的歌姬服装箱以及附带的水晶宝箱无法开启的问题\n5.\u00a0<color=#FF4040FF>兼容恢复</color>家园指挥中心派遣。可手动刷新任务、派遣女武神、提前收队、使用道具加速和领取奖励。\n6.\u00a0修复暗耀者手炮「律令之光」等部分武器技能描述和名称缺失的问题。\n\n<color=#00C3FFFF>V0.1.7-r3 修复与改进</color>\n1.\u00a0修复使用灵魂觉醒角色碎片（如八重樱等觉醒女武神）解锁及晋升时出现报错、无法解锁的问题。\n2.\u00a0调整装备仓库容量上限，改为随舰长等级逐步提升，亦或者可以使用存档编辑器修改\n3.\u00a0修复出售或消耗材料至数量为 0 后，在后续刷新装备数据时仍残留数量为 0 的条目，导致圣痕/装备强化点击「快速选择」异常选中并报错「材料不存在」的问题；同时在登录时自动清理历史存档中的异常零数量条目。\n4.\u00a0修复家园指挥中心的若干问题。\n\n<color=#00C3FFFF>V0.1.7-r4 修复与改进</color>\n1.\u00a0<color=#FF4040FF>兼容修复</color>装备「浅井茶茶」圣痕套装后，进入主线 3-13、3-14、3-15 等关卡时卡死在加载界面的问题。\n2.\u00a0修复购买并使用装备补给卡等补给券消耗至 0 后，界面仍缓存残留数量导致再次点击十连无响应的问题。\n3.\u00a0修复部分每日任务描述文本缺失的问题。\n4.\u00a0<color=#FF4040FF>兼容调整</color>将基础技能点上限提升至 50（旧存档自动提升，保留更高自定义上限），并恢复家园枢纽港科技对技能点上限的加成功能。\n5.\u00a0修复部分灵魂觉醒角色的共享技能加点问题。\n\n<color=#00C3FFFF>更新提示</color>\nV0.1.7 系列热修版本（r1–r4）Windows 构建器沿用 <b>V0.1.7 基础包</b>，仅需下载并导入新版构建主包重新构建 APK；覆盖安装前请先导出备份存档。\n\n<color=#00C3FFFF>问题反馈</color>\n如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n鸣谢 Hssssssssi的开发帮助，daweieee的测试，以及各位AI。'


UPDATE_CONTENT_V020 = (
    '<color=#FF4040FF>该公告面向V0.2.0</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\u00a0<color=#FF4040FF>兼容开放</color>女武神训练基地的生物、异能、机械、武器及圣痕材料训练；掉落数据采用本地兼容规则并适当提高。\n'
    '2.\u00a0<color=#FF4040FF>兼容开放</color>单人曜日活动；修复部分活动及训练基地封面显示异常的问题，未完整验收，按照本地规则实现。\n'
    '3.\u00a0<color=#FF4040FF>兼容开放</color>记忆战场，未完整验收，按照本地规则实现。\n'
    '4.\u00a0进一步修复部分补给券消耗至 0 后，界面数量未及时清零的问题。\n'
    '5.\u00a0<color=#FF4040FF>兼容修复</color>樱色轮回第二轮回末尾剧情结束后报错的问题。\n'
    '6.\u00a0重构更美观的启动页面，保留原核心功能，以及更丰富的内置存档编辑备份，伪服务端GM功能（未做完整测试）。\n\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V020R1 = (
    '<color=#FF4040FF>该公告面向V0.2.0-r1</color>，此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\u00a0<color=#FF4040FF>兼容修复</color>装备「吼姆」圣痕套装后，进入主线困难 2-18 等关卡时卡死在加载界面的问题。\n'
    '2.\u00a0修复脉冲装·绯红闪避技能「瞬斩」及分支「樱花散落」等部分女武神技能描述文本缺失的问题。\n'
    '3.\u00a0补全里纳尔多（下）、时雨绮罗（上）、阿提拉（下）、呼邪（中/下）、姬鳞·戏水（上/中）、查理曼（下）、罗兰（上/下）圣痕缺失部位的数据配置（<color=#FF4040FF>尚未逐一实机穿戴验收</color>）。\n\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '本次为热修版本，Windows 构建器沿用 <b>V0.2.0 基础包</b>，仅需下载并导入新版构建主包重新构建 APK；覆盖安装前请先导出备份存档。\n\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V021 = (
    '<color=#FF4040FF>该公告面向V0.2.1</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1. <b>商店调整</b>。对商店进行重新清洗，规划了商店分类与内容，购买更加直观合理\n'
    '2. <b>新增游戏内 GM 浮窗</b>。可快速方便调节商店上架商品，当期卡池，深渊温度，记忆战场轮值BOSS等多种游戏内容\n'
    '3. <b>新增补给主题轮换</b>。可在 GM 中切换当期卡池与UP\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V030 = (
    '<color=#FF4040FF>该公告面向V0.3.0</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1. <b>新增女武神·迅羽</b>。接入战斗与养成，当前仅可使用初始武器，可以在商店，GM，最新轮换池获取该角色（实验性）\n'
    '2. <b>新增训练场</b>。可从游戏内 GM 打开训练场，在战斗中补满当前角色 SP，并调整假人行动、生命和护盾；切换设置会刷新假人并重置生命与护盾。\n'
    '3. <b>兼容修复部分女武神子技能</b>。完善白练、月光、绯红、影舞、强袭、鬼铠、次元、凯旋、深红、勿忘、紫苑和樱火轮舞的部分子技能配置\n'
    '4. 修复血色玫瑰“火焰爆裂”附加火伤类型及部分角色共享技能学习问题。\n'
    '5. 修复部分圣痕无法正常强化和进化的问题\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V030R1 = (
    '<color=#FF4040FF>该公告面向V0.3.0-r1</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1. 修复V0.3.0音频资源异常导致的舰桥、界面、商店、部分关卡及「女武神·迅羽」战斗、波动拳及通关结算语音与音效丢失的问题，恢复正常声音播放。\n'
    '2. 修复使用「体验模板」存档时，因前置主线任务未同步完成及教学引导记录缺失，导致角色详情页「技能」格显示「未解锁」与主界面连续弹出教学引导的问题。\n'
    '3. 「女武神·迅羽」的展示模型为包体内原生测试版模型，为实验性内容，显示效果异常是可预见情况。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '本次为热修版本，请导入新版构建主包并选择对应配套补充资源包重新构建 APK；覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V031 = (
    '<color=#FF4040FF>该公告面向V0.3.1</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1. <b>新增圣痕词缀培养系统</b>。开放圣痕词缀鉴定、词缀重构（含 0→1 开槽与双词缀重随）、词缀数值强化与分解返还，并尝试补全 25 条词缀战斗能力及部分圣痕装备技能的 1.9 兼容；配套培养材料可通过商店、GM 菜单及存档编辑器获取。\n'
    '2. <b>尝试修复记忆战场解锁等级与关卡奖励</b>。记忆战场解锁等级调整为 Lv.38；修复第 4 章部分普通/困难关卡（4-15～4-17 对应关卡表）的奖励结算比例配置异常导致的无法结算。\n'
    '3. <b>尝试修复「女武神·迅羽」剧情关切人异常与进图崩溃</b>。修复符华在含开场剧情关卡中切出后台瞬间出现在场外卡死的问题；修复助战/AI 控制器初始化迅羽时因缺失行为树资产导致的进图空指针崩溃。\n'
    '4. <b>修复存档编辑器主线难度解锁</b>。修复内置与独立存档编辑器使用「满级模板 / 全难度满星」时未同步前置主线任务链，导致困难与噩梦难度主线未解锁的问题。\n'
    '5. <b>尝试修复部分圣痕字段导致游戏进关卡死问题</b>。尝试兼容性修复阿提拉、时雨绮罗、里纳尔多、呼邪、查理曼、罗兰等圣痕装配导致进关卡死的问题（含圣痕减伤与伤害上限兼容）。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请导入新版构建主包并沿用 V0.3.0-r1 配套补充资源包重新构建 APK；覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V032 = (
    '<color=#FF4040FF>该公告面向V0.3.2</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\u00a0<color=#FF4040FF>重构</color> <b>全新原生启动页</b>，精简首屏并优化资源包与存档导入流程，支持直接从存档弹窗新建或读取已有存档。\n'
    '2.\u00a0<color=#00C3FFFF>重构</color> <b>存档编辑器</b>，优化性能表现，修正满级体验存档的问题\n'
    '3.\u00a0<color=#00C3FFFF>重构</color> <b>GM 控制台</b>，优化物品/套装发放，改善界面表现\n'
    '4.\u00a0<color=#FF4040FF>兼容开放</color> 樱色轮回第 4 轮回附属支线，补全支线剧情与 7 项分支奖励，修复相关 NPC 对话及场景切换兼容。\n'
    '5.\u00a0<color=#FF4040FF>兼容修复</color> 永世回忆第 3 章关卡配置、过场及结算异常；\n'
    '6.\u00a0<color=#FF4040FF>兼容修复</color> 布洛妮娅山吹护盾、部分角色蓄力及服装技能特效依赖，避免进图报错或卡死。\n'
    '7.\u00a0<color=#FF4040FF>兼容修复</color> 女武神·迅羽 AI 行动与助战异常，优化历史旧版存档的兼容性问题，程序将自动尝试无损迁移（<color=#FF4040FF>迅羽当前仍仅适配初始拳套，请勿强行装配其他拳套武器，可能造成未知问题</color>）。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请导入新版构建主包并沿用 V0.3.0-r1 配套补充资源包重新构建 APK；覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V033 = (
    '<color=#FF4040FF>该公告面向V0.3.3</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>尝试修复</color> <b>七日登录奖励及月签到卡死问题</b>。修复部分情况下领取签到奖励后持续加载、点击领取无响应或无法进入舰桥的问题。\n'
    '2.\xa0<color=#00C3FFFF>优化</color> 七日登录奖励领取机制，现可按照累计登录天数依次补领此前未领取的奖励。\n'
    '3.\xa0<color=#00C3FFFF>新增</color> 签到奖励暂存机制。当材料、角色碎片等达到持有上限时，超出部分将自动暂存，<color=#FF4040FF>腾出相应存储空间后重新登录游戏即可自动补发</color>。\n'
    '4.\xa0<color=#00C3FFFF>优化</color> 月签到补签奖励结算提示、角色碎片同步及部分历史存档的签到数据兼容性。\n'
    '5.\xa0<color=#00C3FFFF>更新</color> APK 应用图标及舰桥轮播图，启动器版本号新增 <b>B19</b> 前缀，用于区分不同开发版本，并同步调整相关项目链接。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请导入 B19-V0.3.3 构建主包并选择 V0.3.3 配套补充资源包重新构建 APK；覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V040 = (
    '<color=#FF4040FF>该公告面向V0.4.0</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\u00a0<color=#FF4040FF>新增</color><b>X86架构模拟器支持（实验性）</b>，\n目标模拟器版本：<color=#00C3FFFF>雷电模拟器9.5.39.0（Android9）</color>\n'
    '2.\u00a0<color=#FF4040FF>尝试</color>在启动时会进行<b>兼容性检查</b>，确保安装了对应架构版本\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用 V1.1.0 打包器导入 B19-V0.4.0 构建主包并选择 V0.3.3 配套补充资源包重新构建 APK；覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图；涉及存档的问题，请同时保留并上传出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)

UPDATE_CONTENT_V042 = (
    '<color=#FF4040FF>该公告面向V0.4.2</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈。\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>新增</color>无尽深渊<b>连续挑战功能</b>，通关后可直接进入下一层。\n'
    '2.\xa0<color=#FF4040FF>修复</color>无尽深渊道具掉落及部分道具效果未生效的问题。\n'
    '3.\xa0<color=#FF4040FF>新增</color><b>模拟舰长互动机制</b>，其他舰长将会主动爬层、使用道具，甚至对你发起攻击！\n'
    '4.\xa0<color=#FF4040FF>新增</color><b>深渊互动模式</b>，可在GM面板中选择<color=#00C3FFFF>标准、轻度、和平</color>三种模式。\n'
    '5.\xa0<color=#FF4040FF>优化</color>无尽深渊排行榜、赛季结算及对手行为逻辑。\n'
    '\n'
    '<color=#00C3FFFF>温馨提示</color>\n'
    '该功能为实验性，请各位舰长小心<color=#FF4040FF>炸弹</color>。\n'
    '\n'
    '如不希望受到其他舰长的干扰，可前往<color=#00C3FFFF>「GM面板→深渊与战场→深渊互动」</color>切换为和平模式。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用 V1.1.1 打包器导入 B19-V0.4.2 构建主包并选择 V0.3.3 配套补充资源包重新构建 APK。覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图。涉及存档的问题，请同时保留出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V045 = (
    '<color=#FF4040FF>该公告面向V0.4.5</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈。\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>新增</color>记忆战场<b>模拟挑战</b>，可选择第1至第5阶，反复挑战本周的三位首领。\n'
    '2.\xa0<color=#FF4040FF>优化</color>记忆战场<b>模拟舰长</b>的排名表现。每位舰长都有擅长的首领，也会在不同时间挑战、刷新成绩。\n'
    '3.\xa0<color=#FF4040FF>修复</color>记忆战场排行榜无法正常打开、战斗结算后返回战场可能黑屏或报错的问题。\n'
    '4.\xa0<color=#FF4040FF>修复</color>部分服装的特效错配卡死问题。\n'
    '\n'
    '<color=#00C3FFFF>温馨提示</color>\n'
    '想先练练手的舰长，可在舰桥打开<color=#00C3FFFF>「GM面板→深渊与战场→记忆战场→模拟挑战」</color>，选择难度后重新进入记忆战场。\n'
    '\n'
    '模拟挑战<color=#FF4040FF>不消耗挑战次数，不锁定角色和装备</color>，也不计入排名、不发放奖励。排行榜仍显示正式成绩。可在原处切回<b>正式挑战</b>，重启游戏后也会自动切回。\n'
    '\n'
    '本周已有战场记录的舰长，将从<color=#00C3FFFF>下周</color>起看到模拟舰长按新规则更新成绩。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用 V1.1.1 打包器导入 B19-V0.4.5 构建主包并选择 V0.3.3 配套补充资源包重新构建 APK。覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供游戏包版本、手机型号、操作步骤、使用角色及报错截图。涉及存档的问题，请同时保留出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V050 = (
    '<color=#FF4040FF>该公告面向V0.5.0</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈。\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>开放</color><b>卡莲幻想VII</b>空间挑战，普通、困难、噩梦共48关。首次选择难度后，将直接定位到思维空间。\n'
    '2.\xa0<color=#FF4040FF>新增</color><b>空间挑战奖励</b>弹窗。通关奖励和空间同步奖励自动发放，返回地图即可查看明细。\n'
    '3.\xa0<color=#FF4040FF>开放</color>轩辕篇、蚩尤篇的困难及噩梦关卡，永世回忆篇的困难及EX关卡，补齐相关成就和奖励。\n'
    '4.\xa0<color=#FF4040FF>新增</color>轩辕之秘隐藏关卡，开放轩辕刺杀、蚩尤秘境的每日探索及蚩尤篇每周轮换的记忆幻境。\n'
    '5.\xa0<color=#FF4040FF>修复</color>部分外传关卡解锁、挑战次数刷新及购买次数异常的问题。\n'
    '6.\xa0<color=#FF4040FF>修复</color>轩辕篇、蚩尤篇开启<b>狂暴模式</b>后不生效的问题。开启后每次成功出击消耗1枚狂暴芯片。\n'
    '7.\xa0<color=#FF4040FF>新增</color>GM面板<b>「主线与外传」</b>。可点选封面调整章节进度、切换樱色轮回任务、重置卡莲挑战或指定外传轮换。\n'
    '8.\xa0<color=#FF4040FF>修复</color>部分物品达到持有上限时，重复通关可能无法正常结算的问题。\n'
    '9.\xa0<color=#FF4040FF>修复</color>女武神·强袭「连段保持」、真炎幸魂「梦稽古」共享技能在部分后续版本中再次无法学习及升级的问题。\n'
    '10.\xa0<color=#FF4040FF>修复</color>凯旋「爆发斩击」、紫苑「真身击破」无法加点，以及存档编辑器「技能一键满级」遗漏部分技能的问题。\n'
    '\n'
    '<color=#00C3FFFF>温馨提示</color>\n'
    '按北京时间，探索关卡于<color=#00C3FFFF>每日04:00</color>轮换，记忆幻境和卡莲空间挑战于<color=#00C3FFFF>每周一04:00</color>更新。\n'
    '\n'
    '卡莲空间挑战通关后会锁定出战角色和装备。本周首次获得周奖励后，<color=#FF4040FF>奖励难度将锁定至下周</color>。通过GM重置挑战可解除队伍锁定，已领周奖励不会重复发放。\n'
    '\n'
    '外传轮换已移至<color=#00C3FFFF>「GM面板→主线与外传→挑战与轮换」</color>。请在舰桥调整，修改后重新进入对应玩法。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用V1.1.1及以上版本打包器，导入B19-V0.5.0构建主包，选择V0.3.3配套补充资源包重新构建APK。覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供启动页完整版本号、手机型号或模拟器版本、关卡名称、难度、操作步骤及报错截图。涉及存档的问题，请同时保留出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V052 = (
    '<color=#FF4040FF>该公告面向V0.5.2</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈。\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>新增</color>本地拟真<b>好友与家园社交</b>。保留2名锁定初始好友，扩充至40名独立UID拟真好友池（符合早期崩三风格的50组昵称）；支持申请延迟自动通过、每日主动申请、按原表消耗帮助修建筑/训练、每日回访记录、1小时助战冷却及深渊偶遇好友客串。\n'
    '2.\xa0<color=#FF4040FF>开放</color><b>舰团系统</b>。包含创建舰团、成员列表与战力显示、建设管理（通讯中枢/保税仓库/委托回收/矩阵探索/Boss入侵），以及舰团系统通知邮件与原生邮箱历史回放。\n'
    '3.\xa0<color=#FF4040FF>新增</color><b>保税仓库与委托回收</b>。支持发布/取消物资需求、45秒拟真自动满足与领取冷却、赠送队友需求、委托提交与舰团奖池贡献同步；修复原生委托进度下溢与奖池缺失物品引发的报错。\n'
    '4.\xa0<color=#FF4040FF>新增</color>独立<b>「舰团终端」商店</b>（免入团开放，每日04:00刷新限购），并修复原「角色碎片」商店类型冲突。GM面板「改商店」新增舰团终端货架，支持实时替换槽位。\n'
    '5.\xa0<color=#FF4040FF>开放</color><b>三频道本地/AI聊天</b>（舰团/世界房间号/好友私聊），支持多消息防抖合并、在途打断与历史分享摘要回放。GM面板新增<b>「聊天AI」</b>页签，可自由开关、切换人设与思考档位，也可全程离线使用。\n'
    '6.\xa0<color=#FF4040FF>开放</color><b>舰团Boss入侵</b>与<b>矩阵探索</b>。补齐Boss配置与关卡脚本，支持开战、伤害排行与击杀领奖；矩阵探索接入真实关卡表与探索值结算。\n'
    '7.\xa0<color=#FF4040FF>开放</color><b>Boss Rush（深层战场）</b>三套主题关卡（风之战场/崩坏战场/机械战场），统一使用平坦竞技场避免怪物刷出视野；修复部分试用角色缺装导致的备战报错及缺失增益资源导致的卡加载问题。GM面板「深渊与战场」新增<b>「Boss Rush」</b>子页签。\n'
    '8.\xa0<color=#FF4040FF>新增</color>舰团/好友<b>任务联动</b>与<b>师徒防卡</b>。接入7条真实1.9社交任务（不含阻断养成的师徒任务），师徒5个子页签均提供离线安全兜底与空态提示。\n'
    '\n'
    '<color=#00C3FFFF>温馨提示</color>\n'
    '三频道聊天默认采用本地模拟规则。如填写API Key启用生成式模型回复，内容由模型生成，请注意甄别；KEY仅保存于本机私有文件并直连所填API提供商，不写入存档，也不随构建包分发。\n'
    '\n'
    'Boss Rush角色栏中的<color=#00C3FFFF>「即将加入」</color>倒计时为1.9原生试用解锁机制（开局开放7名，其余每20小时解锁1名）。未选择的增益槽位保持空置以确保正常进图，避免原包缺失的增益资源导致卡加载。\n'
    '\n'
    '按北京时间，舰团终端限购、好友主动申请、委托次数与舰团Boss次数均于<color=#00C3FFFF>每日04:00</color>刷新。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用V1.1.2及以上版本打包器，导入B19-V0.5.2构建主包，选择V0.3.3配套补充资源包重新构建APK。覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供启动页完整版本号、手机型号或模拟器版本、页面/关卡名称、操作步骤及报错截图。涉及存档的问题，请同时保留出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


UPDATE_CONTENT_V053 = (
    '<color=#FF4040FF>当前版本为V0.5.3</color>。此版本由独立打包器进行构建，并未同整包进行完善验收，遇见BUG是正常情况，请提交issue反馈。\n'
    '\n'
    '<color=#00C3FFFF>本次修复与改进</color>\n'
    '1.\xa0<color=#FF4040FF>新增</color><b>深层战场模拟挑战</b>。风之战场、崩坏战场、机械战场均可反复练习。\n'
    '2.\xa0<color=#FF4040FF>新增</color><b>深层战场战绩查询</b>。点击战场旁的<color=#00C3FFFF>「战绩」</color>，可分别查看正式与模拟挑战的最快通关记录，以及最近8场的阵容、增益和用时。\n'
    '3.\xa0<color=#FF4040FF>修复</color><b>崩坏战场</b>显示还有挑战次数却无法进入的问题。三个战场均按各自当天的胜场计算剩余次数。\n'
    '4.\xa0<color=#FF4040FF>修复</color><b>机械战场</b>中近战角色打不到<b>MSR-7 天父</b>的问题。击败前两波敌人后，将转入天父专用场地，沿用剩余挑战时间。\n'
    '5.\xa0<color=#FF4040FF>修复</color><b>樱色轮回</b>紧急委托进行中，从天守阁回村时可能报错的问题。\n'
    '6.\xa0<color=#FF4040FF>修正</color><b>樱色轮回</b>20个紧急委托的奖励预览，使其与实际发放的奖励一致。\n'
    '7.\xa0<color=#FF4040FF>修复</color>点击<b>绯玉丸</b>身旁的罐子时提示「FAIL」、无法领取「材料收集」奖励的问题。\n'
    '8.\xa0<color=#FF4040FF>修复</color><b>记忆战场</b>中卡莲施放十字架后战斗可能卡住的问题。\n'
    '9.\xa0因部分原因，<color=#FF4040FF>更改</color>了<b>应用图标和名称</b>。\n'
    '\n'
    '<color=#00C3FFFF>温馨提示</color>\n'
    'GM面板「深渊与战场」中的「Boss Rush」已改名为<color=#00C3FFFF>「深层战场」</color>。点击「开启模拟」或「恢复正式」后，请重新进入深层战场。重启游戏后会恢复正式模式，并清空模拟战绩。\n'
    '\n'
    '正式挑战每次入场消耗10体力。每个战场每天可获胜3次，战败或退出不扣次数。胜场于北京时间<color=#00C3FFFF>每日04:00</color>重置。\n'
    '\n'
    '完成番外篇<color=#00C3FFFF>「奇怪的声音」</color>且绯玉丸达到<color=#00C3FFFF>8级</color>后，即可点击罐子领取首份材料。每次领取后需等待23小时，奖励不会累积。\n'
    '\n'
    '<color=#00C3FFFF>更新提示</color>\n'
    '请使用V1.1.2及以上版本打包器，导入B19-V0.5.3构建主包，选择V0.5.3配套补充资源包重新构建APK。覆盖安装前，请先在启动页导出当前存档并妥善保管。\n'
    '\n'
    '<color=#00C3FFFF>问题反馈</color>\n'
    '如遇异常，请提交issue，并尽可能提供启动页完整版本号、手机型号或模拟器版本、页面/关卡名称、操作步骤及报错截图。涉及存档的问题，请同时保留出错时的存档，方便复现与排查，感谢。\n'
    '\n'
    '——来自 <color=#00C3FFFF>GITHUB/ClearwSea</color>\n'
    '鸣谢 Hssssssssi，以及各位AI。'
)


def response(name, account, values=None, *, account_path=None):
    if name not in HANDLED_REQUESTS:
        return None

    now = int(time.time())
    banner_ziyuan = {
        "id": 1,
        "type": 2,  # Banner bulletin type recognized by MonoBannerManager
        "weight": 90,
        "title_button": "前往",
        "title": "GitHub",
        "banner_path": "Server19/Bridge/Github",
        "event_date_str": time.strftime("%Y-%m-%d"),
        "content": "GitHub.com/ClearwSea",
        "mark": 0,
        "begin_time": now - 86400 * 30,
        "end_time": now + 86400 * 365,
        "update_time": now,
    }

    banner_standard = {
        "id": 2,
        "type": 2,
        "weight": 100,
        "title_button": "前往",
        "title": "2017庆典",
        "banner_path": "Server19/Bridge/Celebration",
        "event_date_str": time.strftime("%Y-%m-%d"),
        "content": "崩坏3 2017",
        "mark": 0,
        "begin_time": now - 86400 * 30,
        "end_time": now + 86400 * 365,
        "update_time": now,
    }

    # Original BulletinModule: event=0, system=1, holographic banner=2.
    # Supply content explicitly; the native body supports Unity rich text.
    announcements = [dict(
        # Keep the offline guide above release notes in the native weight order.
        id=201701 + show_type, type=show_type, weight=1000,
        title_button="V1.9离线版说明", title="", event_date_str="", content=ANNOUNCEMENT_CONTENT,
        banner_path="Server19/Announcement/TeaParty", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1793098800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201711 + show_type, type=show_type, weight=80,
        title_button="更新公告V0.1.2", title="", event_date_str="", content=UPDATE_CONTENT,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794096000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201721 + show_type, type=show_type, weight=90,
        title_button="更新公告V0.1.3", title="", event_date_str="", content=UPDATE_CONTENT_V013,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794096000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201731 + show_type, type=show_type, weight=95,
        title_button="更新公告V0.1.4", title="", event_date_str="", content=UPDATE_CONTENT_V014,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794240000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201741 + show_type, type=show_type, weight=96,
        title_button="更新公告V0.1.5", title="", event_date_str="", content=UPDATE_CONTENT_V015,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794326400,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201751 + show_type, type=show_type, weight=97,
        title_button="更新公告V0.1.6", title="", event_date_str="", content=UPDATE_CONTENT_V016,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794412800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201761 + show_type, type=show_type, weight=98,
        title_button="更新公告V0.1.7", title="", event_date_str="", content=UPDATE_CONTENT_V017,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794844800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201811 + show_type, type=show_type, weight=103,
        title_button="更新公告V0.2.0", title="", event_date_str="", content=UPDATE_CONTENT_V020,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1794931200,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201821 + show_type, type=show_type, weight=104,
        title_button="更新公告V0.2.0-r1", title="", event_date_str="", content=UPDATE_CONTENT_V020R1,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1795017600,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201831 + show_type, type=show_type, weight=105,
        title_button="更新公告V0.2.1", title="", event_date_str="", content=UPDATE_CONTENT_V021,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1795276800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201841 + show_type, type=show_type, weight=106,
        title_button="更新公告V0.3.0", title="", event_date_str="", content=UPDATE_CONTENT_V030,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1795564800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201851 + show_type, type=show_type, weight=107,
        title_button="更新公告V0.3.0-r1", title="", event_date_str="", content=UPDATE_CONTENT_V030R1,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1795824000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201861 + show_type, type=show_type, weight=108,
        title_button="更新公告V0.3.1", title="", event_date_str="", content=UPDATE_CONTENT_V031,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1796083200,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201871 + show_type, type=show_type, weight=109,
        title_button="更新公告V0.3.2", title="", event_date_str="", content=UPDATE_CONTENT_V032,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1796601600,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201881 + show_type, type=show_type, weight=110,
        title_button="更新公告V0.3.3", title="", event_date_str="", content=UPDATE_CONTENT_V033,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1797177600,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201891 + show_type, type=show_type, weight=111,
        title_button="更新公告V0.4.0", title="", event_date_str="", content=UPDATE_CONTENT_V040,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1797177601,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201901 + show_type, type=show_type, weight=112,
        title_button="更新公告V0.4.2", title="", event_date_str="", content=UPDATE_CONTENT_V042,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1797264000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201911 + show_type, type=show_type, weight=113,
        title_button="更新公告V0.4.5", title="", event_date_str="", content=UPDATE_CONTENT_V045,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1797321600,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201921 + show_type, type=show_type, weight=114,
        title_button="更新公告V0.5.0", title="", event_date_str="", content=UPDATE_CONTENT_V050,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1797696000,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201931 + show_type, type=show_type, weight=115,
        title_button="更新公告V0.5.2", title="", event_date_str="", content=UPDATE_CONTENT_V052,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1798156800,
    ) for show_type in (0, 1)]
    announcements += [dict(
        id=201941 + show_type, type=show_type, weight=116,
        title_button="更新公告V0.5.3", title="", event_date_str="", content=UPDATE_CONTENT_V053,
        banner_path="Server19/Announcement/Update", mark=0,
        begin_time=1767225600, end_time=2145916800, update_time=1798732800,
    ) for show_type in (0, 1)]
    bulletins = announcements + [banner_standard, banner_ziyuan]
    whole = int((values or {}).get("type", 1)) in (0, 1)
    if not whole:
        requested_ids = set((values or {}).get("bulletin_id_list", []))
        bulletins = [b for b in bulletins if b["id"] in requested_ids]

    return "GetBulletinRsp", {
        "retcode": 0,
        "bulletin_list": bulletins,
        "is_all": whole,
    }
