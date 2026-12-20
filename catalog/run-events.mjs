import { matchTags } from './tag-query.mjs';

/** Inferred composite codes, cross-checked against requirement-local UI text.
 * Missing leaves stay unknown unless a sibling already decides the result. */
export function combine(operator, values) {
  const code = operator === null ? 0 : operator;
  if (![0,1,2,3].includes(code) || !values.length) return null;
  const decisive = code === 1 || code === 3;
  if (values.includes(decisive)) return code < 2 ? decisive : !decisive;
  if (values.every(v => v === !decisive)) return code < 2 ? !decisive : decisive;
  return null;
}

const parsed = ({value,...row})=>({...row,value:JSON.parse(value)});

export function run(db,input={}) {
  const query = (sql,...args)=>db.prepare(sql).all(...args);
  if (input.asset===undefined) return {
    counts:query(`SELECT kind,count(*) records,count(distinct asset_id) assets FROM evidence
      WHERE kind IN ('story-conditions','story-time','story-call','quest-link','quest-time','requirement-group','choice-actions')
      GROUP BY kind`),
    switches:query(`SELECT a.asset,e.idx,e.at FROM evidence e JOIN assets a ON a.id=e.asset_id
      WHERE e.kind='story-call' AND json_type(e.value,'$.cases')='array' ORDER BY a.path`),
    schedule:query(`SELECT a.path,e.idx,e.at,e.value FROM assets a JOIN evidence e ON e.asset_id=+a.id
      WHERE e.kind='story-schedule' ORDER BY a.type,a.path`).map(parsed),
    note:'Schedule slot values have no verified sort direction. Select an exact asset name, path or numeric ID.'
  };
  const key = Number.isInteger(input.asset)?'id':String(input.asset).includes('/')?'path':'asset';
  const matches = query('SELECT * FROM assets WHERE '+key+'=?',input.asset);
  if (matches.length!==1) return {matches};
  const root = matches[0];
  const rows = query('SELECT idx,at,kind,value FROM evidence WHERE asset_id=? ORDER BY idx,at',root.id).map(parsed);
  const objects = new Map(query('SELECT idx,type,name,owner FROM objects WHERE asset_id=?',root.id).map(o=>[o.idx,o]));

  // Follow only exact imported objects in the package that declares the field.
  function resolve(id,name,type) {
    const list = query(`SELECT DISTINCT a.* FROM objects o JOIN objects p ON p.asset_id=o.asset_id AND p.idx=o.owner
      JOIN assets a ON a.path='Frostpunk2/Content/'||substr(p.name,7)||'.uasset'
      WHERE o.asset_id=? AND o.idx<0 AND o.name=? AND o.type=? AND p.type='Package' AND p.name LIKE '/Game/%'`,id,name,type);
    if (list.length===1) return list[0];
  }
  function lineage(a) {
    const layers = [];
    while (a && !layers.some(x=>x.id===a.id)) {
      layers.push(a);
      const parent = a.type?.endsWith('_C') ? a.type : a.base;
      if (!parent?.endsWith('_C')) break;
      a = resolve(a.id,parent,'BlueprintGeneratedClass');
    }
    return layers;
  }
  const classes = lineage(root);
  function fields(layers,name) {
    return layers.flatMap(({id,path,asset})=>query(`SELECT p.idx,p.at,p.name,p.type,p.value FROM properties p
      JOIN objects o ON o.asset_id=p.asset_id AND o.idx=p.idx WHERE p.asset_id=? AND p.name=?
      AND o.owner=0 AND o.name IN (?,?)`,id,name,asset,'Default__'+asset+'_C').map(r=>({id,path,...parsed(r)})));
  }
  function operand(arg) {
    if (!arg?.field || arg.viaLocal) return arg;
    let layers = classes;
    if (arg.via) {
      const via = fields(classes,arg.via.name)[0];
      if (via?.type!==arg.field.owner || typeof via.value!=='string') return arg;
      layers = lineage(resolve(via.id,via.value,via.type));
    }
    if (!layers.some(a=>a.asset+'_C'===arg.field.owner)) return arg;
    const candidates = fields(layers,arg.field.name);
    return {...arg,candidates};
  }

  function clock(key,ticks) {
    const startWeek = input.starts?.[key];
    if (!Number.isFinite(startWeek) || !Number.isInteger(ticks) || ticks<0) return;
    const endWeek = startWeek+ticks/1680;
    return {startWeek,endWeek,weeksLeft:Number.isFinite(input.week)?endWeek-input.week:undefined};
  }
  const calls = rows.filter(r=>r.kind==='story-call').map(({idx,at,value:v})=>{
    const key = idx+'.'+at, out = {idx,at,key,function:objects.get(idx).name,...v};
    let duration = v.duration;
    if (Object.hasOwn(v,'beat')) {
      out.beat = operand(v.beat);
      out.lane = operand(v.lane);
    } else if (v.cases) {
      out.cases = v.cases.map(operand);
      const query = v.query && fields(classes,v.query.name)[0];
      let selected = input.select?.[key];
      if (query) {
        out.query = query;
        selected ??= matchTags(query.value?.tree,input.playthroughTags);
      }
      if (v.selector.name==='CallFunc_ReturnDifficultyLevel_DifficultyLevel') selected ??= input.difficulty;
      out.selected = out.cases.find(c=>c.when===selected)?.when ?? null;
      duration = out.cases.find(c=>c.when===out.selected);
    } else if (duration) out.duration = duration = operand(duration);
    const ticks = duration?.ticks ?? duration?.candidates?.[0]?.value?.ticks;
    if (Number.isInteger(ticks)) out.configured = {ticks,weeks:ticks/1680,clock:clock(key,ticks)};
    return out;
  });

  function condition(idx,path=[]) {
    const node = objects.get(idx);
    if (!node || path.includes(idx)) return {idx,met:null};
    const clues = rows.filter(r=>r.idx===idx);
    const group = clues.find(r=>r.kind==='requirement-group');
    if (group) {
      const {operator,children} = group.value;
      const terms = children.map(i=>condition(i,[...path,idx]));
      return {idx,at:group.at,operator,inferred:['ALL','ANY','NOT ALL','NONE'][operator??0],
        terms,met:combine(operator,terms.map(t=>t.met))};
    }
    const ref = clues.find(r=>r.kind==='requirement-reference')?.value;
    const queries = clues.filter(r=>r.kind==='tag-query');
    const tags = queries.length===1 && queries[0].value;
    const observed = input.met?.[idx], reading = input.readings?.[idx];
    let met = null, basis;
    if (typeof observed==='boolean') { met=observed; basis='input'; }
    else if (tags?.tree && input.tags?.[idx] && /^PX(ScenarioScriptTag|PlaythroughTag|Current\w+WithTag)Requirement$/.test(node.type)) {
      met=matchTags(tags.tree,input.tags[idx]); basis='tag query only';
    }
    else if (node.type==='PXStatisticRequirement' && ref?.slot2===3 &&
        Number.isFinite(ref.threshold) && Number.isFinite(reading)) {
      met=reading>=ref.threshold; basis='inferred >= on supplied reading for this check';
    }
    const inner = ref?.idx>0 && objects.get(ref.idx)?.owner===idx ?
      query('SELECT idx,at,name,type,value FROM properties WHERE asset_id=? AND idx=?',root.id,ref.idx).map(parsed) : undefined;
    return {idx,type:node.type,met,basis,clues,inner};
  }
  const scenarios = values=>({ifAll:combine(0,values),ifAny:combine(1,values)});
  function test(refs) {
    const terms = refs.map(r=>condition(r.idx));
    return {terms,...scenarios(terms.map(t=>t.met))};
  }
  const choices = rows.filter(r=>['choice-actions','message-context'].includes(r.kind)).map(({idx,at,kind,value:v})=>{
    const sets = kind==='message-context' ? [v.requirements] : v.requirements;
    return {idx,at,kind,slot:v.slot,groups:sets.map(test),duration:v.duration,actions:v.actions};
  });
  const conditions = rows.filter(r=>r.kind==='story-conditions').map(({idx,at,value})=>{
    const groups = value.groups.map(({refs,...time},i)=>{
      const key = value.slot+'.'+i;
      return {key,...test(refs),...time,clock:clock(key,time.ticks)};
    });
    const ends = groups.map(g=>g.clock?.endWeek);
    const together = ends.length>1 && ends.every(Number.isFinite) ?
      {firstEnd:Math.min(...ends),lastEnd:Math.max(...ends)} : undefined;
    const combinations = groups.length>1 ? {ifAllTerms:scenarios(groups.map(g=>g.ifAll)),
      ifAnyTerm:scenarios(groups.map(g=>g.ifAny))} : undefined;
    return {idx,at,slot:value.slot,groups,together,combinations};
  });
  const layers = classes.map(({id,asset,path})=>{
    const native = query(`SELECT idx,at,kind,value FROM evidence WHERE asset_id=? AND kind IN
      ('story-tags','story-time','slot-references','quest-time','quest-link','story-schedule')`,id).map(parsed);
    const defaults = query(`SELECT p.idx,p.at,p.name,p.type,p.value FROM properties p JOIN objects o
      ON o.asset_id=p.asset_id AND o.idx=p.idx WHERE p.asset_id=? AND o.name=? AND
      (p.type IN ('PXGameTime','GameplayTagQuery') OR p.name LIKE '%spacing%' OR p.name LIKE '%threshold%')`,
      id,'Default__'+asset+'_C').map(parsed);
    for (const row of native) {
      if (row.kind==='quest-time') row.clock=clock('quest',row.value.ticks);
      if (row.kind==='slot-references') for (const ref of row.value.refs) {
        const source = resolve(id,ref.name,ref.type);
        if (source) ref.schedule = query("SELECT idx,at,value FROM evidence WHERE asset_id=? AND kind='story-schedule'",
          source.id).map(r=>({path:source.path,...parsed(r)}));
      }
    }
    const parentChecks = id===root.id ? undefined :
      query("SELECT idx,at,value FROM evidence WHERE asset_id=? AND kind='story-conditions'",id).map(parsed);
    return {id,path,native,defaults,parentChecks};
  });
  const linkedTimers = layers.flatMap(l=>l.native.filter(n=>n.kind==='quest-link').flatMap(({value:{path}})=>
    query(`SELECT e.idx,e.at,e.value FROM assets a JOIN evidence e ON e.asset_id=+a.id
      WHERE a.path=? AND e.kind='quest-time'`,path).map(r=>({path,...parsed(r)}))));
  const triggerTimes = ['Minimum','Maximum'].flatMap(bound=>{
    const name = bound+' Time Passed After Trigger';
    const source = fields(classes,name)[0];
    if (!source) return [];
    return [{...source,clock:clock('trigger',source.value?.ticks)}];
  });
  const check = objects.get(input.idx)?.type.endsWith('Requirement') ? condition(input.idx) : undefined;
  return {root,check,conditions,choices,calls,layers,linkedTimers,triggerTimes,
    note:'Clocks assume supplied starts and no resets. First layer is most specific. Calls may be inactive or overridden. Group operators and comparisons are inferences. No global execution order or event prediction.'};
}
