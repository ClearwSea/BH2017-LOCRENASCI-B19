-- B19 game-side fix for native 1.9 bug where returning from
-- ChatDialogContext -> Share (AvatarOverviewPageContext / StorageShowPageContext)
-- drops PlayerStatusWidgetContext from the context stack, soft-locking pages
-- with no 返回 / 主菜单 top bar.
local function b19_topbar_guard()
    local GameObject = luanet.import_type('UnityEngine.GameObject')
    local id = "B19.TopBarGuard.v1"
    local log_path = "/data/data/com.miHoYo.enterprise.NGHSoI/files/b19-topbar-guard.log"
    local function note(msg)
        local f = io.open(log_path, "a")
        if f then f:write(tostring(msg):sub(1, 240), "\n") f:close() end
    end
    local function start()
        if GameObject.Find(id) then return end
        luanet.load_assembly("Assembly-CSharp-firstpass")
        local state = luanet.import_type("LuaInterface.LuaState")()
        state:set_Item("UIDesign", UIDesign)
        state:DoString([====[
local function setup_guard()
    local log_path = "/data/data/com.miHoYo.enterprise.NGHSoI/files/b19-topbar-guard.log"
    local function log(msg)
        local f = io.open(log_path, "a")
        if f then f:write(tostring(msg):sub(1, 240), "\n") f:close() end
    end
    local function try(f, ...)
        local ok, v = pcall(f, ...)
        if ok then return v end
        return nil
    end
    for _, q in ipairs({"UnityEngine", "UnityEngine.UI", "Assembly-CSharp"}) do try(luanet.load_assembly, q) end
    local Clock = luanet.import_type("UnityEngine.Time")
    local Cv = luanet.import_type("UnityEngine.Canvas")
    local SingletonManager = luanet.import_type("MoleMole.SingletonManager")
    local PlayerStatusWidgetContext = luanet.import_type("MoleMole.PlayerStatusWidgetContext")
    local need_top = {
        FriendOverviewPageContext = true,
        ArmadaMainStubPageContext = true,
        ArmadaCIAPageContext = true,
        ArmadaCIAApplyJoinPageContext = true,
        ArmadaCIAMemberPageContext = true,
        ArmadaWareHouseContext = true,
        ArmadaConsignedOrderPageContext = true,
        ShopPageContext = true,
        SupplyEntrancePageContext = true,
        MailOverviewPageContext = true,
    }
    local suppress = {
        ChatDialogContext = true,
        AvatarOverviewPageContext = true,
        StorageShowPageContext = true,
        IslandMainPageContext = true,
        MainPageContext = true,
    }
    local prev, missing_ticks, last_restore = -1, 0, -10
    local hid_team_brief = false
    local function fix_overlap(list, has_need, has_main)
        for i = 0, list.Count - 1 do
            local ctx = list[i]
            local cn = try(function() return ctx.config.contextName end) or ""
            if cn == "PlayerStatusWidgetContext" then
                local tr = try(function() return ctx.view.transform end)
                if tr then
                    local tb = try(function() return tr:Find("TeamBriefPanel") end)
                    local ab = try(function() return tr:Find("ActionBtns") end)
                    if has_need and not has_main and tb and ab and ab.gameObject.activeSelf and tb.gameObject.activeSelf then
                        try(function() tb.gameObject:SetActive(false) end)
                        hid_team_brief = true
                    elseif has_main and hid_team_brief and tb and (not ab or not ab.gameObject.activeSelf) then
                        try(function() tb.gameObject:SetActive(true) end)
                        hid_team_brief = false
                    end
                end
            end
        end
    end
    local function tick()
        local now = Clock.realtimeSinceStartup
        if now - prev < 0.35 then return end
        prev = now
        local nm = try(function() return SingletonManager.GetSingletonInstance("MoleMole.NotifyManager") end)
        local ui = try(function() return SingletonManager.GetSingletonInstance("MoleMole.MainUIManager") end)
        if not nm or not ui then return end
        local list = try(function() return nm:GetContextList() end)
        if not list then return end
        local has_top, has_need, has_sup, has_main = false, false, false, false
        for i = 0, list.Count - 1 do
            local ctx = list[i]
            local cn = try(function() return ctx.config.contextName end) or ""
            local act = try(function() return ctx.view.gameObject.activeInHierarchy end)
            if act then
                if cn == "PlayerStatusWidgetContext" then has_top = true end
                if cn == "MainPageContext" then has_main = true end
                if need_top[cn] then has_need = true end
                if suppress[cn] then has_sup = true end
            end
        end
        if has_top then
            fix_overlap(list, has_need, has_main)
        end
        if has_need and not has_top and not has_sup then
            missing_ticks = missing_ticks + 1
            if missing_ticks >= 2 and (now - last_restore > 1.5) then
                missing_ticks = 0
                last_restore = now
                local ok, err = pcall(function()
                    ui:ShowWidget(PlayerStatusWidgetContext())
                end)
                if ok then
                    local list2 = try(function() return nm:GetContextList() end)
                    if list2 then fix_overlap(list2, true, false) end
                end
                log(ok and ("restored_topbar@" .. tostring(math.floor(now))) or ("restore_err:" .. tostring(err)))
            end
        else
            missing_ticks = 0
        end
    end
    local cb = UIDesign:CreateLuaDelegate("UnityEngine.Canvas+WillRenderCanvases,UnityEngine", function() pcall(tick) end)
    Cv.add_willRenderCanvases(cb)
    log("active")
end
local ok, err = pcall(setup_guard)
if not ok then
    local f = io.open("/data/data/com.miHoYo.enterprise.NGHSoI/files/b19-topbar-guard.log", "a")
    if f then f:write("setup_err:" .. tostring(err) .. "\n") f:close() end
end
]====])
        local marker = GameObject(id)
        luanet.import_type("UnityEngine.Object").DontDestroyOnLoad(marker)
    end
    local ok, err = pcall(start)
    if not ok then note("start_err:" .. tostring(err)) end
end
pcall(b19_topbar_guard)
