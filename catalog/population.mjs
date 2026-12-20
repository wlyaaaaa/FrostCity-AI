/** Native layouts. Keep slot numbers where the package supplies no field names. */
import { Reader, check } from './archive.mjs';
import { actionList, header } from './properties.mjs';

const slots = r => header(r).map(f=>f.index+(f.zero?'z':'')).join();
function list(r, read) {
  const count = r.u32();
  check(count <= (r.b.length-r.p)/4, 'population count');
  return Array.from({length:count}, read);
}
function scalar(r) {
  const value = r.take(4).readFloatLE();
  check(Number.isFinite(value), 'population scalar');
  return value;
}
function skipText(r) {
  r.take(4);
  const history = r.byte();
  if (history===255) { if (r.i32()) r.string(); }
  else { check(history===0, 'text history'); r.string(); r.string(); r.string(); }
}
function time(r) {
  check(slots(r)==='0', 'time layout');
  const ticks = r.i32();
  return {ticks,weeks:ticks/1680};
}
function rate(r) {
  const layout = slots(r);
  check(['0,1','0z,1','1'].includes(layout), 'rate layout');
  const amount = layout==='1' ? undefined : layout==='0z,1' ? 0 : r.i32();
  return {amount,...time(r)};
}

function decode(pkg,obj,r) {
  const type = obj.type, layout = slots(r), keys = layout.split(','), has = k=>keys.includes(String(k));
  const ref = type => {
    const idx = r.i32(), item = pkg.ref(idx);
    check(idx<0 && item?.type===type, 'population reference');
    return item.name;
  };
  const set = type => {
    check(!r.i32(), 'set removals');
    return list(r,()=>ref(type));
  };
  const at = r.p;
  if (type==='PXNaturalGrowthConfig') {
    check(layout==='0,1,2,3,4,5z,6,7,10' && !r.i32(), 'growth map');
    const tiers = list(r,()=>({threshold:r.i32(),...rate(r)}));
    const values = {1:scalar(r),2:scalar(r),3:scalar(r),4:r.i32(),5:0};
    check(!r.i32(), 'growth display map');
    const display = list(r,()=>{
      const threshold = r.i32(), shape = slots(r);
      check(['0,1,2','0,1,2z'].includes(shape), 'growth display');
      skipText(r);
      const icon = ref('PaperSprite');
      return {threshold,icon,amount:shape.endsWith('z') ? 0 : scalar(r)};
    });
    values[7] = r.byte();
    return [at,'growth-layout',{tiers,slots:values,display}];
  }
  if (type==='PXStatistic') {
    for (const k of [0,1]) if (has(k)) skipText(r);
    if (has(2)) r.take(r.u32()*8);
    const start = r.p, rates = [3,4].filter(has).map(slot=>({slot,...rate(r)}));
    const levels = has(5) ? list(r,()=>{
      const shape = slots(r);
      check(['0,1','0z,1'].includes(shape), 'trait level');
      return {threshold:shape==='0z,1' ? 0 : r.i32(),trait:ref('PXTraitType')};
    }) : [];
    if (levels.length || rates.length) return [start,'statistic-layout',{rates,levels}];
    return;
  }
  if (type==='PXCyclicalEventType') {
    check(/^(0,)?(1,)?2,(3,)?4,6$/.test(layout), 'event layout');
    if (has(0)) skipText(r);
    const start = r.p, interval = [1,2].filter(has).map(slot=>({slot,...time(r)}));
    const requirements = has(3) ? list(r,()=>{
      const idx = r.i32(), child = pkg.ref(idx);
      check(idx>0 && child?.type.endsWith('Requirement') && pkg.ref(child.outer)===obj, 'event requirement');
      return {idx,type:child.type};
    }) : [];
    return [start,'cyclical-event-layout',{interval,requirements,actions:actionList(pkg,obj,r)}];
  }
  if (type==='PXCyclicalEventGroup') {
    check(layout==='0,1,3', 'event group');
    const event = 'PXCyclicalEventType';
    return [at,'cyclical-group-layout',{slot0:list(r,()=>ref(event)),slot1:set(event)}];
  }
  if (type==='PXPeopleAllocationConfig') {
    check(layout==='0,1,2,4,5,6,8', 'allocation layout');
    const need = ref('PXNeed'), slot1 = r.i32(), communities = set('PXCommunityType');
    check(!r.i32(), 'heat map');
    const heat = list(r,()=>({level:ref('PXHeatLevelType'),value:r.i32()}));
    return [at,'people-allocation-layout',{need,slot1,communities,heat,slot5:time(r),slot6:time(r)}];
  }
  if (type==='PXAbsenceGroup' && layout==='0,2')
    return [at,'absence-group-layout',{types:set('PXAbsenceType')}];
  if (type==='PXAbsenceType') {
    for (const k of [0,1]) if (has(k)) skipText(r);
    if (has(2)) ref('PaperSprite');
    const start = r.p, values = {};
    for (const k of [4,5,6,7,8,9]) if (has(k))
      values[k] = k===6 ? time(r) : k===7 || k===9 ? r.byte() : scalar(r);
    if (has(10)) r.string();
    return [start,'absence-layout',{slots:values}];
  }
  if (type==='PXSetCyclicalEventActiveAction') {
    check(['0','0,1z'].includes(layout), 'event switch');
    return [at,'cyclical-event-switch',{event:ref('PXCyclicalEventType'),slot1:has('1z') ? 0 : undefined}];
  }
  if (type==='PXStatisticRateModifierEffect') {
    const target = ref('PXStatistic'), values = {};
    for (const k of [1,2]) if (has(k)) values[k] = scalar(r);
    if (has(4)) skipText(r);
    if (has(5)) values[5] = r.byte();
    if (has(1) && !has(2)) return [at,'scalar-effect',{target,amount:values[1],slots:values}];
    return [at,'parameter-effect',{target,slots:values}];
  }
  if (type==='PXWorkforceModifierEffect' && has(0)) {
    const amount = r.i32();
    if (has(3)) skipText(r);
    if (has(4)) r.byte();
    return [at,'integer-effect',amount];
  }
  if (type==='PXNaturalGrowthModifierEffect' && layout==='0,2') {
    const amount = r.i32();
    skipText(r);
    return [at,'integer-effect',amount];
  }
  if (/^PXAbsence(Base|Ratio)ModifierEffect$/.test(type) && has(0)) {
    check(!r.i32(), 'absence map removals');
    const base = type==='PXAbsenceBaseModifierEffect';
    const entries = list(r,()=>({target:ref('PXAbsenceType'),amount:base ? r.i32() : scalar(r)}));
    const values = {0:entries};
    if (has(1)) values[1] = r.byte();
    if (has(3)) skipText(r);
    if (has(4)) values[4] = r.byte();
    if (entries.length===1) return [at,base?'integer-effect':'ratio-effect',entries[0]];
    return [at,'parameter-effect',{slots:values}];
  }
}

export function* population(pkg,obj,b,resourceMap) {
  const type = obj.type;
  if (type==='PXCommunityType') {
    for (let p=6;p+16<=b.length;++p) {
      if (b.readUInt16LE(p-2)!==0x301 || pkg.ref(b.readInt32LE(p+8))?.type!=='PXNeed') continue;
      const map = resourceMap(pkg,b,p,true);
      if (!map || !Object.keys(map.values).every((_,i)=>pkg.ref(b.readInt32LE(p+8+i*8)).type==='PXNeed')) continue;
      yield [p,'community-needs-layout',map.values];
      // The nested economy-size header lists slot 1 (needs) and optionally
      // slot 3. Cross-check the end against the two following sprite imports.
      const explicit = b.readUInt16LE(p-4)===0x201, end = map.end+(explicit ? 4 : 0);
      if (end+8<=b.length && [end,end+4].every(i=>pkg.ref(b.readInt32LE(i))?.type==='PaperSprite'))
        yield [p-(explicit ? 4 : 2),'community-workforce-layout',
          {slot:3,explicit,amount:explicit ? b.readInt32LE(map.end) : null}];
    }
    return;
  }
  if (!/^PX(NaturalGrowthConfig|Statistic|CyclicalEvent(Type|Group)|PeopleAllocationConfig|Absence(Type|Group)|SetCyclicalEventActiveAction|(StatisticRate|Workforce|NaturalGrowth|AbsenceBase|AbsenceRatio)ModifierEffect)$/.test(type)) return;
  const r = new Reader(b,4);
  try {
    const row = decode(pkg,obj,r);
    if (!row) return;
    // The statistic has additional display fields after the decoded prefix.
    if (type!=='PXStatistic') {
      if (row[1].endsWith('-layout')) { check(r.u32()===128, 'asset trailer'); r.take(128); }
      check(r.p===b.length-4, 'population suffix');
    }
    yield row;
  } catch { /* An unknown native layout leaves the independent fields intact. */ }
}
