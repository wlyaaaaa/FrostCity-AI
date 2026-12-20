-- Read only. Keep live values and native arrays inside the current game-thread callback.
return function(E)
    local WEEK = 1680
    local function push(t, x) t[#t+1] = x end
    local function path(o) if E.valid(o) then return E.path(o) end end
    local function asset(o)
        if E.valid(o) then return (E.name(o):gsub("^DA_", "")) end
    end
    local function instances(class, fn)
        local list=E.worldInstances(class)
        for _,o in ipairs(list or {}) do
            if E.valid(o) and not E.name(o):match("^Default__") then fn(o) end
        end
    end
    local function enumName(o, field)
        local class, value = o:GetClass(), o[field]
        while E.valid(class) do
            local found
            class:ForEachProperty(function(prop)
                if prop:GetFName():ToString():lower() == field:lower() then
                    found = prop:GetEnum():GetNameByValue(value):ToString()
                end
            end)
            if found then return found end
            class = class:GetSuperStruct()
        end
        error("cannot resolve enum " .. field)
    end
    function E.enumProp(o, field)
        return (enumName(o,field):gsub("^.*::", ""))
    end

    local function pauseState(s)
        local reasons = E.array()
        E.each(s.PauseReasons, function(reason)
            push(reasons, reason:ToString())
        end)
        local paused = s.paused
        assert(type(paused)=="boolean", "unknown pause state")
        return {paused=paused, PauseReasons=reasons}
    end
    function E.clockOrNil()
        if E.frameClock then return E.frameClock end
        local clock
        instances("PXTimeSubsystem", function(t)
            if not t.GameplayBegan then return end
            assert(not clock, "clock transition")
            local ticks = t.currentGameTime.ScaledTicks
            local pause = pauseState(t.PauseState)
            assert(pause.paused or #pause.PauseReasons==0, "inconsistent pause state")
            clock = {
                gameplayBegan=true, gameTimeTicks=ticks, week=math.floor(ticks/WEEK),
                logicTicks=t.LogicTicksPassedCount, startDateDays=t.StartDate.Days,
                paused=pause.paused, pauseReasons=pause.PauseReasons,
                speed=enumName(t,"CurrentGameSpeedLevel"), speedIndex=t.CurrentGameSpeedLevel,
                speedLock=E.try(function() return pauseState(t.LockTimeSpeedState) end)
            }
        end)
        E.frameClock=clock
        return clock
    end
    local function time()
        return assert(E.clockOrNil(), "no running gameplay clock")
    end
    E.read("time", time)

    -- The current city selection persists while looking at the frostland.
    local function view()
        local result
        instances("WBP_BlurOnFrostland_C",function(w)
            if not E.path(w):find("/Engine/Transient",1,true) then return end
            local v = w:GetVisibility()
            local name
            if v==1 or v==2 then name="city"
            elseif v==0 or v==3 or v==4 then name="frostland" end
            if result and name~=result then result="unknown" else result=name end
        end)
        return result or "unknown"
    end
    function E.assertCityView()
        assert(view()=="city", "city view required")
        return true
    end
    -- In 1.7.0 the clock and controller can outlive the nation subsystem.
    -- GetPlayerNation checks for that missing subsystem. GetAllPlayerCities
    -- dereferences it before Lua can handle an error.
    function E.playerNation(pc)
        pc = pc or E.pc()
        assert(E.valid(pc:GetWorld()), "no player world")
        local player = E.cdo("PXNationUtils"):GetPlayerNation(pc)
        assert(E.valid(player), "no player nation")
        return player
    end
    local function activeCities()
        local pc = E.pc()
        local player = E.playerNation(pc)
        local nation, access = E.cdo("PXNationUtils"), E.cdo("PXCityUtils")
        local selected = path(E.cdo("PXSelectionUtils"):GetCurrentCity(pc))
        local main = path(nation:GetPlayerMainCity(pc))
        local list, seen = {}, {}
        local listed, valid, owned = 0, 0, 0
        E.each(nation:GetNationCities(player,false),function(c)
            listed = listed+1
            local ref = path(c)
            if not ref or seen[ref] then return end
            valid = valid+1
            if not nation:IsCityOwnedByPlayer(c) then return end
            owned = owned+1
            if access:IsCityAccessible(c) then
                local row = {ref=ref, id=c.CityOfTypeId:ToString(), cityType=asset(c.CityType),
                    index=#list+1, selected=ref==selected, main=ref==main,
                    player=true, accessible=true, inPlayerNationList=true}
                row.kind = row.main and "main" or "colony"
                push(list,{city=c, row=row})
                seen[ref] = true
            end
        end)
        if #list==0 then
            error(("no accessible player cities (main=%s, selected=%s, listed=%d, valid=%d, owned=%d)")
                :format(tostring(main~=nil),tostring(selected~=nil),listed,valid,owned))
        end
        return list
    end
    E.activeCities, E.cityView = activeCities, view
    function E.city(a)
        local key = a and a.city
        local match
        for _,entry in ipairs(activeCities()) do
            local r = entry.row
            if (key==nil and r.selected) or key==r.ref or key==r.id then
                assert(not match,"ambiguous city")
                match = entry.city
            end
        end
        return assert(match,"no accessible city matching selection, id or ref")
    end
    function E.cells(city)
        local cells = {}
        E.each(city:GetCityCells(),function(c)
            if E.valid(c) then
                local i = c.Index or c.VoronoiCellIndex
                assert(type(i)=="number" and not cells[i],"invalid or duplicate cell index")
                cells[i] = c
            end
        end)
        return cells
    end

    -- Do not carry a UObject map key outside its callback.
    local function values(map, visit)
        local out = {}
        map:ForEach(function(k,v)
            local obj = k:get()
            local key = asset(obj)
            if key then
                local n = v:get()
                assert(type(n)=="number","unexpected value for "..key)
                out[key] = n
                if visit then visit(key,obj) end
            end
        end)
        return out
    end
    local aliases = {Core_FoodResource="food", Core_GoodsResource="goods", Core_MaterialsResource="materials",
        Core_Heatnotes="heatstamps", Core_PrefabsResource="prefabs", CoresResource="cores",
        OilResource="oil", CoalResource="coal", S3_CopperResource="copper", S3_ChargeResource="charge",
        S3_CavediggerUnitsReource="diggers"}
    local function stock(c, r)
        local pile, u = c.stockpile, E.cdo("PXStockpileUtils")
        local limits, delta, period, withdrawals = values(pile.StockLimits), {}, {}, {}
        local counts = values(pile.Stock,function(key,res)
            delta[key] = u:GetCityStockpileChangeOfResource(c,res)
            withdrawals[key] = E.try(function() return u:GetCityStockpileDemandOfResource(c,res) end)
            -- PXGameTime contains a scalar tick count. A zero interval has no useful rate.
            local ticks = E.try(function() return u:GetStockpileUpdateInterval(res).ScaledTicks end)
            if ticks and ticks>0 then period[key]=ticks/240 end
        end)
        r.stock = {}
        for k,n in pairs(counts) do
            r.stock[aliases[k] or k] = {resourceId=k, stock=n, limit=limits[k], change=delta[k], periodDays=period[k]}
        end
        return {stock=counts,limits=limits,change=delta,periodDays=period,stockpileDemand=withdrawals}
    end
    local function economy(c, res)
        local h = c.EconomyHolder
        res.supply, res.demand = values(h.TargetSupply), values(h.TargetDemand)
        local eco = E.cdo("PXEconomyUtils")
        local allocations = E.cdo("PXResourceAllocationUtils")
        res.targetBalance, res.affects = {}, {}
        E.each(E.cdo("PXAvailabilityUtils"):GetAvailableResourcesInCity(c),function(resource)
            local id = asset(resource)
            if not id then return end
            -- Some resources can be generated and consumed, but never stockpiled.
            res.supply[id] = eco:GetSupplyOfResource(c,resource)
            res.demand[id] = eco:GetDemandOfResource(c,resource)
            res.targetBalance[id] = eco:GetTargetBalanceOfResource(c,resource)
            local need = allocations:GetNeedAffectedByResource(c,resource)
            res.affects[id] = asset(need)
        end)
    end
    local function numbers(c, r)
        local u = E.cdo("PXWorkforceUtils")
        r.workforce = {total=u:GetCityTotalWorkforce(c), available=u:GetCityAvailableWorkforce(c),
            working=u:GetCityWorkingWorkforce(c), required=u:GetCityRequiredWorkforce(c)}
        local comm = E.cdo("PXCommunityUtils")
        r.communitiesSize = comm:GetCityCommunitiesSize(c)
        r.population = comm:GetScaledCityPopulationSize(c)
        r.communities = E.array()
        local sizes = {}
        E.each(comm:GetCommunitiesSortedBySize(c),function(group)
            if E.valid(group) then
                local key = asset(group.Type)
                if key then
                    sizes[key] = group.Size
                    push(r.communities,{community=key,size=group.Size})
                end
            end
        end)
        return {population=r.population, communitySizes=sizes, totalWorkforce=r.workforce.total,
            availableWorkforce=r.workforce.available}
    end
    local function details(c, r)
        local u, ct = E.cdo("PXTradeUtils"), c.CityType
        r.tradingUnlocked = u:IsTradingUnlocked(c)
        r.hasTradeRoute = u:HasAnyTradeRoute(c)
        r.relocatingOut = E.cdo("PXUnitUtils"):IsAnyUnitRelocatingFromCity(E.pc(),c)
        if E.valid(ct) then
            r.cityTypeLimits = {startCommunitySize=ct.StartCommunitySize, minimalCommunitySize=ct.MinimalCommunitySize,
                minimalCommunitySizeAfterTransfer=ct.MinimalCommunitySizeAfterTransfer,
                canBeAbandonedByPlayer=ct.CanBeAbandonedByPlayer, transportLimit=ct.TransportLimit}
        end
    end
    local function stats(c, r)
        local sh = c.statisticHolder
        local now, target = values(sh.CurrentStatistics), values(sh.TargetStatistics)
        local key = E.try(function() return asset(E.cdo("PXCityUtils"):GetCityTensionStatistic(c)) end)
        local unrest = {}
        for _,k in ipairs({"Tension","ColonyUnrest"}) do
            if now[k] then unrest[k]={current=now[k],target=target[k]} end
        end
        r.unrest = {statistics=unrest,tensionStatistic=key,tension=now[key],tensionTarget=target[key]}
        return {current=now,target=target}
    end
    local function supportedNeeds(c, result)
        local u = E.cdo("PXNeedUtils")
        E.each(u:GetSupportedNeeds(c),function(need)
            local k = asset(need)
            if k then
                result[k] = {required=u:GetCityNeedRequired(c,need), fulfilled=u:GetCityNeedFulfilled(c,need),
                    balance=u:GetCityNeedBalance(c,need)}
            end
        end)
    end
    local function needs(c)
        local result = {}
        E.try(supportedNeeds,c,result)
        -- Keep actual holder entries even when a newly unlocked need is absent from the list.
        local nh = c.NeedHolder
        local req, got = values(nh.NeedsRequired), values(nh.NeedsFulfilled)
        for k,n in pairs(req) do
            if not result[k] then result[k]={required=n,fulfilled=got[k],balance=got[k] and got[k]-n} end
        end
        for k,n in pairs(got) do
            if not result[k] then result[k]={fulfilled=n} end
        end
        return {needs=result}
    end
    local function generator(c)
        local g = c.Generator
        if E.valid(g) then
            return {power=g:GetPowerProduction(), potentialPower=g:GetPotentialPowerProduction(),
                fuelProduction=g:GetFuelProduction(), mode=asset(g:GetCurrentMode())}
        end
    end

    local function shown(w)
        if not E.valid(w) then return false end
        local v = w:GetVisibility()
        return (v==0 or v==3 or v==4) and w:GetRenderOpacity()>0
    end
    local function caption(w)
        if not shown(w) then return end
        local t = w:GetText()
        if type(t)~="string" then t=t:ToString() end
        t = t:gsub("<.->",""):match("^%s*(.-)%s*$")
        if t~="" and utf8.len(t) then return t end
    end
    local function children(layout,fn)
        if not shown(layout) then return end
        local n = layout:GetChildrenCount()
        if n==0 and E.class(layout)=="PXDynamicLayout" then
            E.each(layout:GetChildWidgets(),function(w) if shown(w) then fn(w) end end)
        else
            for i=0,n-1 do
                local w = layout:GetChildAt(i)
                if shown(w) then fn(w) end
            end
        end
    end
    local function hud(class, fn)
        instances(class,function(w)
            if E.path(w):find("/Engine/Transient",1,true) and shown(w) and w:IsVisible() then fn(w) end
        end)
    end
    local function timer(text)
        if not text then return end
        local n = tonumber(text:match("(%d+%.?%d*)"))
        if not n then return end
        if text:find("周") or text:lower():find("week") then return n end
        if text:find("天") or text:find("日") or text:lower():find("day") then return n/7 end
    end
    local function objectives(entry, row)
        children(entry.QuestObjectivesFullLayout,function(w)
            local text = caption(w.QuestObjectiveFullText)
            if not text then return end
            local name, a, b = text:match("^(.-)%s*%(([%d,]+)/([%d,]+)%)%s*$")
            local o = {name=name or text}
            if a then
                o.progress = tonumber((a:gsub(",","")))
                o.max = tonumber((b:gsub(",","")))
            end
            push(row.objectives,o)
        end)
    end
    local function quests()
        local rows, found = E.array(), false
        -- Only inspect entries actually on the HUD. Active quest lists can contain invisible scripts.
        hud("WBP_QuestWidgetNew_C",function(panel)
            local list = panel.QuestWidgetsLayout
            if not shown(list) then return end
            found = true
            children(list,function(entry)
                local name = caption(entry.QuestTitleText)
                if not name then return end
                local row = {name=name, id=name, widget=E.class(entry), objectives=E.array()}
                row.timerText = caption(entry.QuestTimeLeftText)
                row.weeksLeft = timer(row.timerText)
                if row.weeksLeft then row.timeSource = "HUD" end
                local quest = E.try(function() return entry.Quest end)
                if E.valid(quest) then
                    row.class = E.class(quest)
                    if row.timerText and E.try(function() return not quest:HasEndlessDuration() end) then
                        local ticks = E.try(function()
                            return E.cdo("PXQuestUtils"):GetQuestTimeLeft(E.pc(),quest).ScaledTicks
                        end)
                        if ticks then row.weeksLeft=ticks/WEEK; row.timeSource="quest" end
                    end
                end
                row.objectivesVisible = shown(entry.QuestObjectivesFullLayout)
                objectives(entry,row)
                push(rows,row)
            end)
        end)
        assert(found,"quest panel unavailable")
        return rows
    end

    local function temperatures(list)
        local owners, temps = {}, {}
        for _,entry in ipairs(list) do
            local c, ref = entry.city, entry.row.ref
            local owner = path(c:GetOwner())
            if owner then owners[owner]=ref end
            local area = c:GetCityArea()
            if E.valid(area) then
                local actor = path(area:GetOwner())
                if actor then owners[actor]=ref end
            end
        end
        instances("PXTemperatureComponent",function(t)
            local ref = owners[path(t:GetOwner())]
            if ref then
                local level = t.CurrentTemperatureLevel
                if E.valid(level) then
                    temps[ref] = {temperatureC=level.Degrees, temperatureLevel=asset(level),
                        predictionWeeks=E.try(function() return t.PredictionInterval.ScaledTicks/WEEK end)}
                end
            end
        end)
        return temps
    end
    local function weather(c, row)
        local level = E.cdo("PXWeatherUtils"):GetCityWeatherLevel(E.pc(), c)
        if E.valid(level) then
            row.weatherLevel = asset(level)
            row.level = level.Level
            if type(row.level)=="number" then row.storm = row.level>0 end
        end
    end
    -- SetTimePosition moves canvas anchors, not pixel offsets.
    local function chartX(w)
        return E.try(function() return w.Slot.LayoutData.Anchors.Minimum.X end)
            or E.try(function() return w.Slot:GetAnchors().Minimum.X end)
    end
    local function forecast(clock)
        local marks, found = E.array(), false
        -- Estimate dates from the visible chart ticks, never from the hidden weather schedule.
        hud("WBP_WeatherWidget_C",function(panel)
            if not shown(panel.TimeLabelsCanvasContainer) then return end
            found=true
            local now = clock.gameTimeTicks/WEEK
            local labels = {}
            children(panel.TimeLabelsCanvasContainer,function(w)
                local label = caption(w.ValueText) or ""
                local n = tonumber((label:gsub("%D","")))
                local x = chartX(w)
                if n and x and x>=0 and x<=1 then push(labels,{week=n,x=x}) end
            end)
            table.sort(labels,function(a,b) return a.x < b.x end)
            local lo, hi = labels[1], labels[#labels]
            local slope
            if lo and hi and hi.x>lo.x and hi.week>lo.week then
                slope=(hi.week-lo.week)/(hi.x-lo.x)
                for _,l in ipairs(labels) do
                    if math.abs(l.week-lo.week-(l.x-lo.x)*slope)>.25 then slope=nil; break end
                end
            end
            local origin = slope and (lo.week-lo.x*slope)
            if not slope then
                -- Labels can be obscured by the icons. Use the ruler's own scale.
                origin = E.try(function() return panel.CurrentGameTime.ScaledTicks/WEEK end)
                slope = E.try(function() return panel.TimePerMarkingSet.ScaledTicks*panel.MarkingSetsCount/WEEK end)
            end
            local limit = E.try(function() return panel.LastVisibleTime.ScaledTicks/WEEK end)
            if not limit or limit<=now then limit=origin and slope and origin+slope end
            local function date(r,x)
                if x and (x<0 or x>1) then return false end
                if x and slope and slope>0 and origin then
                    local week=origin+x*slope
                    if week<now-.05 or (limit and week>limit+.05) then return false end
                    r.week=math.floor(week*10+.5)/10
                    r.weeksLeft=math.max(0,math.floor((week-now)*10+.5)/10)
                    r.estimated=true
                else
                    r.timeUnknown=true
                end
                return true
            end
            children(panel.TemperatureChangesCanvasContainer,function(w)
                local r={kind="change"}
                if not shown(w.WeatherIconWidget) or not date(r,chartX(w)) then return end
                -- TemperatureChangeInfo is an event argument. Only the images persist.
                for _,field in ipairs({"IconImage","DarkIconImage"}) do
                    local icon=E.try(function() return asset(w[field].Brush.ResourceObject) end)
                    local step=icon and tonumber(icon:match("Weather([%+%-]%d+)"))
                    if step then
                        r.icon, r.levelChange, r.changeC = icon, step, step*10
                        r.atLeast=math.abs(step)==2
                        break
                    end
                end
                if not r.levelChange then r.changeUnknown=true end
                push(marks,r)
            end)
            children(panel.WhiteoutsCanvasContainer,function(w)
                local r={kind="whiteout"}
                local start=E.try(function() return w.StartGameTime.ScaledTicks end)
                local finish=E.try(function() return w.EndGameTime.ScaledTicks end)
                if finish and finish>0 and finish<=clock.gameTimeTicks then return end
                if start and start>0 and limit then
                    if start/WEEK>limit then return end
                    r.timestamp, r.week, r.estimated = start, start/WEEK, false
                    r.weeksLeft=math.max(0,r.week-now)
                elseif start==0 then
                    r.timeUnknown=true -- The bar starts at the chart edge.
                elseif not date(r,chartX(w)) then return end
                if finish and finish>0 and limit and finish/WEEK<=limit then r.endWeek=finish/WEEK end
                local temperature=E.try(function() return w["Temperature Level"] end)
                if E.valid(temperature) then r.temperatureC=temperature.Degrees end
                r.description=E.try(function()
                    local info=w.WeatherSpawnInfo
                    if not E.valid(info) then return end
                    local level=info.Layer.Level
                    if not E.valid(level) then return end
                    local t=level.Description
                    return type(t)=="string" and t or t:ToString()
                end)
                push(marks,r)
            end)
        end)
        assert(found,"weather chart unavailable")
        return marks
    end

    local function levelOf(ref)
        if ref then return ref:match("^(.-):PersistentLevel%.") end
    end
    local function construction(list)
        local refs, levels, rows = {}, {}, E.array()
        for _,e in ipairs(list) do
            local ref = e.row.ref
            refs[ref]=true
            local level = levelOf(ref)
            if level then
                if levels[level] then levels[level]="ambiguous" else levels[level]=ref end
            end
        end
        instances("PXConstructionComponent",function(component)
            if component:IsFinished() then return end
            local owner = component:GetOwner()
            if not E.valid(owner) then return end
            local parent = component.ParentComponent
            local kind = E.valid(parent) and E.class(parent)
            local city, target, district
            if kind=="PXDistrictComponent" then
                city = path(parent:GetCity())
                target = asset(parent.DistrictType)
                district = path(parent)
            elseif kind=="PXBuildingComponent" then
                city = E.try(function() return path(parent:GetCityArea():GetMainCity()) end)
                target = asset(parent.Type)
                district = E.try(function() return path(parent.OwningDistrict) end)
            elseif kind=="PXCityComponent" then
                city = path(parent)
            elseif E.valid(parent) then
                city = E.try(function() return path(parent.City) end)
            end
            if not city and E.class(owner)=="BP_AreaExpander_C" then
                city = levels[levelOf(E.path(owner))]
            end
            if not refs[city] then return end
            local state = E.enumProp(component,"State")
            if state=="Finished" then return end
            local progress = component:GetProgress()
            local left = E.try(function() return component:GetTimeLeft().ScaledTicks end)
            push(rows,{ref=E.path(component), city=city, state=state, target=target or E.class(owner),
                parent=path(parent), district=district, progress=progress, paused=component:IsPaused(),
                weeksLeft=left and left/WEEK})
        end)
        return rows
    end
    E.read("construction",function() return construction(activeCities()) end)

    local function currentTemperature()
        local value
        hud("WBP_TopBarTemperatureForColdStatisticBall_C",function(w)
            local s = caption(w.CurrentTemperatureText) or ""
            local t = tonumber(s:match("([%+%-]?%d+)%s*°%s*C"))
            if t then
                assert(not value or value==t,"multiple temperature displays")
                value=t
            end
        end)
        return value
    end
    local function cityName()
        local name
        hud("WBP_CityName_C",function(w)
            local s=caption(w.CurrentCityName_Text)
            assert(not name or s==name,"multiple city labels")
            name=s
        end)
        return name
    end
    -- Follow the panel that owns the live widget. FindAllOf on a leaf alone
    -- also finds elements pooled by a previous HUD or detached notification.
    local function branch(w)
        if not E.valid(w) then return nil end
        local seen = {}
        while E.valid(w) do
            if not shown(w) then return false end
            if E.class(w)=="WBP_KBM_GameplayScreen_C" then return w:IsInViewport() end
            local id=E.path(w)
            if seen[id] then return nil end
            seen[id]=true
            local parent=w:GetParent()
            if not E.valid(parent) then
                local tree=w:GetOuter()
                if not E.valid(tree) or E.class(tree)~="WidgetTree" then
                    return w:IsVisible()
                end
                parent=tree:GetOuter()
            end
            w=parent
        end
        return nil
    end
    local function integer(s)
        if not s then return end
        local digits=s:gsub("[,%s]",""):gsub(" ",""):gsub(" ","")
        if digits:match("^[+-]?%d+$") then return tonumber(digits) end
    end
    local function label(w)
        if branch(w) then return caption(w) end
    end
    local covers={"PXPanel","PXCommunicationChannelWidget","WBP_FadeWidget_C",
        "WBP_GameplayLoadingScreen_C","WBP_InitializationLoadingScreen_C","WBP_IdeaTreeHub_C"}
    E.warm.mortality=covers
    local function coveringPanel()
        -- Reuse the action layer priorities. Read only panels here; a complete
        -- widget walk on every clock sample would hold the game thread.
        local highest, cover = 0
        for _,base in ipairs(covers) do
            for _,w in ipairs(E.widgets(base)) do
                if E.valid(w) then
                    local class=E.class(w)
                    local level=E.surfaceLayer(class)
                    if level>highest and E.path(w):find("/Engine/Transient",1,true) and branch(w) then
                        highest,cover=level,class
                    end
                end
            end
        end
        return cover
    end
    local function visibleCounter(out)
        local found, hidden
        instances("WBP_RightCenterHUD_C",function(h)
            if not E.path(h):find("/Engine/Transient",1,true) then return end
            local box=h.UnnaturalDeathCounterWrapper
            local visible=branch(box)
            if visible==false then hidden=true; return end
            if not visible then return end
            local weak=box.UnnaturalDeathCounterWidget_WeakPanel
            if not branch(weak) then hidden=true; return end
            local w=weak:GetContentUserWidget()
            if not E.valid(w) or E.class(w)~="WBP_UnnaturalDeathCounterWidget_C" then return end
            if not branch(w) then hidden=true; return end
            assert(not found,"ambiguous mortality HUD")
            found=w
        end)
        if not found then
            if hidden then out.counterState="hidden"; out.counterVisible=false end
            return
        end
        out.counterRef=E.path(found)
        out.counterArea="global"
        local cover=coveringPanel()
        if cover then
            out.counterVisible=false
            out.counterState="obscured"
            out.counterBlockedBy=cover
            if E.valid(found.DeathMeterScript) then return found.DeathMeterScript end
            return
        end
        out.counterVisible=true
        -- The field named DistrictName is the *status label*, never a city identifier.
        local text={number=label(found.DeathNotificationNumberText),
            label=label(found.DeathNotificationDistrictNameText),
            description=label(found.DeathNotificationDescriptionText)}
        out.counterText=text
        local count=integer(text.number)
        if count and count>=0 then
            out.counterState="number"
            out.displayedUnnaturalDeaths=count
            out.unnaturalDeaths=count
        elseif not text.number and (text.label=="死亡率稳定" or
                (text.label or ""):lower()=="mortality is stable") then
            out.counterState="stable"
        end
        -- A transition may interpolate the number. Only the displayed value scores.
        local target=found.TargetDeathCount
        if type(target)=="number" then
            out.targetUnnaturalDeaths=target
            if count then out.animating=target~=count end
        end
        if E.valid(found.DeathMeterScript) then return found.DeathMeterScript end
    end
    local function capture(out,key,fn,...)
        local value, err=E.try(fn,...)
        if err then push(out.issues,key..": "..err) end
        return value
    end
    local function meterValue(out,meter)
        -- When the HUD is hidden, report only the aggregate that its own
        -- Sum Deaths from High Death Start displays. No per-event export.
        if not meter then
            instances("BP_S2F_DeathMeter_Script_C",function(s)
                assert(not meter,"multiple mortality scripts")
                meter=s
            end)
        end
        assert(E.valid(meter),"mortality source unavailable")
        out.meterRef=E.path(meter)
        out.counterArea="global"
        local start=meter["Time Entered High Death State"].ScaledTicks
        assert(type(start)=="number" and start>=0 and start<=out.gameTimeTicks,"invalid counter epoch")
        out.counterScope="highDeathPeriod"
        out.counterStartTicks=start
        local total,seen=0,0
        local entries=meter["Death Event Log"]
        E.each(entries,function(entry)
            seen=seen+1
            local t=entry.TimeStamp_2_03AE60F64672C977690AF99107B828B8.ScaledTicks
            assert(type(t)=="number" and t<=out.gameTimeTicks,"counter time mismatch")
            if t>=start then
                local n=entry.Count_5_EAEA4C6E44AA5BE584B204805D4B9375
                assert(type(n)=="number" and n>=0,"counter entry unreadable")
                total=total+n
            end
        end)
        assert(seen==#entries,"incomplete counter source")
        out.meterCount=total
        -- Only the visible counter has a publicly inspectable cause tooltip.
        if out.counterState=="number" then
            local causes=values(meter["Special Cause Deaths"])
            if next(causes) then out.byCause=causes end
        end
    end
    local function mortality(clock)
        local out={gameTimeTicks=clock.gameTimeTicks,totalDeathsKnown=false,issues=E.array(),
            counterState="unknown",counterScope="unknown",counterArea="unknown"}
        local meter=capture(out,"mortality HUD",visibleCounter,out)
        capture(out,"mortality source",meterValue,out,meter)
        return out
    end
    E.read("mortality",function() return mortality(time()) end)

    local function observed(out,w,kind,n,text)
        local row={ref=E.path(w),source=E.class(w),kind=kind,text=text}
        if n then row.count=math.abs(n) end
        push(out.observations,row)
        return row
    end
    local function geography(panel,approved)
        local where={tracker=E.path(panel)}
        local tc=E.try(function() return panel:GetTrackerComponent() end)
        local d=E.try(function() return panel.TargetDistrict end)
        if not E.valid(d) and E.valid(tc) then
            d=E.try(function()
                local owner=tc:GetOwner()
                if E.valid(owner) then return E.cdo("PXDistrictUtils"):GetDistrictFromActor(owner) end
            end)
        end
        local city
        if E.valid(d) then
            city=E.try(function() return path(d:GetCity()) end)
            if approved[city] then
                where.district=E.path(d)
                where.districtId=d.DistrictId
                where.districtType=asset(d.DistrictType)
            end
        end
        if not city and E.valid(tc) then
            city=E.try(function() return path(E.cdo("PXCityUtils"):GetTrackerComponentCity(tc)) end)
        end
        if approved[city] then where.city=city end
        local cell=E.try(function() return panel.AttachedCityCellComponent end)
        if E.valid(cell) then where.cell=cell.Index end
        return where
    end
    local function tracker(out,panel,approved)
        if not branch(panel) then return end
        local where=geography(panel,approved)
        local function record(w,kind,number,reason)
            local text=label(number)
            local detail=label(reason)
            if not text and not detail then return end
            local row=observed(out,w,kind,integer(text),text)
            row.cause=detail
            for k,v in pairs(where) do row[k]=v end
        end
        local dead=panel.SpawnedDeathTracker
        if branch(dead) then record(dead,"death",dead.DeathCountNumberText,dead.DeathTrackerLabelText) end
        local ill=panel.SpawnedSickInjuredTracker
        if branch(ill) then
            local sick,injured=branch(ill.SickScaleBox),branch(ill.InjuredScaleBox)
            local kind="sickOrInjured"
            if sick and injured==false then kind="sick"
            elseif injured and sick==false then kind="injured" end
            record(ill,kind,ill.InjuredSickNumberText,ill.SickAndInjuredTrackerLabelText)
        end
        local healed=panel.SpawnedPositivePopulationEffectTracker
        if branch(healed) then record(healed,"healing",healed.PositiveNumberText,healed.PositiveTrackerLabelText) end
    end
    local function absenceTypes()
        local result={}
        local clinical={Sickliness_Absence=true,Injured_Absence=true,DLC1_Contaminated_AbsenceType=true}
        instances("PXAbsenceType",function(v)
            local key=asset(v)
            if clinical[key] then result[key]=v end
        end)
        return result
    end
    local function cityHealth(out,c,r,types)
        local a=E.cdo("PXAbsenceUtils")
        local row={ref=r.ref,id=r.id,absences={}}
        push(out.cities,row)
        row.population=r.population or E.cdo("PXCommunityUtils"):GetScaledCityPopulationSize(c)
        row.absent=a:GetTotalCurrentPopulationAbsenceInCity(c)
        row.absentWorkforce=a:GetTotalCurrentWorkforceAbsenceInCity(c)
        for key,t in pairs(types) do
            row.absences[key]={population=a:GetCurrentPopulationAbsenceInCity(c,t),
                workforce=a:GetCurrentWorkforceAbsenceInCity(c,t)}
        end
    end
    local function casualties(clock,list)
        local out=mortality(clock)
        out.observations,out.cities=E.array(),E.array()
        local approved={}
        local types=capture(out,"absence types",absenceTypes) or {}
        for _,k in ipairs({"Sickliness_Absence","Injured_Absence"}) do
            if not types[k] then push(out.issues,k.." unavailable") end
        end
        for _,e in ipairs(list) do
            approved[e.row.ref]=true
            capture(out,e.row.id.."/absence",cityHealth,out,e.city,e.row,types)
        end
        for _,kind in ipairs({"WBP_DeathSickInjuredDistrictTracker_C","WBP_DeathSickInjuredUniversalTracker_C"}) do
            capture(out,kind,instances,kind,function(panel) tracker(out,panel,approved) end)
        end
        capture(out,"death notification",hud,"WBP_PopulationDeathNotification_C",function(w)
            if not branch(w) then return end
            local text=label(w.PopulationNotificationTitleText)
            if text then
                local row=observed(out,w,"death",integer(text),text)
                row.districtName=label(w.PopulationNotificationDistrictName)
            end
        end)
        capture(out,"cause tooltip",hud,"WBP_DeathWidgetTooltip_C",function(w)
            if not branch(w) then return end
            local seen={}
            local function factor(item)
                if not branch(item) or seen[E.path(item)] then return end
                seen[E.path(item)]=true
                local value=label(item.QuantityText)
                local name=label(item.NameText)
                if name or value then
                    local row=observed(out,item,"deathBreakdown",integer(value),value)
                    row.cause=name
                end
            end
            children(w.TotalDeathsByCauseLayout,factor)
            factor(w.OtherDeaths)
        end)
        capture(out,"plague HUD",hud,"WBP_DLC1_PlagueTracker_SpecialQuestEntry_C",function(w)
            if not branch(w) then return end
            local text=label(w.ContaminatedText)
            if text then
                out.plague={contaminatedText=text,otherText=label(w.NonContaminatedText),
                    timeLeft=label(w.OutburstTimeLeftText),header=label(w.OutburstHeaderText)}
            end
        end)
        return out
    end
    E.read("casualties",function() return casualties(time(),activeCities()) end)
    local function resourceSheet()
        local rows=E.array()
        hud("WBP_ResourceTooltip_C",function(w)
            if not branch(w) then return end
            local row={ref=E.path(w),icon=asset(w.ResourceIconSprite),description=label(w.ResourceDescriptionText),
                categories={}}
            local depot=w.ResourceDepotWidget
            if branch(depot) then
                row.depot={name=label(depot.StockpileNameText),value=label(depot.DepotValueText),
                    change=label(depot.ChangeValue_Text),unit=label(depot.ChangeValueTitle_Text),
                    timeLeft=label(depot.TimeLeftText)}
            end
            for _,k in ipairs({"Income","CityDemand","OverallDemand","FulfillNeeds","MissingNeeds",
                    "Abundance","Avaliable"}) do
                local group=w[k.."Category"]
                if branch(group) then
                    row.categories[k]={label=label(group.CategoryNameText),value=label(group.CategoryValueText),
                        sources=label(group.CategoryFactorsListText),detail=label(group.FactorsDescriptionText)}
                end
            end
            push(rows,row)
        end)
        return rows
    end
    E.read("resource_sheet",resourceSheet)

    -- Read fields already populated by the HUD. Do not call tooltip builders:
    -- marshalling their nested FText return values is unsafe on this bridge.
    local function rich(t)
        if not t then return end
        local s=type(t)=="string" and t or t:ToString()
        if s~="" and utf8.len(s) then return s end
    end
    local function styled(w)
        if branch(w) then return rich(w:GetText()) end
    end
    local function uiFactors(factors)
        local rows=E.array()
        E.each(factors,function(f)
            -- The UI uses Value to select a chevron. It need not print a number.
            push(rows,{name=rich(f.Source.IngameName),uiValue=f.Value})
        end)
        return rows
    end
    local function statisticData(data,source,city,live)
        local id=asset(data.Statistic)
        if not id then return end
        local row={source=source,city=city,statistic=id,uiCurrent=data.StatisticValue,
            uiTarget=data.StatisticTargetValue,name=rich(data.StatisticNameText),
            tier=rich(data.StatisticTraitNameText),trend=rich(data.StatisticDynamicStatusText),
            groups=E.array(),needs=uiFactors(data.FactorsNeedsUIData),districtHeat=E.array()}
        -- Initial widget data may predate the last change. Even matching totals
        -- cannot prove that no two contributing effects have offset each other.
        if live and live.current[id] and live.target[id] then
            row.valuesMatch=live.target[id]==row.uiTarget and math.abs(live.current[id]-row.uiCurrent)<0.001
        end
        E.each(data.FactorUIGroups,function(g)
            push(row.groups,{name=rich(g.IngameName),factors=uiFactors(g.factors)})
        end)
        E.each(data.DistrictHeatLevelFactorTexts,function(t) push(row.districtHeat,rich(t)) end)
        return row
    end
    local function socialSheet(w)
        local header=w.StaticPositionTooltipContainer.TooltipContainer
        local row={header=label(header.TooltipHeaderText),tier=label(header.ThirdTooltipHeaderText),
            subtitle=label(header.SecondTooltipHeaderText),description=styled(w.DescriptionText),
            extra=styled(w.FactorGroupText),groups=E.array()}
        children(w.FactorGroupsLines_Layout,function(group)
            local g={name=label(group.FactorGroupName),factors=E.array(),
                text=styled(group.FactorGroupText_BoldText) or styled(group.FactorGroupText_RegularText)}
            children(group.FactorEntryLayout,function(entry)
                local icon=entry.FactorIconWidget
                push(g.factors,{name=styled(entry.NameText),quantity=label(entry.QuantityText),
                    amount=label(entry.ExtraNumberText),icon=branch(icon) and asset(icon.CurrentSprite) or nil})
            end)
            push(row.groups,g)
        end)
        return row
    end
    local function visibleImprints(c)
        local u,rows=E.cdo("PXCommunityUtils"),E.array()
        E.each(u:GetCommunitiesSortedBySize(c),function(cm)
            if not E.valid(cm) or cm.Size<=0 or u:ShouldHideCommunityRelationsWidgets(cm) then return end
            -- Same filtered array of PXImprint objects used by the community panel.
            local items,visible=E.array(),{}
            cm:GetVisibleImprints(visible)
            E.each(visible.Result or visible,function(item)
                if E.valid(item) then
                    push(items,{id=asset(item),name=rich(item.IngameName),description=rich(item.Description)})
                end
            end)
            if #items>0 then push(rows,{community=asset(cm.Type),items=items}) end
        end)
        return rows
    end
    local function panelDetails(w)
        local cm=w.CurrentCommunity
        if not E.valid(cm) then return end
        local row={ref=E.path(w),community=asset(cm.Type),city=path(cm.parentCity),
            name=label(w.FractionNameText),standing=label(w.FractionRelationshipText),
            fervor=label(w.FervourText),imprints=E.array()}
        -- The two controls have different tooltip bindings on CommunityPanelNew.
        for _,field in ipairs({"FractionRelationshipText","StandingBoxLayout"}) do
            local control=w[field]
            if branch(control) and control:IsHovered() then row.hovered=field end
        end
        children(w.ImprintsLayout,function(entry)
            if E.class(entry)~="WBP_ImprintTextBlock_C" then return end
            local name=label(entry.ImprintLabel_Text)
            if name then
                push(row.imprints,{name=name,id=asset(entry.Imprint),description=rich(entry.ToolTipText)})
            end
        end)
        return row
    end
    local function tooltipDetails(w)
        local class=E.class(w)
        local header,body
        if class=="WBP_BaseTooltipWithTutorial_C" or class=="WBP_CommunityRelationsTooltip_C" then
            header,body=w.WBP_TooltipContainer,w.TooltipInfoText
        elseif class=="WBP_DefaultTooltip_C" then
            header,body=w.TooltipContainer,w.TextWidgetText
        else
            header=w.StaticPositionTooltipContainer.TooltipContainer
            if class=="WBP_StrengthTooltip_C" then body=w.FactorGroupText else body=w.TooltipInfoText end
        end
        local row={ref=E.path(w),text=styled(body),source="widget"}
        if E.valid(header) then
            row.header=styled(header.TooltipHeaderText)
            row.second=styled(header.SecondTooltipHeaderText)
            row.third=styled(header.ThirdTooltipHeaderText)
        end
        if class=="WBP_CommunityRelationsTooltip_C" and E.valid(w.Community) then
            row.community=asset(w.Community.Type)
            row.city=path(w.Community.parentCity)
            row.source="communityProperty"
        end
        if row.text or row.header or row.second or row.third then return row end
    end
    local tooltips={"WBP_BaseTooltipWithTutorial_C","WBP_CommunityRelationsTooltip_C",
        "WBP_DefaultTooltip_C","WBP_BaseStaticTooltip_C","WBP_BaseStaticTooltipWithTutorial_C",
        "WBP_BaseStaticTooltipWithPromptAndTutorial_C","WBP_BaseStaticTooltip_QuestPromise_C",
        "WBP_StrengthTooltip_C"}
    E.warm.world={"WBP_BlurOnFrostland_C","WBP_RightCenterHUD_C","WBP_QuestWidgetNew_C",
        "WBP_WeatherWidget_C","WBP_CityName_C","WBP_DeathSickInjuredDistrictTracker_C",
        "WBP_DeathSickInjuredUniversalTracker_C","WBP_PopulationDeathNotification_C",
        "WBP_DeathWidgetTooltip_C","WBP_DLC1_PlagueTracker_SpecialQuestEntry_C","WBP_ResourceTooltip_C",
        "WBP_StatisticBlackHoleElementWithStreaks_C","WBP_StatisticBlackHoleElementforColonies_C",
        "WBP_StatusesTooltip_C","WBP_TensionAndTrustTooltip_C","WBP_ColonyTensionTooltip_C",
        "WBP_CommunityPanelNew_C"}
    for _,list in ipairs({covers,tooltips}) do
        for _,name in ipairs(list) do push(E.warm.world,name) end
    end
    local function indicatorSheets(c,live)
        local selected=path(c)
        local out={issues=E.array(),city=selected,statistics=E.array(),social=E.array(),relations=E.array(),
            tooltip=E.array(),panels=E.array()}
        local function collect(class,rows,fn)
            capture(out,class,hud,class,function(w)
                if E.class(w)~=class or not branch(w) then return end
                local value=capture(out,class,fn,w)
                if value then value.widget=class; push(rows,value) end
            end)
        end
        local function ball(w)
            local city=path(w:GetCurrentStatisticCity())
            if selected and city==selected then return statisticData(w.CurrentUIData,"hudCache",city,live) end
        end
        collect("WBP_StatisticBlackHoleElementWithStreaks_C",out.statistics,ball)
        collect("WBP_StatisticBlackHoleElementforColonies_C",out.statistics,ball)
        collect("WBP_StatusesTooltip_C",out.statistics,function(w)
            return statisticData(w.CurrentStatisticUIData,"tooltip",selected,live)
        end)
        collect("WBP_TensionAndTrustTooltip_C",out.social,socialSheet)
        collect("WBP_ColonyTensionTooltip_C",out.social,socialSheet)
        collect("WBP_CommunityPanelNew_C",out.panels,panelDetails)
        for _,class in ipairs(tooltips) do
            collect(class,out.tooltip,tooltipDetails)
        end
        -- Shared tutorial tooltips have no community field. Do not infer a
        -- subject from a translated heading, the last open panel or its text.
        for _,tip in ipairs(out.tooltip) do
            local panel=out.panels[1]
            if #out.tooltip==1 and #out.panels==1 and panel.community and panel.hovered and
                ((tip.widget=="WBP_BaseTooltipWithTutorial_C" and panel.hovered=="FractionRelationshipText")
                or (tip.widget=="WBP_StrengthTooltip_C" and panel.hovered=="StandingBoxLayout")) then
                tip.source,tip.control,tip.owner="hoveredControl",panel.hovered,panel.ref
                tip.community,tip.city=panel.community,panel.city
            end
            if tip.widget=="WBP_CommunityRelationsTooltip_C" or tip.control=="FractionRelationshipText" then
                push(out.relations,tip)
            end
        end
        if selected then out.imprints=capture(out,"community panel",visibleImprints,c) end
        return out
    end
    E.read("indicator_sheets",function()
        local c=E.city()
        return indicatorSheets(c,stats(c,{}))
    end)
    local function growth(c)
        return {active=c:HasNaturalGrowth(),level=c:GetNaturalGrowthLevel(),progress=c:GetNaturalGrowthProgress()}
    end
    local function housing(c)
        local owner=c:GetOwner()
        if E.valid(owner) then
            local n=E.try(function() return E.cdo("PXPeopleAllocationUtils"):GetHomelessCount(owner) end)
            if type(n)=="number" then return n end
        end
        return c.peopleAllocationHolderComponent.HomelessCount
    end
    local function sample(full)
        local issues, list = E.array(), activeCities()
        local function part(name,fn,...)
            local value, err = E.try(fn,...)
            if err then push(issues,name..": "..err) end
            return value
        end
        local function append(rows, row, value)
            if value then
                value.ref, value.cityType = row.ref, row.cityType
                push(rows,value)
            end
        end
        local cities = {cities=E.array(), playerCitiesFromNation=E.array(), view=part("view",view)}
        local out, temp, health, selectedCity, selectedStats
        if full then
            out = {issues=issues,time=time(),cities=cities,resources=E.array(),statistics=E.array(),
                population=E.array(),needs=E.array(),weather={cities=E.array()}}
            temp = part("temperature",temperatures,list) or {}
            out.casualties=part("casualties",casualties,out.time,list)
            health={}
            if out.casualties then
                out.unnaturalDeaths=out.casualties.displayedUnnaturalDeaths
                for _,row in ipairs(out.casualties.cities) do health[row.ref]=row end
            end
        end
        for _,e in ipairs(list) do
            local r,c = e.row,e.city
            local prefix = r.id.."/"
            push(cities.cities,r)
            push(cities.playerCitiesFromNation,E.ref(c))
            if r.selected then
                cities.selected=r.ref
                if cities.view=="city" then r.name=part("city label",cityName) end
            end
            if r.main then cities.mainCity=r.ref end
            local pop = part(prefix.."population",numbers,c,r) or {}
            local res = part(prefix.."stock",stock,c,r) or {}
            local stat = part(prefix.."statistics",stats,c,r)
            if r.selected then selectedCity,selectedStats=c,stat end
            part(prefix.."trade",details,c,r)
            if full then
                part(prefix.."economy",economy,c,res)
                append(out.resources,r,res)
                append(out.statistics,r,stat)
                append(out.needs,r,part(prefix.."needs",needs,c))
                local current=health[r.ref] or {}
                pop.homeless=part(prefix.."homeless",housing,c)
                pop.growth=part(prefix.."growth",growth,c)
                pop.absent=current.absent
                if r.workforce then r.workforce.absent=current.absentWorkforce end
                pop.generator = part(prefix.."generator",generator,c)
                local w = temp[r.ref] or {}
                if not w.temperatureC and r.selected and cities.view=="city" then
                    w.temperatureC = part(prefix.."temperature HUD",currentTemperature)
                    if w.temperatureC then w.source="HUD" end
                end
                if not w.temperatureC then push(issues,prefix.."temperature unavailable") end
                pop.temperatureC, pop.temperatureLevel = w.temperatureC, w.temperatureLevel
                append(out.population,r,pop)
                part(prefix.."weather",weather,c,w)
                append(out.weather.cities,r,w)
            end
        end
        if not full then cities.issues=issues; return cities end
        out.construction = part("construction",construction,list)
        out.quests = part("quests",quests)
        out.weather.forecast = part("forecast",forecast,out.time)
        out.resourceSheets = part("resource tooltip",resourceSheet)
        out.indicatorSheets = part("indicator details",indicatorSheets,selectedCity,selectedStats)
        return out
    end
    E.read("cities",function() return sample(false) end)
    E.read("world",function() return sample(true) end)
end
