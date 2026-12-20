/** Read-only ability comparison. A shown button can still fail eligibility.
 * The three slots match ordered RequirementHandle arrays in 1.7.1 saves. */
import { combine } from './run-events.mjs';

const gates = {12:'requirements',13:'visibility',20:'failure'};
const bool = value => typeof value === 'boolean' ? value : null;
const has = (list, id) => Array.isArray(list) && id ? list.includes(id) : null;

function evaluate(input, node) {
  const {type, idx, evidence:e} = node;
  const condition = e['ability-condition'], slots = condition?.slots;
  const ref = e['requirement-reference'], id = ref?.asset;
  if (bool(input.leaves?.[idx]) !== null) return input.leaves[idx];
  switch (type) {
    case 'PXCurrentDistrictActiveRequirement': return slots?.[1] ? null : bool(input.districtActive);
    case 'PXAbilityActiveRequirement': return has(input.active, id);
    case 'PXPolicyRequirement': return ref?.flag == null ? has(input.policies, id) : null;
    case 'PXUnlockRequirement':
    case 'PXResearchOutcomeRequirement': {
      const link = e['unlock-check'];
      if (!link || link.flag !== undefined) return null;
      return has(type === 'PXUnlockRequirement' ? input.unlocks : input.outcomes, link.asset);
    }
    case 'PXDistrictRequirement': return slots?.[2] === 1 && input.district?.startsWith('DA_') && id ? input.district === id : null;
    case 'PXStatisticRequirement': {
      const value = input.statistics?.[id?.replace(/^DA_/,'')];
      return Number.isFinite(value) && Number.isFinite(ref?.threshold) && ref.slot2 === 3
        ? value >= ref.threshold : null;
    }
    case 'PXBuildingRequirement': {
      if (slots?.[4] !== 1 || slots[6] || !id || !Array.isArray(input.buildings)) return null;
      const found = input.buildings.filter(b => b.id === id);
      if (!found.length) return false;
      // An inactive building can still count. The zero mask alone cannot settle this.
      return found.some(b => b.active === true) ? true : null;
    }
    case 'PXOngoingActionFromDistrictRequirement': {
      const oa = e['district-ongoing-condition'];
      if (!oa || ![undefined,1].includes(oa.mode) || !Array.isArray(input.ongoing)) return null;
      return oa.types.some(id => input.ongoing.includes(id)) === (oa.mode === 1);
    }
    default: return null;
  }
}

function timing(time, {observed:s, now}) {
  const out = {duration9:time[9], cooldownCandidate10:time[10]};
  const active = s?.phaseName === 'Active', cooling = s?.phaseName === 'Cooldown';
  if (!active && !cooling) return out;
  const start = active ? s.activatedTicks : s.finishedTicks;
  const span = time[active ? 9 : 10]?.ticks;
  if (!Number.isSafeInteger(start) || start <= 0 || !Number.isSafeInteger(now) || now < start) return out;
  out.elapsedTicks = now - start;
  if (span > 0 && !(cooling && s.noCooldown)) {
    out.basePhaseEndTick = start + span;
    out.baseWeeksToBoundary = (out.basePhaseEndTick - now) / 1680;
  }
  return out;
}

function gateTree(db, row, input) {
  const objects = new Map();
  for (const {idx,type,name,kind,value} of db.prepare(`
    SELECT o.idx,o.type,o.name,e.kind,e.value FROM objects o
    LEFT JOIN evidence e ON e.asset_id=o.asset_id AND e.idx=o.idx
    WHERE o.asset_id=? AND o.idx>0 AND o.type LIKE '%Requirement'`).all(row.id)) {
    if (!objects.has(idx)) objects.set(idx,{idx,type,name,evidence:{}});
    if (kind) objects.get(idx).evidence[kind] = JSON.parse(value);
  }
  const labels = db.prepare(`SELECT DISTINCT coalesce(l.local,l.en) AS text FROM texts t
    JOIN labels l ON l.ns='' AND l.key=t.key WHERE t.asset_id=? AND t.idx=? ORDER BY t.at`);
  function expand(idx, trail=[]) {
    const node = objects.get(idx);
    if (!node || trail.includes(idx)) return {idx,met:null};
    const group = node.evidence['requirement-group'];
    const wording = labels.all(row.id,idx).map(t=>t.text).filter(t=>t && !t.includes('BLANK_ON_PURPOSE'));
    const text = wording.length ? wording : undefined;
    if (!group) return {...node,text,met:evaluate(input,node)};
    const children = group.children.map(i=>expand(i,[...trail,idx]));
    return {idx,name:node.name,text,operator:group.operator,logic:['all','any','notAll','none'][group.operator ?? 0],
      met:combine(group.operator,children.map(c=>c.met)),children};
  }
  const result = {};
  for (const [slot,role] of Object.entries(gates)) {
    const roots = (row.data.requirements[slot] ?? []).map(i=>expand(i));
    const saved = input.observed?.roots?.[slot];
    result[role] = {slot:Number(slot), met:combine(0,roots.map(c=>c.met)),
      matchesSavedRoots:saved && JSON.stringify(saved) === JSON.stringify(roots.map(r=>r.name)), roots};
  }
  return result;
}

// A reverse check may exist even when this ability itself has no such check.
// Only direct NONE groups under normal requirements give unconditional exclusions here.
function exclusions(db, abilities, row) {
  const refs = db.prepare(`SELECT o.type,e.idx,e.value FROM objects o JOIN evidence e
    ON e.asset_id=o.asset_id AND e.idx=o.idx WHERE o.asset_id=?
    AND ((o.type='PXAbilityActiveRequirement' AND e.kind='requirement-reference')
      OR (o.type='PXCompositeRequirement' AND e.kind='requirement-group'))`);
  const checks = [];
  for (const a of abilities) {
    if (!a.data.requirements[12]) continue;
    const data = new Map(refs.all(a.id).map(r=>[r.idx,JSON.parse(r.value)]));
    for (const root of a.data.requirements[12]) {
      const group = data.get(root);
      if (group?.operator !== 3) continue;
      for (const idx of group.children) {
        const other = data.get(idx)?.asset;
        if (other && (a === row || other === row.asset))
          checks.push({source:a.path,root,idx,excludes:other});
      }
    }
  }
  return checks;
}

export function run(db, input={}) {
  const rows = db.prepare(`SELECT a.id,a.asset,a.path,e.kind,e.idx,e.at,e.value FROM assets a
    JOIN evidence e ON e.asset_id=+a.id WHERE a.type IN ('PXDistrictType','PXAbility','PXAbilityGroup')
    AND e.kind IN ('district-ability-group','ability-group','ability-layout') ORDER BY a.path`).all();
  for (const r of rows) r.data = JSON.parse(r.value);
  const abilities = rows.filter(r=>r.kind==='ability-layout');
  const groups = rows.filter(r=>r.kind==='ability-group');
  const districts = rows.filter(r=>r.kind==='district-ability-group');
  if (!input.ability) {
    const count = f=>abilities.filter(r=>f(r.data)).length;
    return {abilities:abilities.length,groups:groups.length,districtLinks:districts.length,
      withRequirements:count(d=>d.requirements[12]),withVisibility:count(d=>d.requirements[13]),
      withFailure:count(d=>d.requirements[20]),withDuration:count(d=>d.time[9]),
      withCooldownCandidate:count(d=>d.time[10]),withBoth:count(d=>d.time[9] && d.time[10]),
      example:{ability:'DA_EmergencyShifts_DistrictAbility',districtActive:true,ongoing:[],active:[],policies:[]}};
  }
  const found = abilities.filter(r=>r.asset===input.ability || r.path===input.ability);
  if (found.length!==1) return {ability:input.ability,candidates:found.map(r=>r.path)};
  const row = found[0], {asset,path,idx,at,data} = row;
  const unique = abilities.filter(a=>a.asset===asset).length===1;
  const live = input.observed;
  if (live?.id && ![asset,asset.replace(/^DA_/,'')].includes(live.id)) throw Error('Mismatched observed ability');
  const groupPaths = [];
  function descend(group, district, via=[]) {
    if (!group || via.includes(group.path)) return;
    const chain = [...via,group.path];
    const slots = Object.keys(group.data.abilities).filter(k=>group.data.abilities[k].includes(asset));
    if (slots.length) groupPaths.push({district,via:chain,slots});
    for (const name of group.data.groups) {
      const next = groups.filter(g=>g.asset===name);
      if (next.length===1) descend(next[0],district,chain);
    }
  }
  if (unique) for (const d of districts) {
    if (input.district && ![d.path,d.asset].includes(input.district)) continue;
    descend(groups.find(g=>g.path===d.data.path),d.path);
  }
  const checks = gateTree(db,row,input);
  const blocks = [], disagreements = [];
  for (const [role,key] of [['visibility','visible'],['requirements','requirementsMet']]) {
    const saved = bool(input.observed?.[key]), inferred = checks[role].met;
    if (checks[role].matchesSavedRoots===false || (saved!==null && inferred!==null && saved!==inferred))
      disagreements.push(role);
    if ((saved ?? inferred)===false) blocks.push({role,basis:saved===null?'inferred':'observed',
      failingRoots:checks[role].roots.filter(r=>r.met===false).map(r=>r.idx)});
  }
  if (checks.failure.matchesSavedRoots===false) disagreements.push('failure');
  if (['Active','Cooldown'].includes(live?.phaseName)) blocks.push({role:'phase',basis:'observed',phase:live.phaseName});
  for (const key of ['unlockFailures','costFailures'])
    if (live?.[key]?.length) blocks.push({role:key,basis:'observed',reasons:live[key]});
  const wording = db.prepare(`SELECT coalesce(l.local,l.en) AS text FROM texts t
    JOIN labels l ON l.ns='' AND l.key=t.key WHERE t.asset_id=? AND t.idx=? ORDER BY t.at`).all(row.id,idx);
  return {ability:asset,path,idx,at,wording:wording.map(t=>t.text),observed:live,now:input.now,district:input.district,
    blocks,disagreements,checks,baseResources:data.resources,timing:timing(data.time,input),
    districtId:input.districtId, districtActive:input.districtActive, active:input.active, spreads:input.spreads,
    listedDistrictPaths:groupPaths,exclusionChecks:unique ? exclusions(db,abilities,row) : undefined,
    phaseActionSlots:data.actions,modifiers:data.modifiers,
    limits:'Conditional checks only. Empty blocks do not establish availability. Verify phase, resources, live overrides and actor. Failure checks are separate.'};
}
