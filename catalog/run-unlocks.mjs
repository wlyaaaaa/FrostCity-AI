/** Evaluate only the requirement lists linked by the containing object.
 * A satisfied list does not imply selection, payment or a particular DLC order. */
import { combine } from './run-events.mjs';
import { matchTags } from './tag-query.mjs';

const bool = x => typeof x==='boolean' ? x : null;
const all = rows => combine(0,rows.map(r=>r.pass));
const variants = v => v.outcomes ?? v.policies ?? [];

const parsed = ({value,...r})=>({...r,value:JSON.parse(value)});

// A single reference is 14 bytes including the object header and trailer.
// A decoded display hint adds no test. Even a zero-masked mode is explicit.
function plainReference(type,length,ref,condition) {
  if (ref.zeroSlots?.length || condition?.zeroSlots?.length) return false;
  if (!condition) return length===14;
  const hint = type==='PXBuildingRequirement' ? '7' : '2';
  return Object.entries(condition.slots).every(([slot,value])=>
    slot==='0' || (slot===hint && value!==null && typeof value==='object'));
}

function objectives(db,asset) {
  const rows = db.prepare(`SELECT a.id,a.path,a.asset,e.idx,e.at,e.value FROM evidence e
    JOIN assets a ON a.id=e.asset_id WHERE e.kind='quest-resource-call'`).all();
  if (asset===undefined) return rows.map(({asset,idx})=>({asset,idx}));
  const defaults = db.prepare(`SELECT p.idx,p.at,p.value FROM properties p
    JOIN objects o ON o.asset_id=p.asset_id AND o.idx=p.idx
    JOIN objects c ON c.asset_id=p.asset_id AND c.idx=? AND c.type='BlueprintGeneratedClass'
    WHERE p.asset_id=? AND p.name=? AND o.name='Default__'||c.name`);
  const label = db.prepare("SELECT en,local FROM labels WHERE ns='' AND key=?");
  return rows.filter(r=>r.asset===asset || r.path===asset).map(parsed).map(({id,value,...r})=>{
    const resolve = x=>x?.field ? {...x,defaults:defaults.all(x.idx,id,x.field).map(parsed)} : x;
    for (const text of [value.title,value.detail]) if (text?.key) text.label = label.get(text.key);
    return {...r,...value,resource:resolve(value.resource),amount:resolve(value.amount)};
  });
}

function slots(kind,v) {
  if (kind==='research-tree') return v.requirements.map(x=>[x.slot,x.children]);
  if (kind==='research-outcome') return [[8,(v.requirements??[]).map(x=>x.idx)]];
  if (kind==='research-injection') return (v.requirementLists??[]).map((list,i)=>[i,list]);
  if (kind==='policy-layout') return Object.entries(v.links).filter(([k])=>[8,11,12,13].includes(+k));
  return Object.entries(v.requirements??{});
}

export function run(db,input={}) {
  const rows = db.prepare(`SELECT a.id,a.path,a.asset,e.idx,e.at,e.kind,e.value
    FROM assets a JOIN evidence e ON e.asset_id=a.id JOIN objects o ON o.asset_id=e.asset_id AND o.idx=e.idx
    WHERE (a.type IN ('PXResearchTopic','PXResearchOutcome','PXLawType','PXPolicyType') AND o.owner=0
    AND e.kind IN ('research-tree','research-outcome','law-layout','policy-layout'))
    OR e.kind IN ('research-injection','law-injection')`).all();
  const base = [], extra = [], counts = {};
  for (const r of rows) {
    r.value = JSON.parse(r.value);
    (r.kind.endsWith('injection') ? extra : base).push(r);
    counts[r.kind] = (counts[r.kind]??0)+1;
  }
  const configs = db.prepare(`SELECT a.asset,a.path,p.idx,p.at,json_array_length(p.value) AS keys,p.value
    FROM properties p JOIN assets a ON a.id=p.asset_id WHERE p.name=?`)
    .all("Unlocks used in Scenario - Sandbox should set all these to 'True'");
  const replacements = db.prepare(`SELECT a.id,a.path,p.idx,p.at,json_extract(p.value,'$') AS policy
    FROM properties p JOIN assets a ON a.id=p.asset_id JOIN objects o ON o.asset_id=p.asset_id AND o.idx=p.idx
    WHERE p.name='Policy' AND o.type='BP_SetFallbackPolicy_GameplayAction_C'`).all();
  const match = (list,name)=>list.filter(x=>x.asset===name || x.path===name);
  const selected = match(base,input.asset);
  if (selected.length!==1) {
    const quests = objectives(db,input.asset);
    if (input.asset!==undefined && quests.length) return {quests};
    return {counts,fallbackActions:replacements.length,quests,
      sandbox:configs.map(({value,...source})=>source),
      examples:['research-tree','research-outcome','law-layout','policy-layout'].map(kind=>
        base.find(r=>r.kind===kind && slots(kind,r.value).some(([,ids])=>ids.length>1))?.asset),
      query:input.asset,matchingPaths:selected.map(r=>r.path)};
  }
  const [focus] = selected, presets = match(configs,input.sandbox);
  if (input.sandbox!==undefined && presets.length!==1) throw Error('Choose one sandbox config from the index');
  const sandbox = new Set(presets.length ? JSON.parse(presets[0].value) : []);
  const lookup = db.prepare('SELECT path FROM assets WHERE asset=?');
  const unique = name => lookup.all(name).length===1;
  const state = (asset,path)=>bool(input.state?.[path]) ?? (unique(asset) ? bool(input.state?.[asset]) : null);
  const imports = db.prepare(`SELECT a.id,a.path FROM objects o JOIN objects p ON p.asset_id=o.asset_id AND p.idx=o.owner
    JOIN assets a ON a.path='Frostpunk2/Content/'||substr(p.name,7)||'.uasset'
    WHERE o.asset_id=? AND o.idx<0 AND o.type=? AND o.name=? AND p.type='Package' AND p.name LIKE '/Game/%'`);
  const source = db.prepare(`SELECT o.type,o.length,e.at,e.kind,e.value FROM objects o
    LEFT JOIN evidence e ON e.asset_id=o.asset_id AND e.idx=o.idx WHERE o.asset_id=? AND o.idx=?`);
  const wording = db.prepare(`SELECT t.at,l.en,l.local FROM texts t LEFT JOIN labels l ON l.ns='' AND l.key=t.key
    WHERE t.asset_id=? AND t.idx=? ORDER BY t.at LIMIT 1`);
  const properties = db.prepare('SELECT name,value FROM properties WHERE asset_id=? AND idx=?');
  const assignments = db.prepare(`SELECT a.path,e.idx,e.at,e.kind,e.value FROM evidence e JOIN assets a ON a.id=e.asset_id
    WHERE e.kind='unlock-action' OR (e.kind='unlock-call' AND json_extract(e.value,'$.callee')='SetUnlockActive')`).all().map(parsed);
  const template = db.prepare(`SELECT e.idx,e.at,e.kind,e.value FROM assets a JOIN evidence e ON e.asset_id=+a.id WHERE a.path=?`);
  const actions = db.prepare(`SELECT idx,at,kind,value FROM evidence WHERE asset_id=? AND kind IN ('choice-actions','message-context')`);
  const returns = db.prepare(`SELECT e.idx,e.at,e.value FROM objects o JOIN evidence e ON e.asset_id=o.asset_id AND e.idx=o.idx
    WHERE o.asset_id=? AND o.name='IsConditionFulfilled' AND e.kind='boolean-branches'`);
  const times = db.prepare(`SELECT idx,at,name,value FROM properties WHERE asset_id=? AND type='PXGameTime'`);
  const keys = new Set();

  function evaluate(r,idx) {
    const data = source.all(r.id,idx), {type,length} = data[0]??{};
    const v = Object.fromEntries(data.map(x=>[x.kind,JSON.parse(x.value)]));
    const node = {idx,type,hint:wording.get(r.id,idx),pass:null};
    const group = v['requirement-group'];
    if (group) {
      const children = group.children.map(i=>evaluate(r,i));
      return {...node,operator:group.operator,inferred:['ALL','ANY','NOT ALL','NONE'][group.operator??0],
        children,pass:combine(group.operator,children.map(c=>c.pass))};
    }
    const ref = v['requirement-reference'], link = v['unlock-check'];
    const affinity = v['affinity-threshold']??v['community-requirement'];
    const ability = v['ability-condition'], tool = v['faction-requirement'];
    let query = data.filter(x=>x.kind==='tag-query').length===1 ? v['tag-query'] : undefined;
    let scope;
    if (type==='PXScenarioScriptTagRequirement') scope = 'scenarioTags';
    if (type==='PXPlaythroughTagRequirement') scope = 'playthroughTags';
    if (ref) {
      node.ref = ref;
      const candidates = imports.all(r.id,ref.type,ref.asset);
      node.path = link?.path ?? (candidates.length===1 ? candidates[0].path : undefined);
      if (link?.text) node.sourceText = link.text;
      if (link?.flag!==undefined) node.flag = link.flag;
      if (ability) node.condition = ability;
      if (type==='PXUnlockRequirement' && node.path) keys.add(node.path);
      // Plain policy references occupy one four-byte slot. Extra flags
      // or an unrecognised layout need an observation at the leaf.
      if (type==='PXBlueprintRequirement') {
        node.fields = Object.fromEntries(properties.all(r.id,ref.idx).map(p=>[p.name,JSON.parse(p.value)]));
        const classes = imports.all(r.id,'BlueprintGeneratedClass',ref.type);
        if (classes.length===1) {
          const [{id,path}] = classes;
          node.blueprint = {path,times:times.all(id).map(parsed),terminal:returns.all(id).map(parsed)};
        }
        if (ref.type==='BP_HasPlaythroughTag_Requirement_C' && plainReference(type,length,ref,ability)) {
          query = node.fields['Tag Query'];
          scope = 'playthroughTags';
        }
      } else if (node.path && (link && link.flag===undefined ||
          type==='PXPolicyRequirement' && length===14 ||
          ['PXResearchTopicRequirement','PXBuildingRequirement'].includes(type) && plainReference(type,length,ref,ability) ||
          ['PXFactionRequirement','PXResourceUnlockedRequirement'].includes(type))) {
        node.pass = state(ref.asset,node.path);
        if (type==='PXUnlockRequirement' && node.pass===null && sandbox.has(ref.asset) && unique(ref.asset)) {
          node.pass = true;
          node.fromSandbox = true;
        }
      }
    }
    if (type==='PXPlayerAffinityRequirement' && affinity) {
      node.axis = affinity.axis;
      node.minimum = affinity.amount??affinity.amounts?.[2];
      node.current = input.affinity?.[node.axis];
      if (Number.isFinite(node.current) && Number.isFinite(node.minimum) && !affinity.codes)
        node.pass = node.current>=node.minimum;
    }
    if (query || v['tag-expression']) {
      node.expression = query?.expression ?? v['tag-expression'];
      node.scope = scope;
      node.pass = scope ? matchTags(query?.tree,input[scope]) : null;
      // In native queries the stored ASCII description ends at the hint
      // or the trailer. An intervening mode byte can change the test.
      if (node.pass!==null && type!=='PXBlueprintRequirement') {
        const at = data.find(x=>x.kind==='tag-expression')?.at;
        const end = at + Buffer.byteLength(query.expression) + 1;
        const gap = (node.hint?.at ?? length-4) - end;
        if (gap!==0) { node.unresolvedTagBytes = gap; node.pass = null; }
      }
    }
    if (tool) {
      node.tool = tool;
      if (tool.flag===undefined) node.pass = bool(input.tools?.[tool.tag]);
    }
    const observed = bool(input.checks?.[r.path+'#'+idx]) ??
      (unique(r.asset) ? bool(input.checks?.[r.asset+'#'+idx]) : null);
    if (observed!==null) { node.observed = true; node.pass = observed; delete node.fromSandbox; }
    return node;
  }

  function modifier(id,idx) {
    const links = source.all(id,idx).find(x=>x.kind==='modifier-links');
    const effects = links && JSON.parse(links.value).effects?.map(i=>{
      const clues = source.all(id,i).filter(x=>x.kind).map(parsed).map(({kind,value})=>({
        kind,value,template:kind==='effect-template' ? template.all(value.path).map(parsed) : undefined
      }));
      return {idx:i,clues};
    });
    return {idx,effects};
  }

  function describe({value:v,id,...r}) {
    const lists = slots(r.kind,v).filter(([,ids])=>ids.length).map(([slot,ids])=>{
      const tests = ids.map(idx=>evaluate({...r,id},idx));
      return {slot:+slot,tests,pass:all(tests)};
    });
    const result = {...r,lists,ifAllLists:all(lists)};
    if (r.kind.endsWith('injection')) return {...result,injection:v};
    result.label = wording.get(id,r.idx);
    result.state = state(r.asset,r.path);
    if (r.kind==='policy-layout' && unique(r.asset))
      result.fallbackFrom = replacements.filter(x=>x.policy===r.asset).map(({id,...src})=>({
        ...src,links:actions.all(id).map(parsed).filter(a=>a.value.actions?.some(x=>x.idx===src.idx))
          .map(({value,...a})=>({...a,slot:value.slot}))
      }));
    const direct = v.links?.[6] ?? v.modifiers?.map(x=>x.idx);
    if (direct) result.modifiers = direct.map(idx=>modifier(id,idx));
    if (v.links?.[7] || v.links?.[9] || v.links?.[10])
      result.otherLinks = {conditional:v.links[7],slot9:v.links[9],slot10:v.links[10]};
    if (v.actions) result.actions = v.actions;
    return result;
  }

  const parents = base.filter(r=>variants(r.value).includes(focus.asset) && unique(focus.asset));
  if (['research-tree','law-layout'].includes(focus.kind)) parents.push(focus);
  const named = new Set([...parents,focus].map(r=>r.asset).filter(unique));
  const injections = extra.filter(r=>[r.value.topic,r.value.law,...variants(r.value)].some(x=>named.has(x)));
  const paths = list => list.flatMap(asset=>{
    const candidates = match(base,asset);
    return unique(asset) && candidates.length===1 ? [describe(candidates[0])] :
      [{asset,candidates:candidates.map(r=>r.path)}];
  });
  const families = parents.map(r=>{
    const parent = describe(r);
    const branches = paths(variants(r.value)).map(branch=>({...branch,ifAllBaseLists:branch.lists ?
      all([...parent.lists,...branch.lists]) : null}));
    return {parent,branches};
  });
  const standalone = parents.length ? undefined : describe(focus);
  const additions = injections.map(r=>{
    const owner = r.value.law??r.value.topic;
    const parent = parents.some(p=>p.asset===owner) ? undefined : paths([owner])[0];
    return {...describe(r),parent,branches:paths(variants(r.value))};
  });
  return {focus:focus.path,sandbox:presets[0]?.path,families,standalone,additions,
    writes:assignments.filter(x=>keys.has(x.value.path)),
    scope:'ifAllBaseLists assumes all listed topic/law and branch tests apply. null = unknown or no tests. Additions, actions and selection are separate.'};
}
