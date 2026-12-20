/** Package rates and independent save observations. No clock or migration simulation. */
const sum = (rows, f) => rows.reduce((n, r) => n + f(r), 0);
const nearest = (rows, n) => rows.filter(x => x.threshold <= n).sort((a,b) => b.threshold-a.threshold)[0];
const f32 = Math.fround;

function growthTraits(db) {
  // Resolve each level through its statistic's actual imports.
  const rows = db.prepare(`SELECT s.id,s.asset,s.path,layout.value AS layout,
      t.asset AS trait,t.path AS source,o.idx,e.value AS delta
    FROM assets s JOIN evidence layout ON layout.asset_id=+s.id AND layout.kind='statistic-layout'
    JOIN links l ON l.asset_id=+s.id AND l.kind='import'
    JOIN assets t ON t.id=l.target AND t.type='PXTraitType'
    LEFT JOIN objects o ON o.asset_id=+t.id AND o.idx>0 AND o.type='PXNaturalGrowthModifierEffect'
    LEFT JOIN evidence e ON e.asset_id=+t.id AND e.idx=o.idx AND e.kind='integer-effect'
    WHERE s.type='PXStatistic' AND s.asset IN ('DA_Cold','DA_Hunger','DA_Crime','DA_Squalor')`).all();
  const result = [];
  for (const [id, refs] of Map.groupBy(rows, r => r.id)) {
    const {asset,path,layout} = refs[0];
    const levels = JSON.parse(layout).levels.map(({trait,threshold}) => {
      const matches = refs.filter(r => r.trait===trait);
      const [ref] = matches;
      if (matches.length!==1) return {threshold,trait,delta:null,candidates:matches.map(r=>r.source)};
      return {threshold,trait,source:ref.source,idx:ref.idx,
        delta:ref.idx===null ? 0 : JSON.parse(ref.delta)};
    });
    result.push({id,stat:asset.slice(3),path,levels});
  }
  return result;
}

function savedEffects(db, entries, base) {
  if (!entries?.length) return;
  const lookup = db.prepare(`WITH RECURSIVE paths(asset_id,idx,chain,type) AS (
    SELECT o.asset_id,o.idx,'',o.type FROM assets a JOIN objects o ON o.asset_id=+a.id
      WHERE a.path=? AND o.owner=0 AND o.idx>0 AND o.name=a.asset
    UNION ALL
    SELECT o.asset_id,o.idx,CASE WHEN p.chain='' THEN o.name ELSE p.chain||'.'||o.name END,o.type
      FROM paths p JOIN objects o ON o.asset_id=p.asset_id AND o.owner=p.idx AND o.idx>0)
    SELECT p.idx,e.value FROM paths p JOIN evidence e ON e.asset_id=p.asset_id AND e.idx=p.idx
      WHERE p.type='PXNaturalGrowthModifierEffect' AND p.chain=? AND e.kind='integer-effect'`);
  const rows = entries.map(r => {
    const candidates=lookup.all(r.path,r.chain);
    const delta=candidates.length===1 ? Number(candidates[0].value) : null;
    return {...r,candidates,delta};
  });
  const known = rows.every(r=>Number.isInteger(r.count) && Number.isFinite(r.delta));
  return {rows,estimateIfAdditive:known ? base+sum(rows,r=>r.count*r.delta) : null};
}

function clock(db, config, traits, input) {
  const {current,level,delta=0,progress,unlocked,savedRates=[]} = input;
  const effects = traits.map(({stat,levels}) => {
    const value = current?.[stat];
    return {stat,value,...nearest(levels,value)};
  });
  const complete = new Set(effects.map(x=>x.stat)).size===4 && effects.length===4 &&
    effects.every(x => Number.isFinite(x.value) && Number.isFinite(x.delta));
  const estimated = complete ? config.slots[4]+sum(effects,x=>x.delta) : null;
  const base = level ?? estimated;
  if (base===null) return {effects,unknown:'Supply level or all four current statistics'};
  if (!Number.isInteger(base) || !Number.isInteger(delta)) throw Error('Expected integer growth level and delta');
  const projected = base+delta;
  // Save maps also contain resolved levels (e.g. 8 and 12). Never use
  // those cached keys as new package thresholds.
  const exact = savedRates.find(x => x.threshold===projected);
  const rate = exact ?? nearest(config.tiers, projected);
  const remaining = unlocked === true && rate?.amount>0 && rate.ticks>0 &&
    Number.isFinite(progress) && progress>=0 && progress<=1
    ? (1-progress)*rate.ticks/rate.amount/1680 : null;
  return {effects,savedEffects:savedEffects(db,input.effects,config.slots[4]),
    estimatedFromSlot4AndTraits:estimated,level,delta,projected,unlocked,progress,
    rateSource:exact?'GrowthLevelToSizeChangeRate':rate?'growth-layout':'below listed range',
    rate,display:nearest(config.display, projected),weeksIfUnchanged:remaining,
    reason:unlocked===false?'locked':rate?.amount===0?'zero rate':remaining===null?'incomplete input or rate':undefined};
}

function labour(db, input) {
  const {groups,absences,absenceLimit,positive,free} = input;
  const query = db.prepare(`SELECT a.path,e.value FROM assets a JOIN evidence e ON e.asset_id=+a.id
    WHERE a.type='PXCommunityType' AND a.asset=? AND e.kind='community-workforce-layout'`);
  const breakdown = groups.map(g => {
    const {name,population,absent,perSize} = g;
    if (![population,absent,perSize].every(Number.isInteger)) throw Error('Expected group population, absent and perSize');
    const available = population-absent;
    const candidates = name ? query.all(name).map(r=>({path:r.path,...JSON.parse(r.value)})) : [];
    return {...g,candidates,available,workers:available*perSize};
  });
  const workers = sum(breakdown,g=>g.workers);
  let targets;
  if (absences && Number.isInteger(absenceLimit)) {
    const {Base,Ratio,Target,Current} = absences;
    targets = Array.from(new Set(Object.values(absences).flatMap(Object.keys)), key => {
      const base=Base[key]??0, ratio=Ratio[key]??0;
      return {key,base,ratio,estimate:base+Math.trunc(f32(absenceLimit*f32(ratio))),
        target:Target[key]??0,current:Current[key]??0};
    });
  }
  return {workers,positive,free,absenceLimit,targets,breakdown,
    residual:Number.isInteger(positive)?positive-workers:undefined};
}

function housing(input) {
  const {population,providers,shelterRatio,shelterSupply,shelterDemand,unassigned,homelessField} = input;
  const validRatio = Number.isFinite(shelterRatio) && shelterRatio>0;
  const rows = providers.map(r => {
    const estimated = validRatio && Number.isInteger(r.units) && r.units>=0
      ? Math.trunc(f32(r.units/f32(shelterRatio))) : null;
    return {...r,estimated};
  });
  const capacity = rows.every(r=>r.estimated!==null) ? sum(rows,r=>r.estimated) : null;
  const savedCapacity = rows.every(r=>Number.isInteger(r.capacity)) ? sum(rows,r=>r.capacity) : null;
  const occupied = rows.every(r=>Number.isInteger(r.occupied)) ? sum(rows,r=>r.occupied) : null;
  return {shelterRatio,shelterSupply,shelterDemand,capacity,savedCapacity,occupied,unassigned,homelessField,
    shortfall:capacity!==null && Number.isInteger(population) ? Math.max(0,population-capacity) : null,
    rows};
}

export function run(db,input={}) {
  const configs = db.prepare(`SELECT a.path,e.value FROM assets a JOIN evidence e ON e.asset_id=+a.id
    WHERE a.type='PXNaturalGrowthConfig' AND e.kind='growth-layout'`).all();
  const matches = configs.filter(c=>!input.config || c.path===input.config);
  const traits = growthTraits(db);
  const data = {source:input.source,population:input.population};
  if (!Object.keys(input).length) {
    data.inputs = 'Use pilot/growth.py output or supply level, unlocked, progress (0..1) and optional delta';
    data.traits = traits;
    data.communitySlots = db.prepare(`SELECT json_extract(value,'$.amount') AS amount,count(*) AS entries
      FROM evidence WHERE kind='community-workforce-layout' GROUP BY amount`).all();
  }
  if (matches.length===1) {
    const {path,value}=matches[0], config=JSON.parse(value);
    data.config = path;
    if (input.level!==undefined || input.current) data.growth=clock(db,config,traits,input);
    else data.rates=config;
  } else data.configCandidates=configs.map(r=>r.path);
  if (input.groups) data.labour=labour(db,input);
  if (input.providers) data.housing=housing(input);
  data.limits = [
    'Slot 4 plus one direct effect per current statistic is an estimate. Saved level takes precedence. Laws and other effects may also apply.',
    'ETA assumes uninterrupted linear progress. The batch headcount and timing of future unlocks are unknown.',
    'Use current absences per group, not city targets, for workers. Positive workforce can include other providers. Free workers are separate.',
    'Housing is estimated per provider at the saved ratio. Use unassigned community counts for the snapshot. Occupancy can differ from capacity.'
  ];
  return data;
}
