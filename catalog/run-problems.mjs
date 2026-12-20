// Match the six shared city gauges to their own imported traits. Only the daily
// movement and the timing of a trait change are estimates, never an event clock.
const names = ['Cold', 'Crime', 'Hunger', 'Sickliness', 'Squalor', 'Tension'];
const entries = 'Frostpunk2/Content/Scenarios/Shared/Configs/Statistics/Entries/';
const day = 240, traitInterval = 70;

function lookup(db) {
  const config = db.prepare(`SELECT a.id, a.path, e.idx, e.at, e.value
    FROM assets a JOIN evidence e ON e.asset_id=a.id
    WHERE a.type='PXStatistic' AND a.path=? AND e.kind='statistic-layout'`);
  const imports = db.prepare(`SELECT DISTINCT t.id,t.path FROM links l JOIN assets t ON t.id=l.target
    WHERE l.asset_id=? AND l.kind='import' AND t.type='PXTraitType' AND t.asset=?`);
  const changes = db.prepare(`SELECT e.idx, e.at, e.kind, e.value FROM objects o
    JOIN evidence e ON e.asset_id=o.asset_id AND e.idx=o.idx
    JOIN objects parent ON parent.asset_id=o.asset_id AND parent.idx=o.owner
    WHERE o.asset_id=? AND parent.owner=0 AND parent.type='PXTraitType' AND o.type='PXStatisticModifierEffect'
      AND e.kind IN ('parameter-effect','statistic-effect')`);
  const result = {};
  for (const name of names) {
    const records = config.all(entries+'DA_'+name+'.uasset');
    if (records.length !== 1) throw new Error('Expected one shared statistic layout for '+name);
    const {id, path, idx, at, value} = records[0];
    const {rates, levels} = JSON.parse(value);
    for (const level of levels) {
      level.imports = imports.all(id, level.trait).map(t => {
        const effects = changes.all(t.id);
        return {path:t.path, effects:effects.map(({value,...ref})=>({...ref, value:JSON.parse(value)}))};
      });
    }
    result[name] = {path, idx, at, rates, levels:levels.sort((a,b)=>a.threshold-b.threshold)};
  }
  return result;
}

function movement(rule, saved, ticks) {
  const {current, target, rise, fall, trait, activationTicks, unexplained} = saved;
  if (![current, target].every(Number.isFinite)) throw new Error('Need numeric current and target');
  const band = x => rule.levels.findLast(l=>l.threshold<=x)?.trait;
  const limit = Math.max(0, Math.min(100, target));
  const direction = Math.sign(limit-current);
  const out = {current, target, trait, activationTicks, unexplained, limit,
    currentBand:band(current), targetBand:band(limit),
    direction:direction>0 ? 'up' : direction<0 ? 'down' : 'steady'};
  if (!direction) return {...out, afterWeek:current};
  const slot = direction>0 ? 3 : 4;
  const rate = rule.rates.find(r=>r.slot===slot);
  const ratio = direction>0 ? rise : fall;
  if (!Number.isFinite(ratio) || ratio<0 || !(rate?.ticks>0) || !(rate.amount>0))
    return {...out, timing:'missing rate or directional multiplier'};
  const delta = Math.fround(direction*rate.amount*ratio*day/rate.ticks);
  out.dailyStep = delta;
  let x = current;
  // Record the first band change. A downward crossing must pass below the boundary.
  for (let step=1; step<=3650; step++) {
    const next = Math.fround(x+delta);
    const value = direction>0 ? Math.min(next,limit) : Math.max(next,limit);
    if (!out.crossing && band(value)!==out.currentBand) {
      const crossing = out.crossing = {dailyUpdates:step, value, band:band(value)};
      if (Number.isSafeInteger(ticks) && ticks>=0) {
        crossing.valueTicks = (Math.floor(ticks/day)+step)*day;
        crossing.estimatedActivationTicks = Math.ceil(crossing.valueTicks/traitInterval)*traitInterval;
      }
    }
    if (step===7 || value===limit || value===x) out.afterWeek ??= value;
    if (value===limit || value===x || (step>=7 && (out.crossing || out.targetBand===out.currentBand))) break;
    x = value;
  }
  if (!out.crossing && out.currentBand!==out.targetBand) out.timing='no crossing within 3650 daily updates';
  return out;
}

export function run(db, input={}) {
  const rules = lookup(db);
  const cities = input.cities ?? (input.stats ? [input] : []);
  const estimates = cities.map(({cityKey, stats, parts})=>{
    const readings = {};
    for (const name of Object.keys(stats)) {
      if (!names.includes(name)) throw new Error('Unknown city problem: '+name);
      readings[name] = movement(rules[name], stats[name], input.ticks);
      if (parts) readings[name].contributions = parts
        .filter(p=>name in p.total || name in p.base)
        .map(({total,base,...ref})=>({...ref, base:base[name], total:total[name]}));
    }
    return {cityKey, readings};
  });
  return {saveVersion:input.saveVersion, ticks:input.ticks, estimates, rules,
    assumptions:'One 1.7.1 run. Fixed targets and saved multipliers, current range 0..100. '+
      'Slots 3/4 rise/fall. Estimated updates every 240 ticks, trait checks on multiples of 70. '+
      'Trait effects are raw package entries. Other effects and future target changes are not simulated.'};
}
