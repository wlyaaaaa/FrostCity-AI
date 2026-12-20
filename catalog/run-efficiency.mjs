/** Local integer production. The caller supplies operating actors and active
 * modifier branches. Output is potential per resource in its native unit. */
const all = (db,sql,...args) => db.prepare(sql).all(...args);
function resolve(db,key,type) {
  const found = all(db,'SELECT id,asset,path,type FROM assets WHERE asset=? OR path=?',key,key)
    .filter(a=>!type || a.type===type);
  if (found.length!==1) throw Error(`Expected one ${type??'asset'} for ${key}: ${JSON.stringify(found)}`);
  return found[0];
}

const imports = (db,id,type) => all(db,`SELECT a.id,a.asset FROM links l JOIN assets a ON a.id=l.target
  WHERE l.asset_id=? AND l.kind='import' AND a.type=?`,id,type);
const entries = (db,id,kind) => all(db,'SELECT idx,at,value FROM evidence WHERE asset_id=? AND kind=?',id,kind)
  .map(e=>({...e,value:JSON.parse(e.value)}));

// The field ratios are float32. Use decimal estimates to keep e.g. 20% of 600
// from turning into 119 because the stored reduction is -0.8000000119.
const decimal = x => Math.round(x*1e6)/1e6;
const scale = (x,factor) => Math.trunc(decimal(x*decimal(factor)));

function levelSet(db,type) {
  const levels = imports(db,type.id,'PXEfficiencyLevel').map(({id,asset})=>{
    const ratio = entries(db,id,'economy-ratio'), links = entries(db,id,'modifier-links');
    if (!ratio.length && !links.length && asset.endsWith('District100'))
      return {asset,percent:100,supply:1,demand:1,staff:1};
    const workers = all(db,`SELECT e.idx,e.value FROM evidence e JOIN objects o
      ON o.asset_id=e.asset_id AND o.idx=e.idx WHERE e.asset_id=? AND e.kind='scalar-effect'
      AND o.type='PXWorkforceRatioModifierEffect'`,id);
    const linked = links.find(({value:v})=>v.effects?.includes(ratio[0]?.idx) && v.effects.includes(workers[0]?.idx));
    const r = ratio[0]?.value;
    const targets = all(db,'SELECT idx,type FROM objects WHERE asset_id=? AND idx>0',id)
      .filter(o=>linked?.value.targets?.includes(o.idx)).map(o=>o.type);
    if (workers.length!==1 || ratio.length!==1 || r.slots?.[2]!==1 || !Number.isFinite(r.supply) ||
        !Number.isFinite(r.demand) || !targets.includes('PXCurrentDistrictModifierTarget') ||
        !targets.includes('PXBuildingsInCurrentDistrictModifierTarget'))
      throw Error('Check efficiency effects in '+asset);
    const staff = decimal(1+Number(workers[0].value));
    return {asset,percent:decimal(staff*100),supply:decimal(1+r.supply),demand:decimal(1+r.demand),
      staff,modifier:linked.idx,ratio:ratio[0].idx,workforce:workers[0].idx};
  }).sort((a,b)=>a.percent-b.percent);
  const districts = all(db,`SELECT count(*) AS n FROM links l JOIN assets a ON l.asset_id=a.id
    WHERE l.target=? AND l.kind='import' AND a.type='PXDistrictType'`,type.id)[0].n;
  return {type:type.asset,districts,stages:imports(db,type.id,'PXUpdateStage').map(x=>x.asset),levels};
}

function index(db) {
  const layoutCounts = all(db,`SELECT a.type,count(*) AS layouts,
    count(json_extract(e.value,'$.resources.integer')) AS direct,
    count(json_extract(e.value,'$.deposits')) AS byDeposit FROM assets a JOIN evidence e ON e.asset_id=a.id
    WHERE a.type IN ('PXBuildingType','PXDistrictType') AND e.kind='economy-layout' GROUP BY a.type`);
  const sets = all(db,"SELECT id,asset FROM assets WHERE type='PXEfficiencyType'").map(t=>levelSet(db,t));
  const outsideSets = all(db,"SELECT asset FROM assets WHERE type='PXEfficiencyLevel'")
    .map(a=>a.asset).filter(asset=>!sets.some(s=>s.levels.some(l=>l.asset===asset)));
  return {layoutCounts,sets,outsideSets,example:{district:'DA_Food_Supply_2_Upgraded',deposit:'DA_SoilDepositCategory',
    buildings:['DA_F_DrumHothouse_Base'],effects:['DA_WorkCompensation_Merit_Policy','DA_Ability_ExcesiveFertilization']},
    inspect:{source:'DA_Toggle_IndustrialGoodsProduction'}};
}

// Resolve modifier → target(s) and effect(s) inside a single package. In
// particular, the same target listed twice is still one recipient.
function branches(db,key) {
  const a = resolve(db,key);
  if (a.type==='PXEfficiencyLevel') throw Error('Staffing is already included in levels');
  const rows = all(db,`SELECT o.idx,o.type,o.owner,o.name,e.kind,e.value FROM objects o LEFT JOIN evidence e
    ON o.asset_id=e.asset_id AND o.idx=e.idx WHERE o.asset_id=? AND o.idx>0`,a.id)
    .map(o=>({...o,value:JSON.parse(o.value)}));
  const result = [];
  for (const {idx,value:v} of rows.filter(o=>o.kind==='modifier-links')) {
    const effects = rows.filter(o=>v.effects?.includes(o.idx) &&
      ['PXEconomyRatioModifierEffect','PXEconomyResourceRatioModifierEffect','PXEconomyModifierEffect'].includes(o.type)
      && ['economy-ratio','parameter-effect','ratio-effect','resource-map'].includes(o.kind));
    if (!effects.length) continue;
    const targets = rows.filter(o=>v.targets?.includes(o.idx));
    const groups = rows.filter(o=>o.kind==='modifier-group' && o.value.modifiers?.includes(idx));
    const conditions = rows.filter(o=>groups.some(g=>g.value.requirements?.includes(o.idx)));
    result.push({source:a.asset,path:a.path,modifier:idx,targets,effects,groups,conditions,time:v.time});
  }
  return result;
}

function applies({type,value},actor) {
  const building = actor.type==='PXBuildingType';
  if (type==='PXCurrentDistrictModifierTarget') return !building;
  if (type==='PXBuildingsInCurrentDistrictModifierTarget') return building;
  if (['PXDistrictModifierTarget','PXBuildingModifierTarget','PXAllBuildingsOfTypeInCurrentDistrictModifierTarget'].includes(type))
    return building!==(type==='PXDistrictModifierTarget') && value?.assets?.includes(actor.asset);
  if (!/^PX(AllBuildingsWithTag(InCurrentDistrict)?|BuildingsWithTagInCurrentCity|AllDistrictsWithTag|CurrentDistrictWithTag|DistrictsWithTagInCurrentCity)ModifierTarget$/.test(type))
    return undefined;
  if (building!==type.includes('Buildings')) return false;
  const match = /^(ALL|ANY|NONE)\(\s*([\w., ]+)\s*\)$/.exec(value);
  if (!match) return undefined;
  const hits = match[2].trim().split(/,\s*/).map(t=>actor.tags.some(tag=>tag===t || tag.startsWith(t+'.')));
  return match[1]==='ALL' ? hits.every(Boolean) : hits.some(Boolean)===(match[1]==='ANY');
}

function actor(db,key,type,deposit,injection) {
  const a = resolve(db,key,type), layouts = entries(db,a.id,'economy-layout');
  if (layouts.length!==1) throw Error('Check economy-layout for '+a.path);
  const {value:v,idx} = layouts[0];
  let config = v.resources, injectedBy;
  if (injection) {
    const pack = resolve(db,injection,'PXDataInjectionPack');
    const groups = entries(db,pack.id,'economy-injection').flatMap(e=>e.value.extraction??[])
      .filter(group=>group.targets.includes(a.asset) && Object.hasOwn(group.deposits,deposit));
    if (groups.length!==1) throw Error('Choose one injected deposit in '+pack.path);
    config = groups[0].deposits[deposit];
    injectedBy = pack.path;
  } else if (v.deposits && !deposit) {
    const choices = Object.entries(v.deposits).map(([deposit,m])=>({deposit,...m}));
    const packs = all(db,`SELECT a.asset,e.value FROM assets a JOIN evidence e ON e.asset_id=a.id
      WHERE a.type='PXDataInjectionPack' AND e.kind='economy-injection'`);
    for (const pack of packs) for (const row of JSON.parse(pack.value).extraction??[])
      if (row.targets.includes(a.asset)) for (const [deposit,m] of Object.entries(row.deposits))
        choices.push({deposit,injection:pack.asset,...m});
    return {...a,choices};
  } else if (v.deposits || deposit) {
    if (!v.deposits || !Object.hasOwn(v.deposits,deposit))
      throw Error('Select a deposit for '+a.asset+': '+Object.keys(v.deposits??{}).join(', '));
    config = v.deposits[deposit];
  }
  const tags = [...(v.tags??[]),...(v.depositTags?.[deposit]??[])];
  return {...a,idx,tags,workforce:v.workforce,deposit,injectedBy,at:config?.at,
    integer:config?.integer??{},unscaledFractions:config?.fractional,modifierGroups:v.modifierGroups};
}

function plan(db,effects,actors) {
  const chosen = [], seen = new Set();
  for (const spec of effects) {
    const {source,modifier} = typeof spec==='string' ? {source:spec} : spec;
    const choices = branches(db,source);
    const matches = choices.filter(b=>modifier===undefined || modifier===b.modifier);
    if (matches.length!==1 || seen.has(matches[0].path+'#'+matches[0].modifier))
      throw Error(`Select one distinct modifier for ${source} using {source,modifier}: ${choices.map(b=>b.modifier)}`);
    const branch = matches[0];
    seen.add(branch.path+'#'+branch.modifier);
    branch.recipients = [];
    for (const [i,a] of actors.entries()) {
      const tests = branch.targets.map(t=>applies(t,a));
      if (tests.includes(true)) branch.recipients.push(i);
      else if (!tests.length || tests.includes(undefined)) throw Error('Unresolved target for '+source);
    }
    chosen.push(branch);
  }
  return chosen;
}

function prepare(actor,effects) {
  const base = {...actor.integer};
  for (const e of effects.filter(x=>x.kind==='resource-map'))
    for (const [key,n] of Object.entries(e.value)) base[key] = (base[key]??0)+n;
  return Object.entries(base).map(([resource,amount])=>{
    let ordinary = 0;
    const marked = [];
    for (const {kind,value:v} of effects) {
      if (kind==='economy-ratio') {
        const delta = amount>0 ? v.supply : v.demand;
        if (!delta) continue;
        if (v.slots?.[2]===1) marked.push(decimal(delta));
        else ordinary += delta;
      } else if (kind==='parameter-effect' || kind==='ratio-effect') {
        const rates = kind==='ratio-effect' ? [v] : v.slots[0];
        if (!rates || rates.some(r=>!r.target) || v.slots?.[1]) throw Error('Check resource ratio for '+actor.asset);
        ordinary += rates.find(r=>r.target===resource)?.amount??0;
      }
    }
    ordinary = decimal(ordinary);
    if (ordinary < -1 || marked.length>1) throw Error('Unresolved ratio stacking for '+actor.asset);
    return {resource,amount,ordinary,beforeLevel:scale(amount,1+ordinary),marked:marked[0]};
  });
}

function collapse(values) {
  const numbers = Object.values(values);
  return numbers.every(n=>n===numbers[0]) ? numbers[0] : values;
}

// A paused 1.7.1 comparison separates the four orders for Emergency Shifts on
// Food Districts. The same slot on another ability is not enough evidence.
function foodShift(actors,effects) {
  const resource = 'DA_Core_FoodResource';
  const shift = effects.find(b=>b.source==='DA_EmergencyShifts_DistrictAbility');
  if (!actors[0].tags.includes('District.FoodSupply') ||
      !shift?.effects.some(e=>e.kind==='economy-ratio' && e.value.supply===0.25 && e.value.slots?.[2]===1))
    return;
  for (const [i,a] of actors.entries()) {
    if (!a.rates.some(r=>r.resource===resource && r.amount>0)) continue;
    if (!shift.recipients.includes(i) || (i && !a.tags.includes('Building.Agriculture'))) return;
  }
  return {resource,model:'combinedSum',source:shift.source,
    basis:'Inferred for Food Districts and hothouses from one 1.7.1 expanded district with a standard hothouse, Efficiency Bonuses and Excessive Fertilisation.'};
}

// Compare integer operations per producer before adding district totals.
function project(actors,level,order) {
  const totals = {inputs:{},outputs:{}}, byActor = [], workers = [];
  for (const a of actors) {
    const rates = {};
    workers.push(a.workforce<0 ? scale(-a.workforce,level.staff) : null);
    for (const {resource,amount,beforeLevel:x,marked:y=0} of a.rates) {
      const factor = amount>0 ? level.supply : level.demand;
      const candidates = {
        combinedProduct:scale(x,factor*(1+y)),staffThenEffect:scale(scale(x,factor),1+y),
        effectThenStaff:scale(scale(x,1+y),factor),combinedSum:factor+y<0 ? null : scale(x,factor+y)
      };
      rates[resource] = amount>0 && resource===order?.resource ? candidates[order.model] : collapse(candidates);
      const sum = totals[amount<0 ? 'inputs' : 'outputs'][resource]??={};
      for (const [name,n] of Object.entries(candidates))
        sum[name] = n===null || sum[name]===null ? null : (sum[name]??0)+Math.abs(n);
    }
    byActor.push(rates);
  }
  let comparison;
  for (const side of Object.values(totals)) for (const [key,values] of Object.entries(side)) {
    if (side===totals.outputs && key===order?.resource) {
      comparison = values;
      side[key] = values[order.model];
    } else side[key] = collapse(values);
  }
  const totalJobs = workers.every(Number.isFinite) ? workers.reduce((sum,n)=>sum+n,0) : null;
  return {percent:level.percent,baseJobsAtLevel:workers,totalJobs,byActor,...totals,comparison};
}

export function run(db,input={}) {
  if (input.source) return {branches:branches(db,input.source)};
  if (!input.district) return index(db);
  const district = actor(db,input.district,'PXDistrictType',input.deposit,input.injection);
  if (district.choices) return {district,scope:'Select one active deposit and its injection pack if listed.'};
  const actors = [district,...(input.buildings??[]).map(b=>actor(db,b,'PXBuildingType'))];
  const effects = plan(db,input.effects??[],actors);
  const types = imports(db,district.id,'PXEfficiencyType');
  if (types.length>1) throw Error('Multiple efficiency types for '+district.asset);
  const profile = types.length ? levelSet(db,types[0]) : null;
  for (const [i,a] of actors.entries())
    a.rates = prepare(a,effects.filter(b=>b.recipients.includes(i)).flatMap(b=>b.effects));
  const levels = profile?.levels??[{percent:null,staff:1,supply:1,demand:1}];
  const order = foodShift(actors,effects);
  return {actors,effects,profile,order,projections:levels.map(level=>project(actors,level,order)),
    scope:'Inferred integer potential in native units for operating actors and specified active branches. No eligibility, extra job modifiers, stock limits, needs, fractional accumulation or delivery. Null percent means no imported level set. Multiple values are competing rounding or stacking models.'};
}
