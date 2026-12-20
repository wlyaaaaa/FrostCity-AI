-- Typed request values with byte-counted UTF-8 strings. Do not evaluate client code.
local W = {}
local tag = {}
function W.array() return setmetatable({}, tag) end

function W.request(s)
    local i = 1
    local function count()
        local j = assert(s:find(":", i, true), "missing length")
        local n = assert(tonumber(s:sub(i, j - 1)), "bad length")
        i = j + 1
        return n
    end
    local function take()
        local t = s:sub(i,i)
        i = i + 1
        if t == "T" then return true elseif t == "F" then return false end
        local n = count()
        if t == "S" or t == "N" then
            local start = i
            i = i + n
            local v = s:sub(start,i-1)
            if t == "S" then return v end
            return assert(tonumber(v), "bad number")
        end
        if t == "A" then
            local a = W.array()
            for k=1,n do a[k] = take() end
            return a
        end
        assert(t == "D", "bad request type")
        local d = {}
        for _=1,n do
            local k = take()
            d[k] = take()
        end
        return d
    end
    local r = take()
    assert(i == #s+1, "request size mismatch")
    return r
end

local function escape(c)
    if c == '"' or c == '\\' then return '\\' .. c end
    return string.format("\\u%04x", c:byte())
end
local function quote(s)
    return '"' .. s:gsub('[%z\1-\31"\\]', escape) .. '"'
end
local function encode(v,keys)
    local t = type(v)
    if t == "string" then return quote(v) end
    if t == "nil" then return "null" end
    if t == "boolean" then return tostring(v) end
    if t == "number" then
        assert(math.abs(v) < math.huge, "invalid number")
        return tostring(v)
    end
    assert(t == "table", "unconverted value: " .. t)
    local items = {}
    local array = getmetatable(v) == tag or v[1] ~= nil
    if array then
        for i, x in ipairs(v) do items[i] = encode(x,keys) end
        return "[" .. table.concat(items,",") .. "]"
    end
    for k,x in pairs(v) do
        -- Most keys repeat once per node. Limit reuse to this one reply.
        local prefix=keys[k]
        if not prefix then prefix=quote(tostring(k)) .. ":"; keys[k]=prefix end
        items[#items+1]=prefix .. encode(x,keys)
    end
    return "{" .. table.concat(items,",") .. "}"
end
function W.encode(v) return encode(v,{}) end
return W
