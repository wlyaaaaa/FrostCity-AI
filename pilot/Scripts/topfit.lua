-- Optional display-only layout for a 2864 x 2160 viewport at 100% UI scale.
-- Enabled by layout.txt in the run folder. Uses the regular sample clock.
return function(E)
    local file=require("runtime").directory.."/layout.txt"
    local last,reported
    local function parameters()
        local f=io.open(file,"r")
        if not f then return end
        local line=f:read("l") or ""
        f:close()
        local p={}
        for s in line:gmatch("%S+") do p[#p+1]=assert(tonumber(s),"expected numbers") end
        assert(#p==9,"expected nine numbers")
        return p,line
    end

    local function move(w,x,y)
        local t=w.RenderTransform.Translation
        if math.abs(t.X-x)>.01 or math.abs(t.Y-y)>.01 then
            w:SetRenderTranslation({X=x,Y=y})
        end
    end
    local function backing(w,edge,y)
        local s=w.RenderTransform.Scale
        if math.abs(s.Y-y)>.001 then
            w:SetRenderTransformPivot({X=edge,Y=0})
            w:SetRenderScale({X=1,Y=y})
        end
    end
    local function group(w)
        local c=w.WidgetTree.RootWidget:GetChildAt(0)
        local slot=c:GetChildAt(1):GetChildAt(0)
        assert(E.name(slot)=="TopWidgetElementsNamedSlot","unexpected strip")
        return c:GetChildAt(0),slot:GetChildAt(0)
    end
    local function update(hud,p,line,view)
        local root=hud.WidgetTree.RootWidget
        local bands=root:GetChildAt(1)
        local columns=bands:GetChildAt(1)
        local center=columns:GetChildAt(1)
        local left=columns:GetChildAt(0):GetChildAt(3)
        local right=columns:GetChildAt(2):GetChildAt(4)
        local lb,l=group(left)
        local rb,r=group(right)
        local money=l:GetChildAt(5)
        local shelter,needs,teams=r:GetChildAt(1),r:GetChildAt(2),r:GetChildAt(4)
        assert(E.name(money)=="LeftResourcePanel" and E.name(teams)=="FarRightResourcePanel"
           and E.name(center)=="CentralFuelResourceOrnamentContainer","unexpected resource groups")
        local screen=hud:GetParent()
        local quests=screen:GetChildAt(5):GetChildAt(0)
        local tales=quests.WidgetTree.RootWidget:GetChildAt(5):GetChildAt(0)
        local map=screen:GetChildAt(8)
        assert(E.name(tales)=="TalesPauseMenuLayout_HUD" and E.name(map)=="WBP_TopRightSideHUD",
               "unexpected map or tales")
        local enabled=p[1]==1
        local active=enabled and view=="city"
        local key=E.path(hud).." "..view.." "..line
        if not enabled and not last then return end
        local dy=active and p[2] or 0
        local y=active and p[3] or 0
        local far=teams:GetDesiredSize().X
        local dx=active and ((far>0 and far or 180)+p[5]) or 0
        -- Keep the clock, forecast, and their ornaments together.
        move(bands,0,dy)
        move(root:GetChildAt(2),0,dy)
        move(left,0,-dy)
        move(right,0,-dy)
        move(center,0,-dy)
        backing(lb,0,active and p[6] or 1)
        backing(rb,1,active and p[6] or 1)
        backing(center:GetChildAt(0),.5,active and p[7] or 1)
        move(center:GetChildAt(1),0,active and p[8] or 0)
        move(money,active and -p[4] or 0,y)
        -- The team's centered tooltip needs half its width inside the viewport.
        -- Reserve that room on the map too, where the HUD has a single row.
        move(teams,enabled and -136 or 0,y)
        move(shelter,dx,0)
        move(needs,dx,0)
        move(tales,0,active and p[9] or 0)
        move(map,0,dy)
        if key~=last then
            E.log(("two_rows %s far=%.1f shift=%.1f"):format(key,far,dx))
        end
        last=enabled and key or nil
    end
    local function apply()
        local p,line=parameters()
        if not p then return end
        local v=E.get("viewport")
        local view=E.cityView()
        if view=="unknown" then return end
        if v.width~=2864 or v.height~=2160 then p[1]=0 end
        for _,w in ipairs(E.widgets("WBP_TopCenterHud_C")) do
            if E.valid(w) and w:IsVisible() and E.path(w):find(".WBP_TopCenterHud",1,true) then
                update(w,p,line,view)
            end
        end
    end
    function E.fitTop()
        local ok,why=pcall(apply)
        if not ok and why~=reported then E.log("two_rows "..tostring(why)) end
        reported=why
    end
end
