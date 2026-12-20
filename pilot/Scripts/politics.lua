-- Council, promises, ideas and communities. No orders or retained UObject references.
return function(E)
    local function asset(o)
        if E.valid(o) then return (E.name(o):gsub("^DA_", "")) end
    end

    local function group(o)
        if not E.valid(o) then return end
        local cls = E.class(o)
        if cls == "PXCommunityComponent" then return asset(o:GetCommunityType()) end
        if cls == "PXCommunityType" then return asset(o) end
    end

    -- Attach only to shown widgets. Pass the outer model through to the actual
    -- button as well, so a recycled action row cannot silently change targets.
    local models = {
        WBP_FactionCommunityRatioElement_C = {community="CurrentCommunity"},
        WBP_CommunityPanelNew_C = {community="CurrentCommunity"},
        WBP_CommunityActionButton_C = {community="Community",communityAction="Action"},
        WBP_ResearchNode_C = {researchTopic="ResearchTopic"},
        WBP_FactionCommunitySelector_C = {community="SelectedCommunity",researchTopic="ResearchTopic"},
        WBP_CommunitySharedIdeaBracket_C = {community="CommunityComponent",researchTopic="ResearchTopic"},
        WBP_ResearchTopicSelectionPanelForTracker_C = {researchTopic="ResearchTopic",community="SelectedCommunity"},
        WBP_Parliament_LawPolicy_C = {law="Law"},
        WBP_Parliament_CharterLawPolicy_C = {law="Law"},
        WBP_ParliamentAdditionalPolicy_C = {law="Law",policy="Policy"},
        WBP_Parliament_Negotiation_choice_C = {community="ParlimentCommunity"},
        WBP_Parliament_Negotiation_option_Widget_C = {community="PromisedCommunity"},
        WBP_Parliament_NegotiationsIntroPanel_C = {community="CurrentCommunityType",law="Law",policy="Policy"},
        WBP_Parliament_GroupNegotiationsPanel_C = {community="communityType",law="Law",policy="Policy"},
        WBP_Parliament_PolicyChoicePanel_C = {law="LawType"},
        WBP_C1_CornerstoneHUDButton_C = {cornerstone="DominantCornerstone",oppositeCornerstone="OtherCornerstone"},
        WBP_CornerstoneContentPanel_C = {cornerstone="CurrentCornerstone"}
    }
    -- The tree is reused when switching factions. selectedCommunity is an
    -- event argument, not a property on the two counter widgets.
    local utopiaPanel = {
        WBP_C1_FactionUtopiaPanel_C=true, WBP_C1_UtopiaPointsCounter_C=true,
        WBP_C1_UtopiaProgressCircular_C=true, WBP_C1_UtopiaNode_C=true,
        WBP_C1_UtopiaNodeDetailsPanel_C=true, WBP_C1_EnactUtopiaButton_C=true
    }
    local child = {
        ActionButton=true, OpenTextButtonClickableAreaButton=true, StartResearchButton=true,
        CancelResearchButton=true, GoldenOpenTextButton=true, StartNegotiationButton=true,
        GoldenOpenTextButton_1=true, UnlockButon=true, SmallButton=true,
        TheirTermsCheckmarkButton=true, MyTermsDecisionButton=true, AcceptNegotiation_Button=true,
        ProposeButtonWidget=true, LawSelectButton=true, CharterLawSelectButton=true
    }
    local function identify(w, row, cls)
        if utopiaPanel[cls] then
            row.community = group(E.cdo("PXUtopiaToolPanelsUtils"):GetCurrentCommunity(E.pc()))
            -- UnlockButon is reused even when a different node is selected.
            -- Carry the active title into the existing surface comparison.
            if cls=="WBP_C1_UtopiaNode_C" or cls=="WBP_C1_UtopiaNodeDetailsPanel_C" then
                local switch = w.TextSwitcher
                local i = switch:GetActiveWidgetIndex()
                if i < 0 then return end
                local caption = switch:GetChildAt(i)
                if E.valid(caption) and caption:IsVisible() and caption:GetRenderOpacity()>0 then
                    local title = caption:GetText()
                    if type(title)~="string" then title=title:ToString() end
                    if title~="" and utf8.len(title) then row.item=title end
                end
            end
            return
        end
        if cls == "WBP_Parliament_Negotiationsingle_myterm_Widget_C" then
            if type(w.DesiredVoteResult) == "number" then row.offer = w.DesiredVoteResult end
        end
        for key, field in pairs(models[cls] or {}) do
            local o = w[field]
            if key == "community" then
                row[key] = group(o)
                if row[key] and E.class(o) == "PXCommunityComponent" then
                    local city = o.parentCity
                    if E.valid(city) then row.communityCity = E.path(city) end
                end
            else row[key] = asset(o) end
            if key == "law" and E.valid(o) then
                local flag = E.try(function() return o.isExtremeLaw end)
                if type(flag) == "boolean" then row.extremeLaw = flag end
            end
        end
    end
    function E.politicalWidget(w,row)
        if row.name == "VoteButton" then
            row.policy = E.try(function()
                return asset(E.cdo("PXParliamentUtils"):GetCurrentPolicyFromAgenda(E.pc()))
            end)
        elseif models[row.class] or utopiaPanel[row.class] or row.class == "WBP_Parliament_Negotiationsingle_myterm_Widget_C" then
            E.try(identify,w,row,row.class)
        elseif child[row.name] then
            E.try(function()
                local tree = w:GetOuter()
                if not E.valid(tree) then return end
                local panel = tree:GetOuter()
                if E.valid(panel) then identify(panel,row,E.class(panel)) end
            end)
        end
    end

    local function objects(list, fn)
        E.each(list, function(o) if E.valid(o) then fn(o) end end)
    end
    local function weeks(ticks) return ticks / 1680 end

    -- Same average and rounding as the tree's UtopiaPercentageText. The
    -- percentage measures overall fulfilment, not progress to the next point.
    local function progressPercent(axes)
        local total, count = 0, 0
        local function add(axis)
            total = total + assert(axis.AxisFullfilment, "missing affinity progress")
            count = count + 1
        end
        if type(axes) == "table" then
            for _,v in pairs(axes) do add(type(v)=="userdata" and v:get() or v) end
        else
            axes:ForEach(function(_,v) add(v:get()) end)
        end
        if count > 0 then return math.floor(total / count * 100 + 0.5) end
    end

    E.read("politics", function(a)
        local pc, nu = E.pc(), E.cdo("PXNationUtils")
        local nation, city = E.playerNation(pc), nu:GetPlayerMainCity(pc)
        if a.city then city = E.city(a) end
        assert(E.valid(city), "no player city")
        local out = {city=E.path(city), issues=E.array()}
        local function part(label, fn)
            local v, err = E.try(fn)
            if err then out.issues[#out.issues+1] = label.." "..err end
            return v
        end
        local function research()
            local u = E.cdo("PXResearchUtils")
            local r = {supported=u:IsResearchSupported(pc,nation),active=u:IsResearchActive(pc,nation)}
            if not r.supported then return r end
            r.speed, r.anyInProgress = u:GetResearchSpeed(pc,nation), u:IsAnyResearchTopicInProgress(nation)
            if r.anyInProgress then
                local topic = u:GetResearchTopicInProgress(nation)
                r.topic = assert(asset(topic), "current topic unavailable")
                r.outcome = asset(u:GetResearchOutcomeInProgress(nation))
                part("progress",function()
                    -- Scalar out parameter and a PXGameTime (one numeric field).
                    local pct, left = {}, {}
                    u:GetResearchProgress(nation,topic,pct,left)
                    r.progress = assert(pct.outProgress)
                    if left.ScaledTicks and left.ScaledTicks >= 0 then r.weeksLeft = weeks(left.ScaledTicks) end
                end)
            end
            return r
        end
        local function council()
            local u = E.cdo("PXParliamentUtils")
            local c = {active=u:IsParliamentActive(nation)}
            if not c.active then return c end
            local chamber = u:GetCurrentParliament(pc)
            assert(E.valid(chamber), "missing active chamber")
            c.phase, c.inParliament = u:GetCurrentParliamentPhase(pc), u:IsInParliament(pc)
            if E.enumProp then c.phaseName = E.try(E.enumProp,chamber,"currentPhase") end
            c.session, c.hasVoted = chamber:GetSessionIndex(), chamber:HasVoted()
            c.forced = u:IsCurrentSessionForced(pc)
            c.agenda = asset(u:GetCurrentPolicyFromAgenda(pc))
            -- Remaining ticks during Maintenance and forced Negotiations,
            -- respectively. Both can show the full interval outside those phases.
            c.minTicksToNextSession = part("session clock",function() return u:GetMinTimeToNextSession(pc).ScaledTicks end)
            c.ticksToForcedVote = part("vote clock",function() return u:GetTimeToForcedVote(pc).ScaledTicks end)
            c.intervalTicks = part("session spacing",function() return u:GetMinTimeBetweenSessions(pc).ScaledTicks end)
            -- During recess, the chamber can still report the previous vote and agenda.
            part("session request",function()
                local requested, forced, policy = {}, {}, {}
                if c.phaseName == "Maintenance" then u:IsNextSessionRequested(pc,requested,forced,policy)
                elseif c.phaseName == "Agenda" or c.phaseName == "Negotiations" then
                    u:IsCurrentSessionRequested(pc,requested,forced,policy)
                else return end
                c.sessionRequested = requested.requested
                if c.sessionRequested then c.requestForced = forced.andForced end
            end)
            return c
        end
        local function promises()
            local u, list = E.cdo("PXQuestUtils"), E.array()
            objects(u:GetActiveQuests(pc), function(q)
                if q.VisibleOnUI ~= true or q:IsQuestFinished() then return end
                local cls = q:GetClass()
                while E.valid(cls) and E.name(cls) ~= "PXPromiseQuest" do cls = cls:GetSuperStruct() end
                if not E.valid(cls) then return end
                local entry = {id=E.path(q),community=asset(q:GetCommunityType()),endless=q:HasEndlessDuration()}
                if not entry.endless then entry.weeksLeft = weeks(u:GetQuestTimeLeft(pc,q).ScaledTicks) end
                entry.objectives = E.array()
                objects(q:GetQuestObjectives(), function(o)
                    local item = {id=E.name(o),optional=o:IsObjectiveOptional(),finished=o:IsObjectiveFinished()}
                    -- The promise widget uses this description for its displayed terms.
                    item.name = part("promise terms",function()
                        local text = o:GetObjectiveDescription()
                        if type(text) ~= "string" then text = text:ToString() end
                        if text ~= "" and utf8.len(text) then return text end
                    end)
                    if not o:GetHideObjectiveProgressOnUI() then
                        item.progress, item.target = o:GetObjectiveProgress(), o:GetObjectiveMaxProgress()
                    end
                    entry.objectives[#entry.objectives+1] = item
                end)
                list[#list+1] = entry
            end)
            return list
        end
        local function actions(cm, typ)
            local u, possible, list = E.cdo("PXCommunityActionUtils"), {}, E.array()
            objects(u:GetPossibleCommunityActions(pc,typ),function(act) possible[E.path(act)] = true end)
            -- A possible action absent from the visible set is not a player option.
            objects(u:GetVisibleCommunityActions(pc,typ,false),function(act)
                local row = {id=asset(act), possible=possible[E.path(act)] == true,
                             everExecuted=u:WasCommunityActionEverExecuted(pc,act,cm)}
                -- Despite the API name this is an absolute game time.
                local expiry = u:GetCommunityActionCooldownTimeLeft(pc,act,cm).ScaledTicks
                if expiry and expiry > out.gameTimeTicks then
                    row.cooldownEndTicks = expiry
                    row.cooldownWeeks = weeks(expiry - out.gameTimeTicks)
                end
                list[#list+1] = row
            end)
            return list
        end
        local function communities()
            local u, tu = E.cdo("PXCommunityUtils"), E.cdo("PXTrustUtils")
            local list, total = E.array(), 0
            local dominant
            local pu = E.cdo("PXParliamentUtils")
            local parliament
            if out.council and out.council.active then parliament = pu:GetCurrentParliament(pc) end
            local agenda
            if out.council and out.council.agenda then agenda = pu:GetCurrentPolicyFromAgenda(pc) end
            -- Resume only plain rows for this city and tick. Finish in one
            -- pass on repeated tick changes or a diagnostic so neither can be lost.
            local prior=E.resume("communities")
            local same=prior and prior.city==out.city and prior.tick==out.gameTimeTicks
            local rows,before,cut,worked=same and prior.rows or {},#out.issues
            objects(u:GetCommunitiesSortedBySize(city),function(cm)
                local typ, size = cm:GetCommunityType(), cm:GetCommunitySize()
                if not E.valid(typ) or size <= 0 then return end
                local key=E.path(cm)
                total = total + size
                if rows[key] and rows[key].size==size then list[#list+1]=rows[key]; return end
                if worked and (not prior or same or not prior.restarted) and #out.issues==before and E.budget() then cut=true; return end
                local entry = {community=asset(typ),size=size}
                local id = entry.community
                if not u:ShouldHideCommunityRelationsWidgets(cm) then
                    entry.standing = part(id.." standing", function() return tu:GetCommunityStanding(pc,nation,cm) end)
                    entry.fervor = cm.Fervor
                end
                entry.utopia = part(id.." utopia",function()
                    local tool = E.cdo("PXUtopiaToolsUtils")
                    local component = tool:GetUtopiaToolComponent(cm)
                    if not E.valid(component) then return end
                    local r = {pointAvailable=tool:HasPointToAssign(pc,component)}
                    -- The HUD badge is the dominant tool's available points.
                    -- Never pool the balances or infer a number from the flag.
                    if dominant == nil then
                        dominant = part("dominant utopia",function()
                            local d = tool:GetDominantUtopiaTool(pc)
                            if E.valid(d) then return E.path(d) end
                        end) or false
                    end
                    if dominant then r.dominant = dominant == E.path(component) end
                    part(id.." utopia score",function()
                        local score = E.cdo("PXUtopiaToolPanelsUtils"):GetScoreUIData(pc,component)
                        r.availablePoints = assert(score.AvailablePoints, "missing available points")
                        r.pointsEarned, r.pointsUsed = score.PointsEarned, score.PointsUsed
                        r.scoreReached = score.IsUtopiaScoreReached
                        r.progressPercent = progressPercent(score.AffinityScores)
                    end)
                    return r
                end)
                if E.valid(parliament) then
                    entry.seats = part(id.." seats",function()
                        return pu:GetRepresentativesCountFromCommunityType(parliament,typ)
                    end)
                    if E.valid(agenda) and entry.seats and entry.seats > 0 then
                        entry.position = part(id.." agenda", function()
                            return {policy=asset(agenda),support=pu:GetCommunitySupportToPolicy(pc,typ,agenda),
                                    attitude=pu:GetAttitudeToPolicy(pc,typ,agenda)}
                        end)
                    end
                end
                entry.ongoing = part(id.." ongoing action", function()
                    local action = E.cdo("PXOngoingActionUtils"):GetOngoingActionComponentForCommunity(cm,{})
                    if E.valid(action) then
                        return {id=E.path(action),type=asset(action:GetActionType()),state=action:GetState()}
                    end
                end)
                entry.actions = part(id.." actions",function() return actions(cm,typ) end)
                rows[key],worked=entry,true
                list[#list+1] = entry
            end)
            if cut then E.defer("communities",{city=out.city,tick=out.gameTimeTicks,rows=rows,restarted=prior and (prior.restarted or not same)}) end
            for _,entry in ipairs(list) do entry.share = entry.size / total end
            return list
        end

        -- More expensive lists are requested only on demand.
        -- Keep a failed row local. Visibility checks still precede publication.
        local function eachRow(label, values, fn)
            objects(values,function(o)
                part(label,function() fn(o) end)
            end)
        end
        local function shown(value)
            assert(type(value) == "boolean", "visibility unavailable")
            return value
        end
        local function field(label, kind, read)
            return part(label,function()
                local value = read()
                assert(type(value) == kind, "unavailable")
                return value
            end)
        end
        local function ideas()
            local u, list = E.cdo("PXResearchUtils"), E.array()
            eachRow("topic",u:GetAllResearchTopics(pc), function(t)
                local id = asset(t)
                if a.topic and id ~= a.topic then return end
                if not shown(u:IsResearchTopicUnlockedInCurrentScenario(pc,t))
                    or not shown(u:IsResearchTopicVisibilityUnlocked(pc,nation,t)) then return end
                local item = {topic=id}
                list[#list+1] = item
                item.available = field(id..".available","boolean",function() return u:IsResearchTopicAvailable(pc,nation,t) end)
                item.unlocked = field(id..".unlocked","boolean",function() return u:IsResearchTopicUnlocked(pc,nation,t) end)
                item.radical = field(id..".radical","boolean",function() return u:IsResearchTopicRadical(pc,t) end)
                item.category = field(id..".category","string",function() return asset(u:GetResearchTopicSubCategory(pc,t)) end)
                item.completed = field(id..".completed","number",function() return u:GetResearchedOutcomesCount(nation,t) end)
                if item.completed and item.completed > 0 then
                    item.outcomes = part(id..".outcomes",function()
                        local done = E.array()
                        objects(u:GetResearchedOutcomes(nation,t),function(o) done[#done+1] = asset(o) end)
                        return done
                    end)
                end
                if item.available and item.unlocked then
                    local choices = u:GetCommunitiesAvailableForResearchTopic(pc,nation,t)
                    item.choices = E.array()
                    eachRow(id..".choices",choices,function(cm)
                        local community = assert(group(cm), "unknown community")
                        local o
                        if E.class(cm) == "PXCommunityComponent" then
                            o = u:GetMatchingOutcome(pc,nation,t,cm)
                        else
                            assert(E.valid(u.GetMatchingOutcomeForCommunityType), "no community type lookup")
                            o = u:GetMatchingOutcomeForCommunityType(pc,nation,t,cm)
                        end
                        local choice = {community=community, outcome=assert(asset(o), "missing outcome")}
                        local key = id.."."..community
                        choice.researched = field(key..".researched","boolean",function() return u:IsOutcomeResearched(pc,nation,o) end)
                        choice.blocked = field(key..".blocked","boolean",function() return u:IsOutcomeBlockedByCornerstone(pc,nation,o) end)
                        item.choices[#item.choices+1] = choice
                    end)
                end
            end)
            -- IsRadicalIdeaResearchTopic is not callable in the 1.7 session.
            if #list > 0 then out.issues[#out.issues+1] = "ideas.radicalIdea unavailable in 1.7" end
            return list
        end
        local function laws()
            local u, list = E.cdo("PXPolicyUtils"), E.array()
            local state = u:GetPlayerPolicy(pc)
            assert(E.valid(state), "no policy component")
            eachRow("category",u:GetCategories(state),function(cat)
                if not shown(u:IsLawCategoryUnlocked(state,cat)) then return end
                eachRow("group",u:GetLawGroupsInCategory(state,cat),function(g)
                    if not shown(u:IsLawGroupUnlocked(state,g)) then return end
                    eachRow("law",u:GetLawsInGroup(state,g),function(law)
                        if a.law and asset(law) ~= a.law then return end
                        if not shown(u:IsLawVisible(state,law)) then return end
                        local row = {law=asset(law), category=asset(cat),group=asset(g)}
                        list[#list+1] = row
                        row.unlocked = field(row.law..".unlocked","boolean",function() return u:IsLawUnlocked(state,law) end)
                        row.extremeLaw = field(row.law..".extremeLaw","boolean",function() return law.isExtremeLaw end)
                        if row.unlocked then
                            row.active = part(row.law..".active",function() return asset(u:GetActivePolicyInLaw(pc,law)) end)
                            local policies = u:GetPoliciesInLaw(state,law)
                            row.options = E.array()
                            eachRow(row.law..".options",policies,function(o)
                                if shown(u:IsPolicyUnlocked(state,o)) then row.options[#row.options+1] = asset(o) end
                            end)
                        end
                    end)
                end)
            end)
            return list
        end

        out.gameTimeTicks = E.cdo("PXTimeUtils"):GetCurrentGameTime(pc).ScaledTicks
        out.trust = part("trust",function() return E.cdo("PXTrustUtils"):GetTotalTrust(pc,nation) end)
        out.research = part("research",research)
        out.council = part("council",council)
        out.reachedCornerstone = part("cornerstone",function()
            return asset(E.cdo("PXCornerstoneUtils"):GetReachedCornerstone(pc))
        end)
        out.communities = part("communities",communities)
        out.promises = part("promises",promises)
        if a.ideas and out.research and out.research.active then out.ideas = part("ideas",ideas) end
        if a.laws and out.council and out.council.active then out.laws = part("laws",laws) end
        return out
    end)
end
