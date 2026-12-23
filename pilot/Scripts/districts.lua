-- Player-city component reads, and guarded access to the active placement UI.
return function(E)
    local function path(o)
        if E.valid(o) then return E.path(o) end
    end

    local function id(o)
        if E.valid(o) then return (E.name(o):gsub("^DA_", "")) end
    end

    local function districtLabel(d)
        return assert(id(d.DistrictType), "district type missing") .. "#" .. d.DistrictId
    end

    local function depositInfo(dep)
        if not E.valid(dep) then return end
        local kind = E.try(function() return id(dep.Type) end)
        if not kind then kind = E.try(function() return id(dep.DepositType) end) end
        local value = E.try(function() return dep.Amount end)
        return {ref=E.path(dep),type=kind,amount=type(value)=="number" and value or nil}
    end

    local function inUse(d)
        local list = E.array()
        E.each(E.cdo("PXDepositUtils"):GetDepositsUsedByDistrict(d),function(dep)
            list[#list+1] = depositInfo(dep)
        end)
        return list
    end

    -- Efficiency and potential output can stay positive on an inactive district.
    local function reasons(actor)
        local list = E.array()
        E.each(E.cdo("PXActivityUtils"):GetDeactivationReasons(actor,false),function(reason)
            list[#list+1] = assert(id(reason), "unresolved deactivation reason")
        end)
        table.sort(list)
        return list
    end

    local function wear(actor, row, class)
        local w = actor:GetComponentByClass(class)
        if E.valid(w) then
            row.wear, row.wearIncreasing, row.broken = w.wear, w.bIsIncreasing, w.bIsBroken
            row.wearProgress = E.cdo("PXWearUtils"):GetWearProgress(actor)
        end
    end

    -- Only the two player-facing district effects, when their assets are loaded.
    local function districtStatus(name)
        return StaticFindObject("/Game/DLC/C1_Spectrum/Configs/Statuses/"..name.."."..name)
    end

    E.read("districts", function(a)
        local city, rows = E.city(a), E.array()
        local construction = E.cdo("PXConstructionUtils")
        local workforce = E.cdo("PXWorkforceUtils")
        local economy = E.cdo("PXEconomyUtils")
        local efficiency = E.cdo("PXEfficiencyUtils")
        local wearClass = StaticFindObject("/Script/Frostpunk2.PXWearComponent")
        local effects = {contaminated=districtStatus("DA_DLC1_DistrictContaminated_Status"),
                         doomsayers=districtStatus("DA_C1_DoomsayerGathering_Status")}
        local status = E.cdo("PXStatusUtils")
        E.each(city:GetDistricts(), function(d)
            if not E.valid(d) or (a.id and a.id ~= d.DistrictId) then return end
            local r = {id=d.DistrictId, label=districtLabel(d), ref=E.path(d),
                city=E.path(city), type=id(d.DistrictType), buildings=E.array(),
                underConstruction=construction:IsUnderConstruction(d)}
            local actor = d:GetOwner()
            if E.valid(actor) then
                r.actor = E.path(actor)
                r.workforce = workforce:GetActorTotalWorkforce(actor)
                r.efficiencyPct = economy:GetActorEconomicEfficiencyPercent(actor)
                r.efficiencyLevel = id(efficiency:GetCurrentEfficiencyLevel(actor))
                r.deactivationReasons, r.deactivationError = E.try(reasons,actor)
                if E.valid(wearClass) then
                    local _,err = E.try(wear,actor,r,wearClass)
                    r.wearError = err
                end
                for field,effect in pairs(effects) do
                    if E.valid(effect) then
                        r[field],r[field.."Error"] = E.try(function() return status:HasActiveStatus(actor,effect) end)
                    end
                end
            end
            r.limit = E.try(function() return d:GetBuildingLimit() end)
            r.deposits, r.depositIssue = E.try(inUse,d)
            E.each(d:GetBuildings(), function(b)
                if E.valid(b) then r.buildings[#r.buildings+1] = id(b.Type) end
            end)
            rows[#rows+1] = r
        end)
        table.sort(rows,function(x,y) return x.id < y.id end)
        return rows
    end)

    -- A button may count down or fill up. Keep only scalar observations from
    -- the last requested panel read and infer direction within the same use.
    local lastBars = {}
    local function abilityButtons()
        local ui, buttons = E.get("ui_observe"), {}
        for _,n in ipairs(ui.nodes) do
            if n.shown and n.abilityOwner and n.ability and n.path and not n.obscuredBy
                and not n.coveredPage then
                local key = n.abilityOwner .. ":" .. n.ability:gsub("^DA_", "")
                if buttons[key] == nil then buttons[key] = n else buttons[key] = false end
            end
        end
        return buttons,ui.partialTree
    end

    -- Same two checks used by the ability tooltip. An unreadable list is
    -- unknown, and an empty list alone does not establish eligibility.
    local function failedReasons(result)
        local reasons = E.array()
        E.each(result.FailedReasons, function(t)
            local text = type(t)=="string" and t or t:ToString()
            if text ~= "" and utf8.len(text) then reasons[#reasons+1] = text end
        end)
        return reasons
    end

    local function abilityTiming(row, now, button, bars)
        local start, value
        if button then
            row.buttonPath, row.buttonActive = button.path, button.activePX
            row.buttonEnabled, row.innerEnabled = button.enabled, button.innerEnabled
            row.buttonChecked = button.checkedPX
            row.requiresHold = button.requiresHold
        end
        if row.phaseName == "Cooldown" then
            start, value = row.finishedTicks, button and button.cooldown
        elseif row.phaseName == "Active" then
            start, value = row.activatedTicks, button and button.abilityDuration
        end
        if start and start > 0 and start <= now then row.phaseElapsedWeeks = (now-start)/1680 end
        if type(value) ~= "number" or value < 0 or value > 1 then return end
        row.barValue = value
        if not row.phaseElapsedWeeks then return end
        local old = lastBars[row.ref]
        local current = {phase=row.phaseName,start=start,ticks=now,value=value}
        bars[row.ref] = current
        if not old or old.phase ~= current.phase or old.start ~= start or now < old.ticks then return end
        if old.value == value then current.direction = old.direction
        elseif now > old.ticks then current.direction = value > old.value and 1 or -1 end
        if not current.direction then return end
        local progress = current.direction == 1 and value or 1-value
        row.phaseProgress = progress
        if progress > 0 and progress < 1 then
            row.estimatedWeeksLeft = row.phaseElapsedWeeks * (1-progress) / progress
        end
    end

    E.read("abilities", function(a)
        local city, pc, rows = E.city(a), E.pc(), E.array()
        local utils = E.cdo("PXAbilityUtils")
        local now = E.cdo("PXTimeUtils"):GetCurrentGameTime(pc).ScaledTicks
        local buttons, partial, bars = {}, nil, {}
        if a.buttons then buttons, partial = abilityButtons() end
        local function add(owner, entity)
            if not E.valid(entity) or (a.owner and a.owner ~= owner) then return end
            local actor = entity:GetOwner()
            if not E.valid(actor) then return end
            local list, actorRef = E.array(), E.path(actor)
            E.each(utils:GetActorVisibleAbilityComponents(pc,actor), function(c)
                if not E.valid(c) then return end
                local t = c:GetAbilityType()
                if not E.valid(t) then return end
                local phase = c.currentPhase
                local row = {id=id(t), ref=E.path(c),
                    phase=type(phase)=="number" and phase or nil,
                    phaseName=E.try(E.enumProp,c,"currentPhase"),
                    -- Absolute game ticks. During a later activation, the finish
                    -- time still describes the previous use, not the next one.
                    activatedTicks=E.try(function() return c.TimeActivated.ScaledTicks end),
                    finishedTicks=E.try(function() return c.TimeFinished.ScaledTicks end),
                    active=utils:IsActorAbilityActive(pc,actor,t),
                    everUsed=utils:WasAbilityEverUsedInActor(actor,t)}
                local button = buttons[actorRef .. ":" .. row.id]
                abilityTiming(row, now, button, bars)
                if button and not row.active then
                    row.unlockFailures = E.try(function()
                        return failedReasons(utils:HasActorUnlockedAbility(pc,actor,t))
                    end)
                    row.costFailures = E.try(function()
                        return failedReasons(utils:CanAffordActorAbility(actor,t))
                    end)
                end
                list[#list+1] = row
            end)
            if #list > 0 then
                rows[#rows+1] = {owner=owner,ref=actorRef,city=E.path(city),abilities=list,
                    gameTimeTicks=now,partialButtons=partial}
            end
        end
        add("City",city)
        add("Generator",city.Generator)
        E.each(city:GetDistricts(),function(d)
            if E.valid(d) then add(districtLabel(d),d) end
        end)
        if a.buttons then lastBars = bars end
        return rows
    end)

    local function tile(i,c)
        assert(E.valid(c), "invalid city cell " .. i)
        return {i=i,ref=E.path(c),district=path(c.DistrictOwner)}
    end

    E.read("cell_centres", function(a)
        local city = E.city(a)
        local cells, points, pc = E.cells(city), E.array(), E.pc()
        local function add(i)
            local c = assert(cells[i], "no city cell " .. i)
            local r = tile(i,c)
            if a.district and r.district ~= a.district then return end
            local pos = c.CenterPosition
            r.screen = E.project({X=pos.X,Y=pos.Y,Z=pos.Z},pc)
            points[#points+1] = r
        end
        if a.cells then
            for _,i in ipairs(a.cells) do add(i) end
        else
            for i in pairs(cells) do add(i) end
            table.sort(points,function(x,y) return x.i < y.i end)
        end
        return points
    end)

    E.read("cells", function(a)
        local city, expansion = E.city(a), E.cdo("PXAreaExpanderUtils")
        local resume=E.resume("cellScan")
        if resume then return resume(city) end
        local cells, rows, n = E.cells(city), E.array(), 0
        for _ in pairs(cells) do n = n + 1 end
        local function add(i)
            local c = assert(cells[i], "no city cell " .. i)
            assert(E.valid(c) and (c.Index or c.VoronoiCellIndex)==i,"cell map changed")
            local r = a.geometry and {i=i,district=path(c.DistrictOwner)} or tile(i,c)
            if a.district and r.district ~= a.district then return end
            r.nb = E.array()
            E.each(c.Neighbors, function(other)
                if not E.valid(other) then return end
                local ix = other.Index or other.VoronoiCellIndex
                if cells[ix] then r.nb[#r.nb+1] = ix end
            end)
            rows[#rows+1] = r
            if a.geometry then return end
            r.frozen, r.outside = c.OutOfBuildArea, c.Outside
            r.expanding = expansion:IsCellUnderExpansion(c)
            r.construction = path(c.Construction)
            r.x, r.y = c.CenterPosition.X, c.CenterPosition.Y
            r.preview = E.try(E.enumProp,c,"PreviewMode")
            r.selectable, r.blocked = c:HasSelectablePreviewMode(), c:IsBlockedByNation()
            -- Rim cells can host old waystations and resource deposits.
            if c:HasFilledDeposit() then
                r.deposits = E.array()
                E.each(c.Deposits, function(dep)
                    r.deposits[#r.deposits+1] = depositInfo(dep)
                end)
            end
        end
        local ref,indices,pos=E.path(city),a.cells or {},1
        if not a.cells then
            for i in pairs(cells) do
                if not a.limit or i<a.limit then indices[#indices+1]=i end
            end
            table.sort(indices)
        end
        local function scan(current)
            assert(E.valid(city) and E.path(current)==ref and E.valid(expansion),"city changed")
            while pos<=#indices do
                if E.budget() then E.defer("cellScan",scan) end
                add(indices[pos])
                pos=pos+1
            end
            return {city=ref,cells=rows,total=n}
        end
        return scan(city)
    end)

    local tap
    local function sameMarks(marked, refs, extra)
        if #marked ~= #refs + (extra and 1 or 0) then return false end
        local expected = {}
        for _,v in ipairs(refs) do expected[v] = true end
        if extra then expected[extra] = true end
        for _,v in ipairs(marked) do
            if not expected[v.ref] then return false end
            expected[v.ref] = nil
        end
        return true
    end

    -- Expansion can retain the last LMB duration after release. Require the
    -- matching up receipt and unchanged duration across two result samples.
    local function expansionIdle(r)
        local a = tap and tap.args
        if not a or a.buildTool ~= r.tool.ref or a.city ~= r.city or a.design ~= r.design
            or not r.parent or a.parent ~= r.parent or not sameMarks(r.marked,a.marked,a.hover) then
            return r.hold == 0
        end
        if not (tap.up and tap.up.sent) then return false end
        local previous = tap.duration
        tap.duration = r.hold
        return previous ~= nil and previous == r.hold
    end

    -- Both menus use the same paint tool. Their exit actions identify the
    -- active construction context even when the hub occupies several cells.
    local function hubContext()
        local hub, district = false, false
        for _,key in ipairs(E.get("live_keys")) do
            if key.action == "IA_ExitOneCellDistrictConstruction" then hub = true end
            if key.action == "IA_ExitDistrictConstruction" then district = true end
        end
        if hub ~= district then return hub end
    end

    local function placement()
        local pc = E.pc()
        local tool = E.cdo("PXInputToolUtils"):GetActiveInputTool(pc)
        if not E.valid(tool) then return {active=false} end
        local r, cls = {tool=E.ref(tool)}, E.class(tool)
        if cls == "PXAreaExpanderInputTool" then
            r.kind, r.design = "frost", id(tool:GetSelectedAreaExpander())
        elseif cls == "PXConstructBuildingInputTool" then
            r.kind, r.design = "building", id(tool:GetSelectedBuildingType())
        elseif cls == "PXPaintDistrictInputTool" or cls == "PXPaintCityCellsInputTool"
            or cls == "PXDistrictExpansionInputTool" or cls == "PXRebuildingInputTool"
            or cls == "PXDistrictRebuildingInputTool" then
            r.kind, r.design = "district", id(tool:GetCurrentDistrictType())
            r.parent = path(E.cdo("PXInputToolTypeUtils"):GetInputToolSelectedDistrictComponent(pc))
        else
            return r
        end
        r.city = E.path(E.city({}))
        r.hold = tool:GetLMBHoldDuration()
        r.inputIdle = r.hold == 0
        local hover = E.cdo("PXInteractionUtils")
        r.hover = path(hover:GetHoveredCell(pc))
        r.district = path(hover:GetHoveredDistrict(pc))
        r.marked = E.array()
        if r.kind == "building" then return r end
        E.each(tool:GetMarkedCityCells(),function(c)
            r.marked[#r.marked+1] = assert(E.ref(c), "lost marked cell")
        end)
        if cls == "PXDistrictExpansionInputTool" then r.inputIdle = expansionIdle(r) end
        local utils = E.cdo("PXInputToolTypeUtils")
        r.need = utils:GetActiveInputToolRequiredCityCells(pc)
        local fresh = cls == "PXPaintDistrictInputTool" or cls == "PXPaintCityCellsInputTool"
        r.single = fresh and r.need == 1
        r.oneClick = fresh and (r.single or hubContext())
        r.canFinish = utils:CanFinishInputToolConstruction(pc)
        local panel = tool.ConfirmationTrackerPanel
        if not E.valid(panel) then return r end
        r.panel = E.ref(panel)
        r.visible = panel:IsVisible()
        if not r.visible then return r end
        r.canConfirm = panel:CanFinishConstruction()
        local button = panel.ClickButton
        if not E.valid(button) then return r end
        r.button = E.ref(button)
        r.active = button:IsActive()
        r.enabled = button:GetIsEnabled() and panel:GetIsEnabled()
        r.shown = button:IsVisible()
        return r,button
    end
    E.read("player_build_state",function() return (placement()) end)

    local function samePreview(a)
        E.assertCityView()
        local r,button = placement()
        assert(r.kind and r.city == a.city and r.tool.ref == a.buildTool, "placement changed")
        assert((r.design or a.cancelBuild) and r.design == a.design and r.parent == a.parent and r.inputIdle,
            "design or expansion changed, or still held")
        assert(sameMarks(r.marked,a.marked),"marked cells changed")
        return r,button
    end

    function E.guardCancelBuild(a)
        assert(samePreview(a).kind == a.cancelBuild, "wrong placement to cancel")
    end

    -- Each request gets the normal pause, deadline and stop checks. Re-aim only
    -- before dispatch. Once pressed, only the result reader may advance the plan.
    E.write("paint_cell", function(a)
        local r = samePreview(a)
        assert(r.kind == "frost" or r.kind == "district", "not a cell preview")
        local cell = E.cdo("PXInteractionUtils"):GetHoveredCell(E.pc())
        local target = a.point and path(cell) == a.hover
        local s
        if target then
            local pos = cell.CenterPosition
            s = E.project({X=pos.X,Y=pos.Y,Z=pos.Z})
        else
            local row = E.get("cell_centres", {cells={a.index}})[1]
            assert(row.ref == a.hover, "cell map changed")
            s = row.screen
        end
        local v = E.get("viewport")
        assert(s.inFront and s.x >= .15*v.width and s.x < .85*v.width
            and s.y >= .15*v.height and s.y < .85*v.height,
            "cell "..a.index.." outside central viewport; pan first")
        local p = E.get("cursor")
        if not a.point or math.abs(p.x-s.x)>2 or math.abs(p.y-s.y)>2 then
            return {point=E.moveCursor(s)}
        end
        assert(v.width == a.point.width and v.height == a.point.height, "viewport changed")
        if not target then return {point=a.point} end
        assert(cell:HasSelectablePreviewMode(), "cell "..a.index.." is not selectable")
        -- guardPaint still needs the previous receipt while checking this press.
        local nextTap = {args=a}
        local down = E.tapCell(a,nextTap)
        tap = nextTap
        return {press=down}
    end)

    E.read("paint_result", function(a)
        assert(tap and tap.args.token == a.token, "cell press changed")
        return {release=tap.up, state=placement()}
    end)

    -- The confirmation tracker is outside the viewport tree. Its quoted costs
    -- are in the mouse tracker; a hover warning can refer to the next cell.
    local function checkCosts(a)
        local u = E.get("ui_observe")
        assert(#u.roots > 0 and #u.blockers == 0, "covered placement")
        local seen = 0
        for _,n in ipairs(u.nodes) do
            local root = u.nodes[n.window]
            if n.shown and n.text and n.text ~= "" and root and root.name == "Mouse Tracker Container Panel"
                and (n.name == "EntryText" or n.name == "CurrentCellCountText") then
                seen = seen + 1
                assert(a.quote[seen] == n.text, "placement quote changed")
            end
        end
        assert(seen == #a.quote, "placement quote missing")
        if a.cost then
            local account = E.get("cities")
            assert(account.selected == a.city, "city changed")
            local current
            for _,c in ipairs(account.cities) do if c.ref == a.city then current = c end end
            assert(current, "no player budget")
            for k,n in pairs(a.cost) do
                local amount = k == "workforce" and current.workforce.available or current.stock[k].stock
                assert(amount >= n, "not enough " .. k)
            end
        end
    end

    function E.guardPaint(a)
        local r = samePreview(a)
        if r.kind == "building" then
            assert(r.district and r.district == a.district, "wrong building district")
            assert(not r.hover or r.hover == a.hover, "building cell changed")
            checkCosts(a)
        else
            assert(a.hover and r.hover == a.hover, "wrong hovered city cell")
            for _,v in ipairs(r.marked) do assert(v.ref ~= a.hover, "already selected") end
            assert(r.oneClick == (a.submit == true), "unknown placement mode or incorrect submit flag")
            if r.oneClick then
                assert(r.need == a.need and #r.marked == 0, "one-click footprint changed")
                checkCosts(a)
            end
        end
    end

    E.write("confirm_build", function(a)
        local r,button = samePreview(a)
        assert(#r.marked > 0 and r.kind ~= "building", "nothing to confirm")
        assert(r.visible and r.canFinish and r.canConfirm and r.active and r.shown and r.enabled,
            "confirmation not available")
        assert(r.panel.ref == a.panel and r.button.class == "WBP_NoBackgroundIconButton_C"
            and r.button.ref == a.button, "confirmation widget changed")
        checkCosts(a)
        button:OnButtonClicked()
        return {clicked=true,panel=r.panel.ref,marked=r.marked}
    end)
end
