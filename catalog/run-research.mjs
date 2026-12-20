// Raw rich curves and research operations. No action, eligibility or activation selection.
const f32 = Math.fround, week = 1680, step = 70;
const matches = (row, id) => row.asset === id || row.path === id;

function cubic(a, b, u) {
  const dx = b.x - a.x;
  const left = a.weightMode & 2, right = b.weightMode & 1;
  const x1 = left ? a.leaveWeight / Math.hypot(1, a.leaveTangent) / dx : 1/3;
  const x2 = right ? 1 - b.arriveWeight / Math.hypot(1, b.arriveTangent) / dx : 2/3;
  const bezier = (t,p,q,r,s) => (1-t)**3*p + 3*t*(1-t)**2*q + 3*t*t*(1-t)*r + t**3*s;
  if (left || right) {
    // Weighted tangents also change the time coordinate. Only invert monotone controls.
    if (!(0 <= x1 && x1 <= x2 && x2 <= 1)) return null;
    let lo = 0, hi = 1;
    for (let i = 0; i < 40; ++i) {
      const t = (lo + hi)/2;
      if (bezier(t,0,x1,x2,1) < u) lo = t;
      else hi = t;
    }
    u = (lo + hi)/2;
  }
  return bezier(u,a.y,a.y + a.leaveTangent*dx*x1,b.y - b.arriveTangent*dx*(1-x2),b.y);
}

export function sample(curve, input) {
  const {keys} = curve, x = f32(input);
  if (!Number.isFinite(input) || !Number.isFinite(x)) throw Error('Expected a finite curve input');
  const i = keys.findIndex(k => k.x >= x);
  if (keys[i]?.x === x) {
    const values = [...new Set(keys.filter(k => k.x === x).map(k => k.y))];
    return {x,method:'key',values,y:values.length === 1 ? values[0] : null};
  }
  if (i <= 0) {
    const side = i === 0 ? 'pre' : 'post', code = curve[side] ?? null;
    const a = i === 0 ? keys[0] : keys.at(-1), b = i === 0 ? keys[1] : keys.at(-2);
    const edge = {x,side,code,endpoint:a.y};
    if (code === 3 && b && b.x !== a.x)
      return {...edge,method:'linear extrapolation',y:a.y + (x-a.x)*(b.y-a.y)/(b.x-a.x)};
    if (code === 4) return {...edge,method:'constant extrapolation',y:a.y};
    return {...edge,method:'unresolved extrapolation',y:null};
  }
  const a = keys[i-1], b = keys[i], u = (x-a.x)/(b.x-a.x);
  const method = ['linear','hold','cubic'][a.interpolation] ?? 'unknown';
  const y = method === 'linear' ? a.y + u*(b.y-a.y) : method === 'hold' ? a.y :
    method === 'cubic' ? cubic(a,b,u) : null;
  return {x,segment:[i-1,i],method,y:y === null ? null : f32(y)};
}

function project(base, progress, speed, ticks) {
  if (!(base > 0 && Number.isFinite(speed) && speed > 0 && Number.isFinite(progress) &&
        progress >= 0 && progress <= 1)) return {issue:'Need positive duration and rate, and progress in [0,1]'};
  const left = (1-progress)*base/speed;
  const result = {speed,progress,weeksLeftAtThisRate:left/week};
  if (ticks === undefined) return result;
  if (!Number.isSafeInteger(ticks) || ticks < 0) throw Error('Expected non-negative integer ticks');
  const work = f32(step*speed), fraction = f32(work/base);
  result.continuousProgress = Math.min(1,progress + ticks*speed/base);
  if (ticks % step) return {...result,issue:'Step projection requires whole 70-tick steps'};
  let end = f32(progress), n = 0;
  for (; n < ticks/step && end < 1; ++n) {
    const next = f32(end + fraction);
    if (next === end) return {...result,issue:'Increment below floating-point resolution'};
    end = next;
  }
  return {...result,ticks,steps:n,workPerStep:work,operationTicksAdded:n*Math.trunc(work),
    progressAfter:Math.min(end,1),reachedOne:end >= 1};
}

// A save names an effect by its entire object chain. The same leaf name occurs
// under several requirement groups of a single hospital.
function effects(db) {
  const rows = db.prepare('WITH RECURSIVE branch(id,idx,parent,object) AS ( ' +
    "SELECT asset_id,idx,owner,name FROM objects WHERE type='PXResearchTimeModifierEffect' AND idx>0 " +
    "UNION ALL SELECT id,b.idx,o.owner,o.name||'.'||object FROM branch b JOIN objects o " +
    'ON o.asset_id=b.id AND o.idx=b.parent) SELECT a.asset,a.path,b.idx,b.object,e.at,e.value ' +
    "FROM branch b JOIN assets a ON a.id=b.id LEFT JOIN evidence e ON e.asset_id=b.id AND e.idx=b.idx " +
    "AND e.kind='scalar-effect' WHERE b.parent=0").all();
  for (const r of rows) r.value = JSON.parse(r.value);
  const aliases = db.prepare("SELECT path,asset,idx,at,json_extract(value,'$.path') link FROM clues " +
    "WHERE kind='effect-template'").all();
  return rows.concat(aliases.flatMap(a => rows.filter(r => r.path === a.link)
    .map(template => ({...a,template,value:template.value}))));
}

export function run(db, input = {}) {
  const list = kind => db.prepare('SELECT asset,path,idx,at,value FROM clues WHERE kind=? ORDER BY path')
    .all(kind).map(({value,...ref}) => ({...ref,data:JSON.parse(value)}));
  const curves = list('curve-float'), bindings = list('curve-binding'), topics = list('research-layout');
  const groups = list('dynamic-modifier-group');
  const effectRefs = db.prepare("SELECT target path,type FROM refs WHERE kind='import' AND path=? AND other=?");
  function researchEffect(b) {
    const refs = effectRefs.all(b.path,b.data.effect);
    return refs.length === 1 && refs[0].type === 'PXResearchSpeedDynamicModifierEffectType';
  }
  const local = (path,idx) => db.prepare('SELECT kind,at,value FROM clues WHERE path=? AND idx=?')
    .all(path,idx).map(r => ({...r,value:JSON.parse(r.value)}));
  function bindingInfo({data,...ref}) {
    const explain = t => t.idx > 0 ? {...t,selectors:local(ref.path,t.idx)} : t;
    return {...ref,controller:data.controller,mode:data.mode,effect:data.effect,source:data.source,
      effectRefs:effectRefs.all(ref.path,data.effect),groups:groups.filter(g => g.data.path === ref.path),
      inputs:data.inputs.map(explain),targets:data.targets.map(explain),curve:data.curve,curvePath:data.path};
  }
  function curveReport(curve, binding, points) {
    const found = bindings.filter(r => matches(r,binding));
    if (binding && found.length !== 1) return {issue:'Select one binding',candidates:found.map(bindingInfo)};
    const options = curves.filter(c => binding ? c.path === found[0].data.path : matches(c,curve));
    if (options.length !== 1) return {issue:'Select one curve',candidates:options.map(c => c.path)};
    const {data,...ref} = options[0];
    return {...ref,...data,bindings:(binding ? found : bindings.filter(b => b.data.path === ref.path)).map(bindingInfo),
      samples:points === undefined ? [] : [points].flat().map(x => sample(data,x)),
      scope:'Rich curve interpretation. Omitted extrapolation is unresolved. Controllers may limit inputs or outputs.'};
  }
  if (input.curve || input.binding) return curveReport(input.curve,input.binding,input.x);

  let scalars;
  function scalarInfo(r) {
    const concrete = r.template ?? r;
    const conditions = local(concrete.path,concrete.idx).filter(x => x.kind === 'tag-query');
    const parent = db.prepare('SELECT m.idx modifier,m.owner groupIdx FROM objects e JOIN assets a ON a.id=e.asset_id ' +
      'JOIN objects m ON m.asset_id=e.asset_id AND m.idx=e.owner WHERE a.path=? AND e.idx=?').get(r.path,r.idx);
    if (!parent || !parent.groupIdx) return {...r,conditions};
    const links = local(r.path,parent.modifier).find(x => x.kind === 'modifier-links')?.value;
    const group = local(r.path,parent.groupIdx).find(x => x.kind === 'modifier-group')?.value;
    const targets = db.prepare('SELECT o.idx,o.type FROM objects o JOIN assets a ON a.id=o.asset_id ' +
      'WHERE a.path=? AND o.owner=?').all(r.path,parent.modifier)
      .filter(t => links?.targets?.includes(t.idx)).map(t => ({...t,selectors:local(r.path,t.idx)}));
    return {...r,...parent,time:links?.time,targets,conditions,
      requirements:group?.requirements?.map(idx => ({idx,clues:local(r.path,idx)}))};
  }
  function selectEffect({effect,idx,object}) {
    scalars ??= effects(db);
    return scalars.filter(r => matches(r,effect) && (idx === undefined || r.idx === idx) &&
      (object === undefined || object === r.object)).map(scalarInfo);
  }
  if (input.effect) return {candidates:selectEffect(input),scope:'Alternatives. Check targets, timing and eligibility before adding.'};
  function component(row) {
    const count = row.count ?? 1;
    if (!Number.isSafeInteger(count) || count < 1) throw Error('Expected a positive entry count');
    if (row.effect) {
      const candidates = selectEffect(row);
      if (candidates.length !== 1 || candidates[0].value === null)
        return {...row,issue:'Unresolved scalar effect',candidates,amount:null};
      return {...row,evidence:candidates[0],amount:count*candidates[0].value};
    }
    if (Array.isArray(row.x)) throw Error('Supply one effective input per active controller');
    const x = row.x ?? (row.workforce?.length && row.workforce.every(r => r.base) ?
      row.workforce.reduce((s,r) => s+r.total/r.base,0) : undefined);
    const result = curveReport(undefined,row.binding,x);
    if (result.issue || !bindings.some(b => matches(b,row.binding) && researchEffect(b)))
      return {...row,issue:'No matching research binding',amount:null};
    const y = result.samples[0]?.y;
    const value = row.dynamicValue ?? y;
    return {...row,evidence:result,amount:Number.isFinite(value) ? count*value : null,
      inputHypothesis:row.workforce ? 'Sum of workforce fractions. Only single-institute cases observed.' : undefined,
      dynamicMinusCurve:Number.isFinite(row.dynamicValue) && Number.isFinite(y) ? row.dynamicValue-y : undefined};
  }
  function total(entries, speed) {
    if (!entries?.length) return {};
    const components = entries.map(component);
    const sum = components.every(r => Number.isFinite(r.amount)) ?
      components.reduce((s,r) => s+r.amount,0) : null;
    return {components,sum,savedSpeedMinusSum:sum !== null && speed !== undefined ? speed-sum : undefined};
  }
  function topicInfo(id) {
    const rows = topics.filter(t => matches(t,id));
    if (rows.length !== 1) return {issue:'Select one topic',candidates:rows.map(r => r.path)};
    const {data,...ref} = rows[0];
    return {...ref,...data,baseTicks:Math.round(data.weeks*week)};
  }
  const scope = 'Conditional additive estimate. Check active topic, modifiers and pauses. ' +
    'A 70-tick step, floating progress and separate truncated timer fit observed research. Completion rounding is unverified.';
  function inspect(saved) {
    const {entries,...rest} = saved, op = saved.operation;
    const topic = op && topicInfo(op.topic);
    return {...rest,topic,baseTickDifference:topic?.baseTicks !== undefined ? op.baseTicks-topic.baseTicks : undefined,
      ...total(entries,op?.speed)};
  }
  if (input.saved) {
    const saved = inspect(input.saved), after = input.after && inspect(input.after);
    const a = saved.operation, b = after?.operation;
    const result = {scope,saved,after};
    if (a && b && a.topic === b.topic && a.outcome === b.outcome && a.baseTicks === b.baseTicks &&
        b.progress >= a.progress && after.ticks > saved.ticks) {
      const ticks = after.ticks-saved.ticks, delta = b.progress-a.progress;
      const estimate = project(a.baseTicks,a.progress,a.speed,ticks);
      result.interval = {ticks,assumes:'Same uninterrupted operation. The two snapshots cannot establish continuity.',
        impliedMeanSpeed:delta*a.baseTicks/ticks,operationTicksAdded:b.operationTicks-a.operationTicks,
        ifStartRateHeld:estimate,progressResidual:estimate.progressAfter === undefined ? undefined : b.progress-estimate.progressAfter};
    }
    return result;
  }
  if (input.topic) {
    const topic = topicInfo(input.topic);
    if (topic.issue) return topic;
    let progress = input.progress ?? 0;
    const phases = [];
    for (const phase of input.phases ?? [input]) {
      if (phase.speed !== undefined && phase.entries) throw Error('Specify either an observed speed or a set of effects');
      const fromEntries = total(phase.entries);
      const rate = phase.speed ?? fromEntries.sum;
      const estimate = project(topic.baseTicks,progress,rate,phase.ticks);
      phases.push({...fromEntries,...estimate});
      if (estimate.progressAfter === undefined || estimate.reachedOne) break;
      progress = estimate.progressAfter;
    }
    return {scope,topic,phases};
  }
  return {scope,coverage:{curves:curves.length,bindings:bindings.length,topics:topics.length},
    researchBindings:bindings.filter(researchEffect).map(bindingInfo),
    curves:curves.map(r => r.asset),bindings:bindings.map(r => r.asset),
    examples:[{binding:'DA_ResearchInstituteDynamicModifier',x:[0.8,2,2.5,6,7]},
      {effect:'DA_H_Hospital_Change'},{topic:'DA_HothouseCropsResearchTopic',speed:0.69,ticks:2730}]};
}
