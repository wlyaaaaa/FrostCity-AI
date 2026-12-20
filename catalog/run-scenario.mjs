/** Follow a selected scenario's own presets, level links and explicitly
 * requested DLC. Keep alternative tables and conditional layers separate. */
const plagueClass = 'BP_DLC1_TotalContaminationRatio_Requirement';
const plaguePath = 'Frostpunk2/Content/DLC/C1_Spectrum/BlueprintsNonSerialized/BlueprintRequirements/Tales/'+plagueClass+'.uasset';

// 1.7.1 IsConditionFulfilled uses Get Population From Size Points before
// subtracting vaccinated people. Both arguments to CompareIntegers pass
// through Multiply_DoubleDouble by 100 and Round, independently.
function plaguePercent(input) {
  if (input===undefined) return {};
  if (Number.isFinite(input) && input>=0 && input<=1) return {percent:Math.round(100*input)};
  const {population,vaccinated,contaminated,contaminatedWorkforce} = input??{};
  if (![population,vaccinated,contaminated,contaminatedWorkforce].every(n=>Number.isSafeInteger(n) && n>=0)
      || vaccinated>population) throw Error('Expected contamination ratio 0..1 or four headcounts');
  const numerator = contaminated + contaminatedWorkforce, denominator = population - vaccinated;
  if (!denominator) return {numerator,denominator,zeroPairRejected:!numerator};
  return {numerator,denominator,percent:Math.round(numerator/denominator*100)};
}

export function run(db, input = {}) {
  const {scenario, preset, levels = {}, dlc = [], serenity, size, contamination, deposit} = input;
  const list = db.prepare(`SELECT a.asset,a.path,e.kind,e.value FROM assets a
    JOIN evidence e ON e.asset_id=+a.id WHERE a.type IN ('PXScenario','ElbDlcItem')
    AND e.kind IN ('scenario-config','dlc-injection') ORDER BY a.path`).all()
    .map(({value,...row})=>({...row,...JSON.parse(value)}));
  const scenarios = list.filter(x=>x.kind==='scenario-config');
  const expansions = list.filter(x=>x.kind==='dlc-injection');
  const unique = (rows, label) => {
    if (rows.length!==1) throw Error(`Expected one ${label}, found ${rows.length}: ${rows.map(r=>r.path)}`);
    return rows[0];
  };
  const pick = (rows, id) => unique(rows.filter(x=>x.path===id || x.asset===id),id);
  const config = (s,type) => s.configs.find(c=>c.type===type)?.path;
  const difficulty = s=>config(s,'PXDifficultyLevelConfig');
  const inventory = {
    scenarios:scenarios.map(s=>({asset:s.asset,path:s.path,tags:s.tags,difficulty:difficulty(s)})),
    dlc:expansions.map(({asset,path})=>({asset,path})),
    example:{scenario:'DA_SandboxScenario',preset:'Hard',levels:{Society:'Extreme'}}
  };
  if (!scenario) return inventory;
  if (!Array.isArray(dlc) || !levels || typeof levels!=='object' || Array.isArray(levels)
      || serenity!==undefined && typeof serenity!=='boolean'
      || size!==undefined && (!Number.isInteger(size) || size<0))
    throw Error('Expected dlc array, levels object, boolean serenity and nonnegative integer size');
  if (input.observedDeposit!==undefined && (!deposit || !Number.isSafeInteger(input.observedDeposit) || input.observedDeposit<0))
    throw Error('observedDeposit requires a deposit and a nonnegative whole amount in slot4 units');

  const cache = new Map(), unresolved = [];
  const read = db.prepare(`SELECT o.idx,o.name,o.owner,o.type,e.kind,e.value FROM assets a
    JOIN objects o ON o.asset_id=+a.id LEFT JOIN evidence e ON e.asset_id=o.asset_id AND e.idx=o.idx
    WHERE a.path=?`);
  const fields = db.prepare(`SELECT p.name,p.value FROM assets a JOIN properties p ON p.asset_id=+a.id
    WHERE a.path=? AND p.idx=?`);
  const properties = (path,idx)=>Object.fromEntries(fields.all(path,idx).map(p=>[p.name,JSON.parse(p.value)]));
  function file(path) {
    if (!cache.has(path)) {
      const objects = new Map();
      for (const {idx,name,owner,type,kind,value} of read.all(path)) {
        if (!objects.has(idx)) objects.set(idx,{idx,name,owner,type});
        if (kind) objects.get(idx)[kind] = JSON.parse(value);
      }
      cache.set(path,objects);
    }
    return cache.get(path);
  }
  function data(path,kind) {
    const found = [...file(path).values()].filter(o=>o.owner===0 && o[kind]);
    if (found.length===1) return found[0][kind];
    unresolved.push({path,kind,matches:found.length});
  }
  // Short references are scoped to the importing package and class.
  function link(path,name,type) {
    const objects = file(path), paths = new Set();
    for (const o of objects.values()) if (o.idx<0 && o.name===name && o.type===type) {
      const p = objects.get(o.owner);
      if (p?.type==='Package' && p.name.startsWith('/Game/')) paths.add('Frostpunk2/Content/'+p.name.slice(6)+'.uasset');
    }
    if (paths.size===1) return [...paths][0];
    unresolved.push({path,name,type,candidates:[...paths]});
  }
  const scene = pick(scenarios,scenario), configPath = difficulty(scene);
  const cfg = configPath && data(configPath,'difficulty-config');
  const keyed = rows=>Object.fromEntries((rows??[]).map(({key,value})=>[key.split('::').at(-1),value.path]));
  const presets = keyed(cfg?.presets), categories = keyed(cfg?.categories);
  const result = {scenario:scene.path,tags:scene.tags,configPath,presets,categories,slot0:cfg?.slot0,unresolved,
    scope:'Configured candidates. No load order, DLC activation, native stacking or rounding assumed.'};
  if (preset!==undefined && !Object.hasOwn(presets,preset)) throw Error('Unknown preset: '+preset);
  for (const key of Object.keys(levels)) if (!Object.hasOwn(categories,key)) throw Error('Unknown category: '+key);
  const selected = [], layers = [], actions = [], costs = [], ratios = [], categoryFor = new Map();
  const depositPath = deposit && pick(db.prepare("SELECT asset,path FROM assets WHERE type='PXDepositType'").all(),deposit).path;
  function inspectModifier(path,item,modifier,scope) {
    const objects = file(path), links = objects.get(modifier)?.['modifier-links'];
    if (!links) { unresolved.push({path,modifier}); return {modifier}; }
    const targets = (links.targets??[]).map(i=>objects.get(i)), effects = (links.effects??[]).map(i=>objects.get(i));
    for (const t of targets) for (const e of effects) {
      const source = {path,item,modifier,target:t.idx,effect:e.idx,...scope};
      const ratio = e['ratio-effect'], names = t['modifier-targets'];
      if (e.type==='PXAbilityCostRatioModifierEffect' && ratio && t.type==='PXAllAbilityModifierTarget') {
        const resource = link(path,ratio.target,'PXResource');
        for (const name of names?.abilities??[]) {
          const ability = link(path,name,'PXAbility');
          if (!resource || !ability || link(ability,ratio.target,'PXResource')!==resource) continue;
          const base = data(ability,'ability-layout')?.resources?.[22]?.[ratio.target];
          if (Number.isFinite(base)) costs.push({source,ability,resource,base,ratio:ratio.amount,
            isolated:base*(1+ratio.amount)});
        }
      }
      if (depositPath && t.type==='PXDepositModifierTarget' && e.type==='PXDepositRatioModifierEffect'
          && names?.some(n=>link(path,n,'PXDepositType')===depositPath) && Number.isFinite(e['scalar-effect']))
        ratios.push({source,ratio:e['scalar-effect']});
    }
    return {modifier,targets,effects};
  }
  function itemAt(path,idx,scope) {
    const obj = file(path).get(idx), item = obj['difficulty-modifiers'], act = obj['difficulty-action'];
    if (act) {
      const action = link(path,act.action,'PXOngoingActionType'), values = link(path,act.values,'PXOngoingActionValues');
      if (action && values) actions.push({path,idx,action,values,...scope});
    }
    if (!item && !act && !obj['difficulty-weather'] && !obj['difficulty-sites'] && !obj['difficulty-script'])
      unresolved.push({path,idx,type:obj.type});
    return item ? {...obj,details:item.modifiers.map(m=>inspectModifier(path,idx,m,scope))} : obj;
  }
  function visit(path,category,from) {
    if (!path || layers.some(x=>x.path===path && x.category===category)) return;
    const level = data(path,'difficulty-level');
    if (!level) return;
    const groups = (level.groups??[]).map(idx=>{
      const group = file(path).get(idx)['difficulty-group'];
      if (!group) { unresolved.push({path,idx}); return {idx}; }
      const requirements = group.requirements.map(i=>file(path).get(i));
      const match = requirements.length===1 && requirements[0].type==='PXSerenityRequirement' ? serenity : undefined;
      return {idx,key:group.key,requirements,match:match??null,
        items:match ? group.items.map(i=>itemAt(path,i)) : group.items};
    });
    layers.push({path,category,from,...level,groups,items:level.items.map(i=>itemAt(path,i))});
    if (level.relatedLevel) visit(link(path,level.relatedLevel,'PXDifficultyLevel'),category,path);
  }
  for (const [category,path] of Object.entries(categories)) {
    const members = data(path,'difficulty-category')?.levels.map(n=>link(path,n,'PXDifficultyLevel')).filter(Boolean)??[];
    for (const member of new Set(members)) categoryFor.set(member,categoryFor.has(member) ? null : category);
    const tier = Object.hasOwn(levels,category) ? levels[category] : preset;
    if (tier===undefined) continue;
    if (!Object.hasOwn(presets,tier)) throw Error('Unknown tier for '+category+': '+tier);
    const source = presets[tier], rows = data(source,'difficulty-preset')?.levels??[];
    // S3 presets reference shared category keys but choose S3-specific levels.
    // Resolve these only by exact membership of the selected level asset.
    const choices = rows.map(r=>({key:link(source,r.category,'PXDifficultyLevelCategory'),
      level:r.level && link(source,r.level,'PXDifficultyLevel')}));
    const candidates = choices.filter(r=>r.key===path || members.includes(r.level));
    if (candidates.length!==1) { unresolved.push({category,source,choices}); continue; }
    const {key,level} = candidates[0];
    selected.push({category,tier,source,key,level,keyMatches:key===path,levelListed:members.includes(level)});
    visit(level,category);
  }
  // A different tier excludes a row only within a resolved category.
  function levelMatch(level) {
    if (layers.some(x=>x.path===level)) return true;
    const category = categoryFor.get(level);
    const choice = selected.find(s=>s.category===category && s.levelListed);
    return choice && layers.some(x=>x.path===choice.level && x.category===category) ? false : null;
  }
  // Retain every route into a pack. Following one reference twice must not
  // turn a single serialized effect into two independent modifiers.
  const packs = new Map(), excluded = [], injections = [];
  function follow(path,route) {
    if (route.includes(path)) return;
    const pack = data(path,'injection-pack');
    if (!pack) return;
    if (!packs.has(path)) packs.set(path,{path,routes:[],setups:pack.setups});
    packs.get(path).routes.push(route);
    for (const child of pack.packs??[]) follow(child.path,[...route,path]);
  }
  function inject(path,route) {
    const c = data(path,'injection-config');
    if (!c) return;
    if (route.length && !c.tags.some(tag=>scene.tags.includes(tag))) {
      excluded.push({path,route,tags:c.tags}); return;
    }
    for (const p of c.packs??[]) follow(p.path,[...route,path]);
  }
  const direct = config(scene,'PXDataInjectionConfig');
  if (direct) inject(direct,[]);
  for (const id of new Set(dlc)) {
    const d = pick(expansions,id);
    d.groups.forEach((g,i)=>g.forEach(c=>inject(c.path,[d.path,i])));
  }
  for (const {path,setups} of packs.values()) for (const s of setups??[]) {
    if (s.type!=='PXDifficultyLevelDataInjectionSetup') continue;
    const setup = file(path).get(s.idx)?.['difficulty-injection'];
    if (!setup) unresolved.push({path,idx:s.idx});
    for (const {key,groups} of setup?.entries??[]) {
      const levelMatches = levelMatch(key.path);
      if (levelMatches===false || (levelMatches===null && !categoryFor.has(key.path))) continue;
      const scope = {level:key.path,levelMatches};
      injections.push({path,idx:s.idx,key,levelMatches,groups:groups.map(g=>g.map(i=>itemAt(path,i.idx,scope)))});
    }
  }
  if (depositPath) {
    const slot4 = data(depositPath,'deposit-config')?.slot4;
    result.deposit = {path:depositPath,slot4,ratios};
    if (Number.isFinite(slot4) && ratios.length) result.deposit.hypotheses = {
      eachAlone:ratios.map(r=>slot4*(1+r.ratio)), additive:slot4*(1+ratios.reduce((a,r)=>a+r.ratio,0)),
      compounded:ratios.reduce((a,r)=>a*(1+r.ratio),slot4)};
    if (input.observedDeposit!==undefined && Number.isFinite(slot4)) {
      const {eachAlone=[],additive,compounded} = result.deposit.hypotheses??{};
      const candidates = {slot4,additive,compounded,...Object.fromEntries(eachAlone.map((n,i)=>['eachAlone['+i+']',n]))};
      result.deposit.observation = {amount:input.observedDeposit,
        matchingNearestIntegers:Object.keys(candidates).filter(k=>Math.round(candidates[k])===input.observedDeposit)};
    }
  }
  function table(path) {
    const values = data(path,'ongoing-values');
    if (!values) return {path};
    const objects = file(path), limit = values.slot4??values.slot7;
    const bounds = limit && objects.get(limit.idx)?.['ongoing-size']?.entries;
    const ordered = bounds?.toSorted((a,b)=>a.size-b.size);
    let plague;
    function condition(idx) {
      const o = objects.get(idx), group = o['requirement-group'], ref = o['requirement-reference'];
      if (group) return {idx,operator:group.operator,children:group.children.map(condition)};
      if (ref?.idx>0) return {idx,ref,fields:properties(path,ref.idx)};
      if (ref?.type==='PXDifficultyLevel') return {idx,level:link(path,ref.asset,ref.type)};
      return o;
    }
    const branches = values.branches?.map(b=>{
      const requirements = b.requirements.map(r=>condition(r.idx));
      const children = requirements.flatMap(r=>r.children??[r]);
      const gate = children.find(c=>Object.hasOwn(c,'level')), level = gate?.level;
      const match = gate ? levelMatch(level) : undefined;
      const pair = children.filter(c=>c.ref?.type===plagueClass+'_C');
      let band;
      if (pair.length===2 && [3,4].includes(pair[0].fields.Comparison) && pair[1].fields.Comparison===1 &&
          link(path,plagueClass+'_C','BlueprintGeneratedClass')===plaguePath) {
        plague ??= {source:plaguePath,...plaguePercent(contamination)};
        const {percent} = plague;
        // The first band omits the lower target. Keep comparison codes
        // in requirements and leave threshold inclusivity unresolved.
        const [low,high] = pair.map(c=>Math.round((c.fields['Target Value']??0)*100));
        const position = percent===undefined ? undefined : percent===low || percent===high
          ? 'boundary' : percent>low && percent<high ? 'inside' : 'outside';
        band = {inferredPercent:[low,high],position};
      }
      return {...b,requirements,level,levelMatches:match,band};
    });
    if (plague?.percent!==undefined) {
      plague.candidates = branches.filter(b=>b.levelMatches!==false && ['inside','boundary'].includes(b.band?.position))
        .map(({at,weeks,band,level,levelMatches})=>({at,weeks,position:band.position,level,levelMatches}));
    }
    return {path,...values,branches,bounds,plague,neighbors:size!==undefined && ordered ?
      {atOrBelow:ordered.findLast(r=>r.size<=size),above:ordered.find(r=>r.size>size)}:undefined};
  }
  for (const pair of cfg?.slot4[4]??[]) actions.push({path:configPath,slot:4,action:pair.action.path,values:pair.values.path});
  const ongoing = Object.entries(Object.groupBy(actions,x=>x.action)).map(([action,rows])=>{
    // Action-level requirements can gate the entire activity. The level
    // selecting a timing table alone does not make the activity available.
    const conditions = [...file(action).values()].filter(o=>o.idx>0 && o.type.endsWith('Requirement'))
      .map(o=>({...o,fields:o['requirement-reference']?.idx>0 ?
        properties(action,o['requirement-reference'].idx):undefined}));
    const tables = Object.entries(Object.groupBy(rows,x=>x.values)).map(([path,refs])=>({
      sources:refs.map(({action,values,...source})=>source),...table(path)}));
    return {action,conditions,tables};
  });
  const tagged = layers.flatMap(x=>(x.values??[]).map(v=>({path:x.path,...v})));
  const sharedTags = Object.values(Object.groupBy(tagged,x=>x.tag)).filter(rows=>rows.length>1);
  return {...result,selected,ongoing,costs,layers,sharedTags,injections,packs:[...packs.values()],excluded};
}
