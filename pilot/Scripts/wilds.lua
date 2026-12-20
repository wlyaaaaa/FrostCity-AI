-- Player-controlled cities, revealed territories and discovered sites only.
-- Never issue construction, expedition, relocation or trade orders directly.
return function(E)
    local function path(o)
        if E.valid(o) then return E.path(o) end
    end
    local function tag(o)
        if E.valid(o) then return (E.name(o):gsub("^DA_", "")) end
    end
    local function add(t, row) t[#t+1]=row end
    local function tags(list)
        local r=E.array()
        E.each(list,function(v) if E.valid(v) then add(r,tag(v)) end end)
        return r
    end
    local function weeks(t) return t.ScaledTicks / 1680 end
    local function pos(v)
        return {X=v.X, Y=v.Y, Z=v.Z}
    end
    local function location(o)
        local actor=o:GetOwner()
        if E.valid(actor) then return pos(actor:K2_GetActorLocation()) end
    end
    local function reasons(o)
        local actor=o:GetOwner()
        if E.valid(actor) then
            -- The 1.7 blueprints pass the owning actor and a false flag.
            return tags(E.cdo("PXActivityUtils"):GetDeactivationReasons(actor,false))
        end
    end
    local function resources(map)
        local values={}
        map:ForEach(function(k,v)
            values[assert(tag(k:get()))]=assert(tonumber(v:get()))
        end)
        return values
    end
    local function connection(pc,from,to)
        local a,b=from:GetOwner(),to:GetOwner()
        if not E.valid(a) or not E.valid(b) then return end
        local u=E.cdo("PXTrailUtils")
        local link={connected=u:AreActorsConnectedWithTrail(pc,a,b)}
        if link.connected then
            local kind=u:GetActorsConnectedTrailType(pc,a,b)
            if E.valid(kind) then
                link.type=tag(kind)
                link.capacity=u:GetTrailTypeCapacity(pc,kind)
            end
        end
        return link
    end
    local function teams(n,city)
        local economy=E.cdo("PXEconomyUtils")
        local r="/Game/Scenarios/Shared/Configs/Resources/Types/DA_LogisticsUnitsResource"
        local resource=StaticFindObject(r..".DA_LogisticsUnitsResource")
        if not E.valid(resource) then
            local function check(k)
                local obj=k:get()
                if tag(obj)=="LogisticsUnitsResource" then resource=obj end
            end
            city.EconomyHolder.TargetSupply:ForEach(check)
            city.EconomyHolder.TargetDemand:ForEach(check)
        end
        assert(E.valid(resource),"team resource unavailable")
        local total=economy:GetTargetResourceSupplyInNation(n,resource)
        local used=economy:GetTargetResourceDemandInNation(n,resource)
        return {total=total, inUse=used, free=total-used}
    end

    local function trade(pc,n)
        local cities,r= {},E.array()
        local nutils,cutils=E.cdo("PXNationUtils"),E.cdo("PXCityUtils")
        local t,u=E.cdo("PXTradeUtils"),E.cdo("PXUnitUtils")
        E.each(nutils:GetNationCities(n,false),function(c)
            if E.valid(c) and nutils:IsCityOwnedByPlayer(c) and cutils:IsCityAccessible(c) then
                add(cities,c)
            end
        end)
        for _,src in ipairs(cities) do
            for _,dst in ipairs(cities) do
                if path(src)~=path(dst) then
                    local link={source=path(src),target=path(dst),unlocked=t:IsTradingUnlocked(src)}
                    add(r,link)
                    link.sourceName=E.try(function() return src.CityType.IngameName:ToString() end)
                    link.targetName=E.try(function() return dst.CityType.IngameName:ToString() end)
                    link.network=E.try(connection,pc,src,dst)
                    link.people=u:IsAnyUnitRelocatingFromCity(pc,src)
                        and u:GetUnitRelocatingFromCityAmount(pc,src,dst) or 0
                    if link.people>0 then link.migrationProgress=u:GetUnitRelocatingFromCityProgress(pc,src,dst) end
                    local route=t:GetCityTradeRoute(src,dst)
                    link.exists=E.valid(route)
                    if link.unlocked then link.limit=t:GetTradeRouteResourceLimit(pc,src,dst) end
                    if link.exists then
                        assert(path(route.SourceCity)==link.source and path(route.TargetCity)==link.target,
                            "trade route direction mismatch")
                        link.ref=path(route)
                        link.amount=t:GetTotalAmountOfTradedResources(route)
                        link.shortage=t:HasInsufficientResources(route)
                        link.sending=t:IsSourceCitySendingAnythingToTargetCity(src,dst)
                        link.type=tag(route.TrailConnectionType)
                        link.deactivationReasons=E.try(reasons,route)
                        link.resources=E.try(resources,route.TradedResources)
                    end
                end
            end
        end
        return r
    end

    -- Same target as the territory whiteout check. A site, its outpost and
    -- the surrounding territory can have distinct owners. Never substitute.
    local function weatherReader(out)
        local target=StaticFindObject("/Script/Frostpunk2.PXWeatherTargetComponent")
        local holder=StaticFindObject("/Script/Frostpunk2.PXActivityHolderComponent")
        local seen={}
        local function describe(level)
            local text=level.Description
            return type(text)=="string" and text or text:ToString()
        end
        local function observe(row,component,kind)
            local actor=component:GetOwner()
            if not E.valid(actor) then return end
            local level
            if kind=="outpost" then
                level=E.cdo("PXWeatherUtils"):GetWeatherLevelForActor(actor)
            else
                if kind=="site" and E.valid(holder) and E.valid(actor:GetComponentByClass(holder)) then
                    row.siteDeactivationReasons,row.siteDeactivationError=E.try(reasons,component)
                end
                if not E.valid(target) then return end
                local c=actor:GetComponentByClass(target)
                if E.valid(c) then level=c:GetCurrentWeatherLevel() end
            end
            if not E.valid(level) then return end
            row.weather=tag(level)
            row.weatherLevel=level.Level
            if type(row.weatherLevel)=="number" then row.storm=row.weatherLevel>0 end
            -- HUD description of an observed effect, not a forecast or a block.
            if row.storm and row.weather and not seen[row.weather] then
                seen[row.weather]=true
                local text=E.try(describe,level)
                if text and text~="" then
                    out.weatherDescriptions=out.weatherDescriptions or {}
                    out.weatherDescriptions[row.weather]=text
                end
            end
        end
        return function(row,component,kind)
            if kind=="outpost" then
                row.siteWeather,row.siteWeatherLevel,row.siteStorm=row.weather,row.weatherLevel,row.storm
                row.weather,row.weatherLevel,row.storm=nil,nil,nil
                row.siteWeatherError,row.weatherError=row.weatherError,nil
            end
            local ok,err=pcall(observe,row,component,kind)
            if not ok then row.weatherError=tostring(err) end
        end
    end

    local function territories(pc,n,detail,weather)
        local utils=E.cdo("PXTerritoryUtils")
        local rows,known=E.array(),{}
        -- EPXTerritoryState flags. Do not enumerate hidden neighbours or their rewards.
        for _,flag in ipairs({2,4,8}) do
            E.each(utils:GetTerritoriesByState(pc,flag),function(t)
                local ref=path(t)
                if not ref or known[ref] then return end
                local e=t:GetExplorationComponent(n)
                if not E.valid(e) then return end
                local row={ref=ref, explored=e:IsExplored(), charted=e:IsCharted(),
                    inProgress=e:IsExplorationInProgress(), objective=e:IsMarkedAsObjective(),
                    progress=e:GetExplorationPercentage(), point=pos(t:GetMiddlePosition()),
                    difficulty=tag(utils:GetTerritoryDifficulty(pc,t))}
                row.name=E.try(function()
                    if row.explored then return t.ExploredName:ToString() end
                    return t.UnexploredName:ToString()
                end)
                weather(row,e,"territory")
                if not row.explored then
                    row.explorationWeeks=E.try(function()
                        return weeks(utils:GetTerritoryExplorationTime(pc,e))
                    end)
                    if detail then
                        row.possibleResources=tags(utils:GetTerritoryPossibleResources(pc,n,t))
                    end
                end
                if row.inProgress then
                    row.city=path(e.City)
                    if E.valid(e.unit) then row.travelWeeksLeft=E.try(function()
                        return weeks(E.cdo("PXUnitUtils"):GetUnitPathDurationLeft(pc,e.unit))
                    end) end
                end
                add(rows,row)
                known[ref]=t
            end)
        end
        if detail then
            for _,row in ipairs(rows) do
                row.neighbours=E.array()
                E.each(known[row.ref]:GetNeighborTerritories(),function(t)
                    if known[path(t)] then add(row.neighbours,path(t)) end
                end)
            end
        end
        return rows,known
    end

    local function sites(pc,n,known,weather)
        local out,found,built=E.array(),{},{}
        local s,o=E.cdo("PXSiteUtils"),E.cdo("PXOutpostUtils")
        E.each(o:GetAllConstructedOutposts(pc,n),function(v)
            if E.valid(v) then built[path(v)]=true end
        end)
        for tr,t in pairs(known) do
            E.each(t:GetSites(),function(v)
                if not E.valid(v) or found[path(v)] then return end
                local st=s:GetSiteStateComponent(n,v)
                if not E.valid(st) then return end
                local state=E.enumProp(st,"State")
                assert(state and state:match("^[%a_]+$"),"unresolved site visibility")
                if state:find("Hidden") or state=="None" then return end
                local row={ref=path(v),state=state,territory=tr,kind="site",type=tag(v.SiteType),
                    point=E.try(location,v)}
                found[row.ref]=true
                add(out,row)
                weather(row,v,"site")
                local post=s:TryGetOutpostFromSite(pc,v)
                if not E.valid(post) then
                    -- Digging and story panels use the dilemma's actor for choices.
                    local d,err=E.try(function() return s:TryGetDilemmaFromSite(pc,v) end)
                    if E.valid(d) then
                        local choice={}
                        weather(choice,d,"site")
                        row.choiceWeather,row.choiceWeatherLevel,row.choiceStorm=choice.weather,choice.weatherLevel,choice.storm
                        row.choiceDeactivationReasons=choice.siteDeactivationReasons
                        row.choiceWeatherError=choice.weatherError or choice.siteDeactivationError
                    else row.choiceWeatherError=err end
                    return
                end
                row.outpost=path(post)
                row.kind="outpost"
                row.built=built[row.outpost] or false
                row.outpostType=tag(post.Type)
                row.mainResource=tag(o:GetOutpostMainResource(post))
                local city=o:GetOutpostConnectedCity(post)
                row.connectedCity=path(city)
                weather(row,post,"outpost")
                row.permanent=o:IsPermamentOutpost(post)
                if E.valid(post.Type) then
                    row.name=E.try(function() return post.Type.IngameName:ToString() end)
                    row.requiresTrail=post.Type.RequiresTrailConnection
                end
                local main=E.cdo("PXNationUtils"):GetPlayerMainCity(pc)
                local endpoint=E.valid(city) and city or main
                row.networkCity=path(endpoint)
                row.network,row.networkError=E.try(connection,pc,post,endpoint)
                if row.network then row.connected=row.network.connected end
                if row.built then
                    row.deactivationReasons,row.deactivationError=E.try(reasons,post)
                    row.canShowUpgrade=o:CanShowOutpostUpgrade(pc,post,n)
                    if row.canShowUpgrade then row.upgradesTo=tag(post.UpgradedOutpostType) end
                    if E.valid(post.CommunitiesHolder) then
                        row.population=post.CommunitiesHolder:GetTotalCommunitiesSize()
                    end
                    if E.valid(post.EconomyComponent) then
                        row.resources=E.try(resources,post.EconomyComponent.TotalResources)
                        row.production=E.try(resources,post.EconomyComponent.ProducedResources)
                    end
                    row.upgrading=E.valid(post.UpgradeOperation)
                    if row.upgrading then row.upgradeProgress=o:GetOutpostUpgradeProgress(post) end
                    row.depleted=o:IsOutpostDepleted(post)
                    if not row.permanent then
                        row.depositLeft=o:GetOutpostCurrentDepositAmount(post)
                        row.extractionWeeksLeft=E.try(function() return weeks(o:GetOutpostTimeToFinishExtraction(post)) end)
                    end
                end
            end)
        end
        table.sort(out,function(a,b) return a.ref<b.ref end)
        return out
    end

    local function building(pc)
        local map,count={},0
        E.each(E.cdo("PXTrailUtils"):GetAllTrailConstructing(pc),function(v)
            if E.valid(v) then map[path(v)]=v; count=count+1 end
        end)
        return map,count
    end
    local function trails(pc,n,detail)
        local utils=E.cdo("PXTrailUtils")
        local queue,count=building(pc)
        local rows=E.array()
        for _,v in ipairs(FindAllOf("PXTrailComponent") or {}) do
            if E.valid(v) and not E.name(v):match("^Default__") and not v:IsBeingDestroyed() and E.valid(v.trailType)
                and E.valid(v:GetOwner()) then
                local row={ref=path(v),type=tag(v.trailType),progress=v.Progress,
                    pathLength=#v.Path,inProgress=queue[path(v)]~=nil}
                if row.inProgress or detail then
                    row.point=E.try(function() return pos(utils:GetTrailTrackerPosition(pc,v)) end)
                    row.nodes=E.array()
                    E.each(v.Path,function(node) add(row.nodes,node) end)
                    row.startNode,row.endNode=row.nodes[1],row.nodes[#row.nodes]
                end
                add(rows,row)
                queue[row.ref]=nil
            end
        end
        assert(not next(queue),"construction queue not resolved")
        local types=E.array()
        E.each(utils:GetAvailableTrailTypes(pc,n),function(v)
            if E.valid(v) then
                add(types,{type=tag(v),capacity=utils:GetTrailTypeCapacity(pc,v),
                    weeksPerChunk=weeks(utils:GetTrailTypeConstructionDuration(v,1))})
            end
        end)
        return rows,count,types
    end

    E.read("wild_selection",function()
        local u,pc=E.cdo("PXSelectionUtils"),E.pc()
        return {site=path(u:GetSelectedSite(pc)),territory=path(u:GetSelectedTerritory(pc))}
    end)
    E.read("wilds",function(a)
        local pc=E.pc()
        local n=E.playerNation(pc)
        local out={errors={}}
        local function capture(k,fn)
            local ok,err=pcall(fn)
            if not ok then out.errors[k]=tostring(err) end
        end
        local city=E.cdo("PXNationUtils"):GetPlayerMainCity(pc)
        capture("teams",function() out.teams=teams(n,city) end)
        capture("trade",function() out.trade=trade(pc,n) end)
        capture("territories",function()
            local known
            local weather=weatherReader(out)
            out.territories,known=territories(pc,n,a.detail,weather)
            capture("sites",function() out.sites=sites(pc,n,known,weather) end)
            out.selection=E.try(E.get,"wild_selection",{})
        end)
        capture("trails",function() out.trails,out.constructing,out.types=trails(pc,n,a.detail) end)
        if a.detail then
            capture("endpoints",function()
                local c=a.city and E.city(a) or city
                local points=E.array()
                local u=E.cdo("PXTrailEndpointUtils")
                E.each(u:GetTrailEndpointsInCityArea(pc,c:GetCityArea()),function(v)
                    if E.valid(v) then
                        add(points,{ref=path(v),point=location(v),enabled=v.Enabled,
                            frontOnly=v.OnlyFrontConnection,
                            center=E.valid(v.ParentActor) and pos(v.ParentActor:K2_GetActorLocation()) or nil})
                    end
                end)
                out.endpoints=points
            end)
        end
        return out
    end)
    E.read("trail_tool",function()
        local t=E.cdo("PXInputToolUtils"):GetActiveInputTool(E.pc())
        if not E.valid(t) or E.class(t)~="PXPaintTrailInputTool" then return {active=false} end
        local v=t.VisualizationActor
        local row={active=true,ref=path(t),type=tag(t.trailType),city=path(t.City),visual=path(v),
            started=t:IsTrailPaintingStarted(),finished=t:IsTrailPaintingFinished(),
            chunks=t:GetChuncksCount(),canBuild=t:CanBuildTrail()}
        if row.canBuild and E.valid(v) and E.valid(v.EndTrackerPanelOwner) then
            row.panel=path(v.EndTrackerPanel)
            row.marker=pos(v.EndTrackerPanelOwner:K2_GetActorLocation())
        end
        return row
    end)
    local function tracker(ref)
        local match
        for _,w in ipairs(E.widgets("WBP_TrailTracker_C")) do
            if E.valid(w) and w:IsVisible() and w:GetIsEnabled() and ref and path(w.trail)==ref then
                local b=w.TrackerButton
                if E.valid(b) and b:IsVisible() and b:GetIsEnabled() and b:GetVisibility()==0 then
                    assert(not match,"ambiguous trail tracker")
                    match=w
                end
            end
        end
        return assert(match,"trail tracker missing or hidden")
    end
    E.read("trail_tracker",function(a)
        local t=tracker(a.ref)
        assert(building(E.pc())[a.ref],"trail no longer under construction")
        return {ref=a.ref,panel=path(t),progress=t.trail.Progress}
    end)
    E.write("trail_tracker_press",function(a)
        local t=tracker(a.ref)
        assert(path(t)==a.panel and building(E.pc())[a.ref],"tracker changed")
        E.checkUI(t.TrackerButton)
        assert(t.trail.Progress<=a.maxProgress,"construction advanced")
        t:BndEvt__WBP_P_TrailTracker_PXButton_0_K2Node_ComponentBoundEvent_1_OnButtonClickedEvent__DelegateSignature()
        return {ref=a.ref,event="OnButtonClickedEvent"}
    end)
end
