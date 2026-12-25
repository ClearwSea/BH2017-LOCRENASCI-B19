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
            {127},
            {29},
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
            -- Wave 1: Honkai Beasts
            {"UlyssesWarrior", 2, "AreaD_P (7)"},
            {"UlyssesFast", 1, "AreaD_P (7)"},
            {"wait_die"},
            -- Wave 2: Storm Ulysses
            {"boss_alert"},
            {"BossUlystorm", 1, "AreaD_P (7)", uniqueID = 127, name = "BossStorm",
                HpTrigger = {
                    {
                        threshold = 0.5,
                        triggerEvent = {
                            {"HPMedic", num = 1, target_monster = "BossStorm"},
                            {"SPMedic", num = 2, target_monster = "BossStorm"},
                        },
                    },
                },
            },
            {"wait_die"},
            -- Wave 3: Ulysses Emperor
            {"boss_alert"},
            {"BossUlysses", 1, "AreaD_P (7)", uniqueID = 29, name = "BossFinal",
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
