/** Resolve authored requests. A set-false call and a clear-all call are different. */
const match = (row,key)=>row.asset===key || row.path===key;
const unpack = row=>({...row,value:JSON.parse(row.value)});

function bindings(db,calls) {
  const instances = db.prepare(`
    SELECT a.id,a.path,a.asset,o.idx,o.owner FROM links l JOIN assets a ON a.id=l.asset_id
    JOIN objects o ON o.asset_id=l.asset_id JOIN objects p ON p.asset_id=o.asset_id AND p.idx=o.owner
    WHERE l.target=? AND l.kind='import' AND o.idx>0 AND o.type=?
      AND p.type IN ('PXBlueprintGameplayAction','PXBlueprintRequirement')`);
  const property = db.prepare('SELECT type,at,value FROM properties WHERE asset_id=? AND idx=? AND name=?');
  const imported = db.prepare(`
    SELECT a.path,a.asset FROM links l JOIN assets a ON a.id=l.target
    WHERE l.asset_id=? AND l.kind='import' AND a.type='PXPredefinedModifier' AND a.asset=?`);
  const records = [];
  for (const {id,idx,at,path,owner,asset,cls,cdo,value} of calls) {
    const sites = ['ExecuteAction','IsConditionFulfilled'].includes(owner) ? instances.all(id,cls) : [];
    for (const site of [null,...sites]) {
      const fields = [];
      function bind(arg) {
        if (arg?.cases) return {...arg,cases:arg.cases.map(c=>({...c,value:bind(c.value)})),fallback:bind(arg.fallback)};
        if (!arg?.field || arg.owner!==cls || arg.context) return arg;
        // An encoded zero overrides class defaults. Absence alone doesn't supply a boolean.
        for (const source of [site,{id,idx:cdo,path}]) {
          if (!source?.idx) continue;
          const field = property.get(source.id,source.idx,arg.field);
          if (!field) continue;
          const v = JSON.parse(field.value);
          fields.push({name:arg.field,path:source.path,idx:source.idx,at:field.at,value:v});
          if (field.type==='BoolProperty') return v?.zeroMasked ? false : v;
          if (field.type==='PXPredefinedModifier' && typeof v==='string') {
            const candidates = imported.all(source.id,v);
            return candidates.length===1 ? candidates[0] : {asset:v,candidates};
          }
          break;
        }
        return arg;
      }
      const {operation,modifier,active,target,nation,guard} = value;
      const request = bind(active);
      const instanceFlags = [];
      if (site) for (const name of ['Can Stack','HideEffect?','Also Buildings?']) {
        const flag = property.get(site.id,site.idx,name);
        if (flag?.type==='BoolProperty') instanceFlags.push({name,at:flag.at,value:JSON.parse(flag.value)});
      }
      records.push({asset:site?.asset ?? asset,path:site?.path ?? path,instance:site?.idx,wrapper:site?.owner,
        instanceFlags:instanceFlags.length ? instanceFlags : undefined,
        call:{path,idx,at,owner},operation,modifier:bind(modifier),active:request,target,nation,guard,fields});
    }
  }
  return records;
}

function branches(db,path,records) {
  const data = db.prepare(`
    SELECT idx,at,kind,value FROM clues WHERE path=? AND kind IN ('requirement-group','requirement-reference',
    'choice-actions','message-context','cyclical-event-layout','gameplay-action-layout','policy-layout')`).all(path).map(unpack);
  const controls = data.filter(r=>r.kind.startsWith('requirement-'));
  const checks = (idx,seen=[])=>{
    const row = controls.find(r=>r.idx===idx);
    if (!row || seen.includes(idx)) return {idx};
    const {children,operator} = row.value;
    if (children) return {idx,operator,children:children.map(child=>checks(child,[...seen,idx]))};
    const check = records.find(r=>r.operation==='check' && r.wrapper===idx && r.instance===row.value.idx);
    return {idx,reference:row.value,modifier:check?.modifier,call:check?.call};
  };
  const groups = data.filter(r=>!r.kind.startsWith('requirement-')).flatMap(({idx,at,kind,value:v})=>{
    if (kind==='policy-layout') return [9,10].filter(slot=>v.links?.[slot]).map(slot=>({
      idx,at,kind,linkSlot:slot,actions:v.links[slot].map(wrapper=>({wrapper}))}));
    if (!Array.isArray(v.actions)) return [];
    const requirements = Array.isArray(v.requirements) ? v.requirements.map(g=>
      Array.isArray(g) ? g.map(x=>checks(x.idx)) : checks(g.idx)) : v.requirements;
    return [{idx,at,kind,slot:v.slot,requirements,interval:v.interval,actions:v.actions}];
  });
  for (const group of groups) {
    group.requests = group.actions.flatMap((action,position)=>records.filter(r=>r.instance &&
      r.wrapper===action.wrapper && (action.idx===undefined || r.instance===action.idx)).map(r=>({
        position,instance:r.instance,operation:r.operation,active:r.active,modifier:r.modifier})));
    delete group.actions;
  }
  // Report the exact set of complementary requests without assuming that the
  // engine ran the calls, or that a disable removes every stacked instance.
  const choices = groups.filter(g=>g.kind==='choice-actions');
  const paths = new Set(choices.flatMap(g=>g.requests.map(r=>r.modifier.path)));
  const enabled = choices.map(g=>g.requests.filter(r=>r.active===true));
  const complementary = choices.length>1 && paths.size===choices.length && !paths.has(undefined) &&
    enabled.every(items=>items.length===1) && new Set(enabled.flat().map(r=>r.modifier.path)).size===paths.size &&
    choices.every(g=>g.requests.length===paths.size && new Set(g.requests.map(r=>r.modifier.path)).size===paths.size &&
      g.requests.every(r=>r.operation==='set' && typeof r.active==='boolean'));
  return {groups,complementary};
}

function definition(db,path) {
  const clues = db.prepare(`SELECT idx,at,kind,value FROM clues WHERE path=?`).all(path).map(unpack);
  const layout = clues.find(c=>c.kind==='predefined-layout');
  const links = clues.filter(c=>c.kind==='modifier-links');
  const containers = clues.filter(c=>['modifier-group','conditional-actions','difficulty-modifiers','difficulty-group'].includes(c.kind) ||
    c.kind==='requirement-group' || c.kind==='requirement-reference');
  const effects = db.prepare(`SELECT container,container_type,requirement_container,modifier,target_idx,target,effect_idx,effect,kind,value,at,template_path,
    template_idx,holder_at,holder_attribute,holder_key,holder_code FROM effects WHERE path=?`).all(path).map(row=>({
      ...unpack(row),selectors:clues.filter(c=>c.idx===row.target_idx)}));
  return {path,layout,links,containers,effects,payloads:clues.filter(c=>c.kind==='modifier-payloads')};
}

export function run(db,input={}) {
  const calls = db.prepare(`
    SELECT a.id,a.path,a.asset,f.name owner,f.idx,e.at,e.value,c.name cls,d.idx cdo
    FROM evidence e JOIN assets a ON a.id=e.asset_id JOIN objects f USING(asset_id,idx)
    JOIN objects c ON c.asset_id=f.asset_id AND c.idx=f.owner
    LEFT JOIN objects d ON d.asset_id=c.asset_id AND d.owner=0 AND d.name='Default__'||c.name
    WHERE e.kind='predefined-call' ORDER BY a.path,f.idx,e.at`).all().map(unpack);
  if (!calls.length) throw Error('Run refresh.mjs with the modifier decoder before querying this catalog.');
  const records = bindings(db,calls);
  const summary = {calls:calls.length,operations:{},instanceCalls:records.length-calls.length,
    tracedTargetOwners:calls.filter(c=>c.value.target?.getOwner).length,
    immediateGuards:calls.filter(c=>c.value.guard).length,checkedGuards:calls.filter(c=>c.value.guard?.checkAt!=null).length};
  for (const {value:{operation}} of calls) summary.operations[operation]=(summary.operations[operation] ?? 0)+1;
  const {source,modifier,slot} = input;
  if (!source && !modifier) return {summary,examples:[
    {source:'DA_TheAlgorithm_ChangeFocus_ModalLens',slot:4},{modifier:'DA_GeneratorOff_Tension_PredefinedModifier'},
    {source:'DA_TheGreatChain_Ability'}]};
  const paths = new Set(), sources = [];
  const variants = m=>m.cases ? [...m.cases.flatMap(c=>variants(c.value)),...variants(m.fallback)] : [m];
  const selected = records.filter(r=>(!source || match(r,source)) &&
    (!modifier || variants(r.modifier).some(m=>match(m,modifier))));
  for (const path of new Set(selected.map(r=>r.path))) {
    const all = records.filter(r=>r.path===path);
    const {groups,complementary} = branches(db,path,all);
    const branchesInScope = slot===undefined ? groups : groups.filter(g=>g.slot===slot || g.kind==='message-context');
    if (slot!==undefined && !groups.some(g=>g.slot===slot)) continue;
    const visible = selected.filter(r=>r.path===path && (slot===undefined ||
      branchesInScope.some(g=>g.requests.some(q=>q.instance===r.instance))));
    if (!visible.length && !branchesInScope.length) continue;
    sources.push({path,complementary,branches:branchesInScope,records:visible});
    for (const r of visible) for (const v of variants(r.modifier)) if (v.path) paths.add(v.path);
  }
  // Also accept assets with inline modifiers and no scripted setters. These
  // are the asset's full definitions, independent of any selected choice.
  const key = modifier ?? source;
  for (const row of db.prepare(`SELECT path,type FROM assets a WHERE (asset=? OR path=?) AND EXISTS
    (SELECT 1 FROM objects o WHERE o.asset_id=+a.id AND o.idx>0 AND o.type IN ('PXModifier','PXTimedModifier'))`)
    .all(key,key)) if (!modifier || row.type==='PXPredefinedModifier') paths.add(row.path);
  return {summary,sources,definitions:Array.from(paths,path=>definition(db,path)),
    scope:'Requests and class defaults. Guards identify local true edges only. Definitions include all inline effects. Live order, stack counts and totals unknown.'};
}
