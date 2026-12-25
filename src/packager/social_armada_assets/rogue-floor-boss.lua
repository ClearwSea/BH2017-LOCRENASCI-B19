require('Base/LevelDesignNormal')

local function safe_call(fn, fallback)
    local ok, val = pcall(fn)
    if ok and val ~= nil and val ~= 0 then
        return val
    end
    return fallback
end

local hard_level = safe_call(function() return LevelDesign:GetRogueHardLevel() end, 1)
local progress = safe_call(function() return LevelDesign:GetRogueProgress() end, 5)

local BOSS_POOL = {
    {class = "BossUlysses", uid = 29},
    {class = "DeadKiller", uid = 36},
    {class = "UlyssesHalo", uid = 53},
    {class = "RobotTitan", uid = 97},
}
local pick = BOSS_POOL[((progress + hard_level) % #BOSS_POOL) + 1]

local stage_scene = "Memory_MainDatabase_MP_01_Raid_06"
local stage_avatar_born = "AreaD_P (20)"
local stage_monster_born = "AreaD_P (7)"
local boss_hp = math.floor(45000 * (1 + (hard_level - 1) * 0.6 + math.min(progress, 30) * 0.08))
local stage_attack_ratio = 0.9 + (hard_level - 1) * 0.25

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
    bgm = "Boss_Stage",
    ai_attack_max_num = 2,

    section_1 = {
        stage = stage_scene,
        born = stage_avatar_born,
        attackRatio = stage_attack_ratio,

        preloadunique = {
            {pick.uid},
        },
        preloads = {
            {"Func", "stage_Init"},
        },

        waves = {
            {"level_punishment_switch", false},
            {"set_camera_higher"},
            {"set_camera_ratio", 1.1},
            {"count_down", 180,
                triggerEvent = {
                    {"count_stop"},
                    {"clear_all_monsters"},
                    {"level_end", result = "fail"},
                },
            },
            {"boss_alert"},
            {"Func", "stage_SpawnBoss"},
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

level.stage_SpawnBoss = function()
    do_wave({
        pick.class, 1, stage_monster_born,
        uniqueID = pick.uid,
        name = "Boss",
        BosshpMaxhp = boss_hp,
        Bosshp = boss_hp,
    })
    pcall(function()
        do_wave({"set_camera_focus", target = "Boss"})
    end)
end

return level
