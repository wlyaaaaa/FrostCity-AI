/** Native heating and weather records. Keep unnamed slots and tag filters
 * beside their referenced effects. A tooltip alone is not a modifier. */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';
import { economy } from './economy.mjs';

const kinds = new Map([
  ['PXTemperatureLevel','temperature-level'], ['PXTemperatureConfig','temperature-config'],
  ['PXWeatherLevel','weather-level'], ['PXWeatherConfig','weather-config'],
  ['PXHeatLevelType','heat-level'], ['PXHeatAllocationHolderType','heat-holder'],
  ['PXHeatAllocationLevelType','heat-allocation'], ['PXGeneratorType','generator-type'],
  ['PXHeatManagementConfig','heat-management'], ['PXGeneratorConfig','generator-config'],
  ['PXWeightedAverageDynamicModifierControllerType','heat-weight']
]);
const slots = r => header(r).filter(f=>!f.zero).map(f=>f.index).join();
const expect = (r,layout) => check(slots(r)===layout,'unexpected slots');
function list(r,read) {
  const length = r.u32();
  check(length*4<=r.b.length-r.p,'list length');
  return Array.from({length},read);
}
function textKey(r) {
  r.take(4);
  const history = r.byte();
  if (history===255) { if (r.i32()) r.string(); return null; }
  check(history===0,'text layout');
  const ns = r.string(), key = r.string();
  r.string();
  return ns ? {ns,key} : key;
}
function float(r) {
  const value = r.take(4).readFloatLE();
  check(Number.isFinite(value),'invalid float');
  return value;
}

function decode(pkg,obj,r,kind) {
  const layout = slots(r), at = r.p, has = i => layout.split(',').includes(String(i));
  const name = t => pkg.name(t.i32(),t.i32());
  const soft = t => {
    const path = name(t), id = name(t);
    check(path.startsWith('/Game/') && !t.string(),'soft reference');
    return id;
  };
  const ref = (type,t=r) => {
    const x = pkg.ref(t.i32());
    check(x?.type===type,'reference to '+type);
    return x.name;
  };
  const tag = () => { expect(r,'0'); return name(r); };
  const key = () => { expect(r,'0'); return r.take(16).toString('hex'); };
  const query = () => {
    const fields = slots(r);
    check(['1,2,3,4','1,2,4'].includes(fields),'tag query');
    const tags = list(r,tag);
    r.take(r.u32());
    const description = fields==='1,2,3,4' ? r.string() : undefined;
    return {tags,description:description || undefined,expression:r.string().trim()};
  };
  const child = (t,owner) => {
    const idx = t.i32(), x = pkg.ref(idx);
    check(idx>0 && x && pkg.ref(x.outer)===owner,'child ownership');
    return {idx,x,body:new Reader(pkg.body(x),4)};
  };
  function requirements(t,owner) {
    return list(t,()=>{
      const {idx,x,body:u} = child(t,owner), type = x.type;
      let result = {idx,type};
      if (type==='PXCompositeRequirement') {
        expect(u,'0,1');
        result.operator = u.byte();
        result.children = requirements(u,x);
      } else {
        expect(u,'0');
        if (type==='PXGeneratorModeRequirement') result.mode = soft(u);
        else if (type==='PXBuildingRequirement') result.building = ref('PXBuildingType',u);
        else if (type==='PXResearchOutcomeRequirement') result.outcome = ref('PXResearchOutcome',u);
        else throw Error('requirement type');
      }
      check(u.p===u.b.length-4,'requirement boundary');
      return result;
    });
  }
  function effect() {
    const {idx,x,body:t} = child(r,obj), type = x.type;
    const data = {idx,type};
    if (type==='PXTagValueModifierEffect') {
      expect(t,'0,1'); expect(t,'0');
      data.tag = name(t); data.amount = float(t);
    } else if (type==='PXStatisticRateModifierEffect') {
      expect(t,'0,1,2,5');
      Object.assign(data,{target:ref('PXStatistic',t),slot1:float(t),slot2:float(t),slot5:t.byte()});
    } else {
      expect(t,'0');
      if (type==='PXTemperatureLevelModifierEffect') data.levels = t.i32();
      else if (type==='PXDeactivationReasonModifierEffect') data.reason = ref('PXDeactivationReasonType',t);
      else if (type==='PXModifierEffectTemplateHolder') data.template = ref('PXModifierEffectTemplate',t);
      else if (type==='PXEconomyRatioModifierEffect') data.supply = float(t);
      else if (type==='PXNaturalGrowthModifierEffect') data.amount = t.i32();
      else {
        check(['PXNeedModifierEffect','PXNeedRatioModifierEffect','PXEconomyResourceRatioModifierEffect'].includes(type)
          && !t.u32() && t.u32()===1,'single effect target');
        data.target = ref(type==='PXEconomyResourceRatioModifierEffect'?'PXResource':'PXNeed',t);
        data.amount = type==='PXNeedModifierEffect' ? t.i32() : float(t);
      }
    }
    check(t.p===t.b.length-4,'effect boundary');
    return data;
  }
  let value;
  if (kind==='temperature-config' && layout==='0,1,2,4') {
    value = {slot0:ref('PXTemperatureLevel'),levels:list(r,()=>ref('PXTemperatureLevel')),query:query()};
  } else if (kind==='temperature-level' && layout==='1,2,3,5') {
    const celsius = r.i32();
    key();
    value = {celsius,effects:list(r,effect)};
  } else if (kind==='weather-config' && ['1,2,3,4,6','0,1,2,3,6'].includes(layout)) {
    value = {slot0:has(0)?float(r):undefined,level:ref('PXWeatherLevel'),reason:ref('PXDeactivationReasonType'),
      slot3:float(r),slot4:has(4)?float(r):undefined};
  } else if (kind==='weather-level' && /^0,1,2,(3,)?(5,)?(7,)?8,(9,)?11$/.test(layout)) {
    textKey(r); textKey(r); ref('PaperSprite');
    const communication = has(3) ? soft(r) : undefined, slot5 = has(5) ? r.i32() : undefined;
    const groups = has(7) ? list(r,()=>{
      const at = r.p, fields = slots(r);
      check(['0,1','0,1,2'].includes(fields),'weather group');
      return {at,query:query(),effects:list(r,effect),slot2:fields==='0,1,2'?r.byte():undefined};
    }) : [];
    value = {groups,communication,slot5,volume:ref('BlueprintGeneratedClass'),slot9:has(9)?r.string():undefined};
  } else if (kind==='heat-level' && /^0,(1,)?2,4,(5,)?(7,)?(8,)?9,(10,)?12$/.test(layout)) {
    textKey(r); if (has(1)) textKey(r);
    const status = ref('PXStatusType');
    const levelKey = key();
    const slot5 = has(5)?r.byte():undefined;
    if (has(7)) ref('PaperSprite');
    if (has(8)) textKey(r);
    r.take(4);
    const tooltips = has(10) ? list(r,()=>{
      expect(r,'0,1');
      return {query:query(),at:r.p,key:textKey(r)};
    }) : [];
    value = {status,levelKey,slot5,tooltips};
  } else if (kind==='heat-management' && layout==='0,1,2,3,4,5,6,7,8,10,11,12,13,14,16,18,20') {
    value = {holder:ref('PXHeatAllocationHolderType'),conversion:ref('PXHeatLevelConversionTable'),
      slot2:ref('PXNeed'),slot3:ref('PXNeed'),allocation:ref('PXHeatAllocationLevelType'),
      unlock:ref('PXUnlockType'),status:ref('PXStatusType'),context:ref('PXCompositeContext'),
      levels:list(r,()=>ref('PXHeatLevelType')),slot10:query(),slot11:query()};
    check(!r.u32(),'level removals');
    value.slot12 = list(r,()=>({levelKey:key(),value:float(r)}));
    Object.assign(value,{slot13:float(r),slot14:float(r),slot16:ref('PXHeatLevelType'),slot18:float(r)});
  } else if (kind==='heat-weight' && layout==='0,1,2,5') {
    const entries = list(r,()=>{ expect(r,'0,1'); return {query:query(),weight:r.i32()}; });
    check(entries.some(e=>e.query.tags.some(tag=>tag.startsWith('HeatLevel.'))),'heat weight');
    check(!r.u32(),'target removals');
    const targets = list(r,()=>child(r,obj).idx);
    value = {entries,targets,slot5:r.byte()};
  } else if (kind==='heat-holder' && layout==='1,2,3,4,5,8') {
    value = {slot1:r.i32(),conversion:ref('PXHeatLevelConversionTable'),slot3:ref('PXHeatAllocationLevelType'),
      slot4:ref('PXHeatLevelType'),allocations:list(r,()=>ref('PXHeatAllocationLevelType'))};
  } else if (kind==='heat-allocation' && ['5','2,5','0,2,5','2,3,5'].includes(layout)) {
    if (has(0)) textKey(r);
    value = {level:has(2)?r.i32():null,requirements:has(3)?requirements(r,obj):[]};
  } else if (kind==='generator-config' && layout==='0,2,4,5,7') {
    value = {reason:ref('PXDeactivationReasonType'),resource:ref('PXResource'),status:ref('PXStatusType'),slot5:float(r)};
  } else if (kind==='generator-type' && /^0,1,(3,)?4,5,6,7,(8,)?9,(10,)?11,12,14$/.test(layout)) {
    textKey(r); textKey(r);
    const tags = has(3) ? list(r,()=>name(r)) : [];
    const blueprint = soft(r), mode = ref('PXGeneratorMode'), modes = list(r,()=>ref('PXGeneratorMode'));
    const abilityGroup = soft(r), abilities = has(8) ? list(r,()=>{
      expect(r,'0,1');
      return {ability:ref('PXAbility'),requirements:requirements(r,obj)};
    }) : [];
    expect(r,'1,2');
    const slot9 = [1,2].map(slot=>{
      expect(r,'0,1');
      const amount = r.i32();
      expect(r,'0');
      const ticks = r.i32();
      return {slot,amount,ticks,weeks:ticks/1680};
    });
    let reasons;
    if (has(10)) {
      expect(r,'1'); check(!r.u32(),'reason removals');
      reasons = list(r,()=>ref('PXDeactivationReasonType'));
    }
    expect(r,'0');
    value = {mode,modes,abilityGroup,abilities,slot9,reasons,priority:ref('PXPriorityCategory'),
      allocations:ref('PXHeatAllocationHolderType'),blueprint,tags};
  } else return;
  check(r.p===r.b.length-136 && r.u32()===128,'native trailer');
  return [at,kind,value];
}

// Continue after district repair (31). The five positions match the named
// PXHeatAllocationSetup in saves. Preserve omission separately from zero.
function districtHeat(pkg,obj,b) {
  const fields = header(new Reader(b,4)).filter(f=>!f.zero).map(f=>f.index);
  if (!fields.includes(41)) return;
  const r = new Reader(b,economy(pkg,obj,b).end);
  const ref = type=>check(pkg.ref(r.i32())?.type===type,'heat setup reference');
  const map = read=>{ check(!r.i32(),'setup removals'); list(r,read); };
  for (const i of fields.filter(n=>n>=32 && n<41)) {
    if (i===32) { expect(r,'0'); map(()=>ref('Class')); }
    if (i===33) {
      const layout = slots(r);
      check(['0','0,1'].includes(layout),'setup priority');
      expect(r,'0'); ref('PXPriorityCategory');
      if (layout==='0,1') {
        const cost = slots(r);
        check(['1','1,2'].includes(cost),'setup cost');
        expect(r,'0'); r.i32();
        if (cost==='1,2') map(()=>{ ref('PXResource'); r.i32(); });
      }
    }
    if (i===34) r.take(20);
    if (i===35) for (const f of header(r).filter(f=>!f.zero)) {
      check(f.index<3,'setup proximity');
      if (f.index===2) r.byte();
      else map(()=>{ ref('PXCellProximityType'); if (f.index) { expect(r,'0'); r.i32(); } });
    }
    if (i>=36 && i<=38) ref(['PXDistrictExpansionType','PXEfficiencyType','PXEnhancementGroup'][i-36]);
    if (i===39) list(r,()=>ref('PXStatusType'));
    if (i===40) r.take(r.u32()*20);
  }
  const at = r.p, setup = {};
  const keys = ['hasHeatLevel','hasHeatAllocation','alwaysAuto','ignoreRequirements','priority'];
  for (const {index,zero} of header(r)) {
    check(index<keys.length,'unknown heat setup field');
    const v = zero ? 0 : index===4 ? r.i32() : r.byte();
    check(index===4 || v<=1,'invalid flag');
    setup[keys[index]] = index===4 ? v : !!v;
  }
  check(Object.keys(setup).length,'empty heat setup');
  return [at,'heat-setup',setup];
}

export function* weather(pkg,obj,b) {
  if (obj.type==='PXDistrictType') {
    try {
      const row = districtHeat(pkg,obj,b);
      if (row) yield row;
    } catch { /* Preserve district fields decoded before the optional setup. */ }
    return;
  }
  const kind = kinds.get(obj.type);
  if (!kind) return;
  try {
    const row = decode(pkg,obj,new Reader(b,4),kind);
    if (row) yield row;
  } catch { /* Unrecognized layouts leave the original object and individual clues available. */ }
}
