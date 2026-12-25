require('Base/LevelDesignNormal')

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
        stage = "Memory_MainDatabase_MP_01_Raid_06",
        born = "AreaD_P (20)",
        hpRatio = 1.0,

        preloadunique = {
            {27},
            {25},
        },
        preloads = {
            {"Func", "stage_Init"},
        },

        waves = {
            {"level_punishment_switch", false},
            {"set_camera_higher"},
            {"set_camera_ratio", 1.1},
            {"count_down", 300,
                triggerEvent = {
                    {"count_stop"},
                    {"clear_all_monsters"},
                    {"level_end", result = "fail"},
                },
            },
            {"set_count_down_speed_ratio", 1, 3},
            {"count_begin"},
            -- Wave 1: Mecha Vanguard
            {"RobotLauncher", 1, "AreaD_P (7)"},
            {"RobotSpider", 2, "AreaD_P (7)"},
            {"wait_die"},
            -- Wave 2: Heavy Titan
            {"boss_alert"},
            {"RobotTitan", 1, "AreaD_P (7)", uniqueID = 27, name = "BossT1",
                HpTrigger = {
                    {
                        threshold = 0.5,
                        triggerEvent = {
                            {"HPMedic", num = 1, target_monster = "BossT1"},
                            {"SPMedic", num = 2, target_monster = "BossT1"},
                        },
                    },
                },
            },
            {"wait_die"},
            -- Wave 3: Godfather Titan
            {"boss_alert"},
            {"BossTitan", 1, "AreaD_P (7)", uniqueID = 25, name = "BossFinal",
                HpTrigger = {
                    {
                        threshold = 0.5,
                        triggerEvent = {
                            {"HPMedic", num = 1, target_monster = "BossFinal"},
                            {"SPMedic", num = 2, target_monster = "BossFinal"},
                        },
                    },
                },
            },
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

return level
