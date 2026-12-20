/** Native ability slots are numbered. A reference to an ability or a
 * requirement does not imply that the ability can be used this turn. */
import { Reader, check } from './archive.mjs';
import { header, actionList } from './properties.mjs';
import { gamePath } from './package.mjs';

// Only emit additional fields when there is more than the reference
// already handled by requirement-reference. Preserve flags as raw bytes.
const conditions = {
  PXTraitRequirement:{0:'PXTraitType',1:'byte',2:'byte',3:'text'},
  PXResearchTopicRequirement:{0:'PXResearchTopic',1:'byte',2:'text'},
  PXStatusRequirement:{0:'PXStatusType',1:'byte',3:'text'},
  PXCurrentCityTemperatureLevelRequirement:{0:'PXTemperatureLevel',1:'byte'},
  PXOverallTrustRequirement:{0:'PXTrustType',1:'int',2:'PXTraitType',3:'byte',4:'byte',5:'text'},
  PXDepositCategoryRequirement:{0:'PXDepositCategory',1:'byte'},
  PXTrailTypeConnectedRequirement:{0:'PXTrailType',2:'text'},
  PXAbilityActiveRequirement:{0:'PXAbility',2:'text'},
  PXAbilityInCityRequirement:{0:'PXAbility',1:'byte'},
  PXBlueprintRequirement:{0:'blueprint',1:'byte',2:'text'},
  PXBuildingRequirement:{0:'PXBuildingType',2:'int',4:'byte',5:'byte',6:'byte',7:'text'},
  PXDistrictRequirement:{0:'PXDistrictType',2:'byte',3:'byte',4:'text'},
  PXCurrentDistrictActiveRequirement:{1:'byte',2:'text'},
  PXDistrictWearRequirement:{1:'byte',2:'float',3:'byte',4:'text'},
  PXUtopiaToolRequirement:{0:'tag',1:'byte',2:'text'},
  PXTagValueRequirement:{0:'tag',1:'byte',2:'float',5:'byte',6:'byte',8:'text'},
  PXStockpileLimitRequirement:{0:'byte',1:'PXResource',3:'text'},
  PXQuestsRequirement:{0:'quests',1:'byte'},
  PXCityExistenceRequirement:{0:'byte',1:'cities'},
  PXParliamentPhaseRequirement:{0:'byte',2:'text'}
};

function list(r, read) {
  const length = r.u32();
  check(length <= (r.b.length-r.p)/4,'array size');
  return Array.from({length},read);
}

function text(r) {
  r.take(4);
  const history = r.byte();
  if (history===255) { if (r.i32()) r.string(); return; }
  check(history===0,'text history');
  r.string();
  const key = r.string();
  r.string();
  return key;
}

function layout(pkg,obj,b,resourceMap) {
  const r = new Reader(b,4), fields = header(r), at = r.p;
  const ref = (type,nullable=false)=>{
    const idx = r.i32(), asset = pkg.ref(idx);
    if (!idx && nullable) return null;
    check(idx<0 && asset?.type===type && !asset.name.startsWith('Default__'),'expected '+type);
    return asset.name;
  };
  const children = pattern=>list(r,()=>{
    const idx = r.i32(), item = pkg.ref(idx);
    check(idx>0 && item && pkg.ref(item.outer)===obj && pattern.test(item.type),'child '+pattern);
    return idx;
  });
  const set = type=>{
    check(!r.u32(),'removed entries');
    return list(r,()=>ref(type));
  };
  const expect = slots=>check(header(r).filter(f=>!f.zero).map(f=>f.index).join()===slots,'expected slots '+slots);
  const zeroSlots = fields.filter(f=>f.zero).map(f=>f.index);
  const slots = fields.filter(f=>!f.zero).map(f=>f.index);
  let kind, value = {zeroSlots};
  if (/^PXStory(ArcCategory|Beat(Type|Lane|Config))$/.test(obj.type)) {
    kind = 'story-schedule';
    const end = {PXStoryArcCategory:2,PXStoryBeatLane:3,PXStoryBeatType:3,PXStoryBeatConfig:4}[obj.type];
    check(slots.at(-1)===end,'schedule layout');
    value.slots = {};
    for (const i of slots.slice(0,-1)) {
      if (obj.type==='PXStoryBeatConfig') {
        if (i===1) {
          expect('0');
          const ticks = r.i32();
          value.slots[i] = {ticks,weeks:ticks/1680};
        } else {
          check(i===2 && !r.u32(),'lane set');
          value.slots[i] = list(r,()=>imported(pkg,r,'PXStoryBeatLane'));
        }
      } else {
        check(i<=1,'schedule slot');
        value.slots[i] = !i && obj.type==='PXStoryBeatType' ? r.byte() : r.i32();
      }
    }
    check(r.u32()===128 && r.take(128),'schedule trailer');
  } else if (obj.type==='PXAbilityGroup') {
    check(slots.at(-1)===4,'group layout');
    kind = 'ability-group';
    value.abilities = {};
    value.groups = [];
    for (const i of slots) {
      if (i===0 || i===1) value.abilities[i] = set('PXAbility');
      else if (i===2) value.groups = list(r,()=>ref('PXAbilityGroup',true));
      else check(i===4 && r.u32()===128 && r.take(128),'group trailer');
    }
  } else if (obj.type==='PXAbility') {
    check(slots[0]===0 && slots.at(-1)===28,'ability layout');
    kind = 'ability-layout';
    Object.assign(value,{requirements:{},modifiers:{},actions:{},time:{},resources:{}});
    for (const i of slots) {
      if ([0,1,6].includes(i)) text(r);
      else if (i===2) ref('PaperSprite');
      else if (i===3) value.category = ref('PXAbilityCategory');
      else if (i===4) value.slot4 = r.byte();
      else if (i===5) value.tags = list(r,()=>pkg.name(r.i32(),r.i32()));
      else if (i===8) value.controller = ref('BlueprintGeneratedClass');
      else if (i===9 || i===10) {
        expect('0');
        const ticks = r.i32();
        value.time[i] = {ticks,weeks:ticks/1680};
      } else if (i===11) value.affinity = list(r,()=>{
        const pair = header(r);
        check(pair.length===2 && !pair[0].zero && pair[0].index===0 && pair[1].index===1,'affinity pair');
        expect('0,1,2'); expect('0');
        const axis = pkg.name(r.i32(),r.i32()), amount = r.i32();
        text(r);
        return {axis,amount,bucket:pair[1].zero ? null : ref('PXAffinityBucket')};
      });
      else if ([12,13,20].includes(i)) value.requirements[i] = children(/Requirement$/);
      else if (i===14 || i===15) value.modifiers[i] = children(i===14 ? /^PX(Timed)?Modifier$/ : /^PXModifiersWithRequirements$/);
      else if ([16,17,19].includes(i)) value.actions[i] = actionList(pkg,obj,r);
      else if (i===18) { expect('0'); value.priority = ref('PXPriorityCategory'); }
      else if (i===21 || i===22) {
        const map = resourceMap(pkg,b,r.p);
        check(map,'ability resources');
        value.resources[i] = map.values;
        r.p = map.end;
      } else if (i===23) value.slot23 = r.i32();
      else if (i===25) r.string();
      else check(i===28 && r.u32()===128 && r.take(128),'ability trailer');
    }
  } else if (obj.type==='PXOngoingActionFromDistrictRequirement') {
    kind = 'district-ongoing-condition';
    for (const i of slots) {
      if (i===0) value.mode = r.byte();
      else if (i===2 || i===4) value['slot'+i] = r.byte();
      else if (i===3) value.types = set('PXOngoingActionType');
      else if (i===5) value.key = text(r);
      else throw Error('ongoing condition');
    }
    check(value.types,'missing types');
  } else {
    kind = 'ability-condition';
    const format = conditions[obj.type];
    if (!fields.length || fields.length===1 && slots[0]===0 && format[0]==='blueprint') return;
    value.slots = {};
    for (const i of slots) {
      const t = format[i];
      let v;
      if (t==='byte') v = r.byte();
      else if (t==='int') v = r.i32();
      else if (t==='float') { v = r.take(4).readFloatLE(); check(Number.isFinite(v),'threshold'); }
      else if (t==='text') v = {key:text(r)};
      else if (t==='tag') { expect('0'); v = pkg.name(r.i32(),r.i32()); }
      else if (t==='quests' || t==='cities') v = list(r,()=>ref(t==='quests'?'BlueprintGeneratedClass':'PXCityType'));
      else if (t==='blueprint') {
        const idx = r.i32(), bp = pkg.ref(idx);
        check(idx>0 && bp && pkg.ref(bp.outer)===obj,'condition blueprint');
        v = {idx,type:bp.type};
      } else if (i===0 && t?.startsWith('PX')) {
        const idx = r.i32(), item = pkg.ref(idx);
        check(item?.type===t && item.name.startsWith('DA_'),'condition target');
        // References to the containing building or ability are positive.
        // The general import reader deliberately skips positive indices.
        if (idx>0) {
          check(slots.length===1,'self reference');
          kind = 'requirement-reference';
          value = {idx,asset:item.name,type:t,zeroSlots};
          break;
        }
        if (fields.length===1) return;
        v = item.name;
      } else if (t) v = ref(t);
      else throw Error('unknown condition slot');
      value.slots[i] = v;
    }
  }
  check(r.p===b.length-4 && !r.i32(),'unexpected tail');
  return [at,kind,value];
}

function imported(pkg,r,type) {
  const idx = r.i32(), item = pkg.ref(idx), path = gamePath(pkg.ref(item?.outer)?.name);
  check(idx<0 && item.type===type && path?.endsWith('/'+item.name+'.uasset'),'schedule import');
  return {idx,path};
}

// Read the arguments of three known calls only. A direct switch operand is
// mutually exclusive. Separate calls in the same function imply no ordering.
function* waits(pkg,b) {
  const calls = ['SetQuestDuration','AsyncAction_WaitForDurationPassed','AsyncAction_WaitForStoryBeat'];
  for (const [i,fn] of pkg.imports.entries()) {
    if (fn.type!=='Function' || !calls.includes(fn.name)) continue;
    const key = Buffer.alloc(4); key.writeInt32LE(-1-i);
    for (let offset=1; (offset=b.indexOf(key,offset))>=1; ++offset) {
      const at = offset-1;
      if (![0x68,0x1c,0x46].includes(b[at])) continue;
      const r = new Reader(b,at+5), call = fn.name;
      const field = (p,token)=>{
        check(b[p]===token && b.readInt32LE(p+1)===1,'single field');
        const owner = pkg.ref(b.readInt32LE(p+13));
        check(owner,'field owner');
        return {owner:owner.name,name:pkg.name(b.readInt32LE(p+5),b.readInt32LE(p+9))};
      };
      const argument = type=>{
        const p = r.p, token = b[p];
        if (token===0x2a && type) { r.byte(); return null; }
        if (token===0x42 && !type) {
          const member = field(p,token), struct = field(p+17,0);
          r.take(34);
          return {struct,member};
        }
        if (token===0x20 && type) { r.byte(); return imported(pkg,r,type); }
        if (token===0x2f && !type) {
          r.byte();
          check(pkg.ref(r.i32())?.name==='PXGameTime' && r.i32()===4 && r.byte()===0x1d,'time');
          const ticks = r.i32();
          check(r.byte()===0x30,'time end');
          return {ticks,weeks:ticks/1680};
        }
        if (token===0x19) {
          check([0,1].includes(b[p+1]),'context source');
          const via = field(p+1,b[p+1]);
          check(b.readInt32LE(p+18)===9 && b.subarray(p+22,p+38).equals(b.subarray(p+39,p+55)),'context');
          r.take(55);
          return {[b[p+1]?'via':'viaLocal']:via,field:field(p+38,1)};
        }
        check(token===0 || token===1,'field reference');
        r.take(17);
        return {[token?'field':'local']:field(p,token)};
      };
      try {
        const value = {call};
        if (call===calls[0] && b[at-30]===0x19 && [0,1].includes(b[at-29]))
          value.receiver = field(at-29,b[at-29]);
        if (call===calls[2]) {
          value.beat = argument('PXStoryBeatType');
          value.lane = argument('PXStoryBeatLane');
        } else if (b[r.p]===0x69) {
          r.byte();
          const n = r.take(2).readUInt16LE();
          check(n===2 || n===4,'switch');
          r.take(4);
          const p = r.p, selector = argument();
          const bind = at-(call===calls[0]?64:52);
          check(selector.local && b.subarray(bind,bind+17).equals(b.subarray(p,p+17)),'switch input');
          check([0,1].includes(b[bind+17]) && b[bind-1]===(n===4 ? 0 : 0x14),'switch assignment');
          value.selector = field(bind+17,b[bind+17]);
          if (value.selector.name.startsWith('CallFunc_DoesContainerMatchTagQuery_') &&
              b.subarray(bind+17,bind+34).equals(b.subarray(bind-58,bind-41)) &&
              pkg.ref(b.readInt32LE(bind-40))?.name==='DoesContainerMatchTagQuery' &&
              b.subarray(bind-83,bind-66).equals(b.subarray(bind-36,bind-19)) &&
              pkg.ref(b.readInt32LE(bind-65))?.name==='GetPlaythroughTags')
            value.query = field(bind-19,1);
          value.cases = Array.from({length:n},()=>{
            const code = r.byte();
            check([0x24,0x27,0x28].includes(code),'switch case');
            const when = code===0x24 ? r.byte() : code===0x27;
            r.take(4);
            return {when,...argument()};
          });
          value.otherwise = argument();
        } else value.duration = argument();
        if (call!==calls[0]) check(r.byte()===0x17 && r.byte()===0x17,'async context');
        check(r.byte()===0x16,'call end');
        yield [at,'story-call',value];
      } catch { /* Other argument expressions are not evaluated. */ }
    }
  }
}

// District configurations store soft links. Require both serialized names
// (full package and short object), no suffix, and an empty subobject path.
export function* triggers(pkg,obj,b,resourceMap) {
  if (obj.type==='Function' && /\/(ScenarioScripts|Quests|StoryArcs|GameplayActions)\//.test(pkg.path)) {
    yield* waits(pkg,b);
  } else if (obj.type==='PXDistrictType') {
    for (let i=0; i+20<=b.length; ++i) {
      const name = pkg.names[b.readInt32LE(i)];
      if (!name?.startsWith('/Game/') || !name.includes('/Abilities/') || !name.includes('AbilityGroup')) continue;
      const group = pkg.names[b.readInt32LE(i+8)], path = gamePath(name);
      if (group && path.endsWith('/'+group+'.uasset') && !b.readInt32LE(i+4) &&
          !b.readInt32LE(i+12) && !b.readInt32LE(i+16)) yield [i,'district-ability-group',{group,path}];
    }
  } else if (Object.hasOwn(conditions,obj.type) || /^PXStory(ArcCategory|Beat(Type|Lane|Config))$/.test(obj.type) ||
             ['PXAbility','PXAbilityGroup','PXOngoingActionFromDistrictRequirement'].includes(obj.type)) {
    try {
      const result = layout(pkg,obj,b,resourceMap);
      if (result) yield result;
    }
    catch { /* Unknown native layout. Preserve independent evidence. */ }
  }
}
