-- Current UMG tree. A prior scan can suggest routes, never authorize input.
-- Dispatch receipts never imply that an action took effect.
return function(E)
local array, valid, path = E.array, E.valid, E.path
local districtPanel = "WBP_DistrictSectionPanelForTracker_SectionHolder_C"
local mapButton = "WBP_UtopiaCreator_MapSelectionSection_MapSelectionButton_C"
local community = "WBP_UtopiaCreator_Communities_CommunitySelectionButton_C"
local faction = "WBP_UtopiaCreator_Communities_StartingFactionCheckButton_C"
local tale = "WBP_UtopiaCreator_TaleSelectionButton_C"
local load = {WBP_GameplayLoadingScreen_C=true, WBP_InitializationLoadingScreen_C=true}
local wildPanels = {
    WBP_UnexploredTerritoryPanel_C=true, WBP_BasicStorySitePanel_C=true, WBP_DiggingSiteExpeditionPanel_C=true,
    WBP_OutpostConstructionFrostlandPanel_C=true, WBP_OutpostSettlementPanel_C=true,
    WBP_ColonyCreationNewPanel_C=true, WBP_WinterhomeCreationPanel_C=true,
    WBP_S2_IndependentColonyFrostlandPanel_C=true, WBP_S2_IndependentOutpostFrostlandPanel_C=true,
}
local trackers = {
    "WBP_FrostlandPin_C", "WBP_FL_ConstructionConfirmationButton_C", "WBP_TrailTracker_C",
    "WBP_S3_PowerNodeConfirmationTracker_C", "WBP_TeslaMastPowerGridNodeTracker_C",
    "WBP_S3_ElectricityMapMastTracker_C", "WBP_ChoristersTracker_C",
    "WBP_GhostsTracker_Shader_C", "WBP_LensesTracker_Shader_C",
    "WBP_FoodHeatLevelWarningTracker_C", "WBP_InactiveDistrictTracker_C",
    "WBP_AbilityTrackerElementWidget_C", "WBP_HeatLevelTracker_C", "WBP_PlagueTracker_C",
    "WBP_BatteryPowerGridNodeTracker_C", "WBP_PowerGridNodeTracker_C",
    "WBP_CommunityMovedInOrOutTracker_C", "WBP_DoomsayerGathering_Tracker_C",
}
-- Wake the ordinary viewport reader on an icon or notification transition.
-- Never present detached objects as text or choices without the full UI check.
local notices={
    "WBP_ChoristersTracker_C","WBP_GhostsTracker_Shader_C","WBP_LensesTracker_Shader_C",
    "WBP_GhostsMessage_C","WBP_AngryGhostsMessage_C","WBP_HappyGhostsMessage_C",
    "WBP_LensesMessageBig_C","WBP_LensesMessagesNew_C","WBP_NormalNotification_C",
    "WBP_BigNotification_Universal_C","WBP_BarkMessage_C","WBP_AngryBarkMessage_C",
}
local prior=""
function E.noticesChanged()
    local visible={}
    for _,name in ipairs(notices) do
        for _,w in ipairs(E.widgets(name)) do
            if valid(w) and w:IsVisible() and w:GetRenderOpacity()>0 then
                local ref=path(w)
                if ref:find("/Engine/Transient",1,true) then visible[#visible+1]=ref end
            end
        end
    end
    table.sort(visible)
    local key=table.concat(visible,"\n")
    local changed=key~=prior
    prior=key
    return changed
end
-- Names from the game's KBM component bindings. The method is derived from
-- the owner class *and* child name. The request never selects a Lua method.
local bound = {}
local function bind(owner, name, index, alias, pressed)
    local base = "WBP_" .. owner
    bound[base .. "_C." .. name] = {
        click = "BndEvt__" .. (alias and ("WBP_"..alias) or (base.."_"..name))
            .. "_K2Node_ComponentBoundEvent_" .. (index or 0) .. "_OnButtonClickedEvent__DelegateSignature",
        press = pressed and ("BndEvt__" .. base .. "_" .. name
            .. "_K2Node_ComponentBoundEvent_" .. pressed .. "_OnButtonPressedEvent__DelegateSignature")
    }
end
bind("UtopiaCreator_Communities_CommunitySelectionButton", "Button")
bind("UtopiaCreator_Communities_StartingFactionCheckButton", "Button")
bind("UtopiaCreator_Communities_StartingFactionSelectionSet", "AlternateSelectionLeftButton", 3)
bind("UtopiaCreator_Communities_StartingFactionSelectionSet", "AlternateSelectionRightButton")
bind("UtopiaCreator_TaleSelectionButton", "Button")
bind("UtopiaCreator_TopTabButton", "ClickableButton", 3)
bind("UtopiaCreator_RandomizeButton", "Button", 1)
bind("UtopiaCreator_ChallengeSection_DifficultyPresetButton", "Button", 2)
bind("UtopiaCreator_MapSelectionSection_MapSelectionButton", "AreaButton")
bind("GameplayLoadingScreen", "ContinueBackgroundButton", 4, "BlackoutWidget_ContinueBackgroundButton")
bind("InitializationLoadingScreen", "ContinueBackgroundButton", 4, "BlackoutWidget_ContinueBackgroundButton")
bind("ChoristersTracker", "LensesTrackerButton", 2, "P_LensesTracker_LensesTrackerButton", 3)
for _,c in ipairs({"GhostsTracker_Shader", "LensesTracker_Shader"}) do
    bind(c, "LensesTrackerButton", 2, "P_LensesTracker_Shader_LensesTrackerButton", 3)
end
bind("NewSmallMarker", "RemoveNotificationButton")
bind("GhostsOnlyButton", "ClickableButton")
bind("BarkMessage", "BarkTrackerButton")
bind("AngryBarkMessage", "BarkTrackerButton", 0, "BarkMessage_BarkTrackerButton")
bind("BigNotification_Research", "CloseNotificationButton", 0, "P_BigNotificationPanel_PXButton_139")
bind("BigNotification_Universal", "CloseNotificationButton", 0, "P_BigNotificationPanel_PXButton_139")
bind("TutorialNotification", "OpenNotificationButton", 1)
bind("AbilityTrackerElementWidget", "ClickableButton")
bind("CommunityMovedInOrOutTracker", "TrackerInteractivitButton")
bind("FactionPanel_TopRightCorner", "ClickableButton")
bind("UtopiaCornerstoneProgressCircular", "UtopiaButton", 1)
bind("CharterLawSelectionModal", "BGExitModalButton", 2)
bind("CentralNodeWidget", "ReadytoResearchButton")
bind("ResearchNode", "OpenTextButtonClickableAreaButton")
bind("IdeaTreeCurrentResearch", "OnHoverAreaButton")
bind("NavigationButtonElement", "NavigationButton")
bind("ResourceSlotContainer", "DisplayValueSwitchButton", 0, "ResourceSlotContainer_PXButton_62")
bind("ShelterResourceSlotContainer", "DisplayValueSwitchButton")
bind("HeatLevelTracker", "DecreaseHeatLevelButton", 1)
bind("HeatLevelTracker", "IncreaseHeatLevelButton", 0, "HeatLevelTracker_IncreaseHeatLevelButon")
bind("FrostlandUnit", "ScoutButton", 0, "FrostlandUnit_PXButton_38")
bind("FrostlandPin_CityColony_Button", "ButtonClickableAreaButton")
bind("FrostlandPin_Settlement_Button", "ButtonClickableAreaButton")
bind("S2_IndependentColonyFrostlandTracker", "ClickableButton")
bind("S2_IndependentColonyPin_Button", "ButtonClickableAreaButton", 0, "FrostlandPin_CityColony_Button_ButtonClickableAreaButton")
bind("S2_NegotationEntryButton", "ClickableButton", 1)
for _,c in ipairs({"BatteryPowerGridNodeTracker", "PowerGridNodeTracker", "TeslaMastPowerGridNodeTracker"}) do
    bind(c, "OpenPaintMode_Button")
end
for _,c in ipairs({"InactiveDistrictTracker", "FoodHeatLevelWarningTracker", "P_InactiveBuildingTracker",
    "DoomsayerGathering_Tracker", "ConstructionProgressbar", "C1_RecentAlphaChallenge_Tracker"}) do
    bind(c, "ClickableButton", 0, "InactiveDistrictTracker_ClickableButton")
end

local sliders = {
    WBP_WorkforceAllocationProgressbar_C={"WorkforceAllocationSlider", "HeatAllocationProgressbar_HeatAllocationSlider", true},
    WBP_HeatAllocationProgressbar_C={"HeatAllocationSlider", "HeatAllocationProgressbar_HeatAllocationSlider", true},
    WBP_TransferSlider_C={"Slider", "TransferSlider_ResourceSlider"},
    WBP_S2_TradePanel_ResourceSlider_C={"Slider", "TransferSlider_ResourceSlider"},
    WBP_S2_TroopsTransferPanel_Slider_C={"Slider", "TransferSlider_ResourceSlider"},
    WBP_UtopiaCreator_ChallengeSection_DifficultyAdjustmentSlider_C={"ValueSlider", "Slider_NewValue"},
}
local function layer(c)
    if c=="WBP_FadeWidget_C" then return 6 end
    if load[c] then return 5 end
    if c:match("ConfirmationDialog_C$") or c:match("ConfirmationModal_C$") or c:match("InputModal_C$") then return 4 end
    -- A standard notice sits above story choices, below explicit confirmation dialogs.
    -- Equal priorities would mark both the notice and the story as obscured.
    if c=="WBP_Modal_C" then return 3.5 end
    if c:match("Modal_C$") or c:match("LensesMessageBig_C$") or c:match("GhostsMessage_C$")
        or c:match("LensesMessagesNew_C$") or c=="WBP_MiniatureModalForSpecialBuildingSlot_C" then return 3 end
    if c=="WBP_PauseMenuPanel_C" or c:match("StorySitePanel_C$") or c=="WBP_DiggingSiteExpeditionPanel_C" then return 2 end
    if c=="WBP_IdeaTreeHub_C" then return 1 end
    return 0
end
E.surfaceLayer=layer
local function isRaw(r) return r.class=="PXButton" or r.class=="Button" end
local choiceDetails={
    WBP_FrostlandOpenTextButtonWithChoiceDescription_C="FrostlandOnHoverConsequencesTextElement",
    WBP_SettlementOpenTextButtonWithChoiceDescription_C="FrostlandOnHoverConsequencesTextElement",
    WBP_SmallOpenTextButtonWithChoiceDescription_C="LensesOnHoverConsequencesTextElement_widget",
}
local function asList(items)
    if type(items)=="table" then return items end
    local list={}
    E.each(items,function(v) list[#list+1]=v end)
    return list
end

-- An entry can be rebound in-place. Compare hierarchy, dynamic slot, selection,
-- visible captions and domain identities as well as its path on every dispatch.
local fields = {"class","name","slot","path","active","checkedPX","chosen","selectedPX","communitySelection",
    "startingFactionSelected","ability","abilityOwner","community","communityCity","communityAction","researchTopic",
    "law","policy","offer","faction","requiresHold","duration","value","boundEvent","district","item","wildRef"}
local function stamp(nodes, row, finish)
    local parts={}
    local function add(value)
        local s=tostring(value)
        parts[#parts+1]=#s..":"..s
    end
    local cur,scope=row,row
    while cur do
        for _,k in ipairs(fields) do
            local v=cur[k]
            if v~=nil then add(k); add(v) end
        end
        if cur.panel or cur.choice or (cur.listEntry and scope==row and not row.listEntry) then scope=cur end
        cur=nodes[cur.parent]
    end
    if not finish then return scope end
    local inactive=row.checkable and row.checkedPX~=nil and (row.checkedPX and "^Unchecked" or "^Checked")
    local i=scope.id
    while i<=finish[scope.id] do
        local n=nodes[i]
        if n.shown then
            if n.class=="WBP_CommunityPanelNew_C" and row.class=="WBP_FactionCommunityRatioElement_C"
                and row.community and row.communityCity then
                -- The HUD toggle owns an entire live panel. Keep its target, not its changing census.
                add(n.community); add(n.communityCity)
                i=finish[i]
            elseif inactive and n.owner==row.id and n.class=="WBP_IconWidget_C" and n.name:match(inactive) then
                -- Both icon layers can be visible during a crossfade. checkedPX selects the active one.
                i=finish[i]
            elseif n.choiceLabel then
                -- A hover swaps the caption for its bound preview. Compare the
                -- caption and terms in both states, without animated copies.
                add(n.choiceLabel)
                local preview=nodes[n.owner] and nodes[n.owner].preview
                if preview then
                    add(preview.description); add(preview.gameplay); add(preview.hasEconomy)
                    for _,v in ipairs(preview.amounts or {}) do add(v) end
                    for _,v in ipairs(preview.desires or {}) do add(v) end
                end
            elseif (n.name=="ButtonFixedText" or n.name=="SlotForConsequences")
                and nodes[n.owner] and nodes[n.owner].choiceLabel then
                i=finish[i]
            elseif n.text then add(n.text)
            elseif n.icon then
                -- Quest markers recreate their material on refresh. Keep price icons verbatim.
                local quest=nodes[n.owner].name=="QuestIcon"
                add(quest and n.icon:match("^(MID_.+)_%d+$") or n.icon)
            end
        end
        i=i+1
    end
    -- A compact comparison key, not an authorization token.
    local s,h=table.concat(parts),5381
    for i=1,#s do h=(h*33) ~ s:byte(i) end
    return ("%x"):format(h)
end

-- Guard hashing over the captured plain rows can run beside JSON encoding.
-- A press always computes its own comparison key in the dispatch frame.
local function candidate(r)
    return r.shown and r.path and (r.px or isRaw(r) or r.value~=nil or r.scroll~=nil or load[r.class])
end
function E.finishUI(ui)
    if not ui.ends then return end
    local finish=ui.ends
    ui.ends=nil
    for _,r in ipairs(ui.nodes) do
        if candidate(r) then r.guard=stamp(ui.nodes,r,finish) end
    end
end

local types={}
local function kind(w,class)
    if types[class] then return types[class] end
    local flags,c={},w:GetClass()
    while valid(c) do
        flags[E.name(c)]=true
        c=c:GetSuperStruct()
    end
    types[class]=flags
    return flags
end

-- Only cache candidates. A new subclass also invalidates its base lists,
-- including previously empty lists. Never cache visibility or a guard.
local cache={}
local tracking=NotifyOnNewObject~=nil
local native={PXTimeSubsystem=true,PXTemperatureComponent=true,
    PXConstructionComponent=true,PXAbsenceType=true}
if tracking then
    for name in pairs(native) do
        NotifyOnNewObject("/Script/Frostpunk2."..name,function()
            cache[name]=nil
            return false
        end)
    end
    NotifyOnNewObject("/Script/UMG.UserWidget",function(w)
        if next(cache) then
            local ok,flags=pcall(function() return kind(w,E.class(w)) end)
            if ok and flags.UserWidget then
                for name in pairs(flags) do cache[name]=nil end
            else cache={} end
        end
        return false
    end)
end
local function candidates(name)
    if not tracking then return FindAllOf(name) or {} end
    local list=cache[name]
    if list then
        for i,w in ipairs(list) do
            if not valid(w) or E.class(w)~=list.classes[i] then list=nil; break end
        end
    end
    if not list then
        cache[name]=nil
        local t=os.clock()
        list=FindAllOf(name) or {}
        if E.parts then
            E.parts[#E.parts+1]=("find.%s:%.1f"):format(name,1000*(os.clock()-t))
        end
        local classes={}
        for i,w in ipairs(list) do
            if not valid(w) then return list end
            classes[i]=E.class(w)
        end
        list.classes=classes
        cache[name]=list
    end
    return list
end
E.widgets=candidates
function E.worldInstances(name)
    if name:match("^WBP_") then return candidates(name) end
    -- Only reuse native classes whose exact notification path resolves.
    if native[name] and (cache[name] or valid(StaticFindObject("/Script/Frostpunk2."..name))) then
        return candidates(name)
    end
    return FindAllOf(name)
end

-- Cold discovery does not read values. Populate the expensive lists in
-- advance without carrying any partial observation into the actual read.
E.warm.ui_observe=trackers
function E.prepare(q,started)
    if not tracking then return true end
    if not q.warm then
        q.warm={}
        local function add(names)
            for _,name in ipairs(names or {}) do
                if not cache[name] then q.warm[#q.warm+1]=name end
            end
        end
        for _,k in ipairs(q.name=="sample" and q.args.names or {q.name}) do
            if k=="world" or k=="mortality" then add(notices) end
            add(E.warm[k])
        end
    end
    while #q.warm>0 do
        E.try(E.widgets,table.remove(q.warm))
        if os.clock()-started>=.012 then return false end
    end
    return true
end

-- Let UMG filter the viewport. Only the fallback enumerates every widget.
local function viewport()
    local widgets={}
    local class=StaticFindObject("/Script/UMG.UserWidget")
    assert(valid(class))
    E.cdo("WidgetBlueprintLibrary","UMG"):GetAllWidgetsOfClass(E.pc(),widgets,class,true)
    local roots={}
    E.each(widgets,function(w)
        assert(valid(w) and w:IsInViewport())
        roots[#roots+1]=w
    end)
    if #roots>0 then return roots end
end

local detachedClass={[districtPanel]=true,WBP_FL_TerritoryButton_C=true,
    WBP_ResearchNode_C=true,WBP_ResearchTopicSelectionPanelForTracker_C=true}
for _,name in ipairs(trackers) do detachedClass[name]=true end
for name in pairs(wildPanels) do detachedClass[name]=true end

local function promptRoot(spec,r,up)
    if spec.classes[r.class] or r.class=="WBP_UnnaturalDeathCounterWrapper_C"
        or r.name=="WeekNumberText" then return true end
    if up and spec.containers[up.name] and r.class:sub(1,4)=="WBP_" then return true end
    for suffix in pairs(spec.suffixes) do
        if r.class:sub(-#suffix)==suffix then return true end
    end
end

local function retainPrompts(out,detail)
    -- Preserve original IDs and the parent name used for generic modals.
    local keep,rows={},array()
    for _,i in ipairs(out.blockers) do keep[i]=true end
    for i in pairs(detail) do
        local parent=out.nodes[i].parent
        if parent then keep[parent]=true end
    end
    for i,r in ipairs(out.nodes) do
        if detail[i] or keep[i] or not r.parent then rows[#rows+1]=r end
    end
    out.nodes=rows
end

local lastRoutes
local function snapshot(action,prompts,restarted,instant)
    local resume=not instant and E.resume("uiResult")
    if resume then return resume(action,prompts) end
    local started=os.clock()
    local guide=E.writing and lastRoutes and lastRoutes(action)
    lastRoutes=nil
    local stack,open,watch,changed={},{},{},{}
    local sliced,split=E.cityMode and not guide and not instant,restarted
    local out={roots=array(),nodes=array(),failures=array(),pruned=0,
        requiresHold="unknown",unobstructed="unknown",blockers=array()}
    local nodes=out.nodes
    local objects,finish,raw,seen={},{},{},{}
    local detail,choiceBranch={},{}
    local game,research,loading,level=false,false,false,0
    local pausePages={}
    local function fail(id,field,why)
        out.failures[#out.failures+1]={node=id,field=field,reason=tostring(why or "unavailable")}
        if field=="classTree" or field=="visibility" or field=="opacity" or field=="activeChild"
            or field=="dynamic" or field=="children" or field=="displayedEntries" or field=="active"
            or field:match("^viewport%-") then out.partialTree=true end
    end
    local function read(id,field,fn)
        local ok,value=pcall(fn)
        if ok and value~=nil then return value end
        fail(id,field,value)
    end
    local function text(id,field,fn)
        local s=read(id,field,function()
            local v=fn()
            if type(v)=="string" then return v end
            return v:ToString()
        end)
        if not s or s=="" then return end
        if not utf8.len(s) then fail(id,field,"invalid UTF-8"); return end
        return s
    end
    local function previewRows(id,layout,field)
        local labels=array()
        local function add(entry)
            if valid(entry) and entry:IsVisible() then
                local value=text(id,field,function() return entry[field]:GetText() end)
                labels[#labels+1]=value or false  -- icon only or unreadable
            end
        end
        local count=layout:GetChildrenCount()
        if count==0 then E.each(layout:GetChildWidgets(),add)
        else for i=0,count-1 do add(layout:GetChildAt(i)) end end
        if #labels>0 then return labels end
    end
    local function inspect(w,r,t)
        local id,c=r.id,r.class
        if t.UserWidget or isRaw(r) or t.Slider or t.ScrollBox or c=="PXInfiniteScrollBox" or t.ListViewBase then
            r.path=path(w)
            objects[id]=w
            seen[r.path]=true
        end
        if c=="PXImage" and r.owner and nodes[r.owner].class=="WBP_IconWidget_C" then
            r.icon=E.try(function()
                local asset=w.Brush.ResourceObject
                if valid(asset) then return E.name(asset) end
            end)
        end
        if t.TextBlock or t.RichTextBlock then
            r.text=text(id,"text",function() return w:GetText() end)
        elseif t.CheckBox then
            r.checked=read(id,"checked",function() return w:IsChecked() end)
        elseif t.ProgressBar then
            r.percent=read(id,"percent",function() return w.Percent end)
        elseif t.Slider then
            r.value=read(id,"value",function() return w:GetValue() end)
            r.min,r.max,r.locked,r.step=w.MinValue,w.MaxValue,w.Locked,w.StepSize
        elseif t.ScrollBox and c~="PXInfiniteScrollBox" then
            r.scroll=read(id,"scroll",function() return w:GetScrollOffset() end)
            r.scrollEnd=read(id,"scrollEnd",function() return w:GetScrollOffsetOfEnd() end)
        elseif t.ComboBoxString then
            r.selected=read(id,"selected",function() return w:GetSelectedIndex() end)
            r.optionCount=read(id,"optionCount",function() return w:GetOptionCount() end)
            if r.selected and r.selected>=0 then
                r.selectedText=text(id,"selectedText",function() return w:GetOptionAtIndex(r.selected) end)
            end
        end
        if read(id,"hovered",function() return w:IsHovered() end) then r.hovered=true end
        -- An inactive option can leave only its canvas hovered. The live button
        -- already owns the formatted failure text, even before cursor entry.
        if r.hovered or (choiceBranch[id] and (t.PXButtonUserWidget or isRaw(r))) then
            local tip=text(id,"tooltip",function() return w.ToolTipText end)
            if r.hovered then r.tooltip=tip end
            if choiceBranch[id] then r.controlTip=tip end
        end
        local field=choiceDetails[c]
        if choiceBranch[id] and (r.name=="MinimalOpenTextButton_widget" or r.name=="SmallOpenTextButton_widget") then
            -- The button swaps its caption for a preview on hover.
            r.choiceLabel=text(id,"choiceLabel",function() return w.ButtonFixedText:GetText() end)
        end
        if field then
            local hint=E.try(function() return w[field] end)
            if valid(hint) then
                -- Only the hover preview bound to this visible entry. Never
                -- initialize a widget or search pooled/hidden choices.
                r.preview={
                    description=text(id,"description",function() return hint.ConsequenceText:GetText() end),
                    gameplay=text(id,"gameplay",function() return hint.GameplayConsequenceText:GetText() end),
                    hasEconomy=E.try(function() return not hint.GameplayEffectsEconomicLayout:IsEmpty() end),
                }
                if r.preview.hasEconomy then
                    r.preview.amounts=E.try(function()
                        return previewRows(id,hint.GameplayEffectsEconomicLayout.EconomyLayout,"EntryText")
                    end)
                end
                if c=="WBP_SmallOpenTextButtonWithChoiceDescription_C" then
                    r.preview.desires=E.try(function()
                        return previewRows(id,hint.DesireLayout.DesireDynamicLayout,"DesireNameText")
                    end)
                end
            end
        end
        local caption=(r.text or "").." "..(r.tooltip or "")
        if caption:find("长按",1,true) or caption:lower():match("%f[%a]hold%f[%A]") then r.holdHint=true end
        if c=="WBP_UnexploredTerritoryPanel_C" then
            r.wildRef=E.try(function() if valid(w.TerritoryComponent) then return path(w.TerritoryComponent) end end)
        end
        if t.PXButtonUserWidget then
            r.px=true
            local owner=nodes[r.owner]
            if r.name=="CircularIconHUDButton" and r.path:find("GoToFrostlandButtonContainer",1,true) then
                out.frostland=w:IsChecked()
            elseif owner and owner.class=="WBP_FL_TerritoryButton_C" and r.name=="TerritoryButton" then
                r.wildRef=E.try(function()
                    local territory=objects[r.owner].TerritoryComponent
                    if valid(territory) then return path(territory) end
                end)
            elseif owner and owner.class=="WBP_FrostlandPin_C" then
                r.wildRef=E.try(function()
                    local pin=objects[r.owner]
                    if not valid(pin.CurrentFrostlandTrackerPin) or path(pin.CurrentFrostlandTrackerPin)~=r.path then return end
                    local site=E.try(function() return pin.SiteComponent end)
                    if not valid(site) then site=pin.CurrentSite end
                    if valid(site) then return path(site) end
                end)
            end
            r.checkable=w.Checkable
            r.activePX=read(id,"activePX",function() return w:IsActive() end)
            r.checkedPX=read(id,"checkedPX",function() return w:IsChecked() end)
            r.selectedPX=read(id,"selectedPX",function() return w:GetIsSelected() end)
            if t.PXHoldableButtonWidget then
                r.holdClass="PXHoldableButtonWidget"
                r.requiresHold=read(id,"hold",function() return w:GetIsHoldable() end)
                r.held=read(id,"held",function() return w:GetIsHeld() end)
                if r.requiresHold then r.duration=read(id,"duration",function() return w.HoldDurationThreshold end) end
            end
            if t.PXAbilityWidget then
                local comp=w.currentAbilityComponent
                r.abilityWidget=true
                if valid(comp) then
                    r.ability=read(id,"ability",function()
                        local a=comp:GetAbilityType()
                        if valid(a) then return E.name(a) end
                    end)
                    r.abilityOwner=read(id,"abilityOwner",function()
                        local o=comp:GetAbilityHolderOwner()
                        if valid(o) then return path(o) end
                    end)
                    r.cooldown=read(id,"cooldown",function() return w:GetCooldownProgress() end)
                    r.abilityDuration=read(id,"abilityDuration",function() return w:GetDurationProgress() end)
                end
            end
            if c==community then r.locked,r.communitySelection=w.Locked,w.Selected
            elseif c==tale then
                r.locked,r.chosen=w.Locked,w.Selected
                r.paywalled,r.available=w.IsPaywalled,w.Available
            elseif c==mapButton then
                -- Also false on playable 1.7 maps. Keep the raw field for inspection.
                r.available,r.entitled=w.Available,w.IsPlayerEntitledToMap
            elseif c==faction then
                local locked=E.try(function() return w.Locked end)
                local selected=E.try(function() return w.Selected end)
                if type(locked)=="boolean" then r.locked=locked end
                if type(selected)=="boolean" then r.startingFactionSelected=selected end
            end
        elseif isRaw(r) and r.owner then
            local parent=nodes[r.owner]
            local b=bound[parent.class.."."..r.name]
            if b then r.boundEvent=b.click end
            local list=raw[r.owner] or {}
            list[#list+1]=r
            raw[r.owner]=list
        end
        if c=="WBP_ChoristersTracker_C" or c=="WBP_LensesTracker_Shader_C" or c=="WBP_GhostsTracker_Shader_C" then
            r.almostTimeout=E.try(function()
                local anim=w.Tracker_AlmostTimeout
                if valid(anim) then return w:IsAnimationPlaying(anim) end
            end)
        end
        if E.energyTracker and (c=="WBP_HeatLevelTracker_C" or c=="WBP_BatteryPowerGridNodeTracker_C"
            or c=="WBP_PowerGridNodeTracker_C" or c=="WBP_TeslaMastPowerGridNodeTracker_C") then
            local _,err=E.try(E.energyTracker,w,r)
            if err then fail(id,"district",err) end
        end
        if E.politicalWidget and (t.UserWidget or isRaw(r)) then E.politicalWidget(w,r,t) end
    end

    local function enabled(w,r)
        local up=nodes[r.parent]
        -- On a prompt read, query ancestors only for branches we report.
        if prompts and up and up.selfEnabled==nil then enabled(objects[up.id],up) end
        r.selfEnabled=read(r.id,"enabled",function() return w:GetIsEnabled() end)
        if r.selfEnabled==false or (up and up.enabled==false) then r.enabled=false
        elseif r.selfEnabled and (not up or up.enabled) then r.enabled=true end
        if r.enabled==false then r.availability="disabled" end
    end
    local function visit(w,parent,window,owner,slot,blocked,entry,route)
        if not valid(w) then fail(parent,"child","invalid child "..tostring(slot)); return end
        local id=#nodes+1
        local r={id=id,parent=parent,window=window or id,owner=owner,slot=slot,listEntry=entry,
            name=E.name(w),class=E.class(w),availability="unknown"}
        if route and (route.name~=r.name or route.class~=r.class) then route=nil end
        if route and not route.keep then return end
        nodes[id]=r
        local up=nodes[parent]
        choiceBranch[id]=choiceBranch[parent] or choiceDetails[r.class]
            or r.class=="WBP_S3_DialogueChoiceButtonContainer_C" or r.class=="WBP_DilemmaSiteChoicesWidget_C"
            or r.class=="WBP_FL_AdditionalChoicesList_C" or r.class:match("Modal_C$")
            or r.class:match("ConfirmationDialog_C$")
        if prompts then detail[id]=detail[parent] or promptRoot(prompts,r,up) end
        if not parent then
            out.roots[#out.roots+1]=id
            r.path=path(w)
        end
        local v=read(id,"visibility",function() return w:GetVisibility() end)
        r.visibility=v
        if sliced and (v==1 or v==2) then watch[id]=w end
        if v==1 or v==2 then r.shown=false; out.pruned=out.pruned+1; return end
        if v~=0 and v~=3 and v~=4 then fail(id,"visibility","unknown enum"); return end
        local alpha=read(id,"opacity",function() return w:GetRenderOpacity() end)
        if not alpha then return end
        if alpha<=0 then watch[id]=w; r.shown=false; out.pruned=out.pruned+1; return end
        r.shown=true
        if sliced or prompts then objects[id]=w end
        r.visibilityAllowsHit=not blocked and v==0
        local t=read(id,"classTree",function() return kind(w,r.class) end)
        if not t then r.shown=nil; return end
        -- Walk exactly the same visible structure even for a monitor read.
        -- Keep owners for site IDs, and deduplicate detached HUD trackers.
        if not prompts or detail[id] or r.name=="CircularIconHUDButton" then
            enabled(w,r)
            inspect(w,r,t)
        elseif detachedClass[r.class] then
            seen[path(w)]=true
        end
        if owner and nodes[owner].class==faction and r.name=="LockedImage" then nodes[owner].locked=true end
        if r.class=="WBP_KBM_GameplayScreen_C" then game=true end
        if r.class=="WBP_IdeaTreeHub_C" then research=true end
        if load[r.class] then loading=true end
        if r.class:match("ButtonWithChoiceDescription_C$") then r.choice=true end
        r.wildPanel=wildPanels[r.class]
        local nlayer=r.wildPanel and 2 or layer(r.class)
        -- The pause canvas visits pause, save/load and settings in stacking order.
        -- Lower pages remain shown even when the player cannot reach them.
        if up and up.name=="PauseMenuScreensContainer" and slot>=0 and slot<=2 then
            local previous=pausePages[parent]
            if previous then
                for i=previous,finish[previous] do nodes[i].coveredPage=true end
                if level==2 then
                    for i,b in ipairs(out.blockers) do
                        if b==previous then table.remove(out.blockers,i); break end
                    end
                end
            end
            pausePages[parent]=id
            nlayer=2
        end
        if nlayer>0 then
            if nlayer>level then level=nlayer; out.blockers=array() end
            if nlayer==level then out.blockers[#out.blockers+1]=id end
            if nlayer>1 then r.panel=true end
        end
        local base=#stack+1
        local function child(obj,index,dynamic,offset)
            if not open[id] then
                open[id]=w
                table.insert(stack,base,function() finish[id]=#nodes; open[id]=nil end)
                base=base+1
            end
            local branch=route and route.children and route.children[index]
            table.insert(stack,base,function()
                local row=visit(obj,id,r.window,t.UserWidget and id or owner,index,blocked or v==3,dynamic,branch)
                if row then row.offset=offset end
            end)
        end
        if t.PXWeakContentWidgetPanel then
            local item=read(id,"weak-content",function() return w:GetContentUserWidget() end)
            if valid(item) then child(item,"content",true) end
            local ref=valid(item) and path(item)
            changed[id]=function()
                local now=valid(w) and w:GetContentUserWidget()
                return not valid(w) or (valid(now) and path(now))~=ref
            end
        elseif t.UserWidget then
            local root=read(id,"WidgetTree.RootWidget",function() return w.WidgetTree.RootWidget end)
            if root then child(root,"root") end
        elseif t.WidgetSwitcher then
            local i=read(id,"active",function() return w:GetActiveWidgetIndex() end)
            r.active=i
            watch[id]=w
            if i and i>=0 then
                local obj=read(id,"activeChild",function() return w:GetChildAt(i) end)
                if obj then child(obj,i) end
            end
        elseif t.ListViewBase then
            local list=read(id,"displayedEntries",function() return asList(w:GetDisplayedEntryWidgets()) end)
            for i,item in ipairs(list or {}) do child(item,i-1,true) end
        elseif t.PanelWidget then
            local n=read(id,"children",function() return w:GetChildrenCount() end)
            local slots=(t.PXDynamicLayout or t.NamedSlot) and {}
            changed[id]=function()
                if not valid(w) or w:GetChildrenCount()~=n then return true end
                if r.dynamic==0 then return #asList(w:GetChildWidgets())>0 end
                for i,ref in pairs(slots or {}) do
                    local item=w:GetChildAt(i)
                    if not valid(item) or path(item)~=ref then return true end
                end
            end
            if t.PXDynamicLayout and n==0 then
                local dyn=read(id,"dynamic",function() return asList(w:GetChildWidgets()) end)
                r.dynamic=#(dyn or {})
                for i,item in ipairs(dyn or {}) do
                    local obj=E.try(function() return item:get() end) or item
                    if r.name=="MapSelectionEntriesRadioLayout" then
                        local offset=read(id,"scroll",function()
                            return w:GetParent():GetWidgetScrollOffsetFromViewCenter(obj)
                        end)
                        r.offsets=r.offsets or array()
                        r.offsets[i]=offset or false
                        if offset and math.abs(offset)<1000 then
                            child(obj,i-1,true,offset)
                        end
                    else child(obj,i-1,true) end
                end
            end
            for i=0,(n or 0)-1 do
                local obj=read(id,"child-"..i,function() return w:GetChildAt(i) end)
                if slots and valid(obj) then slots[i]=path(obj) end
                if obj then child(obj,i,t.PXDynamicLayout or nil) end
            end
        end
        if not open[id] then finish[id]=id end
        return r
    end
    local roots,why=E.try(viewport)
    local found
    if not roots then
        E.log("viewport fallback "..(why or "no viewport roots"))
        found=read(nil,"UserWidget",function() return FindAllOf("UserWidget") or {} end)
        out.instances=#(found or {})
    end
    local beforeTree=os.clock()
    local function queueRoot(w,tracker)
        table.insert(stack,1,function()
            if tracker and (not valid(w) or not w:IsVisible() or seen[path(w)]) then return end
            local row=visit(w,nil,nil,nil,nil,nil,nil,guide and guide[path(w)])
            if row and tracker then row.tracker=true end
        end)
    end
    for i,w in ipairs(roots or found or {}) do
        if roots then queueRoot(w)
        elseif valid(w) then
            if read(nil,"viewport-"..i,function() return w:IsInViewport() end) then queueRoot(w) end
        else fail(nil,"instance-"..i,"invalid widget") end
    end
    local function detached(name)
        for _,w in ipairs(E.widgets(name)) do
            if valid(w) and w:IsVisible() and path(w):find("/Engine/Transient",1,true)==1 then queueRoot(w,true) end
        end
    end
    local function trackersForView()
        if #out.roots==0 then fail(nil,"roots","no viewport roots resolved") end
        if game and not loading then
            local d=E.try(function() return E.cdo("PXSelectionUtils"):GetSelectedDistrict(E.pc()) end)
            if valid(d) then out.selectedDistrict=path(d); detached(districtPanel) end
            for _,cls in ipairs(trackers) do detached(cls) end
            if out.frostland then
                detached("WBP_FL_TerritoryButton_C")
                -- Reusable panels may be outside the viewport tree. Only follow a
                -- current panel pause, never open or initialize a pooled widget.
                local clock=E.try(E.clockOrNil)
                for _,name in ipairs(clock and clock.pauseReasons or {}) do
                    if wildPanels[name] then detached(name) end
                end
            end
            if research then
                detached("WBP_ResearchNode_C")
                detached("WBP_ResearchTopicSelectionPanelForTracker_C")
            end
        end
    end
    table.insert(stack,1,trackersForView)
    -- Rebuild the target scope, covering panels and changed branches at dispatch.
    local function routes()
        local byPath,plan,index={}, {}, {}
        local function keep(b,full)
            if full then b.children=nil end
            while b and not b.keep do b.keep=true; b=b.up end
        end
        for i,r in ipairs(nodes) do
            local up=plan[r.parent]
            local b={name=r.name,class=r.class,up=up,children={}}
            plan[i]=b
            if up then up.children[r.slot]=b else index[r.path]=b end
            if r.path then byPath[r.path]=byPath[r.path]~=nil and 0 or i end
            local t=types[r.class] or {}
            if r.panel or layer(r.class)>0 or r.name=="CircularIconHUDButton"
                or r.class=="WBP_KBM_GameplayScreen_C" or r.name=="PauseMenuScreensContainer"
                or (r.shown and (t.ListViewBase or (r.dynamic or 0)>0)) then keep(b) end
        end
        return function(a)
            local target=a and nodes[byPath[a.path]]
            if a and not target then return end
            if target then keep(plan[stamp(nodes,target).id],true) end
            for i,dirty in pairs(changed) do if dirty() then keep(plan[i],true) end end
            for i,w in pairs(watch) do
                local r=nodes[i]
                if not valid(w) or w:GetVisibility()~=r.visibility or (r.active and w:GetActiveWidgetIndex()~=r.active)
                    or (not r.shown and r.visibility~=1 and r.visibility~=2 and w:GetRenderOpacity()>0) then keep(plan[i],true) end
            end
            for i,r in ipairs(nodes) do
                if not a and (r.name=="Mouse Tracker Container Panel" or r.class=="WBP_S3_PowerNodeConfirmationTracker_C") then keep(plan[i],true) end
                if ((a and a.focus) or E.writing=="player_key") and r.shown
                    and (not valid(objects[i]) or objects[i]:IsHovered()) then keep(plan[i]) end
            end
            return index
        end
    end
    local function complete()
        local target
        for _,r in ipairs(nodes) do
            if candidate(r) then
                local root=nodes[r.window]
                if root.class==districtPanel then r.district=out.selectedDistrict end
                local current,under=r,{}
                while current do
                    under[current.id]=true
                    if current.class==mapButton then r.offset=current.offset end
                    if current.class=="WBP_FL_ConstructionConfirmationButton_C" then r.trailPreview=true end
                    if current.district then r.district=current.district end
                    current=nodes[current.parent]
                end
                for _,block in ipairs(out.blockers) do
                    if not under[block] then
                        local ownResearch=root.tracker and root.class:find("Research",1,true)
                        if not (level==1 and ownResearch) then r.obscuredBy=block end
                    end
                end
                if r.px or load[r.class] then
                    local controls=raw[r.id] or {}
                    if #controls==1 then
                        local b=controls[1]
                        r.inner=b.id
                        r.innerEnabled=b.enabled and b.visibilityAllowsHit or false
                        r.boundEvent=b.boundEvent
                    end
                    if r.class==mapButton then
                        for i=r.id+1,finish[r.id] do
                            local n=nodes[i]
                            if n.owner==r.id then
                                if n.name=="LockSymbolImage" then r.locked=n.shown end
                                if n.name=="DLCPaywallInfo_MapSelection" then r.paywalled=n.shown end
                            end
                        end
                    elseif r.class==faction and r.locked==nil then
                        for i=r.id+1,finish[r.id] do
                            local n=nodes[i]
                            if n.owner==r.id and n.name=="LockedImage" and n.shown==false then r.locked=false end
                        end
                    end
                end
                if action and ((action.path and action.path==r.path)
                    or (instant and not action.path and r.name=="PauseButton" and r.px)) then
                    r.guard=stamp(nodes,r,finish)
                    assert(not target,"ambiguous control path")
                    target=r
                end
            end
        end
        if prompts then retainPrompts(out,detail)
        elseif not action then out.ends=finish end
        if sliced and not out.partialTree then lastRoutes=routes() end
        if split and E.writing then
            assert(not out.partialTree,"incomplete UI traversal")
            assert(not action or target,"control changed or missing")
            E.defer("uiResult",snapshot)
        end
        return out,target,objects,finish
    end
    E.parts[#E.parts+1]=("%s:%.1f"):format(roots and "native" or "all",1000*(beforeTree-started))
    local elapsed=beforeTree-started
    local function record()
        local cost=os.clock()-beforeTree
        elapsed=elapsed+cost
        E.parts[#E.parts+1]=("tree:%.1f"):format(1000*cost)
    end
    local function context()
        local t=E.frameClock
        local u=E.cdo("PXSelectionUtils")
        local c,d=u:GetCurrentCity(E.pc()),u:GetSelectedDistrict(E.pc())
        return table.concat({path(E.pc()),valid(c) and path(c) or "",valid(d) and path(d) or "",
            t and table.concat(t.pauseReasons,"|") or ""},";")
    end
    local initial=sliced and context()
    local function current(done)
        if initial~=context() then return false end
        if done and roots then
            for i,r in ipairs(nodes) do
                if r.shown~=nil and (layer(r.class)>0 or wildPanels[r.class]) then
                    local w=watch[i] or objects[i]
                    if not valid(w) or w:GetVisibility()~=r.visibility
                        or (r.visibility~=1 and r.visibility~=2 and (w:GetRenderOpacity()>0)~=r.shown) then return false end
                end
            end
            local live=E.try(viewport)
            if not live or #live~=#roots then return false end
            for i,w in ipairs(live) do
                if not valid(roots[i]) or path(w)~=path(roots[i]) then return false end
            end
        end
        for i,w in pairs(open) do
            local r=nodes[i]
            if not valid(w) or w:GetVisibility()~=r.visibility or w:GetRenderOpacity()<=0 or (changed[i] and changed[i]())
                or (r.active and w:GetActiveWidgetIndex()~=r.active) then return false end
        end
        return true
    end
    local function walk()
        while true do
            if sliced and E.budget(#stack==0 and .009 or .017) then
                split=true
                record()
                E.defer("uiScan",function()
                    beforeTree=os.clock()
                    if not current() then return snapshot(action,prompts,true) end
                    return walk()
                end)
            end
            if #stack==0 then break end
            table.remove(stack)()
        end
        if split and not current(true) then return snapshot(action,prompts,true) end
        local u,r,o,f=complete()
        record()
        out.scanMs=math.floor(1000*elapsed)
        return u,r,o,f
    end
    return walk()
end

local function checkControl(r,hold)
    assert(r and r.enabled and r.shown and not r.obscuredBy,"disabled or covered")
    assert(not r.locked and not r.paywalled and r.available~=false,"locked")
    if r.class==mapButton then
        assert(r.available and r.locked==false and r.paywalled==false,"map availability unconfirmed")
        assert(r.offset and math.abs(r.offset)<125,"map not centered")
    elseif r.class==tale then
        assert(r.locked==false and r.paywalled==false and r.available,"tale not available")
    elseif r.class==community or r.class==faction then
        assert(r.locked==false,"selection lock unknown")
    end
    if r.abilityWidget then assert(r.ability and r.abilityOwner,"ability identity unavailable") end
    if r.px then
        assert(r.activePX and r.checkedPX~=nil and r.selectedPX~=nil,"inactive or unknown")
        if r.holdClass then assert(r.requiresHold~=nil and r.held==false,"hold state unavailable") end
    end
    assert((r.requiresHold==true)==(hold==true),"wrong trigger for hold state")
end

local function drag(a,u,r,w,objects)
    local v=a.slider
    assert(r.visibilityAllowsHit and r.locked==false and r.value==a.old and r.value~=v,"slider state changed")
    local owner=u.nodes[r.owner]
    local def=owner and sliders[owner.class]
    assert(def and r.name==def[1],"no supported slider binding")
    if def[3] then
        assert(a.district and u.selectedDistrict==a.district,"district changed")
        if r.name=="WorkforceAllocationSlider" then assert(v%1==0,"integer workforce only") end
    end
    assert(type(v)=="number" and v>=r.min and v<=r.max and r.step>0,"slider range")
    local n=(v-r.min)/r.step
    assert(math.abs(n-math.floor(n+0.5))<0.001,"slider step")
    local bar=objects[owner.id]
    assert(valid(bar) and path(w:GetOuter():GetOuter())==owner.path,"slider parent changed")
    local method="BndEvt__WBP_"..def[2].."_K2Node_ComponentBoundEvent_0_OnFloatValueChangedEvent__DelegateSignature"
    assert(bar[method],"missing UI binding")
    w:SetValue(v)
    assert(valid(bar) and valid(w) and math.abs(w:GetValue()-v)<0.0001,"slider did not move")
    bar[method](bar,v)
    return {event="OnFloatValueChanged",path=r.path,value=v}
end

-- Release the original control even if its panel is now covered. Do not
-- dispatch into a replacement with the same name.
local serial,last=0,nil
local function schedule(r,control,ms,hover)
    serial=serial+1
    local state={id=serial,path=r.path,class=r.class,delayMs=ms,pending=true}
    last=state
    local started=os.clock()
    E.after(ms,function(stopped)
        if stopped then
            state.interrupted=true
            state.elapsedMs=math.ceil((os.clock()-started)*1000)
            if not hover then state.thresholdReached=state.elapsedMs>=ms-80 end
        end
        local ok,why=pcall(function()
            if not valid(control) or E.class(control)~=state.class or path(control)~=state.path then
                state.gone=true
                return
            end
            if hover then control:OnButtonUnhovered() else control:OnButtonReleased() end
            state.released=true
        end)
        state.pending=false
        if stopped then
            E.log("Stop during gesture "..state.id.." elapsedMs="..state.elapsedMs
                .." thresholdReached="..tostring(state.thresholdReached)
                .." released="..tostring(state.released).." retired="..tostring(state.gone))
        end
        if not ok then state.error=tostring(why); E.log("Gesture release failed: "..state.error) end
    end)
    return state.id
end
E.read("gesture",function(a)
    assert(last and last.id==a.id,"gesture superseded")
    local result={}
    for k,v in pairs(last) do result[k]=v end
    return result
end)
local function dispatch(a,mode,beforePause)
    assert(not last or not last.pending,"previous gesture still active")
    local u,r,objects,finish=snapshot(a,nil,nil,beforePause)
    assert(not E.stopped(),"operator stop")
    assert(not u.partialTree,"incomplete UI traversal")
    if beforePause then
        -- A modal can hide the HUD before its choice. Match the single live
        -- pause button in this frame without consuming a pending UI read.
        assert(r and r.name=="PauseButton" and r.px and r.checkedPX==false
            and not r.coveredPage and #u.blockers==0,"pause control changed or covered")
    else
        assert(r and r.path and r.guard and r.guard==a.guard,"control changed or missing")
    end
    -- The 1.7 main menu has a gameplay clock. Use the same live tree as the press.
    if mode=="menu" and not a.continueLoad then
        local menu=false
        for _,n in ipairs(u.nodes) do
            if n.shown then
                assert(not load[n.class] and n.class~="WBP_KBM_GameplayScreen_C"
                    and n.name~="WeekNumberText" and n.name~="ChoristerMessageContentText",
                    "expected main menu")
                if n.window==r.window and (n.class=="WBP_KBM_MainMenuScreen_C"
                    or n.class:match("^WBP_UtopiaCreator_")) then menu=true end
            end
        end
        assert(menu,"expected main menu or Utopia Builder control")
    end
    local w=objects[r.id]
    assert(valid(w) and not r.obscuredBy,"control invalid or covered")
    if a.focus then E.guardWild(a.focus,u,r) end
    if a.district then assert(u.selectedDistrict==a.district,"district changed") end
    if a.selection then
        local key=next(a.selection)
        assert((key=="site" or key=="territory") and not next(a.selection,key),"one wilds selection required")
        local selected=E.get("wild_selection")
        assert(type(a.selection[key])=="string" and selected[key]==a.selection[key]
            and (key~="territory" or not selected.site),"wilds selection changed")
    end
    local modes=0
    for _,key in ipairs({"scroll","slider","hover","hold","full","continueLoad"}) do
        if a[key] then modes=modes+1 end
    end
    assert(modes<=1 and (not a.event or modes==0 or a.continueLoad),"incompatible gestures")
    local nodes=u.nodes
    if a.scroll then
        assert(r.enabled,"disabled scroll target")
        if r.class==mapButton then
            assert(r.offset and nodes[r.parent].name=="MapSelectionEntriesRadioLayout","not a map entry")
            local panel=objects[nodes[r.parent].parent]
            assert(valid(panel) and E.class(panel)=="PXInfiniteScrollBox","wrong map scroller")
            panel:ScrollWidgetIntoView(w,true,2,0.0)
        else
            assert(type(a.scroll)=="number" and r.scroll and r.scrollEnd and a.old==r.scroll,"scroll offset changed")
            assert(a.scroll>=0 and a.scroll<=r.scrollEnd and a.scroll~=r.scroll,"scroll range")
            w:SetScrollOffset(a.scroll)
        end
        return {scrolled=true,path=r.path}
    end
    if a.hover then
        assert(r.px and not r.hovered and r.inner and nodes[r.inner].visibilityAllowsHit,"invalid hover")
        local id=schedule(r,w,1600,true)
        w:OnButtonHovered()
        return {event="OnButtonHovered",path=r.path,gesture=id,delayMs=1600}
    end
    checkControl(r,a.hold)
    if a.slider~=nil then return drag(a,u,r,w,objects) end
    local owner,button=r,nodes[r.inner]
    if isRaw(r) then
        owner,button=nodes[r.owner],r
        assert(a.event and owner and not owner.px and not load[owner.class],"use the owning control")
        checkControl(owner,false)
    end
    assert(button and button.enabled and button.visibilityAllowsHit and button.owner==owner.id,"no unambiguous live inner button")
    local inner=objects[button.id]
    assert(valid(inner) and inner:GetIsEnabled() and inner:GetVisibility()==0,"inner control unavailable")
    if a.abilityRef then
        -- Validate the live ability before using the standard full gesture below.
        -- Calling BP_OnClicked alone leaves emergency shifts idle.
        assert(r.class=="WBP_AbilityButton_C" and r.abilityWidget and r.px and modes==0
            and not a.event and not r.coveredPage and a.district and r.district==a.district
            and nodes[r.window].class==districtPanel,"expected selected district ability button")
        local c=w.currentAbilityComponent
        assert(valid(c) and path(c)==a.abilityRef and w:ShouldButtonBeActive(),"ability changed or unavailable")
        local actor=c:GetAbilityHolderOwner()
        assert(valid(actor) and path(actor)==a.abilityOwner and a.abilityOwner==r.abilityOwner,
            "ability owner changed")
        local active=E.cdo("PXAbilityUtils"):IsActorAbilityActive(E.pc(),actor,c:GetAbilityType())
        assert(active==a.wasActive and (not r.checkable or r.checkedPX==active),
            "ability state changed or out of sync. Inspect before further input")
    end
    local trailPanel=r.trailPreview
    if trailPanel or a.trail then
        assert(trailPanel and r.name=="Icon_Button" and a.trail,"trail preview required")
        local t=E.get("trail_tool")
        assert(t.active and t.started and t.canBuild and t.ref and t.ref==a.trail.ref
            and t.chunks==a.trail.chunks and t.type==a.trail.type and t.city==a.trail.city
            and t.visual and t.visual==a.trail.visual and t.panel and t.panel==a.trail.panel
            and r.path:find(t.panel..".",1,true) and t.marker and a.trail.marker
            and math.abs(t.marker.X-a.trail.marker.X)<.01 and math.abs(t.marker.Y-a.trail.marker.Y)<.01,
            "trail changed")
    end
    if load[owner.class] then
        assert(a.continueLoad and button.name=="ContinueBackgroundButton","explicit continue required")
        local ready=false
        for i=r.id,finish[r.id] do
            local n=nodes[i]
            if n.shown and n.name=="KBM_PressText" and n.text and n.owner
                and nodes[n.owner].name=="LoadingScreen_ContinueWidget" then ready=true end
        end
        assert(ready,"not ready to continue")
        if owner.class=="WBP_GameplayLoadingScreen_C" then
            E.loadSpace()
            return {event="Space",path=r.path}
        end
    else assert(not a.continueLoad,"not a loading screen") end
    if a.event or a.continueLoad or owner.class==mapButton then
        local b=bound[owner.class.."."..button.name]
        assert(b and (not a.event or b.click==a.event),"unmatched component binding")
        local widget=objects[owner.id]
        assert(valid(widget) and widget[b.click],"missing binding")
        if b.press then
            widget[b.press](widget)
            -- Press can open the event and retire its tracker. Let choose verify the new window.
            if not (valid(widget) and valid(inner) and inner:GetIsEnabled() and inner:IsVisible()) then
                return {event=b.press,path=r.path}
            end
        end
        widget[b.click](widget)
        return {event=b.click,path=r.path}
    end
    assert(r.px,"not a PX button")
    if a.hold then
        assert(r.duration and r.duration>0,"unknown hold duration")
        local ms=math.ceil(r.duration*1000)+80
        local id=schedule(r,w,ms,false)
        w:OnButtonPressed()
        return {event="OnButtonPressed",gesture=id,delayMs=ms,path=r.path}
    end
    if a.full or a.abilityRef then
        w:OnButtonPressed()
        assert(valid(w),"control retired on press")
        w:OnButtonReleased()
        assert(valid(w) and valid(inner) and w:IsVisible() and w:GetIsEnabled() and w:IsActive()
            and inner:IsVisible() and inner:GetIsEnabled(),"control changed on release")
    end
    if beforePause then beforePause() end
    w:OnButtonClicked()
    return {event="OnButtonClicked",path=r.path}
end

function E.pauseAt(path,check)
    return dispatch({path=path},"city",check)
end

function E.checkUI(w)
    assert(valid(w),"invalid control")
    local u,r=snapshot({path=path(w)})
    assert(not u.partialTree,"incomplete UI traversal")
    checkControl(r,false)
    if r.px then assert(r.innerEnabled,"no enabled inner button")
    else
        assert(isRaw(r) and r.visibilityAllowsHit,"no live button")
        local owner=u.nodes[r.owner]
        if owner and owner.px then checkControl(owner,false) end
    end
    return r
end

E.read("ui_observe",function(a) return (snapshot(nil,a.prompts)) end)
E.write("probe_press",dispatch)
end
