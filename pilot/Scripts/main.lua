-- The queue is specific to this installation. UE objects never leave the game thread.
local wire = require("wire")
local config = require("runtime")
local base = config.directory .. "/"
local readers, writers, pending = {}, {}, {}
local E = {array=wire.array, warm={}}
local active, started
local messages, maximum = {}, 0

local function file(name)
    local f = io.open(base .. name, "rb")
    if not f then return end
    local s = f:read("a")
    f:close()
    return s
end

function E.log(s) messages[#messages+1]=tostring(s) end
local function flush()
    if #messages==0 then return end
    local batch=messages
    messages={}
    local stamp=os.date("!%Y-%m-%dT%H:%M:%SZ ")
    local s=table.concat(batch,"\n"..stamp)
    local f = io.open(base .. "bridge.log", "a")
    if f then f:write(stamp,s,"\n"); f:close() end
end

local more={}
function E.try(fn,...)
    local ok,v = pcall(fn,...)
    if ok then return v end
    if v==more then error(more,0) end
    return nil,tostring(v)
end
-- Only pure readers can suspend. Unwind to the poller, never yield through a
-- native callback. Re-enter through execute for fresh stop, clock and city checks.
function E.budget(limit) return os.clock()-started>=(limit or .017) end
function E.defer(key,fn)
    active[key]=fn
    error(more,0)
end
function E.resume(key)
    local fn=active[key]
    active[key]=nil
    return fn
end
function E.valid(o)
    if o == nil then return false end
    local ok,v = pcall(function() return o:IsValid() end)
    return ok and v == true
end
function E.name(o) return o:GetFName():ToString() end
function E.path(o) return (o:GetFullName():gsub("^%S+%s+", "")) end
function E.class(o) return E.name(o:GetClass()) end
function E.ref(o)
    if E.valid(o) then return {ref=E.path(o),class=E.class(o)} end
end
function E.pc()
    local pc = E.controller or FindFirstOf("PlayerController")
    assert(E.valid(pc), "no local player controller")
    E.controller=pc
    return pc
end
function E.cdo(name, pkg)
    local o = StaticFindObject("/Script/" .. (pkg or "Frostpunk2") .. ".Default__" .. name)
    assert(E.valid(o), "missing utility " .. name)
    return o
end
function E.each(list,fn)
    if type(list) == "table" then
        for i,v in ipairs(list) do
            -- UFunction arrays can wrap object pointers in parameter userdata.
            if type(v)=="userdata" and not E.valid(v) then
                local ok,item=pcall(function() return v:get() end)
                if ok then v=item end
            end
            fn(v,i)
        end
    else
        local i=0
        list:ForEach(function(_,v) i=i+1; fn(v:get(),i) end)
    end
end
local function release(item,stop)
    local t=os.clock()
    local _,why=E.try(item.task,stop)
    E.controller,E.frameClock=nil,nil
    local ms=(os.clock()-t)*1000
    maximum=math.max(maximum,ms)
    E.log(("release %s %s ms=%.1f maxMs=%.1f lateMs=%.1f"):format(
        item.name,item.id,ms,maximum,1000*(t-item.due)))
    if why then E.log(why) end
end
function E.after(ms,fn)
    local item={due=os.clock()+ms/1000,task=fn,name=active.name,id=active.id}
    pending[#pending+1]=item
end
function E.read(k,fn) assert(not readers[k] and not writers[k],k); readers[k]=fn end
function E.write(k,fn) assert(not readers[k] and not writers[k],k); writers[k]=fn end
function E.get(k,a) return assert(readers[k],"unknown read: "..k)(a or {}) end

for _,name in ipairs(config.modules) do require(name)(E) end

-- Keep non-UI sections together on clock movement. A pending UI walk can
-- continue across ticks, but a city or pause transition invalidates the walk.
local function sample(q,clock)
    local a,b=q.args,q.batch
    -- Collect the HUD last so the notice check sees the same world/mortality tick.
    if not b then
        for i,k in ipairs(a.names) do
            if k=="world" or k=="mortality" then
                table.insert(a.names,table.remove(a.names,i))
                break
            end
        end
    end
    local focus
    if clock and #a.names>1 then
        local city=E.cdo("PXSelectionUtils"):GetCurrentCity(E.pc())
        focus=E.valid(city) and E.path(city) or false
    end
    if b and (not clock or b.clock.gameTimeTicks~=clock.gameTimeTicks
        or b.clock.logicTicks~=clock.logicTicks or b.clock.paused~=clock.paused
        or b.clock.speedIndex~=clock.speedIndex
        or table.concat(b.clock.pauseReasons,"|")~=table.concat(clock.pauseReasons,"|")
        or b.nation~=E.nation or b.focus~=focus) then
        q.retries=(q.retries or 0)+1
        b=nil
    end
    if not b then
        b={clock=clock,nation=E.nation,focus=focus,index=1,values={},issues={},ticks={}}
        q.batch=b
        if q.mode=="city" and E.fitTop then E.fitTop() end
    end
    local values,issues=b.values,b.issues
    local function collect(k,args)
        local start=os.clock()
        local v,err=E.try(E.get,k,args)
        E.parts[#E.parts+1]=("%s:%.1f"):format(k,1000*(os.clock()-start))
        if v==nil then issues[k]=err or "no value" else
            values[k]=v
            b.ticks[k]=clock and clock.gameTimeTicks
        end
    end
    while b.index<=#a.names do
        local k=a.names[b.index]
        assert(k~="sample")
        collect(k,k=="energy" and {allCities=true} or {})
        b.index=b.index+1
        if clock and b.index<=#a.names and (q.retries or 0)<2 and os.clock()-started>=.006 then
            return
        end
    end
    if (values.world or values.mortality) and not values.ui_observe then
        local changed,why=E.try(E.noticesChanged)
        if why then issues.noticeScan=why end
        if changed or q.uiResult then
            collect("ui_observe",{prompts=a.prompts})
        end
    end
    return {values=values,issues=issues,ticks=b.ticks}
end

local function execute(q)
    assert(q.session == config.session, "wrong run")
    local release = q.name=="player_key" and q.args.release==true
    assert(release or os.time() <= q.expiry, "expired, request not dispatched")
    if ((q.name=="vmouse" and q.args.x) or q.name=="shake") and not q.args.off then
        assert(not file("stop"),"operator stop")
    end
    local r = {id=q.id}
    if q.mode=="city" then
        -- Between cold lookups there is no city data to validate. Acquire
        -- the player and clock again immediately before taking observations.
        if q.warm and #q.warm>0 and not E.prepare(q,started) then return end
        if not release then
            local player,why = E.try(E.playerNation)
            if not player then
                return {id=q.id,ok=false,detached=true,error="City unavailable: "..why}
            end
            if q.name=="sample" then E.nation=E.path(player) end
        end
        if not q.write and not q.warm and not E.prepare(q,started) then return end
        r.clock = E.try(E.clockOrNil)
        E.cityMode=true
        E.writing=q.write and q.name
        -- Resume discovery before repeating any expensive section or input
        -- checks. The final dispatch must still pass all guards below.
        if q.uiScan then
            if q.write then assert(not file("stop"),"operator stop") end
            local ui,why=E.try(E.resume("uiScan"))
            q.uiResult=function() return assert(ui,why) end
        end
    end
    if q.write then
        local fn = assert(writers[q.name], "unknown action")
        if not release then
            assert(not file("stop"),"operator stop")
            E.virtualPointer()
            if q.mode == "menu" or q.mode == "loading" then
                assert(q.name=="probe_press","expected a UI control")
            end
            if q.mode == "loading" or (q.mode=="menu" and q.args.continueLoad) then
                assert(q.args.continueLoad or q.args.path:match("%.SmallOpenTextButton_widget$"),
                       "expected loading screen or opening acknowledgement")
                local t = E.clockOrNil()
                if t then
                    for _,reason in ipairs(t.pauseReasons) do
                        assert(reason~="UserPaused","manual pause during load")
                    end
                end
            end
            if q.mode=="city" then
                local t = assert(r.clock,"lost game clock")
                if t.paused then
                    assert(t.pauseReasons and #t.pauseReasons>0, "unknown pause")
                    for _,reason in ipairs(t.pauseReasons) do
                        assert(q.allowed[reason],"unexpected pause: "..reason)
                    end
                end
                if q.requirePause then assert(t.paused,"no longer paused") end
                if q.handoffTicks then
                    assert(t.paused and #t.pauseReasons==q.handoffCount
                           and t.gameTimeTicks==q.handoffTicks,
                           "manual handoff expired or panel closed")
                end
                if q.requirePlay then assert(not t.paused,"no longer running") end
                if q.untilTicks then assert(t.gameTimeTicks<=q.untilTicks,"order expired") end
            end
        end
        r.result = fn(q.args,q.mode)
    elseif q.name=="sample" then
        r.result=sample(q,r.clock)
        if not r.result then return end
    else
        r.result = E.get(q.name,q.args)
    end
    assert(r.result ~= nil, "empty result")
    r.ok=true
    return r
end

local function encode(r)
    if r.ok and active.name=="ui_observe" then E.finishUI(r.result) end
    if r.ok and active.name=="sample" then
        local ui=r.result.values.ui_observe
        if ui then
            local _,why=E.try(E.finishUI,ui)
            if why then
                r.result.values.ui_observe=nil
                r.result.ticks.ui_observe=nil
                r.result.issues.ui_observe=why
            end
        end
        local ok,encoded = pcall(wire.encode,r)
        if ok then return encoded end
        for section,value in pairs(r.result.values) do
            local good,why = pcall(wire.encode,value)
            if not good then
                r.result.values[section] = nil
                r.result.ticks[section] = nil
                r.result.issues[section] = tostring(why)
            end
        end
    end
    return wire.encode(r)
end

local function publish(q)
    if not q.encoded then
        local ok,text=pcall(encode,q.reply)
        if not ok then
            E.log(tostring(text))
            text=wire.encode({id=q.id,ok=false,error=tostring(text)})
        end
        q.encoded=text
    end
    local f=assert(io.open(base.."reply.tmp","wb"))
    local written,why=f:write(q.encoded)
    local closed,err=f:close()
    assert(written,why)
    assert(closed,err)
    assert(os.rename(base.."reply.tmp",base.."reply"))
end

-- Only this game-thread loop owns pending. Register it once, so the async
-- poller never pushes a new callback onto the hook stack during a release.
local function step(q)
    started=os.clock()
    E.parts={}
    local stop=#pending>0 and file("stop")~=nil
    for i=#pending,1,-1 do
        local item=pending[i]
        if stop or item.interrupted or item.due<=started then
            table.remove(pending,i)
            release(item,stop or item.interrupted or false)
        end
    end
    if q then return execute(q) end
end

local function tick()
    local q=active
    if q and q.reply then q=nil end
    if not q and #pending==0 then return end
    local ok,result=pcall(step,q)
    E.controller,E.frameClock,E.cityMode,E.nation,E.writing=nil,nil,nil,nil,nil
    if not ok then
        if result~=more then
            local message=tostring(result)
            if q then
                -- A press may have reached the engine before the handler failed.
                for _,item in ipairs(pending) do
                    if item.id==q.id then item.interrupted=true end
                end
                q.reply={id=q.id,ok=false,error=message}
            end
            E.log(message)
        end
    elseif q and result then q.reply=result end
    if q then
        local ms=(os.clock()-started)*1000
        maximum=math.max(maximum,ms)
        E.log(("game %s %s ms=%.1f maxMs=%.1f retries=%d partsMs=%s"):format(
            q.name,q.id,ms,maximum,q.retries or 0,table.concat(E.parts,",")))
    end
    E.parts=nil
end

-- Publish the request only after decoding it. Once the game thread hands
-- back a result, retry only the receipt if the file is temporarily busy.
local function poll()
    local q=active
    if q and q.reply then
        local t=os.clock()
        publish(q)
        active=nil
        E.log(("reply %s %s asyncMs=%.1f elapsedMs=%.1f"):format(
            q.name,q.id,1000*(os.clock()-t),1000*(os.clock()-q.arrived)))
    end
    flush()
    if not active then
        local s=file("request")
        if s and os.remove(base.."request") then
            local request,why=E.try(wire.request,s)
            if request then
                request.arrived=os.clock()
                active=request
            else E.log(why) end
        end
    end
end
LoopInGameThreadWithDelay(EngineTickAvailable and 0 or 4,tick)
local lastError
LoopAsync(4,function()
    local ok,why=pcall(poll)
    if not ok and why~=lastError then E.log(why) end
    lastError=why
    return false
end)
E.log("Pilot ready")
flush()
