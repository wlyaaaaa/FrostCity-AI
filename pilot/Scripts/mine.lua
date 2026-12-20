-- The virtual pointer belongs to the game process, not the Windows desktop.
return function(E)
    local here=debug.getinfo(1,"S").source:gsub("^@",""):gsub("\\","/"):gsub("[^/]*$","")
    local function native(name)
        local f,why=package.loadlib(here.."vmouse.dll",name)
        assert(f,why)
        if name=="vm_on" or name=="vm_off" or name=="vm_status" then
            -- A previous "on" must not count as a fresh success.
            assert(io.open(here.."vmouse.txt","w")):close()
        end
        f()
        local t=io.open(here.."vmouse.txt","r"); local s=t and t:read("a") or "?"; if t then t:close() end
        return s
    end
    local active
    function E.virtualPointer()
        if not active then
            local state=native("vm_on")
            assert(state=="on","virtual pointer unavailable: "..state)
            active=true
        end
    end
    function E.pointerWindow()
        E.virtualPointer()
        local state=native("vm_status")
        assert(state=="foreground" or state=="background","game window or virtual pointer unavailable: "..state)
        return state
    end
    E.read("vmouse",function(a)
        if a.off then active=false; return {state=native("vm_off")} end
        local window=E.pointerWindow()
        if a.x then E.moveCursor(a) end
        local point=E.get("cursor")
        return {state="on",window=window,x=point.x,y=point.y}
    end)
    E.read("shake",function(a)
        E.virtualPointer()
        return {state=native(a.off and "vm_still" or "vm_shake")}
    end)
    function E.loadSpace()
        E.pointerWindow()
        native("vm_space")
    end
    local card="WBP_ParliamentAdditionalPolicy_C"
    E.write("council_card",function(a)
        local hit
        for _,w in ipairs(FindAllOf(card) or {}) do
            if E.valid(w) and w:IsVisible() and E.valid(w.Policy) then
                local name=E.name(w.Policy):gsub("^DA_","")
                if name==a.policy then assert(not hit,"two cards for one policy"); hit=w
                elseif a.others then w:OnMouseLeave({}) end
            end
        end
        assert(hit,"no visible card for "..tostring(a.policy))
        hit:OnMouseEnter({},{})
        return {event="OnMouseEnter",policy=a.policy}
    end)
end
