/** Cooked proximity declarations. Preserve both sides, including shared
 * modifiers, and keep district declarations separate from optional injections. */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';
import { mentions } from './package.mjs';

const cell = 'PXCellProximityType', group = 'PXCellProximityGroup';
const expect = ok=>check(ok,'proximity layout');
function slots(r) {
  const fields = header(r);
  expect(fields.every(f=>!f.zero));
  return fields.map(f=>f.index);
}
function list(r,read) {
  const n = r.u32();
  expect(n*4<=r.b.length-r.p);
  return Array.from({length:n},()=>read());
}
function ref(pkg,r,type) {
  const idx = r.i32(), x = pkg.ref(idx);
  expect(idx<0 && x?.type===type && !x.name.startsWith('Default__'));
  return x.name;
}

// District sets contain bare type keys. In the adjacent map each type has
// a one-field depth structure. Infer direction from these two layouts, never
// from a Giver/Taker suffix. A type can occur in both for the same district.
function bindings(pkg,r,depth) {
  expect(!r.i32());
  return list(r,()=>{
    const type = ref(pkg,r,cell);
    if (!depth) return type;
    expect(slots(r).join()==='0');
    return {type,depth:r.i32()};
  });
}

function* district(pkg,b) {
  const hits = [];
  for (let at=4;at+12<=b.length-4;at++) {
    if (b.readInt32LE(at) || !b.readUInt32LE(at+4) || pkg.ref(b.readInt32LE(at+8))?.type!==cell) continue;
    const depth = at+14<=b.length && b.readUInt16LE(at+12)===0x300;
    const r = new Reader(b,at);
    try {
      const types = bindings(pkg,r,depth);
      if (r.p<=b.length-4) hits.push({at,end:r.p,depth,types});
    } catch { /* Not a full typed set or map. */ }
  }
  if (hits.length===1 || (hits.length===2 && !hits[0].depth && hits[1].depth && hits[0].end===hits[1].at)) {
    yield [hits[0].at,'proximity-district',{receives:hits.find(h=>!h.depth)?.types ?? [],
      emits:hits.find(h=>h.depth)?.types ?? []}];
  }
}

function rule(pkg,obj,r,layout,readActions) {
  const grid = obj.type==='PXCellProximityRule', keys = new Map([...mentions(r.b)].map(t=>[t.at,t.key]));
  const children = pattern=>list(r,()=>{
    const idx = r.i32(), child = pkg.ref(idx);
    expect(idx>0 && child && pkg.ref(child.outer)===obj && pattern.test(child.type));
    return idx;
  });
  function side() {
    const value = {textKeys:[],modifiers:[],effects:[]};
    for (const i of slots(r)) {
      if (i<2) {
        const key = keys.get(r.p);
        expect(key);
        value.textKeys.push(key);
        r.take(47);
        r.string();
      } else if (i===2) value.type = ref(pkg,r,grid ? cell : 'PXProximityType');
      else if (i===(grid ? 3 : 4)) value.modifiers = children(/^PXModifier$/);
      else if (!grid && i===3) value.effects = children(/ModifierEffect(TemplateHolder)?$/);
      else if (grid && (i===4 || i===5)) value['actions'+i] = readActions(pkg,obj,r);
      else throw Error('unknown side');
    }
    expect(value.type);
    return value;
  }
  expect(grid ? /^0,1,(?:[345],)?7$/.test(layout) : /^0,1,(?:2,)?6$/.test(layout));
  const result = {sides:[side(),side()],requirements:[]};
  if (layout==='0,1,2,6') result.slot2 = r.i32();
  if (layout==='0,1,3,7') result.slot3 = r.byte();
  if (layout==='0,1,5,7') result.slot5 = list(r,()=>[r.i32(),r.i32()]);
  if (layout==='0,1,4,7') {
    result.requirements = children(/Requirement$/);
    // Preserve composite operators in the existing requirement-group clue.
    result.conditionRefs = [];
    for (const [i,child] of pkg.exports.entries()) {
      const {type,outer} = child;
      if (pkg.ref(outer)!==obj && !result.requirements.includes(outer)) continue;
      if (!['PXResearchOutcomeRequirement','PXUtopiaToolRequirement'].includes(type)) continue;
      const c = new Reader(pkg.body(child),4);
      if (slots(c).join()!=='0') continue;
      const target = type==='PXResearchOutcomeRequirement' ? ref(pkg,c,'PXResearchOutcome') :
        slots(c).join()==='0' && pkg.name(c.i32(),c.i32());
      if (target && c.p===c.b.length-4) result.conditionRefs.push({idx:i+1,type,target});
    }
  }
  return result;
}

function injection(pkg,r,layout) {
  expect(layout==='0' || layout==='0,1');
  expect(!r.i32());
  const cities = list(r,()=>{
    const city = ref(pkg,r,'PXCityType');
    expect(slots(r).join()==='0');
    return {city,groups:list(r,()=>ref(pkg,r,group))};
  });
  if (layout==='0') return {cities,districts:[]};
  expect(!r.i32());
  const districts = list(r,()=>{
    const district = ref(pkg,r,'PXDistrictType');
    expect(slots(r).join()==='0,1,2');
    return {district,receives:bindings(pkg,r,false),emits:bindings(pkg,r,true),code:r.byte()};
  });
  return {cities,districts};
}

function config(pkg,r,layout) {
  const name = ()=>pkg.name(r.i32(),r.i32());
  const tags = ()=>list(r,name);
  expect(layout==='0,1,2,4,6' && !r.i32());
  const statuses = list(r,()=>({status:name(),tags:tags()}));
  const slot1 = tags(), slot2 = tags();
  expect(slots(r).join()==='0');
  return {statuses,slot1,slot2,slot4:name()};
}

const kinds = {
  PXCellProximityRule:'rule', PXProximityRule:'rule', PXCellProximityGroup:'group',
  PXCellProximityType:'type', PXProximityType:'type', PXCellProximityInjectionSetup:'injection',
  PXCityCellProximityConfig:'config'
};
export function* proximity(pkg,obj,b,readActions) {
  const {type} = obj;
  if (type==='PXDistrictType') return yield* district(pkg,b);
  if (type==='PXCityType') {
    for (let at=8;at+8<=b.length-4;at++) {
      const g = pkg.ref(b.readInt32LE(at));
      if (g?.type===group && pkg.ref(b.readInt32LE(at-4))?.type==='PXResourceAllocationGroup' &&
          pkg.ref(b.readInt32LE(at+4))?.type==='PXAbsenceGroup') yield [at,'proximity-city',{group:g.name}];
    }
    return;
  }
  const kind = kinds[type];
  if (!kind) return;
  try {
    const r = new Reader(b,4), layout = slots(r).join(), at = r.p;
    let value;
    if (kind==='type') {
      expect(type===cell ? /^(1,)?3$/.test(layout) : /^(0,)?2$/.test(layout));
      value = {parameter:layout.includes(',') ? r.i32() : null};
    } else if (kind==='rule') value = rule(pkg,obj,r,layout,readActions);
    else if (kind==='group') {
      expect(layout==='0,2' && !r.i32());
      value = {rules:list(r,()=>ref(pkg,r,'PXCellProximityRule'))};
    } else if (kind==='injection') value = injection(pkg,r,layout);
    else value = config(pkg,r,layout);
    if (kind!=='injection') {
      expect(r.u32()===128);
      r.take(128);
    }
    expect(r.p===b.length-4);
    yield [at,'proximity-'+kind,value];
  } catch { /* Unknown native layout. Keep independent clues. */ }
}
