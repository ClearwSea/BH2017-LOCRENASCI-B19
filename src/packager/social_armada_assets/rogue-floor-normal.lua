require('Base/LevelDesignNormal')

local function safe_call(fn, fallback)
    local ok, val = pcall(fn)
    if ok and val ~= nil and val ~= 0 then
        return val
    end
    return fallback
end

local hard_level = safe_call(function() return LevelDesign:GetRogueHardLevel() end, 1)
local progress = safe_call(function() return LevelDesign:GetRogueProgress() end, 1)

local stage_scene = "Memory_MainDatabase_MP_01_Raid_06"
local stage_avatar_born = "AreaD_P (20)"
local stage_monster_born = "AreaD_P (7)"
local stage_attack_ratio = 0.8 + (hard_level - 1) * 0.25 + math.min(progress, 30) * 0.02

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
    bgm = "Battle",
    ai_attack_max_num = 2,

    section_1 = {
        stage = stage_scene,
        born = stage_avatar_born,
        attackRatio = stage_attack_ratio,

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
            {"count_begin"},
            {"DeadWalker", 2, stage_monster_born},
            {"DeadArcher", 1, stage_monster_born},
            {"wait_die"},
            {"DeadKiller", 1, stage_monster_born, isElite = (hard_level >= 2 or progress >= 5)},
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
        LevelDesign:PreloadMonster("DeadWalker", "CS_Default", false)
        LevelDesign:PreloadMonster("DeadArcher", "CS_Default", false)
        LevelDesign:PreloadMonster("DeadKiller", "CS_Default", false)
    end)
    pcall(function()
        LevelDesign:SetHintArrowOnlyCheckMonsterWithAttackTarget(true)
    end)
end

return level
