require('Base/LevelDesignNormal')

local function safe_call(fn, fallback)
    local ok, val = pcall(fn)
    if ok and val ~= nil and val ~= 0 then
        return val
    end
    return fallback
end

local unique_id = safe_call(function() return LevelDesign:GetArmadaBossUniqueID() end, 53)
local hard_level = safe_call(function() return LevelDesign:GetArmadaBossHardLevel() end, 1)
local max_hp = safe_call(function() return LevelDesign:GetArmadaBossMaxHP() end, 300000)
local left_hp = safe_call(function() return LevelDesign:GetArmadaBossHP() end, max_hp)

if left_hp <= 0 or left_hp > max_hp then
    left_hp = max_hp
end

local BOSS_CLASS_BY_UID = {
    [29] = "BossUlysses",
    [36] = "DeadKiller",
    [53] = "UlyssesHalo",
    [97] = "RobotTitan",
    [122] = "DASakura",
    [123] = "BossXuanyuan",
}

local boss_class = BOSS_CLASS_BY_UID[unique_id] or "UlyssesHalo"
local stage_scene = "Memory_MainDatabase_MP_01_Raid_06"
local stage_avatar_born = "AreaD_P (20)"
local stage_monster_born = "AreaD_P (7)"
local stage_time = 180
local stage_bgm = "Boss_Stage"
local stage_camera_ratio = 1.1

local stage_attack_ratio = 1.0
if hard_level >= 50 then
    stage_attack_ratio = 1.6
elseif hard_level >= 30 then
    stage_attack_ratio = 1.4
elseif hard_level >= 15 then
    stage_attack_ratio = 1.2
end

level = {}

level.main = function()
    preset(level)
    main()
end

level.preloads = {
    monsters = {}
}

level.leveldata = {
    begin_section = "section_1",
    bgm = stage_bgm,
    ai_attack_max_num = 2,

    section_1 = {
        stage = stage_scene,
        born = stage_avatar_born,
        attackRatio = stage_attack_ratio,

        preloadunique = {
            {unique_id},
        },
        preloads = {
            {"Func", "stage_Init"},
        },

        waves = {
            {"level_punishment_switch", false},
            {"set_camera_higher"},
            {"set_camera_ratio", stage_camera_ratio},
            {"count_down", stage_time,
                triggerEvent = {
                    {"count_stop"},
                    {"clear_all_monsters"},
                    {"level_end", result = "fail"},
                },
            },
            {"set_count_down_speed_ratio", 1, 3},
            {"boss_alert"},
            {"Func", "stage_SpawnMonster"},
            {"count_begin"},
            {"lastKillCamera"},
            {"wait_die"},
            {"count_stop"},
            {"level_end", result = "win"},
        },
    },
}

level.stage_Init = function()
    pcall(function()
        do_wave({"barrier", 36, "B1"})
        do_wave({"barrier", 36, "B2"})
    end)
    pcall(function()
        LevelDesign:SetHintArrowOnlyCheckMonsterWithAttackTarget(true)
    end)
end

level.stage_SpawnMonster = function()
    do_wave({
        boss_class, 1, stage_monster_born,
        uniqueID = unique_id,
        name = "Boss",
        BosshpMaxhp = max_hp,
        Bosshp = left_hp,
        HpTrigger = {
            {
                threshold = 0.75,
                triggerEvent = {
                    {"HPMedic", num = 1, target_monster = "Boss"},
                    {"SPMedic", num = 1, target_monster = "Boss"},
                },
            },
            {
                threshold = 0.25,
                triggerEvent = {
                    {"HPMedic", num = 1, target_monster = "Boss"},
                    {"SPMedic", num = 1, target_monster = "Boss"},
                },
            },
        },
    })
    pcall(function()
        do_wave({"set_camera_focus", target = "Boss"})
    end)
end

return level
