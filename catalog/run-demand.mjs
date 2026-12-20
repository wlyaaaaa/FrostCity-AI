// Reconcile one save against the local packages, or estimate an explicitly selected set of effects.
const needs = ['Nourishment', 'Possession', 'Shelter'];
// Decode per-person float noise at the same decimal precision as the save reader.
const units = value => Math.round(value * 1e7);
const byNeed = fn => Object.fromEntries(needs.map(k => [k, fn(k)]));
const pathOf = name => name.startsWith('/Game/') ? 'Frostpunk2/Content/' + name.slice(6) + '.uasset' : name;

export function run(db, input = {}) {
  const allocations = db.prepare("SELECT asset,path,idx,at,value FROM clues WHERE kind='allocation-layout'")
    .all().map(row => ({...row,value:JSON.parse(row.value)})).filter(r => r.value.needs);
  if (!input.cities && !input.groups) {
    const candidates = db.prepare(`SELECT asset,path,idx,at,kind,value FROM clues
      WHERE kind IN ('size-modifier','community-needs-layout') OR (kind='resource-map' AND type='PXNeedModifierEffect')`)
      .all().filter(row => needs.some(k => row.value.includes('"DA_'+k+'"')) && (row.kind !== 'resource-map' || /":-/.test(row.value)));
    const counts = {};
    for (const {kind} of candidates) counts[kind] = (counts[kind] ?? 0)+1;
    return {counts, allocations, find:input.find, matches:input.find ?
      candidates.filter(r => r.asset.toLowerCase().includes(input.find.toLowerCase())).map(r=>({...r,value:JSON.parse(r.value)})) : undefined,
      input:'Pass the JSON from pilot/demand.py, {find: substring} or {groups: [{asset,people,effects:["asset#idx"]}], fixed:["asset#idx"]}.'};
  }

  // Resolve the entire owner chain. Several actions can own a PXTimedModifier_0 in the same asset.
  const assets = db.prepare('SELECT id,path,asset FROM assets WHERE path=? OR asset=?');
  const objects = db.prepare('SELECT idx,owner,type,name FROM objects WHERE asset_id=? AND idx>0');
  const query = db.prepare('SELECT idx,at,kind,value FROM evidence WHERE asset_id=? AND kind=?');
  const details = db.prepare('SELECT at,kind,value FROM evidence WHERE asset_id=? AND idx=?');
  function entries({id,path,asset},kind) {
    const tree = new Map(objects.all(id).map(o=>[o.idx,o]));
    return query.all(id,kind).map(r=>{
      const trail = [];
      for (let o=tree.get(r.idx);o && trail.length<tree.size;o=tree.get(o.owner)) trail.unshift(o.name);
      const obj = tree.get(r.idx);
      const modifier = kind==='timed-modifier' ? r.idx : obj?.owner;
      const children = [...tree.values()].filter(o=>o.owner===modifier);
      const targets = children.filter(o=>o.type.endsWith('ModifierTarget')).map(o=>o.type);
      const effects = kind==='timed-modifier' ? children.filter(o=>o.type.includes('ModifierEffect'))
        .map(o=>({idx:o.idx,type:o.type,fields:details.all(id,o.idx).map(e=>({...e,value:JSON.parse(e.value)}))})) : undefined;
      return {...r,path,asset,name:trail.join('.'),type:obj?.type,targets,effects};
    });
  }
  const sources = [], unresolved = [], cache = new Map();
  function resolve(id, kind) {
    const ref = typeof id === 'string' ? id : id.ref;
    const key = kind+' '+ref;
    if (!cache.has(key)) {
      const [identifier, idx] = ref.split('#'), dot = identifier.indexOf('.');
      const nested = identifier.startsWith('/Game/') && dot >= 0;
      const path = pathOf(nested ? identifier.slice(0,dot) : identifier);
      const packages = assets.all(path,path);
      const hits = packages.flatMap(a=>entries(a,kind)).filter(r =>
        (!nested || r.name===identifier.slice(dot+1).replace(':','.')) && (idx===undefined || +idx===r.idx));
      if (packages.length===1 && hits.length===1) {
        const r = hits[0];
        cache.set(key,sources.length);
        sources.push({...r,value:JSON.parse(r.value)});
      } else {
        unresolved.push({ref,kind,candidates:packages.length>1 ? packages.map(a=>a.path) : hits.map(h=>h.path+'#'+h.idx)});
        cache.set(key,null);
      }
    }
    return cache.get(key);
  }
  function effects(list, kind) {
    return list.map(id=>({source:resolve(id,kind), count:typeof id==='string' ? 1 : id.count}));
  }
  function amount(key, list) {
    if (list.some(r => r.source===null || !Number.isSafeInteger(r.count))) return null;
    return list.reduce((sum,r) => sum+r.count*units(sources[r.source].value['DA_'+key] ?? 0), 0);
  }
  function community(g) {
    if (!Number.isSafeInteger(g.people) || g.people<0) throw Error('Expected population in whole people');
    const base = resolve(g.path ?? g.asset,'community-needs-layout');
    const changes = effects(g.effects ?? [],'size-modifier');
    const perThousand = byNeed(k => {
      const rate = sources[base]?.value['DA_'+k], delta = amount(k,changes);
      return rate==null || delta==null || units(rate)+delta>0 ? null : -(units(rate)+delta)/10000;
    });
    return {asset:g.asset ?? g.path.split('/').at(-1), people:g.people,base,changes,perThousand,
      savedBasePerThousand:g.base && byNeed(k=>g.base[k]==null ? null : -units(g.base[k])/10000),
      savedPerThousand:g.perSize && byNeed(k=>g.perSize[k]==null ? null : -units(g.perSize[k])/10000)};
  }
  function city(c) {
    const groups = c.communities.map(community);
    const complete = groups.length && (c.population==null || groups.reduce((s,g)=>s+g.people,0)===c.population);
    const fixed = effects(c.effects ?? [],'resource-map');
    const demand = byNeed(k => {
      const total = field => !complete || groups.some(g=>g[field]?.[k]==null) ? null :
        Math.trunc(groups.reduce((s,g)=>s+g.people*Math.round(g[field][k]*10000),0)/1e7);
      const perHeadTotal = total('perThousand'), add = amount(k,fixed);
      const baseline = perHeadTotal==null || add==null ? null : perHeadTotal + Math.max(0,-add/1e7);
      const saved = c.NeedsRequired?.[k];
      return {perHeadTotal,fixed:add==null ? null : Math.max(0,-add/1e7), calculated:baseline,
        fromSavedRates:c.communities[0]?.perSize && total('savedPerThousand'), sizeNeeds:c.sizeNeeds?.[k],
        cityNeeds:c.cityNeeds?.[k], required:saved, fulfilled:c.NeedsFulfilled?.[k],
        residual:saved!=null && baseline!=null ? saved-baseline : undefined};
    });
    const daily = {};
    for (const [path, record] of Object.entries(c.allocations ?? {})) {
      const allocation = allocations.find(a=>a.path===pathOf(path));
      if (!allocation) continue;
      const resource = allocation.value.resource.slice(3);
      const supply = c.TargetSupply && (c.TargetSupply[resource] ?? 0);
      const direct = c.TargetDemand && (c.TargetDemand[resource] ?? 0);
      const net = supply!=null && direct!=null ? supply-direct+record.usage : null;
      const stock = c.Stock?.[resource] ?? null;
      for (const [name,rate] of Object.entries(allocation.value.needs)) {
        const need = name.slice(3), required = c.NeedsRequired?.[need], received = c.NeedsFulfilled?.[need];
        const unmet = required!=null && received!=null ? Math.max(0,required-received) : null;
        daily[need] = {resource,supply,direct,stock,resourceUsage:record.usage,level:record.level,
          allocated:record.total[need],converted:-record.usage*rate,required,received,unmet,net,
          fullDaysAtCurrentDraw:unmet===0 && net<0 && stock!=null ? Math.floor(stock/-net) : null};
      }
    }
    return {cityKey:c.cityKey,population:c.population,groups,fixed,demand,daily};
  }
  const cities = (input.cities ?? [{communities:input.groups,effects:input.fixed}]).map(city);
  const timers = input.timers?.map(({ref,activation,community,context})=>{
    const source = resolve(ref,'timed-modifier'), duration = sources[source]?.value.ticks;
    const end = duration==null ? null : activation+duration;
    return {source,asset:sources[source]?.asset ?? ref,community,context,activation,duration,end,
      endWeek:end==null ? null : Math.floor(end/1680), tickInWeek:end==null ? null : end%1680,
      remaining:end==null ? null : end-input.ticks};
  }).sort((a,b)=>(a.end ?? Infinity)-(b.end ?? Infinity));
  return {version:input.version,ticks:input.ticks,issues:input.issues,cities,timers,allocations,sources,unresolved,
    scope:'Indices refer to sources, starting at 0. Manual effects assume eligibility. '+
      'Context IDs apply only to this snapshot. Timers assume uninterrupted duration. '+
      'Net uses sparse target maps and signed allocation usage. Priority under competing shortages is unknown.'};
}
