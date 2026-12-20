/** Native action lists, community gates and typed modifier selectors. Slot
 * numbers identify unnamed serialized members, not their polarity or defaults. */
import { Reader, check } from './archive.mjs';
import { actionList, header } from './properties.mjs';
import { gamePath } from './package.mjs';

const targets = {
  PXBuildingModifierTarget:'PXBuildingType',
  PXAllBuildingsOfTypeInCurrentDistrictModifierTarget:'PXBuildingType',
  PXDistrictModifierTarget:'PXDistrictType',
  PXTraitCategoryModifierTarget:'PXTraitCategory',
  PXTraitTypeModifierTarget:'PXTraitType'
};

function text(r) {
  r.take(4);
  const mode = r.byte();
  if (mode===255) { if (r.i32()) r.string(); }
  else { check(mode===0,'text history'); r.string(); const key = r.string(); r.string(); return key; }
}

function single(r) {
  const fields = header(r);
  check(fields.length===1 && fields[0].index===0 && !fields[0].zero,'single member');
}

function imported(pkg,r,type,nullable=false) {
  const idx = r.i32(), obj = pkg.ref(idx);
  if (nullable && !idx) return null;
  check(idx<0 && obj?.type===type && !obj.name.startsWith('Default__'),'import type');
  return obj.name;
}

function local(pkg,obj,r,pattern,nullable=false) {
  const idx = r.i32(), ref = pkg.ref(idx);
  if (nullable && !idx) return {idx:null};
  check(idx>0 && ref && pkg.ref(ref.outer)===obj && pattern.test(ref.type),'local reference');
  return {idx,type:ref.type};
}

function list(r,read) {
  const n = r.u32();
  check(n<=(r.b.length-r.p)/4,'count');
  return Array.from({length:n},read);
}

// Unlock keys are actually serialized next to their child actions. Ownership
// alone would put every difficulty's modifiers into a single unordered pool.
function branches(pkg,obj,r) {
  check(!r.i32(),'removed entries');
  const entries = list(r,()=>{
    const unlock = imported(pkg,r,'PXUnlockType');
    single(r);
    const action = local(pkg,obj,r,/^PX(ApplyModifierAction|BlueprintGameplayAction)$/);
    const child = pkg.ref(action.idx), inner = new Reader(pkg.body(child),4);
    single(inner);
    if (action.type==='PXApplyModifierAction')
      action.modifiers = list(inner,()=>local(pkg,child,inner,/^PX(Timed)?Modifier$/).idx);
    else action.blueprint = local(pkg,child,inner,/_C$/);
    check(inner.p===inner.b.length-4,'child layout');
    return {unlock,...action};
  });
  check(new Set(entries.map(e=>e.unlock)).size===entries.length,'duplicate key');
  return entries;
}

function gameplay(pkg,obj,r,fields,resourceMap) {
  const result = {requirements:{}};
  for (const {index,zero} of fields) {
    if (zero) { (result.zeroSlots ??= []).push(index); continue; }
    if (index===0 || index===7) (result.flags ??= {})[index] = r.byte();
    else if (index===1 || index===2) text(r);
    else if (index===3) result.actions = actionList(pkg,obj,r);
    else if (index===4) {
      const map = resourceMap(pkg,r.b,r.p);
      check(map,'action resources');
      result.resources = map.values;
      r.p = map.end;
    } else if (index===5 || index===6) {
      result.requirements[index] = list(r,()=>local(pkg,obj,r,/Requirement$/));
    } else if (index===8) {
      single(r);
      const ticks = r.i32();
      result.time = {ticks,weeks:ticks/1680};
    } else if (index===9) result.key = r.string();
    else if (index===11) { check(r.u32()===128,'action suffix'); r.take(128); }
    else throw Error('action slot');
  }
  if (result.actions || Object.keys(result.requirements).length) return ['gameplay-action-layout',result];
}

const gates = {
  PXCommunityRelationRequirement:{0:'byte',1:'float',2:'PXTraitType',3:'byte',4:'byte',5:'text'},
  PXCommunitySizeRequirement:{0:'byte',1:'PXCommunityType',2:'int',3:'byte'},
  PXFactionFervourRequirement:{0:'byte',1:'PXTraitType',2:'int',3:'byte',4:'byte',6:'byte',7:'text'},
  PXCommunityDeathsRequirement:{0:'int',1:'int',3:'byte',4:'time'},
  PXImprintRequirement:{0:'byte',1:'PXImprint',2:'byte'},
  PXCoreAffinityRequirement:{0:'axis',1:'byte'},
  PXAnyCommunityWithCoreAffinityRequirement:{0:'axis'},
  PXPlayerAffinityRequirement:{0:'axis',2:'int',3:'byte',4:'text'}
};

// Keep both sides of each explicit link. Local indices are only meaningful
// within this package. The order of a set does not imply execution order.
function grouping(pkg,obj,r,slots) {
  const type = obj.type, result = {};
  const ids = pattern=>list(r,()=>local(pkg,obj,r,pattern,true).idx);
  const modifiers = ()=>ids(/^PX(Timed)?Modifier$/);
  const items = ()=>ids(/^PXDifficultyLevel\w+Item$/);
  const requirements = ()=>ids(/Requirement$/);
  const name = ()=>pkg.name(r.i32(),r.i32());
  const ref = cls=>imported(pkg,r,cls);
  const set = pattern=>{ check(!r.i32(),'set'); return ids(pattern); };
  if (type==='PXModifier' || type==='PXTimedModifier') {
    const timed = type==='PXTimedModifier';
    if (!(timed ? /^[0-3](,[0-3])*$/ : /^(0,)?1$|^0$/).test(slots)) return;
    if (timed && slots.includes('0')) {
      single(r);
      const ticks = r.i32();
      result.time = {ticks,weeks:ticks/1680};
    }
    if (timed && slots.includes('1')) result.code = r.byte();
    if (slots.includes(timed?'2':'0')) result.targets = set(/Target$|^PXCommunitiesWithRelationToContextPolicy$/);
    if (slots.includes(timed?'3':'1')) result.effects = set(/ModifierEffect(TemplateHolder)?$/);
    if (result.targets || result.effects) return ['modifier-links',result];
  }
  if (type==='PXModifiersWithRequirements' && /^(0,)?1(,2)?$|^0$/.test(slots)) {
    if (slots.includes('0')) result.modifiers = modifiers();
    if (slots.includes('1')) result.requirements = requirements();
    if (slots.includes('2')) result.code = r.byte();
    return ['modifier-group',result];
  }
  if (type==='PXDifficultyLevelItemsWithRequirements' && slots==='0,1,2')
    return ['difficulty-group',{items:items(),requirements:requirements(),key:name()}];
  if (type==='PXDifficultyLevelModifiersItem' && /^0(,[12])?(,3)?$/.test(slots)) {
    result.modifiers = modifiers();
    if (slots.includes('1')) result.nation = ref('PXNationType');
    if (slots.includes('2')) result.source = local(pkg,obj,r,/^PXCustomModifierSource$/).idx;
    if (slots.includes('3')) result.key = name();
    return ['difficulty-modifiers',result];
  }
  if (type==='PXDifficultyLevelWeatherItem' && slots==='0,1')
    return ['difficulty-weather',{level:ref('PXDifficultyLevelType'),key:name()}];
  if (type==='PXDifficultyLevelSiteRandomizationItem' && slots==='0,1')
    return ['difficulty-sites',{level:ref('PXDifficultyLevelType'),values:ref('BP_PDA_SitesRandomizationValues_C')}];
  if (type==='PXDifficultyLevelOngoingActionItem' && /^0,1(,2)?$/.test(slots))
    return ['difficulty-action',{action:ref('PXOngoingActionType'),values:ref('PXOngoingActionValues'),
      key:slots.includes('2') ? name() : undefined}];
  function suffix() { check(r.u32()===128,'asset suffix'); r.take(128); }
  if (type==='PXDifficultyLevelCategory' && /^0,(1,)?2,4$/.test(slots)) {
    text(r);
    if (slots.includes('1')) text(r);
    result.levels = list(r,()=>ref('PXDifficultyLevel'));
    suffix();
    return ['difficulty-category',result];
  }
  if (type==='PXDifficultyLevelsPreset' && slots==='0,1,2,3,6') {
    text(r); text(r);
    check(!r.i32(),'preset map');
    result.levels = list(r,()=>({category:ref('PXDifficultyLevelCategory'),level:imported(pkg,r,'PXDifficultyLevel',true)}));
    name(); name(); r.string();
    suffix();
    return ['difficulty-preset',result];
  }
  if (type==='PXDifficultyLevel' && /^0,1,2,(3,)?(4,)?5,(6,)?7,9$/.test(slots)) {
    text(r); text(r);
    result.items = items();
    if (slots.includes('3')) result.groups = ids(/^PXDifficultyLevelItemsWithRequirements$/);
    if (slots.includes('4')) result.relatedLevel = ref('PXDifficultyLevel');
    result.tags = list(r,name);
    if (slots.includes('6')) {
      check(!r.i32(),'difficulty map');
      result.values = list(r,()=>{
        single(r);
        const tag = name(), amount = r.take(4).readFloatLE();
        check(Number.isFinite(amount),'difficulty amount');
        return {tag,amount};
      });
    }
    result.key = r.string();
    suffix();
    return ['difficulty-level',result];
  }
}

// Multi-key maps, sparse parameters and vote rows. Do not merge missing
// slots with explicit zeros or turn an attitude's pair into a probability.
const mapSlots = {1:'byte',2:'PXAttributeType',3:'text',4:'byte'};
const formats = {
  PXStatisticModifierEffect:{0:'map:PXStatistic',...mapSlots},
  PXStatisticRatioModifierEffect:{0:'map:PXStatistic',...mapSlots},
  PXEconomyResourceRatioModifierEffect:{0:'map:PXResource',...mapSlots},
  PXNeedRatioModifierEffect:{0:'map:PXNeed',...mapSlots},
  PXEconomyRatioModifierEffect:{0:'float',1:'float',2:'byte',3:'PXAttributeType',4:'text',5:'byte'},
  PXEconomyPartialModifierEffect:{0:'map:PXResource',1:'byte',4:'byte'},
  PXEconomySizeModifierEffect:{3:'int'},
  PXAbilityModifierEffect:{0:'cost',3:'byte'},
  PXConstructionModifierEffect:{0:'cost',3:'byte'},
  PXConstructionCostRatioModifierEffect:{0:'float',1:'map:PXResource',4:'byte'},
  PXCellProximityModifierEffect:{0:'map:PXCellProximityType',3:'byte'},
  PXResourceCalorificModifierEffect:{0:'PXResource',1:'float',3:'text'},
  PXAbilityCostRatioModifierEffect:{0:'map:PXResource',1:'float',2:'PXAttributeType',4:'byte'},
  PXCellProximityDepthModifierEffect:{0:'depth'},
  PXResearchSpeedDynamicModifierEffect:{0:'PXDynamicModifierType',3:'byte'},
  PXNationDynamicModifierEffect:{0:'PXDynamicModifierType'},
  PXResourceAllocationModifierEffect:{0:'PXResourceAllocation',3:'PXStatistic',4:'float'},
  PXTagValueModifierEffect:{0:'tag',1:'float',2:'byte',3:'float',4:'PXAttributeType',5:'PXAttributeType',7:'byte'},
  PXGeneratorPowerLimitModifierEffect:{0:'int'},
  PXGeneratorOverdriveModifierEffect:{0:'float'},
  PXTemperatureLevelModifierEffect:{0:'int'},
  PXPowerToHeatLevelRatioModifierEffect:{0:'int'},
  PXTrustScaleModifierEffect:{0:'float',1:'float',2:'float',3:'float'},
  PXCommunityTrustScaleModifierEffect:{0:'float',1:'float',3:'float',4:'float'},
  PXWearModifierEffect:{0:'float',1:'float'},
  PXSwayModifierEffect:{0:'float',1:'float',4:'byte'},
  PXCommunityRepresentationModifierEffect:{0:'float',1:'PXAttributeType'},
  PXParliamentRepresentationModifierEffect:{1:'float',3:'map:PXCommunityType',6:'byte'},
  PXParliamentVotingModifierEffect:{0:'votes',1:'PXAttributeType'},
  PXUnlockDepositCategoryModifierEffect:{0:'array:PXDepositCategory',3:'byte'},
  PXAdditionalChoiceModifierEffect:{0:'array:PXAdditionalChoiceType'},
  PXBlockageModifierEffect:{0:'set:PXActionType',1:'PXBlockageReason'},
  PXDeactivationReasonModifierEffect:{0:'PXDeactivationReasonType'}
};

function parameters(pkg,r,type,fields,resourceMap) {
  const value = {};
  const number = ()=>{
    const x = r.take(4).readFloatLE();
    check(Number.isFinite(x),'finite float');
    return x;
  };
  function vote() {
    const group = {};
    for (const {index,zero} of header(r)) {
      check(index<=6,'vote slot');
      if (zero) group[index] = 0;
      else if (index!==4) group[index] = index<4 ? r.byte() : number();
      else {
        check(!r.i32(),'attitude map');
        group[index] = list(r,()=>{
          const attitude = pkg.name(r.i32(),r.i32()), pair = {};
          check(attitude.startsWith('EPXVoteAttitude::'),'attitude');
          for (const field of header(r)) {
            check(field.index<2,'attitude pair');
            pair[field.index] = field.zero ? 0 : r.i32();
          }
          return {attitude,pair};
        });
      }
    }
    check(group[4]?.length,'attitudes');
    return group;
  }
  for (const {index,zero} of fields) {
    const format = formats[type][index];
    if (!format) return;
    if (zero) { (value.zeroSlots ??= []).push(index); continue; }
    if (format==='text') {
      const key = text(r);
      if (key) value[index] = {key};
      continue;
    }
    const [kind,cls] = format.split(':');
    if (kind==='map') {
      check(!r.i32(),'map removals');
      value[index] = list(r,()=>{
        const target = imported(pkg,r,cls,true);
        if (cls==='PXCellProximityType') single(r);
        return {target,amount:cls==='PXCellProximityType' || type==='PXStatisticModifierEffect' ? r.i32() : number()};
      });
    } else if (kind==='tag') {
      single(r);
      value[index] = pkg.name(r.i32(),r.i32());
    } else if (kind==='depth') {
      check(!r.i32(),'depth map');
      value[index] = list(r,()=>({target:imported(pkg,r,'PXCellProximityType'),amount:r.i32()}));
    } else if (kind==='cost') {
      const h = header(r), map = resourceMap(pkg,r.b,r.p);
      check(h.length===1 && !h[0].zero && [2,3].includes(h[0].index) && map,'resource costs');
      value[index] = {slot:h[0].index,resources:map.values};
      r.p = map.end;
    } else if (kind==='array' || kind==='set') {
      if (kind==='set') check(!r.i32(),'set removals');
      value[index] = list(r,()=>imported(pkg,r,cls));
    } else if (kind==='votes') value[index] = list(r,vote);
    else if (kind==='byte') value[index] = r.byte();
    else if (kind==='float') value[index] = number();
    else if (kind==='int') value[index] = r.i32();
    else value[index] = imported(pkg,r,format);
  }
  // Keep the familiar single-value shape, including any other stored slots.
  const result = (kind,row,slots)=>[kind,Object.keys(slots).length ? {...row,slots} : row];
  if (type==='PXEconomyRatioModifierEffect') {
    const {0:supply,1:demand,3:attribute,...slots} = value;
    if (supply!==undefined || demand!==undefined) return result('economy-ratio',{supply,demand,attribute},slots);
    return;
  }
  if (type==='PXTagValueModifierEffect' && value[0] && (value[1]!==undefined || value[3]!==undefined)) {
    const slot = value[1]!==undefined ? 1 : 3;
    const {0:tag,[slot]:amount,...slots} = value;
    return result('tag-effect',{tag,slot,amount},slots);
  }
  if (/^PX(Statistic|StatisticRatio|NeedRatio|EconomyResourceRatio|AbilityCostRatio)ModifierEffect$/.test(type)
      && value[0]?.length===1) {
    const {0:[entry],...slots} = value;
    const kind = type==='PXStatisticModifierEffect' ? 'statistic-effect' :
      type==='PXStatisticRatioModifierEffect' ? 'statistic-ratio' : 'ratio-effect';
    return result(kind,entry,slots);
  }
  return ['parameter-effect',{slots:value}];
}

function parse(pkg,obj,r,fields,resourceMap) {
  const type = obj.type, slots = fields.map(f=>f.index).join();
  const name = ()=>pkg.name(r.i32(),r.i32());
  const axis = ()=>{ single(r); return name(); };
  const ref = cls=>imported(pkg,r,cls);
  if (type==='PXGameplayAction') return gameplay(pkg,obj,r,fields,resourceMap);
  if (gates[type]) {
    // The basic player threshold already has its own decoder in evidence.mjs.
    if (type==='PXPlayerAffinityRequirement' && slots==='0,2') return;
    const result = {};
    for (const {index,zero} of fields) {
      const format = gates[type][index];
      check(format,'gate slot');
      if (zero) { (result.zeroSlots ??= []).push(index); continue; }
      if (format==='text') text(r);
      else if (format==='axis') result.axis = axis();
      else if (format==='byte') (result.codes ??= {})[index] = r.byte();
      else if (format==='int') (result.amounts ??= {})[index] = r.i32();
      else if (format==='float') {
        result.amount = r.take(4).readFloatLE();
        check(Number.isFinite(result.amount),'amount');
      } else if (format==='time') {
        single(r);
        result.ticks = r.i32();
        result.weeks = result.ticks/1680;
      } else if (format==='PXImprint' && r.b.readInt32LE(r.p)>0) {
        result.localIdx = r.i32();
        const imprint = pkg.ref(result.localIdx);
        check(imprint?.type===format && !imprint.outer,'local imprint');
        result.reference = imprint.name;
      } else result.reference = ref(format);
    }
    return ['community-requirement',result];
  }
  if (formats[type]) return parameters(pkg,r,type,fields,resourceMap);
  if (fields.some(f=>f.zero)) return;
  if (/^PX(Modifier|TimedModifier|ModifiersWithRequirements|DifficultyLevel\w*)$/.test(type))
    return grouping(pkg,obj,r,slots);
  if (/^PXUnlock(Forever)?ModifierEffect$/.test(type) && /^0(,2)?(,3)?$/.test(slots)) {
    const result = {unlocks:list(r,()=>ref('PXUnlockType'))};
    if (slots.includes('2')) text(r);
    if (slots.includes('3')) result.code = r.byte();
    return ['unlock-effect',result];
  }
  if (type==='PXAbilityInOngoingActionDistrictTarget' && slots==='0,3') {
    check(!r.i32(),'ability set');
    const abilities = list(r,()=>ref('PXAbility'));
    check(!r.i32(),'action set');
    return ['modifier-targets',{abilities,actions:list(r,()=>ref('PXOngoingActionType'))}];
  }
  if (type==='PXNationModifierTarget' && slots==='0')
    return ['modifier-targets',{nation:ref('PXNationType')}];
  if (type.endsWith('ModifierTarget') && /^(0,)?1$/.test(slots) && r.p+fields.length===r.b.length-4)
    return ['modifier-targets',{codes:Object.fromEntries(fields.map(f=>[f.index,r.byte()]))}];
  const ability = /^PX(All|Current)AbilityModifierTarget$/.test(type);
  if (ability || type==='PXMainDistrictFromMainCityModifierTarget') {
    const result = {};
    if (ability) {
      check(/^0(,1,2|,3)?$/.test(slots) && !r.i32(),'ability set');
      result.abilities = list(r,()=>{
        // An ability can select itself, so both imported and local IDs occur.
        const item = pkg.ref(r.i32());
        check(item?.type==='PXAbility' && !item.name.startsWith('Default__'),'ability selector');
        return item.name;
      });
      if (slots==='0,1,2') result.codes = {1:r.byte(),2:r.byte()};
    } else check(slots==='2','district attribute');
    if (!ability || slots==='0,3') {
      const path = gamePath(name()), asset = name();
      check(path?.endsWith('/'+asset+'.uasset') && !r.i32(),'attribute path');
      result.attribute = {asset,path,soft:true};
    }
    return ['modifier-targets',result];
  }
  if (type==='PXCommunitiesWithRelationToContextPolicy' && /^0(,1,2)?$/.test(slots)) {
    const codes = {0:r.i32()};
    if (slots.includes('1')) { codes[1] = r.byte(); codes[2] = r.byte(); }
    return ['modifier-targets',{codes}];
  }
  if (type==='PXConditionalAction' && slots==='0') return ['conditional-actions',branches(pkg,obj,r)];
  if (type==='PXFervorModifierEffect' && /^0,[123]$/.test(slots)) {
    const result = {amount:r.i32()};
    if (slots==='0,1') result.attribute = ref('PXAttributeType');
    if (slots==='0,2') text(r);
    if (slots==='0,3') result.code = r.byte();
    return ['fervor-effect',result];
  }
  if (type==='PXTagModifierEffect' && /^0(,[13])?$/.test(slots)) {
    const result = {tags:list(r,name)};
    if (slots==='0,1') result.attribute = ref('PXAttributeType');
    if (slots==='0,3') result.code = r.byte();
    return ['tag-list-effect',result];
  }
  if (!(targets[type] || ['PXCommunitiesWithAffinityModifierTarget','PXCommunitiesWithImprintModifierTarget'].includes(type))) return;
  const result = {};
  for (const {index} of fields) {
    if (targets[type] && index===0) {
      check(!r.i32(),'target set');
      result.assets = list(r,()=>ref(targets[type]));
    } else if (type==='PXCommunitiesWithAffinityModifierTarget' && index===3) {
      check(!r.i32(),'axis set');
      result.axes = list(r,axis);
    } else if (type==='PXCommunitiesWithImprintModifierTarget' && index===0) {
      result.imprint = ref('PXImprint');
    } else {
      check((type==='PXCommunitiesWithAffinityModifierTarget' ? [0,1,4,5] : [1,2]).includes(index),'selector slot');
      (result.codes ??= {})[index] = r.byte();
    }
  }
  return ['modifier-targets',result];
}

export function* conditions(pkg,obj,b,resourceMap) {
  const {type} = obj;
  if (!(formats[type] || type.endsWith('ModifierTarget') || gates[type] ||
      /^PX(Modifier|TimedModifier|ModifiersWithRequirements|DifficultyLevel\w*|Unlock(Forever)?ModifierEffect)$/.test(type) ||
      type==='PXAbilityInOngoingActionDistrictTarget' || type==='PXCommunitiesWithRelationToContextPolicy' ||
      ['PXConditionalAction','PXGameplayAction','PXCommunityAction','PXFervorModifierEffect','PXTagModifierEffect'].includes(type))) return;
  try {
    const r = new Reader(b,4), fields = header(r), at = r.p;
    if (!fields.length) return;
    if (type==='PXCommunityAction') {
      // The first member is a soft object path, never a condition.
      if (fields[0].index || fields[0].zero) return;
      const path = gamePath(pkg.name(r.i32(),r.i32())), asset = pkg.name(r.i32(),r.i32());
      if (path?.endsWith('/'+asset+'.uasset') && !r.i32())
        yield [at,'community-action-path',{asset,path,soft:true}];
      return;
    }
    const item = parse(pkg,obj,r,fields,resourceMap);
    if (item && r.p===b.length-4 && !r.i32()) yield [at,...item];
  } catch { /* Unknown layout. Preserve independently decoded fields. */ }
}
