/** Gameplay tables and scalar curves. Keep raw units and serialized enum codes. */
import { Reader, check } from './archive.mjs';
import { gamePath } from './package.mjs';
import { header } from './properties.mjs';

const slots = r => header(r).filter(f => !f.zero).map(f => f.index).join();
const name = (pkg,r) => pkg.name(r.i32(),r.i32());

function curve(r) {
  check(slots(r)==='0', 'curve object');
  const at = r.p, fields = slots(r);
  check(/^0(,2)?(,3)?$/.test(fields), 'curve fields');
  const count = r.u32();
  check(count && count * 27 <= r.b.length - r.p, 'key count');
  const keys = Array.from({length:count},()=>{
    const interpolation = r.byte(), tangentMode = r.byte(), weightMode = r.byte();
    const values = Array.from({length:6},()=>r.take(4).readFloatLE());
    check(values.every(Number.isFinite), 'nonfinite curve data');
    const [x,y,arriveTangent,arriveWeight,leaveTangent,leaveWeight] = values;
    return {x,y,interpolation,tangentMode,weightMode,arriveTangent,arriveWeight,leaveTangent,leaveWeight};
  });
  const pre = fields.includes('2') ? r.byte() : undefined;
  const post = fields.includes('3') ? r.byte() : undefined;
  check(!r.i32() && r.p===r.b.length, 'curve end');
  return [at,'curve-float',{keys,pre,post}];
}

function heat(pkg,r) {
  check(slots(r)==='0,1,2,4', 'heat fields');
  const level = ()=>{
    const ref = pkg.ref(r.i32());
    check(ref?.type==='PXHeatLevelType', 'heat level');
    return ref.name;
  };
  const at = r.p, entries = new Map();
  check(!r.i32(), 'heat removals');
  for (let n=r.u32(); n; --n) {
    const key = level();
    check(!entries.has(key), 'duplicate heat level');
    entries.set(key,r.i32());
  }
  const slot1 = level(), slot2 = level();
  check(r.u32()===128 && r.p+132===r.b.length, 'heat trailer');
  return [at,'heat-conversion',{levels:Object.fromEntries(entries),slot1,slot2}];
}

function textKey(r) {
  r.take(4);
  const history = r.byte();
  if (history===255) {
    if (r.i32()) r.string();
    return null;
  }
  check(history===0, 'text history');
  const ns = r.string(), key = r.string();
  r.string();
  return {ns,key};
}

function rows(pkg,r) {
  check(slots(r)==='0', 'table fields');
  const type = pkg.ref(r.i32());
  check(type?.type==='ScriptStruct' && ['PXAffinity','GameplayTagTableRow'].includes(type.name), 'row type');
  const guid = r.u32();
  check(guid<=1, 'table GUID flag');
  if (guid) r.take(16);
  const count = r.u32(), result = [], seen = new Map();
  for (let i=0; i<count; ++i) {
    const at = r.p, row = name(pkg,r), layout = slots(r);
    check(!seen.has(row), 'duplicate table row');
    if (type.name==='GameplayTagTableRow') {
      check(layout==='0,1', 'gameplay tag fields');
      result.push([at,'gameplay-tag-row',{row,tag:name(pkg,r),comment:r.string()}]);
    } else {
      check(layout==='0,1,2,3,4,5,6,7,8', 'affinity fields');
      const label = textKey(r);
      textKey(r);
      textKey(r);
      check(slots(r)==='0', 'affinity axis');
      const axis = name(pkg,r), direction = r.i32();
      check(slots(r)==='0', 'affinity pair');
      const opposite = name(pkg,r), slot6 = r.i32();
      textKey(r);
      name(pkg,r); name(pkg,r); r.string(); // soft icon reference
      result.push([at,'affinity-row',{row,axis,direction,opposite,slot6,label}]);
    }
    seen.set(row,result.at(-1)[2]);
  }
  check(r.p===r.b.length, 'table end');
  if (type.name==='PXAffinity') for (const v of seen.values()) {
    const other = seen.get(v.opposite);
    check(other?.axis===v.axis && other.opposite===v.row && other.direction===-v.direction, 'affinity pair');
  }
  return result;
}

// Follow the object's controller, not a similarly named curve or another
// import in the package. Input and affected target sets have different roles.
function binding(pkg,obj,r) {
  const at = r.p;
  check(slots(r)==='0,1,2,3,5', 'dynamic modifier fields');
  const controller = pkg.ref(r.i32()), effect = pkg.ref(r.i32());
  check(pkg.ref(controller?.outer)===obj && controller.type.endsWith('DynamicModifierControllerType') &&
    effect?.type.endsWith('DynamicModifierEffectType'), 'controller and effect');
  function targets(reader,expected) {
    check(!reader.u32(), 'target removals');
    const n = reader.u32();
    check(n && n*4<=reader.b.length-reader.p, 'target count');
    return Array.from({length:n},()=>{
      const idx = reader.i32(), ref = pkg.ref(idx);
      check(expected ? ref?.type===expected : ref?.type.endsWith('ModifierTarget'), 'target reference');
      return {idx,type:ref.type,name:ref.name};
    });
  }
  const affected = targets(r), source = pkg.ref(r.i32());
  check(source?.type.endsWith('ModifierSource') && r.u32()===128 && r.p+132===r.b.length, 'modifier trailer');
  const c = new Reader(pkg.body(controller),4), fields = slots(c);
  const kind = controller.type.slice(2,-'DynamicModifierControllerType'.length);
  let inputs, mode;
  if (kind==='Curve' && fields==='1,2,4') inputs = targets(c);
  else if (kind==='Absence' && fields==='0,1,2,4') {
    inputs = targets(c,'PXAbsenceType');
    mode = c.byte();
  } else if (kind==='TagValue' && fields==='0,2,4') {
    check(slots(c)==='0', 'tag input');
    inputs = [{tag:name(pkg,c)}];
  } else if (kind==='Trust' && fields==='0,2') inputs = [];
  else {
    const spec = {Statistic:['0,1,3','PXStatistic'],Stockpile:['0,1,3','PXResource'],
      Economy:['0,1,2,4','PXResource'],Need:['0,1,3,5','PXNeed']}[kind];
    const idx = c.i32(), ref = pkg.ref(idx);
    check(spec && fields===spec[0] && ref?.type===spec[1], 'controller input');
    inputs = [{idx,name:ref.name,type:ref.type}];
    if (kind==='Economy' || kind==='Need') mode = c.byte();
  }
  const ref = pkg.ref(c.i32()), path = gamePath(pkg.ref(ref?.outer)?.name);
  check(ref?.type==='CurveFloat' && path && c.u32()===128 && c.p+132===c.b.length, 'controller curve');
  return [at,'curve-binding',{controller:controller.type,inputs,mode,curve:ref.name,path,
    effect:effect.name,targets:affected,source:source.name}];
}

export function* tableFacts(pkg,obj,b) {
  const r = new Reader(b,4);
  try {
    if (obj.type==='CurveFloat') {
      if (!obj.outer && /\/Configs\/(Curves|DynamicModifiers|Trust|PredefinedModifiers)\//.test(pkg.path) &&
          !/TremorHigh|BattleVisualization|VatFadeIn/.test(obj.name))
        yield curve(r);
    } else if (obj.type==='PXHeatLevelConversionTable') yield heat(pkg,r);
    else if (obj.type==='DataTable') {
      if (/^DT_(AffinityEntries|BuildingGameplayTags|DistrictGameplayTags|FrostlandTilesTags)$/.test(obj.name))
        yield* rows(pkg,r);
    } else if (obj.type==='PXDynamicModifierType' && pkg.imports.some(v=>v.type==='CurveFloat'))
      yield binding(pkg,obj,r);
  } catch (error) {
    yield [4,'table-layout-unknown',{detail:error.message}];
  }
}
