-- Player input and observations. Never keep a native reference between frames.
return function(E)
    local function finite(x)
        return type(x) == "number" and math.abs(x) < math.huge
    end

    local function xy(x, y)
        assert(finite(x) and finite(y), "missing screen coordinates")
        return {x=math.floor(x + 0.5), y=math.floor(y + 0.5)}
    end

    function E.project(point, pc)
        assert(finite(point.X) and finite(point.Y) and finite(point.Z), "expected world X,Y,Z")
        -- This single vector output was exercised on city cells and trail landmarks.
        local screen = {}
        local front = (pc or E.pc()):ProjectWorldLocationToScreen(
            {X=point.X, Y=point.Y, Z=point.Z}, screen, false)
        if not front then return {inFront=false} end
        local pos = screen.ScreenLocation or screen
        local result = xy(pos.X, pos.Y)
        result.inFront = true
        return result
    end

    E.read("project_route", function(a)
        local result, pc = E.array(), E.pc()
        for _, point in ipairs(a.points) do result[#result+1] = E.project(point, pc) end
        return result
    end)

    local function inCity(city)
        E.assertCityView()
        local selected = E.cdo("PXSelectionUtils"):GetCurrentCity(E.pc())
        assert(E.valid(selected) and E.path(selected) == city, "switch to the landmark city first")
    end

    E.read("landmark_cells", function(a)
        inCity(a.city)
        return E.get("cell_centres", {cells=a.cells, district=a.district})
    end)

    local function viewport()
        local size = E.cdo("WidgetLayoutLibrary", "UMG"):GetViewportSize(E.pc())
        assert(finite(size.X) and finite(size.Y) and size.X > 0 and size.Y > 0,
            "game viewport unavailable")
        return {width=math.floor(size.X), height=math.floor(size.Y)}
    end
    E.read("viewport", viewport)

    local function cursor()
        local lib, pc = E.cdo("WidgetLayoutLibrary", "UMG"), E.pc()
        local scale = lib:GetViewportScale(pc)
        assert(finite(scale) and scale > 0, "invalid viewport scale")
        local pos = lib:GetMousePositionOnViewport(pc)
        return xy(pos.X * scale, pos.Y * scale)
    end
    E.read("cursor", cursor)

    local function checkBounds(point)
        local v = viewport()
        assert(math.tointeger(point.x) and math.tointeger(point.y)
            and point.x >= 0 and point.y >= 0 and point.x < v.width and point.y < v.height,
            "outside game viewport")
        return v
    end

    local held, autoReleased
    function E.moveCursor(a)
        assert(not held, "release input before moving")
        local v = checkBounds(a)
        E.pointerWindow()
        E.pc():SetMouseLocation(a.x, a.y)
        return {x=a.x, y=a.y, width=v.width, height=v.height}
    end
    E.write("move_cursor", E.moveCursor)

    local function activeTool(pc)
        local t = E.cdo("PXInputToolUtils"):GetActiveInputTool(pc)
        assert(E.valid(t), "no active tool")
        return t
    end

    E.read("player_pointer", function(a)
        local pc, u = E.pc(), E.cdo("PXInteractionUtils")
        local r = {hover=E.ref(u:GetHoveredCell(pc)), district=E.ref(u:GetHoveredDistrict(pc)),
                   selected=E.ref(E.cdo("PXSelectionUtils"):GetSelectedDistrict(pc))}
        if a.wilds then
            r.site = E.ref(u:GetHoveredSite(pc))
            r.territory = E.ref(u:GetHoveredTerritory(pc))
        end
        if a.frost then
            local tool = activeTool(pc)
            assert(E.class(tool) == "PXAreaExpanderInputTool", "not frostbreaking")
            r.expander = E.ref(tool:GetSelectedAreaExpander())
            r.hold = tool:GetLMBHoldDuration()
            r.marked = E.array()
            E.each(tool:GetMarkedCityCells(), function(cell)
                r.marked[#r.marked+1] = assert(E.ref(cell), "invalid marked cell")
            end)
        end
        return r
    end)

    -- District tracker controls can live outside the viewport tree.
    E.read("pointer_widget", function()
        local hits = E.array()
        for _, class in ipairs({"WBP_DistrictSectionPanelForTracker_SectionHolder_C",
                "WBP_WorkforceDistrictSlider_C", "WBP_AbilityButton_C",
                "PXHoldableButtonWidget", "Slider"}) do
            local candidates
            if class=="Slider" then candidates=FindAllOf(class)
            else candidates=E.widgets(class) end
            for _, w in ipairs(candidates or {}) do
                if E.valid(w) and w:IsVisible() and w:IsHovered() then
                    local hit = {class=E.class(w), path=E.path(w), enabled=w:GetIsEnabled()}
                    if class == "PXHoldableButtonWidget" then
                        hit.required, hit.held = w:GetIsHoldable(), w:GetIsHeld()
                        if hit.required then hit.seconds = w.HoldDurationThreshold end
                    elseif class == "Slider" then hit.value = w:GetValue() end
                    hits[#hits+1] = hit
                end
            end
        end
        return hits
    end)

    -- Only navigation, camera, player selection and preview tools.
    local allowed = {}
    for name in ([[
        FrostlandButton ResearchButton HODButton ToggleUtopiaFactionPanel PausePanel
        NextColonyCity PreviousColonyCity FocusOnCity CameraYaw CameraX CameraY
        CameraZoomOut CameraZoomIn CameraToggleTopDownView
        DistrictConstructionButton BuildingConstructionButton
        OneCellDistrictConstructionButton AreaExpanderConstructionButton
        ActorSelection ActorDeselection Construct HoldExit ExitPanel FrostlandPanelExit
        ExitAreaExpanderPaint ExitAreaExpanderConstruction ExitDistrictPaint
        ExitDistrictConstruction ExitBuildingPlacing ExitBuildingConstruction
        ExitOneCellDistrictConstruction ExitTrailConstruction
        DistrictPanelExit ExitFactionPanel ExitCommunityPanel ExitHOD
        ExitResearchSelection ExitTutorialPanel ExitUtopiaFactionPanel
    ]]):gmatch("%S+") do allowed["IA_" .. name] = true end

    local function mappings(fn)
        local player = FindFirstOf("EnhancedPlayerInput")
        assert(E.valid(player), "player input unavailable")
        E.each(player.EnhancedActionMappings, function(m)
            if not m.bShouldBeIgnored and E.valid(m.Action) then
                fn(m, E.name(m.Action), m.Key.KeyName:ToString())
            end
        end)
    end

    local function holdInfo(row, t)
        row.required, row.held, row.trigger = t.HoldTimeThreshold, t.HeldDuration, E.path(t)
    end

    E.read("live_keys", function()
        local rows = E.array()
        mappings(function(m, action, key)
            local row = {action=action, key=key, ref=E.path(m.Action), supported=allowed[action] or false}
            E.each(m.Triggers, function(t)
                if E.valid(t) and E.class(t) == "InputTriggerHold" then holdInfo(row, t) end
            end)
            rows[#rows+1] = row
        end)
        return rows
    end)

    -- Capture actual modifiers and triggers for this dispatch only.
    local function describe(m, name)
        local parts = {E.path(m.Action)}
        local b = {object=m.Action, mods={}, triggers={}}
        local info = {name=name, triggers=E.array(), ref=parts[1]}
        E.each(m.Modifiers, function(v)
            assert(E.valid(v), "invalid input modifier")
            b.mods[#b.mods+1] = v
            parts[#parts+1] = E.path(v)
        end)
        E.each(m.Triggers, function(t)
            assert(E.valid(t), "invalid input trigger")
            b.triggers[#b.triggers+1] = t
            local class = E.class(t)
            info.triggers[#info.triggers+1] = class
            parts[#parts+1] = E.path(t)
            if class == "InputTriggerHold" then holdInfo(info, t) end
        end)
        info.modifiers = #b.mods
        b.signature, b.info = table.concat(parts, "|"), info
        return b
    end

    local function binding(a, signature)
        local matches = {}
        local blocked = false
        mappings(function(m, action, key)
            if action == "IA_InputBlocker" and key == a.key then blocked = true end
            if action == a.action and key == a.key then
                local candidate = describe(m, action)
                if not signature or candidate.signature == signature then
                    matches[#matches+1] = candidate
                end
            end
        end)
        if signature then
            assert(#matches <= 1, "ambiguous prior player mapping")
            return matches[1]
        end
        assert(not blocked, "input blocked by active panel")
        assert(#matches > 0, "no active player mapping")
        if #matches > 1 then
            local one, two = matches[1].info, matches[2].info
            assert(#matches == 2 and a.action == "IA_HoldExit" and one.ref == two.ref
                and #one.triggers == 1 and #two.triggers == 1 and one.required
                and one.required == two.required and one.trigger ~= two.trigger,
                "ambiguous key binding")
        end
        local b = assert(matches[a.alternate and 2 or 1], "missing alternate binding")
        assert(not a.ref or a.ref == b.info.ref, "action changed")
        assert(not a.trigger or a.trigger == b.info.trigger, "trigger changed")
        return b
    end

    local function expect(obj, path, message)
        assert(E.valid(obj) and E.path(obj) == path, message)
    end

    function E.guardWild(a, ui, pin)
        local pc = E.pc()
        assert(E.class(activeTool(pc)) == "PXSelectionInputTool", "leave the active tool first")
        for _,reason in ipairs(E.get("time").pauseReasons) do
            assert(reason == "UserPaused", "close the active panel first")
        end
        local point, pos = E.project(a.point, pc), cursor()
        assert(point.inFront and point.x == a.screen.x and point.y == a.screen.y, "projection changed")
        checkBounds(point)
        assert(math.abs(pos.x-point.x) <= 2 and math.abs(pos.y-point.y) <= 2, "wilds cursor moved")
        ui = ui or E.get("ui_observe")
        assert(ui.frostland and not ui.partialTree and #ui.blockers == 0, "clear frostland view required")
        if pin then assert(pin.wildRef and pin.wildRef == (a.territory or a.site), "pin changed") end
        for _,r in ipairs(ui.nodes) do
            if r.hovered and (r.visibilityAllowsHit or r.px) then
                assert(pin and (r.id == pin.id or r.id == pin.inner or r.id == pin.owner),
                    "widget covers target: "..r.name)
            end
        end
        local u = E.cdo("PXInteractionUtils")
        local site = u:GetHoveredSite(pc)
        if E.valid(site) then expect(site, a.site, "another site covers target") end
        if a.territory then
            local territory = u:GetHoveredTerritory(pc)
            if E.valid(territory) then expect(territory, a.territory, "wrong territory") end
        end
    end

    local function selection(a, releasing)
        local u, pc = E.cdo("PXInteractionUtils"), E.pc()
        if a.territory or a.site then
            if not releasing then E.guardWild(a)
            elseif a.site and E.get("wild_selection").site == a.site then return end
            if a.site then expect(u:GetHoveredSite(pc), a.site, "wrong site") end
        else
            E.assertCityView()
            expect(u:GetHoveredDistrict(pc), a.district, "wrong district")
        end
    end

    local function preview(a)
        local pc = E.pc()
        local tool = activeTool(pc)
        if a.newMast then
            E.guardNewMast(a, pc, tool)
        elseif a.grid then
            E.assertCityView()
            assert(E.class(tool) == "PXPaintPowerNodeInputTool" and #tool.Actions == 0,
                   "unexpected power tool state")
            expect(tool.ParentNode, a.source, "wrong power source")
            expect(tool.LastHoveredActor, a.target, "wrong power target")
            expect(E.cdo("PXInteractionUtils"):GetHoveredDistrict(pc), a.grid, "wrong district")
        elseif a.trail then
            local status = E.get("trail_tool", {step="status"})
            assert(E.class(tool) == "PXPaintTrailInputTool" and status.active and a.tool
                and status.ref == a.tool and status.started == a.started and status.chunks == a.chunks
                and status.canBuild == a.canBuild and status.finished == false, "trail preview changed")
            local screen = E.project(a.point,pc)
            assert(screen.inFront and screen.x==a.screen.x and screen.y==a.screen.y, "trail projection changed")
            assert(a.screen and a.screen.inFront == true, "missing trail projection")
            checkBounds(a.screen)
            local pos = cursor()
            assert(math.abs(pos.x-a.screen.x) <= 2 and math.abs(pos.y-a.screen.y) <= 2,
                "trail cursor moved")
            if a.trailSite then
                expect(E.cdo("PXInteractionUtils"):GetHoveredSite(pc),a.trailSite,"trail site changed")
            end
        elseif a.buildTool then
            E.guardPaint(a)
        else
            E.assertCityView()
            assert(E.class(tool) == "PXAreaExpanderInputTool" and tool:GetLMBHoldDuration() == 0,
                "expected idle frostbreaking tool")
            expect(E.cdo("PXInteractionUtils"):GetHoveredCell(pc), a.hover, "wrong cell")
        end
    end

    local function guard(a)
        if a.focusCity then inCity(a.focusCity) end
        if a.cancelBuild then E.guardCancelBuild(a) end
        if a.action == "IA_Construct" then preview(a)
        elseif a.action == "IA_ActorSelection" then selection(a)
        elseif a.action == "IA_ExitDistrictPaint" then
            local tool = activeTool(E.pc())
            if E.class(tool) == "PXPaintPowerNodeInputTool" then
                if a.gridUndo then
                    assert(#tool.Actions == 1, "expected one pending action")
                    expect(tool.Actions[1].ParentNode, a.gridUndo.source, "wrong undo source")
                    expect(tool.Actions[1].childNode, a.gridUndo.target, "wrong undo target")
                else
                    assert(#tool.Actions == 0, "pending connection")
                    expect(tool.ParentNode, a.gridExit, "power source changed")
                end
            else
                assert(not a.gridUndo and not a.gridExit, "power tool closed")
            end
        end
    end

    local function send(b, x)
        local s = FindFirstOf("EnhancedInputLocalPlayerSubsystem")
        assert(E.valid(s), "player input subsystem unavailable")
        s:InjectInputVectorForAction(b.object, {X=x,Y=0,Z=0}, b.mods, b.triggers)
        b.info.sent = true
        return b.info
    end

    -- Keep only names and a signature. A panel change can remove a mapping
    -- entirely. Never send the release into a replacement mapping.
    local function release(old)
        local b = binding(old, old.signature)
        if not b then
            held = nil
            return {name=old.action, detached=true, sent=false}
        end
        local same = old.action ~= "IA_ActorSelection" or pcall(selection, old, true)
        local result = send(b, 0)
        held = nil
        if not same then result.hoverChanged = true end
        return result
    end

    local function matches(a, old)
        return old and a.token and a.token == old.token and a.action == old.action and a.key == old.key
    end

    local function playerKey(a)
        assert(allowed[a.action] and not (a.press and a.release), "invalid player action")
        if a.release then
            -- The game thread drains due releases before handling a queued request.
            if matches(a, autoReleased) then
                local up = autoReleased.up
                autoReleased = nil
                return up
            end
            if not held then return {sent=false, idle=true} end
            assert(matches(a, held), "release does not match held action")
            return release(held)
        end
        local b = binding(a)
        if not a.press then return b.info end
        assert(not a.continuation or held, "hold expired before next input")
        if held then
            assert(matches(a, held)
                and b.signature == held.signature and (b.info.required or
                a.action == "IA_CameraYaw" or a.action == "IA_CameraX" or a.action == "IA_CameraY"),
                "release the previous action first")
        end
        guard(a)
        local current = {action=a.action, key=a.key, token=a.token, signature=b.signature,
            district=a.district, site=a.site, territory=a.territory}
        E.after(450, function()
            if held == current then
                current.up = release(current)
                current.up.watchdog = true
                autoReleased = current
            end
        end)
        held, autoReleased = current, nil
        return send(b, 1)
    end
    E.write("player_key", playerKey)

    -- Release on the next game-thread pass, independent of the service or disk.
    -- The existing watchdog remains armed until the original mapping is released.
    function E.tapCell(a, receipt)
        a.action, a.press = "IA_Construct", true
        local down = playerKey(a)
        local current = held
        E.after(0, function()
            assert(current == held, "cell input changed before release")
            receipt.up = release(current)
        end)
        return down
    end
end
