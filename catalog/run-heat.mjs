/** Heat is bought in batches per active district. Power and warmth use different units. */
const check = (ok,message) => { if (!ok) throw Error(message); };
const positive = x => Number.isFinite(x) && x>0;
const sum = (list,field) => list.reduce((n,r)=>n+r[field],0);

// Fractional fuel equivalents only. The order of a package map has no priority semantics.
function fuelBudget(input,base,power) {
  check(Number.isFinite(power) && power>=0,'Expected non-negative power');
  const rates = {...base}, observed = input.saved?.intake;
  const used = Object.keys(observed ?? {}).filter(k=>observed[k]>0);
  const result = {power,base};
  if (used.length===1 && Object.hasOwn(base,used[0]) && positive(input.saved.PowerProduced)) {
    const k = used[0], rate = input.saved.PowerProduced/observed[k];
    result.observedPowerPerUnit = {[k]:rate};
    result.equivalentAtObservedRate = {[k]:power/rate};
  }
  for (const [key,rate] of Object.entries(input.rates ?? {})) {
    check(Object.hasOwn(base,key) && positive(rate),'Unsupported fuel or invalid conversion: '+key);
    rates[key] = rate;
  }
  result.singleFuelEquivalent = Object.fromEntries(Object.entries(rates).map(([k,v])=>[k,power/v]));
  if (!input.supply) return result;
  const names = Object.keys(input.supply);
  const order = input.order ?? (names.length===1 ? names : null);
  check(order && new Set(order).size===order.length && names.every(k=>order.includes(k)),
    'Provide an explicit fuel order covering the available supply');
  let remaining = power;
  result.inOrder = order.map(resource=>{
    const supply = input.supply[resource] ?? 0, rate = rates[resource];
    check(Object.hasOwn(rates,resource) && positive(rate) && Number.isFinite(supply) && supply>=0,
      'Invalid supply or fuel for this mode: '+resource);
    const produced = Math.min(remaining,supply*rate);
    remaining -= produced;
    return {resource,rate,supply,used:produced/rate,produced};
  });
  result.uncoveredPower = remaining;
  return result;
}

export function run(db,input={}) {
  const rows = db.prepare(`SELECT a.id,a.asset,e.kind,e.idx,e.at,e.value FROM assets a
    CROSS JOIN evidence e ON e.asset_id=+a.id WHERE a.type IN ('PXGeneratorType','PXGeneratorMode',
    'PXTemperatureLevel','PXTemperatureConfig','PXHeatAllocationHolderType','PXHeatAllocationLevelType',
    'PXHeatLevelConversionTable','PXDistrictType') AND e.kind IN ('generator-type','generator-layout','temperature-level',
    'temperature-config','heat-holder','heat-allocation','heat-conversion','heat-setup')`).all()
    .map(({value,...row})=>({...row,value:JSON.parse(value)}));
  const list = kind=>rows.filter(r=>r.kind===kind);
  if (!input.generator && !input.cities) return {
    generators:list('generator-type').map(({id,asset,value:g})=>({id,asset,modes:g.modes,holder:g.allocations})),
    baseRates:list('generator-layout').map(({id,asset,value:g})=>({id,asset,fuels:g.fuels ?? null})),
    holders:list('heat-holder').map(({id,asset,value:h})=>({id,asset,power:h.slot1,settings:h.allocations.length})),
    explicitDistrictSetups:list('heat-setup').length,
    inputs:'Use a generator and mode, or JSON exported by pilot/heat.py. See the heating examples.'
  };
  function city(x) {
    const sources = new Map();
    function get(kind,name) {
      const matches = list(kind).filter(r=>name===undefined || r.asset===name);
      check(matches.length===1,'Missing or ambiguous '+kind+': '+(name ?? ''));
      const {value,...source} = matches[0];
      sources.set(source.id,source);
      return value;
    }
    const g = get('generator-type',x.generator), mode = x.mode ?? g.mode;
    check(g.modes.includes(mode),'Mode not listed for this generator');
    const base = get('generator-layout',mode).fuels;
    const holder = x.holder ?? g.allocations, h = get('heat-holder',holder);
    const t = get('heat-conversion',h.conversion);
    const levels = Object.entries(t.levels).sort((a,b)=>b[1]-a[1]);
    const classify = balance=>levels.find(([,min])=>balance>=min)?.[0] ?? t.slot1;
    const powerPerBatch = x.powerPerBatch ?? h.slot1;
    const warmthPerBatch = x.warmthPerBatch ?? levels[0][1]-levels[1][1];
    check(positive(powerPerBatch) && positive(warmthPerBatch),'Invalid batch ratios');
    const gates = h.allocations.map(asset=>({asset,...get('heat-allocation',asset)}));
    const setup = type=>type && list('heat-setup').some(r=>r.asset===type) ? get('heat-setup',type) : undefined;
    const out = {city:x.city,generator:x.generator,mode,holder,configuredHolder:g.allocations,
      powerPerBatch,warmthPerBatch,saved:x.saved,order:x.order,
      withoutAllocation:(x.withoutAllocation ?? []).map(d=>({...d,setup:setup(d.type)})),
      allocationConditions:gates.filter(a=>a.requirements.length),abilities:g.abilities};
    let change = 0;
    if (x.forecastC!==undefined) {
      const config = get('temperature-config');
      const weather = config.levels.map(asset=>({asset,...get('temperature-level',asset)}));
      function points(matches) {
        check(matches.length===1,'Choose an exact configured temperature');
        const effects = matches[0].effects.filter(e=>e.target==='DA_Warmth' && e.amount!==0);
        check(effects.length===1 && effects[0].type==='PXNeedModifierEffect','Ambiguous temperature effects');
        return effects[0].amount;
      }
      const from = weather.filter(w=>x.temperature ? w.asset===x.temperature : w.celsius===x.celsius);
      change = points(weather.filter(w=>w.celsius===x.forecastC))-points(from);
      out.weather = {from:from[0].celsius,to:x.forecastC,change,filter:config.query.expression};
    }
    if (x.districts) {
      const active = [], inactive = [], target = t.levels[h.slot4];
      check(Number.isFinite(target),'Unknown target level');
      const needed = w=>Math.max(0,Math.ceil((target-w)/warmthPerBatch));
      for (const d of x.districts) {
        if (d.level===t.slot2 || d.inactive) { inactive.push(d); continue; }
        const config = setup(d.type);
        if (!x.saved && config?.hasHeatAllocation===false) {
          out.withoutAllocation.push({...d,setup:config});
          continue;
        }
        check(Number.isInteger(d.allocation) && d.allocation>=0,'Missing district allocation');
        const warmth = d.warmth ?? d.balance-d.allocation*warmthPerBatch;
        const balance = warmth+d.allocation*warmthPerBatch;
        const projected = warmth+(d.weather===false ? 0 : change)+(d.delta ?? 0);
        check(Number.isFinite(balance) && Number.isFinite(projected),'Provide district warmth or balance');
        const after = projected+d.allocation*warmthPerBatch, required = needed(projected);
        const row = {...d,setup:config,balance,computedLevel:classify(balance),computedNeed:needed(warmth),
          forecastBalance:after,forecastLevel:classify(after),forecastNeed:required,
          extra:Math.max(0,required-d.allocation)};
        if (!(d.ignoreRequirements ?? config?.ignoreRequirements)) {
          const checks = out.allocationConditions.filter(a=>a.level>d.allocation && a.level<=required);
          if (checks.length) row.conditionalSteps = checks.map(a=>a.level);
        }
        if (required>Math.max(...gates.map(a=>a.level))) row.aboveConfiguredRange = true;
        if (Number.isInteger(d.maxLevel)) row.beyondLimit = Math.max(0,required-d.maxLevel);
        active.push(row);
      }
      const allocated = sum(active,'allocation'), required = sum(active,'computedNeed');
      const power = allocated*powerPerBatch, demand = required*powerPerBatch;
      const forecast = sum(active,'forecastNeed')*powerPerBatch;
      out.totals = {target:h.slot4,allocated,required,power,demand,balance:power-demand,
        warmth:allocated*warmthPerBatch,forecast,extraWithoutRedistribution:sum(active,'extra')*powerPerBatch};
      if (x.saved) {
        const s = x.saved, spare = s.FullPotentialPower-power;
        const outside = out.withoutAllocation.reduce((v,d)=>v+Math.max(0,-d.warmth),0);
        const activeDemand = active.reduce((v,d)=>v+Math.max(0,-d.warmth),0);
        out.check = {powerDelta:power-s.PowerAllocated,demandDelta:demand-s.NeedsRequired.Heating,
          warmthDelta:out.totals.warmth-s.HeatAllocated,activeDemand,outside,
          warmthDemandDelta:activeDemand+outside-s.NeedsRequired.Warmth,
          levelMismatches:active.filter(d=>d.level!==d.computedLevel).map(d=>d.id),
          needMismatches:active.filter(d=>d.needed!==d.computedNeed).map(d=>d.id),
          sparePotential:spare,wholeBatches:Math.floor(Math.max(0,spare)/powerPerBatch),
          forecastAbovePotential:Math.max(0,forecast-s.FullPotentialPower),
          forecastAboveLimit:s.unlimited ? undefined : Math.max(0,forecast-s.PowerLimit)};
      }
      out.active = active;
      out.inactive = inactive;
    }
    const power = x.power ?? out.totals?.forecast ?? powerPerBatch;
    out.fuel = base ? fuelBudget(x,base,power) : {unknown:'No fuel map decoded for this mode'};
    out.sources = [...sources.values()];
    return out;
  }
  return {snapshot:input.snapshot,
    cities:input.cities ? input.cities.map(x=>city({forecastC:input.forecastC,...x})) : [city(input)],
    limits:['Forecast holds other effects fixed. Manual rows must match the temperature filter or set weather=false.',
      'Demand is per district before caps. Priority and condition records do not resolve automatic tie breaks.',
      'Fuel equivalents use package rates unless rates supplied. No rounding, grid routing or stock draw simulated.']};
}
