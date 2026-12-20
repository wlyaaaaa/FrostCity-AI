-- All game components here belong to the requested player city. Only the active
-- construction tracker can commit a line or a single marked mast.
return function(E)
    local function path(o)
        if E.valid(o) then return E.path(o) end
    end
    local function asset(o)
        if E.valid(o) then return (E.name(o):gsub("^DA_", "")) end
    end
    local function nativeClass(name)
        local c = StaticFindObject("/Script/Frostpunk2." .. name)
        assert(E.valid(c), "missing component class: " .. name)
        return c
    end
    local function component(actor, class)
        local c = actor:GetComponentByClass(class)
        if E.valid(c) then return c end
    end
    function E.energyTracker(widget, row)
        local d = widget.DistrictComponent
        if E.valid(d) then
            row.district = E.path(d)
            row.districtId = d.DistrictId
        end
    end

    local function generator(g)
        local u = E.cdo("PXGeneratorUtils")
        local out = {
            ref=E.path(g), mode=asset(g:GetCurrentMode()), power=g:GetPowerProduction(),
            potentialPower=g:GetPotentialPowerProduction(), fuelProduction=g:GetFuelProduction(),
            capacity=u:GetGeneratorCapacity(g), capacityPct=u:GetGeneratorCapacityPercentage(g),
            powerLimit=u:GetGeneratorPowerLimit(g), changingMode=u:IsGeneratorChangingMode(g),
            overdriveSupported=u:IsGeneratorOverdriveSupported(g),
            overdriveActive=u:IsGeneratorOverdriveActive(g), canOverdrive=u:CanActivateOverdrive(g),
            visibleModes=E.array()
        }
        if out.changingMode then out.modeProgress=u:GetGeneratorModeChangeProgress(g) end
        out.overdriveLocked,out.lockError = E.try(function()
            return E.cdo("PXTagUtils"):HasGameplayTag(g:GetOwner(),
                {TagName=FName("Building.Generator.OverdriveLocked")})
        end)
        local w = component(g:GetOwner(),nativeClass("PXWearComponent"))
        if w then
            out.wear, out.wearIncreasing, out.broken = w.wear, w.bIsIncreasing, w.bIsBroken
            out.wearProgress = E.try(function() return E.cdo("PXWearUtils"):GetWearProgress(g:GetOwner()) end)
            out.wearMax = E.try(function() return E.cdo("PXWearUtils"):GetWearMaxValue(g:GetOwner()) end)
        end
        E.each(u:GetVisibleGeneratorModes(E.pc(),g), function(m)
            out.visibleModes[#out.visibleModes+1] = asset(m)
        end)
        out.powerPerResource,out.powerError = E.try(function()
            local tally = {}
            -- A UFunction returns a Lua map keyed by resource parameters.
            -- Component properties such as Connections are native TMaps.
            for k,v in pairs(u:GetGeneratorCurrentPowerPerResources(g)) do
                local resource=E.valid(k) and k or k:get()
                local power=type(v)=="userdata" and v:get() or v
                tally[assert(asset(resource),"invalid generator resource")]=assert(tonumber(power))
            end
            return tally
        end)
        out.nonGeneratorPowerBalance = E.try(function() return u:GetNonGeneratorPowerBalance(g) end)
        out.overdriveAbility = E.try(function()
            local a=g:GetCurrentOverdriveAbility()
            if E.valid(a) then return asset(a:GetAbilityType()) end
        end)
        return out
    end

    local function visible(w)
        if not E.valid(w) or not w:IsVisible() or w:GetRenderOpacity()<=0 then return false end
        local v=w:GetVisibility()
        return v==0 or v==3 or v==4
    end
    local function visibleText(w)
        if not visible(w) then return end
        -- Only the displayed text block's GetText, like the ordinary UI reader.
        local s=w:GetText()
        if type(s)~="string" then s=s:ToString() end
        s=s:gsub("<.->",""):match("^%s*(.-)%s*$")
        if s~="" and utf8.len(s) then return s end
    end
    local function integer(s)
        if not s then return end
        -- Keep abbreviated and fractional displays verbatim instead of guessing.
        s=s:gsub("−","-"):gsub(",",""):gsub(" ","")
        if s:match("^[+-]?%d+$") then return tonumber(s) end
    end
    local function widgets(class,func)
        for _,w in ipairs(E.widgets(class)) do
            if E.valid(w) and E.path(w):find("/Engine/Transient",1,true)==1 and visible(w) then func(w) end
        end
    end
    local function readSlots(city,h)
        -- FindAllOf on the individual slot classes can include detached copies.
        -- Read only the current entries of the top bar, as the UI reader does.
        local function read(w)
            if not visible(w) then return end
            local class=E.class(w)
            if class~="WBP_HeatResourceSlotContainer_C" and class~="WBP_ChargeResourceSlotContainer_C" then return end
            local own=E.try(function() return path(w.City) end)
            if own and own~=city then return end
            local text=visibleText(w.FulfilledResourceText)
            if not text then return end
            if class=="WBP_ChargeResourceSlotContainer_C" then
                assert(not h.chargeHudText or h.chargeHudText==text,"conflicting charge readings")
                h.chargeHudText,h.chargeHudBalance=text,integer(text)
                return
            end
            local bound=E.try(function() return path(w.HeatAllocationHolderComponent) end)
            if bound and bound~=h.holder then return end
            assert(not h.hudText or h.hudText==text,"conflicting heat readings")
            h.hudText,h.hudBalance=text,integer(text)
            h.hudLastAllocated=E.try(function()
                if type(w.LastPowerAllocated)=="number" then return w.LastPowerAllocated end
            end)
            h.hudLastDemand=E.try(function()
                if type(w.LastPowerDemand)=="number" then return w.LastPowerDemand end
            end)
        end
        widgets("WBP_TopCenterHud_C",function(bar)
            local fuel=bar.FuelResourcePanel
            if not visible(fuel) or not visible(fuel.HeatResourcePanel) then return end
            local layout=fuel.HeatResourcePanel.Resources_Layout
            if not visible(layout) then return end
            local count=layout:GetChildrenCount()
            if count==0 then E.each(layout:GetChildWidgets(),read)
            else for i=0,count-1 do read(layout:GetChildAt(i)) end end
        end)
    end
    local function hud(city,h)
        local _,err=E.try(readSlots,city,h)
        if err then h.hudError=err end
        widgets("WBP_BottomTemperatureOverlayButtonsBar_C",function(w)
            local own=path(w.HeatAllocationHolder)
            if own and own~=h.holder then return end
            if not w.bAreUnlivableConditionsHidden then
                h.unlivableText=visibleText(w.PeopleUnderUnlivableConditionsText)
            end
            h.homelessText=visibleText(w.HomelessText)
            h.possibleIncreasesText=visibleText(w.HeatAvailableToDistributeText)
        end)
    end

    local function occupants()
        local counts={}
        local function sample(w)
            if not visible(w.DistrictPopulationLayout) then return end
            local ref=path(w.DistrictComponent)
            local text=visibleText(w.NumberOfPopulationText)
            if ref and text then
                if counts[ref] and counts[ref]~=text then counts[ref]=false
                elseif counts[ref]==nil then counts[ref]=text end
            end
        end
        widgets("WBP_HeatVisualizationWorldWidget_C",sample)
        widgets("WBP_UniversalDistrictPanelHeader_C",sample)
        return counts
    end

    local function heatNeeds(city,h)
        local u=E.cdo("PXNeedUtils")
        E.each(u:GetSupportedNeeds(city),function(need)
            if asset(need)=="Heating" then
                h.needBalance=u:GetCityNeedBalance(city,need)
                h.needRequired=u:GetCityNeedRequired(city,need)
                h.needFulfilled=u:GetCityNeedFulfilled(city,need)
            end
        end)
    end

    local levels={"Freezing","VeryCold","Cold","Chilly","Livable","Comfortable"}
    levels[0]="NotActive"
    local function workforceByLevel(city)
        local people=E.cdo("PXPeopleAllocationUtils")
        local counts={}
        for i=1,6 do
            local level="HeatLevel_"..i.."_"..levels[i]
            local name="DA_"..level
            local kind=StaticFindObject("/Game/Scenarios/Shared/Configs/Heat/HeatLevels/"..name.."."..name)
            if E.valid(kind) then counts[level]=people:GetWorkforceForHeatLevel(city,kind) end
        end
        return counts
    end
    local function adaptation()
        local stone=StaticFindObject("/Game/Scenarios/Shared/Configs/Affinity/Cornerstones/Environment/"..
            "DA_Adaptation_Cornerstone.DA_Adaptation_Cornerstone")
        local statuses=StaticFindObject("/Script/Frostpunk2.EPXCornerstoneStatus")
        if not E.valid(stone) or not E.valid(statuses) then return end
        local code=E.cdo("PXCornerstoneUtils"):GetCornerstoneStatus(E.pc(),stone)
        return (statuses:GetNameByValue(code):ToString():gsub("^.*::",""))
    end
    local function levelName(l,actor)
        local current=l and E.try(function() return asset(l.CurrentHeatLevel) end)
        if l and not current then current=E.try(function() return asset(l.CurrentLevel) end) end
        local n=current and tonumber(current:match("^HeatLevel_([0-6])_"))
        if n then return current,n,"component" end
        -- No numeric inference from the allocation setting or city balance.
        local su=E.cdo("PXStatusUtils")
        for i=0,6 do
            local name="DA_Status_HeatLevel_"..levels[i]
            local obj=StaticFindObject("/Game/Scenarios/Shared/Configs/Statuses/Heat/"..name.."."..name)
            if E.valid(obj) and su:HasActiveStatus(actor,obj) then
                return "HeatLevel_"..i.."_"..levels[i],i,"status"
            end
        end
        return current
    end
    local function readLevels(d,row,l,population)
        local u=E.cdo("PXHeatManagementUtils")
        row.kind=d.kind
        row.districtRef=d.ref
        row.hasShelter=E.try(function()
            return E.cdo("PXTagUtils"):HasGameplayTag(d.actor,{TagName=FName("District.HasShelter")})
        end)
        row.livingSpace=E.try(function()
            return E.cdo("PXPeopleAllocationUtils"):GetMaxLivingSpace(d.actor)
        end)
        row.residentsText=population[d.ref] or nil
        row.residents=integer(row.residentsText)
        row.housing=row.hasShelter==true or (row.livingSpace or 0)>0 or (row.residents or 0)>0
            or d.kind:find("Housing",1,true)~=nil or d.kind=="S3_MainDistrict" or d.teslaMain
        if not l and not row.housing and not row.ref then return end
        row.workforce=E.try(function()
            return E.cdo("PXWorkforceUtils"):GetActorTotalWorkforce(d.actor)
        end)
        row.level,row.levelIndex,row.levelSource=levelName(l,d.actor)
        if l then
            row.balance = E.try(function() return u:GetHeatBalance(l) end)
            row.heatNeeded = E.try(function() return u:GetHeatNeeded(l) end)
        end
    end
    local function allocations(g,districts,result,byRef)
        local h = assert(component(g:GetOwner(), nativeClass("PXHeatAllocationHolderComponent")),
                         "generator has no heat allocation holder")
        local u, pc = E.cdo("PXHeatManagementUtils"), E.pc()
        result.holder=E.path(h)
        result.autoAllocate=h.AutoAllocate
        result.heatAllocated=h:GetHeatAllocated()
        result.powerAllocated=h:GetPowerAllocated()
        result.unallocatedHeatBatches=h.HeatBatchesLeftover
        result.totalPowerAllocated=u:GetTotalPowerAllocated(h,true)
        result.totalPowerNeeded=u:GetTotalPowerNeeded(h,true)
        result.powerAllocatedToHeatingNeed=E.try(function() return u:GetPowerAllocatedToHeatingNeed(h,true) end)
        E.each(h.AllocationComponents, function(c)
            if not E.valid(c) then result.incomplete=true; return end
            local owner = c:GetOwner()
            local d = districts[path(owner)]
            if not d then result.incomplete=true; return end
            local row = {ref=E.path(c), id=d.id, district=d.kind.."#"..d.id,
                allocation=c.Allocation, needed=c.AllocationsNeeded, heat=c.HeatAllocated,
                maxLevel=u:GetMaxPossibleAllocationLevel(pc,c), available=c:IsAvailable(),
                power=c:GetPowerAllocated(), powerNeeded=c:GetPowerNeeded(), auto=c:HasAutoAllocation()}
            byRef[d.ref]=row
            result.allocations[#result.allocations+1] = row
        end)
    end
    local function heat(city,g,districts,onScreen)
        local result={allocations=E.array(),residential=E.array(),unallocatedDistricts=E.array()}
        local byRef,population={},{}
        if E.valid(g) then
            local _,err=E.try(allocations,g,districts,result,byRef)
            if err then result.allocationError=err; result.incomplete=true end
        end
        local _,err=E.try(heatNeeds,city,result)
        result.needError=err
        result.workforceByHeatLevel,result.workforceError=E.try(workforceByLevel,city)
        result.adaptationStatus=E.try(adaptation)
        if onScreen then
            local _,fault=E.try(hud,E.path(city),result)
            if fault then result.hudError=fault end
            local rows,why=E.try(occupants)
            population=rows or {}
            result.occupancyError=why
        end
        local level=nativeClass("PXHeatLevelComponent")
        for _,d in pairs(districts) do
            local l=component(d.actor,level)
            local row=byRef[d.ref] or {id=d.id,district=d.kind.."#"..d.id}
            local _,why=E.try(readLevels,d,row,l,population)
            if why then row.readError=why; result.levelsIncomplete=true end
            if row.housing then
                result.residential[#result.residential+1]=row
                if not row.levelIndex then result.levelsIncomplete=true end
            end
            if not byRef[d.ref] and (l or row.housing or row.level) then
                result.unallocatedDistricts[#result.unallocatedDistricts+1]=row
            end
        end
        local function byId(a,b) return a.id<b.id end
        table.sort(result.residential,byId)
        table.sort(result.unallocatedDistricts,byId)
        return result
    end

    local function links(node, endpoints)
        local list = E.array()
        node.Connections:ForEach(function(k,v)
            local target = k:get()
            assert(E.valid(target), "grid changed during connection read")
            local ref = E.path(target)
            list[#list+1] = {ref=ref, load=v:get(), district=assert(endpoints[ref], "unresolved endpoint")}
        end)
        table.sort(list,function(a,b) return a.district < b.district end)
        return list
    end

    local function status(actor, key)
        local name = key:match("[^/]+$")
        local object = StaticFindObject("/Game/Scenarios/Shared/Configs/Statuses/TeslaGenerator/"
                                        ..key.."."..name)
        if E.valid(object) then return E.cdo("PXStatusUtils"):HasActiveStatus(actor,object) end
    end

    local function charge(actor, row)
        -- Scalar tag reads used by the player battery, mast and node panels.
        local tags = E.cdo("PXTagValueUtils")
        local function read(key, raw)
            local t = {TagName=FName("PowerGrid."..key)}
            if raw then return tags:GetTagValueForActor(actor,t) end
            return tags:GetModifiedTagValueForActor(actor,t)
        end
        row.chargeBalance = read("Charge.Balance")
        if row.kind:find("TeslaMast",1,true) then
            row.load, row.capacity = read("Load"), read("Capacity")
            assert(row.capacity > 0, "mast capacity not resolved")
        end
        if row.kind=="S3_BatteryHub" or row.kind=="S3_DomePillar" or
           row.kind=="S3_WhiteoutDeflectors" or row.kind=="S3_MainDistrict" then
            row.stockpile = read("Charge.Stockpile",true)
            row.storage = read("Charge.Stockpile.Capacity")
            row.change = read("Charge.Stockpile.Change")
            row.softDemand = read("Charge.Stockpile.SoftDemand")
            row.softSupply = read("Charge.Stockpile.SoftSupply")
        end
        return true
    end

    local function toolState()
        local pc = E.pc()
        local tool = E.cdo("PXInputToolUtils"):GetActiveInputTool(pc)
        if not E.valid(tool) or E.class(tool)~="PXPaintPowerNodeInputTool" then
            return {active=false,tool=E.ref(tool)}
        end
        local state = {active=true,tool=E.ref(tool),parent=path(tool.ParentNode),
            hover=path(tool.LastHoveredActor),actions=E.array(),
            district=path(E.cdo("PXInteractionUtils"):GetHoveredDistrict(pc))}
        for i=1,#tool.Actions do
            local action = tool.Actions[i]
            state.actions[i]={source=path(action.ParentNode),target=path(action.childNode)}
        end
        local panel = tool.PowerNodeConfirmationTracker
        if E.valid(panel) and panel:IsVisible() then
            local b = panel.AreaButton
            state.panel = E.path(panel)
            state.confirmable = panel:GetIsEnabled() and E.valid(b) and b:IsVisible()
                                and b:GetIsEnabled() and b:GetVisibility()==0
        end
        return state
    end
    E.read("electric_tool",toolState)

    local function subgrids(holder)
        local rows = E.array()
        E.each(holder.SubGrids, function(s,i)
            local r = {grid=E.path(holder),network=i-1}
            -- The generator UI takes ChargeBalance from PXSubGrid.Balance.
            local balance=E.try(function() return s.Balance end)
            if type(balance)=="number" then r.ChargeBalance=balance end
            for _,field in ipairs({"ChargeStockpile","ChargeStockpileCapacity",
                    "ChargeStockpileChangeRate","TotalChargeDemandSansGeneratorAbsolute",
                    "TotalChargeSupply","GeneratorDemand","GeneratorFullSupply"}) do
                local n=E.try(function() return s[field] end)
                if type(n)=="number" then r[field]=n end
            end
            rows[#rows+1]=r
        end)
        return rows
    end

    local function grid(districts,onScreen,g)
        local nodeClass = nativeClass("PXPowerGridNodeComponent")
        local result = {nodes=E.array(),tool=onScreen and toolState() or {active=false},
                        networks=E.array()}
        -- Resolve both ends by the exact node component before following any links.
        -- The sandbox Tesla center keeps its heat and hover on the district actor.
        local seen, endpoints = {}, {}
        for _,d in pairs(districts) do
            d.node = component(d.actor,nodeClass)
            if not d.node and d.teslaMain then
                if E.valid(g) then d.node=component(g:GetOwner(),nodeClass) end
                if not d.node then result.incomplete=true; result.networkError="missing Tesla generator node" end
            end
            if d.node then endpoints[E.path(d.node)] = d.id end
        end
        -- A preview mast owns a cell before it joins the city district list.
        -- Expose the same ticket after an interruption, never guess its future ID.
        local actions=result.tool.actions or {}
        if #actions>0 then
            result.pending=E.array()
            for i,a in ipairs(actions) do
                local edit={source=endpoints[a.source],target=endpoints[a.target]}
                result.pending[i]=edit
                if #actions==1 and edit.source and not edit.target and a.target then
                    for index,c in pairs(E.cells(E.city({}))) do
                        local d=c.DistrictOwner
                        if E.valid(d) and asset(d.DistrictType)=="S3_TeslaMastHub"
                            and path(component(d:GetOwner(),nodeClass))==a.target then
                            edit.ticket={source=edit.source,target=a.target,cell=index,site=E.path(c)}
                            break
                        end
                    end
                end
            end
        end
        for actor,d in pairs(districts) do
            local n = d.node
            if n then
                local row = {district=d.id,kind=d.kind,ref=E.path(n),districtRef=d.ref,hoverActor=actor,
                    network=n.SubGridIndex, grid=path(n.powerGrid), baseLoad=n.BaseLoad,
                    parent=path(n.Parent)}
                row.connections,row.connectionError = E.try(links,n,endpoints)
                if row.grid and not seen[row.grid] then
                    seen[row.grid] = true
                    local nets,err=E.try(subgrids,n.powerGrid)
                    if not nets then result.networkError=err end
                    for _,item in ipairs(nets or {}) do
                        result.networks[#result.networks+1]=item
                    end
                end
                local ok,err = E.try(charge,n:GetOwner(),row)
                if not ok then row.chargeError = err end
                if d.kind:find("TeslaMast",1,true) then
                    row.overcharged = status(d.actor,"MastLoad/DA_Overcharged_Status")
                    row.upgraded = status(d.actor,"MastLoad/DA_TeslaMast_Upgrade_01_Status")
                    for _,v in ipairs({"High","Medium","Low","Safe","Zero"}) do
                        if status(d.actor,"MastLoad/DA_MastLoad_"..v.."_Status") then
                            row.loadStatus = v
                            break
                        end
                    end
                end
                if not row.connections or not ok then result.incomplete = true end
                result.nodes[#result.nodes+1]=row
            end
        end
        table.sort(result.nodes,function(a,b) return a.district < b.district end)
        return result
    end

    local function dome(districts)
        local rows = E.array()
        for _,d in pairs(districts) do
            if d.kind=="S3_DomePillar" or d.kind=="S3_WhiteoutDeflectors" then
                local row = {district=d.id,kind=d.kind,ref=d.ref,
                    building=E.cdo("PXConstructionUtils"):IsUnderConstruction(d.component)}
                for lvl=1,3 do
                    if status(d.actor,"DomePillars/DA_S3_Pillar_lvl"..lvl.."Charge") then
                        row.level = lvl
                    end
                end
                local w=component(d.actor,nativeClass("PXWearComponent"))
                if w then row.wear, row.broken = w.wear, w.bIsBroken end
                rows[#rows+1]=row
            end
        end
        table.sort(rows,function(a,b) return a.district < b.district end)
        return rows
    end

    local function sample(entry,gridOnly,view)
        local city,info=entry.city,entry.row
        local onScreen=info.selected and view=="city"
        local districts, out = {}, {city=info.ref,id=info.id,cityType=info.cityType,selected=info.selected,
            main=info.main,view=view,errors={}}
        E.each(city:GetDistricts(),function(d)
            if not E.valid(d) then out.errors.districts="district list changed"; return end
            local actor = d:GetOwner()
            local kind = assert(asset(d.DistrictType))
            districts[assert(path(actor))] = {id=d.DistrictId,kind=kind,
                teslaMain=info.main and d.DistrictId==0 and kind=="S3_TeslaGenerator_Sandbox_MainDistrict",
                ref=E.path(d),actor=actor,component=d}
        end)
        local g = city.Generator
        if not gridOnly then
            out.hasGenerator = E.valid(g)
            if out.hasGenerator then
                out.generator,out.errors.generator = E.try(generator,g)
            end
            out.heat,out.errors.heat = E.try(heat,city,g,districts,onScreen)
            out.dome,out.errors.dome = E.try(dome,districts)
        end
        out.grid,out.errors.grid = E.try(grid,districts,onScreen,g)
        return out
    end

    E.read("energy",function(a)
        local entries,view=E.activeCities(),E.cityView()
        local focus,main
        for _,entry in ipairs(entries) do
            local row=entry.row
            if row.main then main=entry end
            if (not a.city and row.selected) or row.ref==a.city or row.id==a.city then
                assert(not focus,"multiple cities matched")
                focus=entry
            end
        end
        if not focus and a.allCities and not a.city then focus=main end
        local out=sample(assert(focus,"no accessible player city selected"),a.gridOnly,view)
        if a.allCities then
            out.otherCities=E.array()
            for _,entry in ipairs(entries) do
                if entry~=focus then
                    local value,err=E.try(sample,entry,a.gridOnly,view)
                    out.otherCities[#out.otherCities+1]=value or
                        {city=entry.row.ref,id=entry.row.id,errors={sample=err}}
                end
            end
        end
        return out
    end)

    local function mastTool(pc)
        local tool=E.cdo("PXInputToolUtils"):GetActiveInputTool(pc)
        assert(E.valid(tool) and E.class(tool)=="PXPaintPowerNodeInputTool","wiring tool inactive")
        return tool
    end

    local function mastCell(a, tool)
        local city=E.city({})
        assert(E.path(city)==a.city and path(tool)==a.tool, "wiring context changed")
        local c=assert(E.cells(city)[a.cell],"unknown tile")
        assert(path(c)==a.newMast, "tile changed")
        return c
    end

    function E.guardNewMast(a,pc,tool)
        E.assertCityView()
        assert(E.class(tool)=="PXPaintPowerNodeInputTool" and #tool.Actions==0
            and path(tool.ParentNode)==a.source and a.source,"source changed")
        local c=mastCell(a,tool)
        assert(asset(tool:GetCurrentDistrictType())=="S3_TeslaMastHub", "not a mast")
        assert(not E.valid(c.DistrictOwner) and not E.valid(c.Construction),"cell occupied")
        assert(path(E.cdo("PXInteractionUtils"):GetHoveredCell(pc))==a.newMast,"cell hover changed")
        local available=false
        tool.AvailableCells:ForEach(function(k)
            if path(k:get())==a.newMast then available=true end
        end)
        assert(available and tool:GetLMBHoldDuration()==0,"mast cell unavailable")
    end

    E.read("mast_cells",function()
        local pc,city = E.pc(),E.city({})
        local tool=mastTool(pc)
        local index,out = {},E.array()
        for i,c in pairs(E.cells(city)) do index[E.path(c)]=i end
        tool.AvailableCells:ForEach(function(k)
            local i=index[path(k:get())]
            if i then out[#out+1]=i end
        end)
        table.sort(out)
        return {city=E.path(city), cells=out, design=asset(tool:GetCurrentDistrictType()),
                source=path(tool.ParentNode),tool=E.path(tool)}
    end)

    local function mastPreview(a,tool)
        local c=mastCell(a,tool)
        assert(asset(tool:GetCurrentDistrictType())=="S3_TeslaMastHub","unexpected design")
        local marks=E.array()
        E.each(tool:GetMarkedCityCells(),function(tile) marks[#marks+1]=assert(path(tile)) end)
        assert(#marks<=1,"multiple marked cells")
        local owner=c.DistrictOwner
        if E.valid(owner) then
            assert(asset(owner.DistrictType)=="S3_TeslaMastHub" and
                path(tool.Actions[1].childNode:GetOwner())==path(owner:GetOwner()),"different mast")
        else
            assert(marks[1]==a.newMast,"mast preview does not identify the cell")
        end
        assert(not marks[1] or marks[1]==a.newMast,"different marked cell")
    end

    local function linePreview(a)
        local gridNow=assert(E.get("energy",{gridOnly=true}).grid)
        local seen,target=false,false
        for _,node in ipairs(gridNow.nodes) do
            if node.ref==a.target then target=true end
            if node.ref==a.source then
                local connected=false
                for _,edge in ipairs(assert(node.connections)) do
                    if edge.ref==a.target then connected=true end
                end
                assert(connected==a.connected,"line preview changed")
                seen=true
            end
        end
        assert(seen and target,"endpoint disappeared")
    end

    E.write("electric_apply",function(a)
        E.assertCityView()
        assert(a.city and E.path(E.city({}))==a.city, "wrong city")
        local s=toolState()
        assert(s.active and s.tool.ref==a.tool and s.panel==a.path and s.confirmable,
               "confirmation is no longer available")
        assert(a.source and a.target and a.source~=a.target and #s.actions==1 and
               s.actions[1].source==a.source and s.actions[1].target==a.target and
               (s.parent==a.source or s.parent==a.target), "line changed")
        local tool=mastTool(E.pc())
        if a.newMast then mastPreview(a,tool) else linePreview(a) end
        local ui=E.get("ui_observe")
        local found=false
        for _,r in ipairs(ui.nodes) do
            if r.shown and r.name=="AreaButton" and r.owner and ui.nodes[r.owner].path==a.path then
                assert(not found and r.enabled and r.visibilityAllowsHit and not r.obscuredBy
                    and not r.locked, "ambiguous or covered confirmation")
                found=true
            end
        end
        assert(found,"missing confirmation")
        local panel=tool.PowerNodeConfirmationTracker
        assert(E.class(panel)=="WBP_S3_PowerNodeConfirmationTracker_C")
        panel:BndEvt__WBP_S3_PowerNodeConfirmationTracker_AreaButton_K2Node_ComponentBoundEvent_1_OnButtonClickedEvent__DelegateSignature()
        return {pressed=true,source=a.source,target=a.target}
    end)
end
