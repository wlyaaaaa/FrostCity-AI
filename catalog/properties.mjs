/** Sparse unversioned properties. Only declarations present in a cooked class are used.
 * Unknown native layouts stop that object. No guessed field names or extrapolated defaults.
 */
import { Reader, check } from './archive.mjs';
import { gamePath, packageData } from './package.mjs';
import { tagTree } from './tag-query.mjs';

export function header(r) {
  let index = 0, bits = 0, fragment;
  const entries = [];
  do {
    fragment = r.take(2).readUInt16LE();
    index += fragment & 127;
    for (let j = fragment >>> 9; j; --j) {
      entries.push({index:index++, bit:fragment & 128 ? bits++ : -1});
    }
  } while (!(fragment & 256));
  const mask = r.take(bits <= 8 ? Number(bits > 0) : bits <= 16 ? 2 : Math.ceil(bits / 32) * 4);
  for (const item of entries)
    item.zero = item.bit >= 0 && !!(mask[item.bit >> 3] & (1 << (item.bit & 7)));
  return entries;
}

function definition(pkg, e, lookup) {
  const r = new Reader(pkg.body(e), 4);
  const fields = header(r);
  // A blueprint may have a component list and an event graph before UStruct.
  // Widget classes have their own layout. Only use an exact, unique parent
  // and list of child exports as the start of a widget declaration table.
  if (e.type === 'UserDefinedStruct') {
    check(fields.length === 1 && fields[0].index === 1 && !fields[0].zero, 'struct header');
    r.take(16); // struct GUID
  } else if (e.type === 'WidgetBlueprintGeneratedClass') {
    const children = pkg.exports.flatMap((x,i) => pkg.ref(x.outer) === e &&
      x.type === 'Function' ? [i + 1] : []);
    const positions = [];
    const parent = Buffer.alloc(4);
    parent.writeInt32LE(e.parent);
    for (let p = r.p; (p = r.b.indexOf(parent,p)) !== -1; ++p) {
      if (p < 4 || p + 12 + 4 * children.length > r.b.length ||
          r.b.readInt32LE(p - 4) || r.b.readInt32LE(p + 4) !== children.length) continue;
      const list = new Set(children);
      for (let j = 0; j < children.length; ++j) list.delete(r.b.readInt32LE(p + 8 + 4*j));
      if (!list.size) positions.push(p - 4);
    }
    check(positions.length === 1, 'widget class layout');
    r.p = positions[0];
  } else for (const f of fields) {
    if (f.zero) continue;
    if ([2,3,4].includes(f.index)) r.take(4 * r.u32());
    else if ([7,8,9].includes(f.index)) r.take(4);
    else throw Error('class header');
  }
  r.take(4);
  check(r.i32() === e.parent, 'class parent mismatch');
  r.take(r.u32() * 4);
  const count = r.u32();
  check(count <= 10000, 'declaration count');
  const name = () => pkg.name(r.i32(), r.i32());
  function field() {
    const type = name(), key = name();
    check(type.endsWith('Property'), 'property layout');
    r.take(4);
    check(r.i32() === 1, 'fixed size property array');
    r.take(4 + 8 + 2);
    name();
    r.take(1);
    const f = {type, key};
    switch (type) {
      case 'ArrayProperty': case 'SetProperty': f.inner = field(); break;
      case 'MapProperty': f.mapKey = field(); f.inner = field(); break;
      case 'ClassProperty': case 'SoftClassProperty': r.take(4); f.ref = pkg.ref(r.i32())?.name; break;
      case 'ByteProperty': case 'StructProperty': case 'ObjectProperty': case 'SoftObjectProperty':
      case 'InterfaceProperty': case 'DelegateProperty': case 'MulticastInlineDelegateProperty':
      case 'MulticastDelegateProperty': {
        const ref = pkg.ref(r.i32());
        f.ref = ref?.name;
        if (ref?.type === 'UserDefinedStruct' || ref?.type === 'UserDefinedEnum') {
          const path = gamePath(pkg.ref(ref.outer)?.name);
          f.definition = () => lookup(path, ref);
        }
        break;
      }
      case 'EnumProperty': f.ref = pkg.ref(r.i32())?.name; f.inner = field(); break;
      case 'BoolProperty': r.take(6); break;
      case 'NameProperty': case 'IntProperty': case 'Int64Property': case 'DoubleProperty':
      case 'FloatProperty': case 'StrProperty': case 'TextProperty': break;
      default: throw Error('unrecognized declaration ' + type);
    }
    return f;
  }
  return Array.from({length:count}, field);
}

function enumLabels(pkg, e) {
  const r = new Reader(pkg.body(e),4), labels = new Map(), codes = new Map();
  const name = () => pkg.name(r.i32(),r.i32());
  check(r.take(2).readUInt16LE() === 0x300 && !r.u32(), 'enum labels');
  const n = r.u32();
  for (let i=0; i<n; ++i) {
    const key = name();
    r.take(4);
    const history = r.byte();
    if (!history) { r.string(); r.string(); labels.set(key,r.string()); }
    else { check(history === 255, 'enum text'); labels.set(key,r.i32() ? r.string() : ''); }
  }
  check(!r.u32() && r.u32() === n+1 && r.b.length-r.p === 16*(n+1)+1, 'enum entries');
  for (let i=0; i<=n; ++i) {
    const key = name(), code = r.u64();
    check(key.startsWith(e.name+'::'), 'enum key');
    const label = labels.get(key.slice(e.name.length+2));
    if (label) codes.set(code,{key,label,code,path:pkg.path});
  }
  return codes;
}

export function resolver(archive) {
  const cache = new Map();
  function member(path, ref) {
    check(path, 'missing declaration package');
    const id = path+'#'+ref.name;
    if (!cache.has(id)) {
      const source = packageData(archive,path);
      const e = source.exports.find(v=>v.name === ref.name && v.type === ref.type);
      check(e, 'missing declaration');
      cache.set(id, e.type === 'UserDefinedEnum' ? enumLabels(source,e) : definition(source,e,member));
    }
    return cache.get(id);
  }
  return function lookup(pkg, object, depth = 0) {
    check(depth < 32, 'class hierarchy');
    const cls = pkg.ref(object.classId);
    const outer = pkg.ref(cls.outer)?.name;
    const path = object.classId > 0 ? pkg.path : outer?.startsWith('/Engine/') ?
      'Engine/Content/' + outer.slice(8) + '.uasset' : gamePath(outer);
    check(path, 'missing class package');
    const id = path + '#' + cls.name;
    if (cache.has(id)) return cache.get(id);
    const source = path === pkg.path ? pkg : packageData(archive, path);
    const e = source.exports.find(v => v.name === cls.name);
    check(['BlueprintGeneratedClass','WidgetBlueprintGeneratedClass'].includes(e?.type), 'unsupported class');
    const fields = definition(source, e, member);
    fields.base = source.ref(e.parent)?.name;
    if (fields.base?.endsWith('_C')) {
      // Parent declarations follow locally added fields in the sparse stream.
      try {
        const parent = lookup(source, {classId:e.parent}, depth + 1);
        fields.push(...parent);
        fields.base = parent.base;
      }
      catch { /* A missing parent is reported if the stream reaches it. */ }
    }
    cache.set(id, fields);
    return fields;
  };
}

// Action arrays are local export references. Follow a Blueprint wrapper only
// when both its serialized reference and the child's owner agree.
export function actionList(pkg, owner, r) {
  const count = r.u32();
  check(count <= (r.b.length - r.p) / 4, 'action count');
  return Array.from({length:count}, () => {
    const idx = r.i32(), action = pkg.ref(idx);
    check(idx > 0 && action && pkg.ref(action.outer) === owner &&
      /Action(Effect)?$/.test(action.type), 'action reference');
    const result = {idx,type:action.type};
    const inner = new Reader(pkg.body(action),4);
    if (inner.take(2).readUInt16LE() !== 0x300) return result;
    if (action.type === 'PXApplyModifierAction') {
      const n = inner.u32();
      check(inner.p + n*4 + 4 === inner.b.length, 'modifier count');
      result.modifiers = Array.from({length:n},()=>{
        const child = inner.i32(), obj = pkg.ref(child);
        check(child>0 && obj?.outer===idx && ['PXModifier','PXTimedModifier'].includes(obj.type), 'modifier owner');
        return child;
      });
    }
    if (inner.b.length !== 14) return result;
    const child = inner.i32(), obj = pkg.ref(child);
    if (action.type !== 'PXBlueprintGameplayAction') {
      const target = {PXSetUnlockAction:'PXUnlockType', PXSpawnOutpostAction:'PXOutpostType',
        PXPredefinedGameplayAction:'PXPredefinedGameplayActionEffect', PXSetCyclicalEventActiveAction:'PXCyclicalEventType'};
      if (child<0 && obj && target[action.type]===obj.type) result.reference = obj.name;
      return result;
    }
    check(child > 0 && obj?.outer === idx, 'action owner');
    return {idx:child,type:obj.type,wrapper:idx};
  });
}

// Keep state IDs in serialized byte order. Several groups can share an ID.
export function stateRecords(pkg, object, b) {
  const r = new Reader(b,4), fields = header(r), slots = fields.filter(s=>!s.zero).map(s=>s.index);
  if (object.type === 'PXSetStateByEntryAction') {
    check(slots.join() === '0' && r.take(2).readUInt16LE() === 0x300, 'state action');
    const at = r.p, stateId = r.take(16).toString('hex');
    check(!r.u32() && r.p === b.length,'state action trailer');
    return [[at,'state-reference',{stateId,zero:fields.filter(s=>s.zero).map(s=>s.index)}]];
  }
  check(slots.join()==='0,2,4','state group');
  const group = pkg.name(r.i32(),r.i32());
  check(!r.u32(),'state group removals');
  const n = r.u32();
  check(n <= (b.length-r.p)/19,'state group count');
  const entries = Array.from({length:n},()=>{
    const row = header(r);
    check(row.length===2 && !row[0].index && !row[0].zero && row[1].index===1,'state row');
    const at = r.p, stateId = r.take(16).toString('hex');
    const name = row[1].zero ? null : pkg.name(r.i32(),r.i32());
    return [at,'state-label',{group,stateId,name}];
  });
  check(r.u32()===128 && r.p+132===b.length && !b.readInt32LE(b.length-4), 'state group trailer');
  return entries;
}

// Nested native records in declared scenario setup fields. Keep unknown
// scalars as unsigned bit patterns, without assigning names, units or signs.
const setupLayouts = new Map([
  ['PXTraitNotificationAudioConfig', ['PXTraitNotificationAudioEvent',null]],
  ['PXCommunityBatchData', ['u32','PXCommunityBatchType','u32',null,'time','time']],
  ['PXGameDate', ['u32']],
  ['PXDistrictsToBuild', ['PXDistrictType','PXDepositCategory','u32']],
  ['PXSkipCommunitySetup', ['u32','imprints','u32']],
  ['PXSkipCheatTradeRouteSetup', ['byte',null,'u32']],
  ['PXSkipOutpostSetup', ['PXOutpostType','byte','PXCityType','PXTrailType','u32']],
  ['PXSkipModifierStruct', ['PXPredefinedModifier','contexts','contexts']]
]);

function timeLayout(r) {
  const members = header(r);
  check(members.length===1 && members[0].index===0, 'time layout');
  const ticks = members[0].zero ? 0 : r.i32();
  return {ticks,weeks:ticks/1680};
}

function setupRecord(pkg, kind, r, slots) {
  const layout = setupLayouts.get(kind), nativeSlots = {};
  function reference(type) {
    const idx = r.i32(), ref = pkg.ref(idx);
    check(idx < 0 && ref?.type === type, 'expected ' + type);
    return {idx,type,name:ref.name};
  }
  for (const {index,zero} of slots) {
    const type = layout[index];
    check(index < layout.length, 'unknown slot in ' + kind);
    if (zero) nativeSlots[index] = {zeroMasked:true};
    else if (type === 'u32') nativeSlots[index] = {rawU32:r.u32()};
    else if (type === 'byte') nativeSlots[index] = {rawByte:r.byte()};
    else if (type === 'time') nativeSlots[index] = {timeLayout:timeLayout(r)};
    else if (type === 'imprints') {
      const n = r.u32();
      check(n <= (r.b.length-r.p)/4, 'imprint count');
      nativeSlots[index] = Array.from({length:n},()=>reference('PXImprint'));
    } else if (type === 'contexts') {
      const n = r.u32();
      check(n <= (r.b.length-r.p)/10, 'modifier context count');
      nativeSlots[index] = Array.from({length:n},()=>{
        check(r.take(2).readUInt16LE()===0x700,'modifier context');
        const targets = header(r).filter(s=>!s.zero);
        const slot = targets[0]?.index, target = ({1:'PXCityType',4:'PXCommunityType',8:'PXNationType'})[slot];
        check(targets.length===1 && target,'modifier context target');
        const ref = reference(target), rawU32 = r.u32();
        return {slot,ref,rawU32,timeLayout:timeLayout(r)};
      });
    } else {
      check(type,'unsupported slot in ' + kind);
      nativeSlots[index] = reference(type);
    }
  }
  return {kind,nativeSlots};
}

// These inherited slots have no cooked names. Require the entire native
// suffix to match, including the trailer, before publishing any clues.
function nativeTail(pkg, object, r, base, start, rest) {
  // PXPromiseQuest adds four sparse slots before its inherited quest data.
  const promise = base === 'PXPromiseQuest', quest = base === 'PXQuest' || promise;
  const clues = [];
  function array(min, read) {
    const n = r.u32();
    check(n <= (r.b.length-r.p)/min, 'native array');
    return Array.from({length:n},read);
  }
  if (base === 'PXFrostlandRandomizationPass') {
    const at = r.p, fields = rest.filter(s=>!s.zero).map(s=>s.index-start);
    if (!/^0,(2,)?(3,)?(4,)?(6,)?7,8,(9,)?10,11$/.test(fields.join())) return [];
    const dimensions = [r.u32(),r.u32()], flags = {};
    for (const i of fields) if (i>0 && i<7) flags[i] = r.byte();
    const tiles = array(4,()=>{
      const idx = r.i32(), ref = pkg.ref(idx), path = gamePath(pkg.ref(ref?.outer)?.name);
      check(idx<0 && path && /^PXFrostland(Grid|Tile)Type$/.test(ref.type),'tile type');
      return {idx,type:ref.type,name:ref.name,path};
    });
    // Multiple records may share coordinates. Keep their order and code
    // without assuming orientation, a probability or a first-match rule.
    const positions = array(3,()=>{
      const parts = header(r);
      check(parts.length===2 && parts[0].index===0 && parts[1].index===1,'position');
      const code = parts[0].zero ? 0 : r.byte();
      const pair = parts[1].zero ? [0,0] : [r.u32(),r.u32()];
      check(pair.every((v,i)=>v<dimensions[i]),'grid bounds');
      return {code,pair,zero:parts.filter(s=>s.zero).map(s=>s.index)};
    });
    const tags = fields.includes(9) ? array(8,()=>pkg.name(r.i32(),r.i32())) : undefined;
    const slot10 = r.i32();
    check(r.u32()===128 && r.p+132===r.b.length && !r.b.readInt32LE(r.p+128),'pass trailer');
    return [[at,'frostland-grid-pass',{dimensions,flags,tiles,positions,tags,slot10}]];
  }
  if (!quest && base !== 'PXStoryArc' && base !== 'PXParameterizedStoryArc') return [];
  function requirements() {
    return array(4,()=>{
      const idx = r.i32(), ref = pkg.ref(idx);
      check(idx>0 && ref?.type.endsWith('Requirement') && pkg.ref(ref.outer) === object, 'story requirement');
      return {idx,type:ref.type,name:ref.name};
    });
  }
  for (const {index:slot,zero} of rest) {
    if (zero) continue;
    const i = slot-start-(promise ? 4 : 0), at = r.p, info = {base,slot};
    if (quest) {
      if (i===0 || i===1) {
        r.take(4);
        const history = r.byte();
        if (history===255) { if (r.i32()) r.string(); }
        else { check(!history,'quest text'); r.string(); r.string(); r.string(); }
      } else if (i===3 || i===19) {
        const target = pkg.name(r.i32(),r.i32()), name = pkg.name(r.i32(),r.i32());
        const path = gamePath(target);
        check(path && name === target.split('/').at(-1)+'_C' && !r.string(),'quest class');
        clues.push([at,'quest-link',{...info,path,name}]);
      } else if (i===4) check(pkg.ref(r.i32())?.type==='PaperSprite','quest sprite');
      else if ([2,5,9,17].includes(i)) r.byte();
      else if (i===6) r.take(4);
      else if (i===8) clues.push([at,'quest-time',{...info,...timeLayout(r)}]);
      else if (i===18) r.string();
      else return [];
    } else if (i===0) {
      const tags = array(8,()=>pkg.name(r.i32(),r.i32()));
      clues.push([at,'story-tags',{...info,tags}]);
    } else if (i===2) r.take(4);
    else if ([3,8,9].includes(i)) {
      const idx = r.i32(), ref = pkg.ref(idx);
      check(idx<0 && ref?.type === ({3:'PXStoryArcCategory',8:'PXStoryBeatType',9:'PXStoryBeatLane'})[i], 'story link');
      clues.push([at,'slot-references',{...info,refs:[{idx,type:ref.type,name:ref.name}]}]);
    } else if (i===6 || i===7) {
      const groups = i===7 ? [{refs:requirements()}] : array(2,()=>{
        const members = header(r);
        check(members.length===2 && members[0].index===0 && members[1].index===1, 'story group');
        const refs = members[0].zero ? [] : requirements();
        return members[1].zero ? {refs,zeroMasked:[1]} : {refs,...timeLayout(r)};
      });
      if (groups.length) clues.push([at,'story-conditions',{...info,groups}]);
    } else if (i===10 || i===12) r.byte();
    else if (i===11) clues.push([at,'story-time',{...info,...timeLayout(r)}]);
    else return [];
  }
  check(!r.i32() && r.p===r.b.length, 'native trailer');
  return clues;
}

function tagQuery(pkg, r) {
  const result = {};
  let tokens;
  for (const {index,zero} of header(r)) {
    if (zero) continue;
    if (index === 0) result.version = r.byte();
    else if (index === 1) {
      const n = r.u32();
      check(n < 10000 && n <= (r.b.length-r.p)/2, 'query tag count');
      result.tags = Array.from({length:n}, () => {
        const list = header(r).filter(f=>!f.zero);
        if (!list.length) return null;
        check(list.length === 1 && list[0].index === 0, 'query tag');
        return pkg.name(r.i32(),r.i32());
      });
    } else if (index === 2) tokens = r.take(r.u32());
    else if (index === 3 || index === 4) result[index === 3 ? 'label' : 'expression'] = r.string();
    else throw Error('unknown query member');
  }
  result.tree = tagTree(tokens,result.tags,result.expression);
  if (!result.tree) result.stream = !tokens ? 'omitted' : tokens.length ? 'unresolved' : 'empty';
  return result;
}

// Native layouts can contain two independent queries. Keep the offset of
// each verified struct. Bare descriptions may have no local token stream.
export function* nativeTagQueries(pkg, b) {
  for (const {index:at} of b.toString('latin1').matchAll(/\x01\x04\x01\x03|\x01\x09|\x80\x0b\x01/g)) {
    try {
      const query = tagQuery(pkg,new Reader(b,at));
      if (query.tree && query.expression) yield [at,'tag-query',query];
    } catch { /* A header match alone is insufficient. */ }
  }
}

// Native condition groups use local child indices. Soft requirements instead
// store a top-level object path with no import/export index.
export function nativeConditions(pkg, object, b) {
  const type = object.type;
  if (!['PXDynamicModifierWithRequirements','PXDynamicModifierConfig',
        'PXGeneratorModeRequirement','PXSoftStatusRequirement'].includes(type)) return;
  const r = new Reader(b,4), slots = header(r), at = r.p;
  const present = slots.filter(s=>!s.zero).map(s=>s.index).join();
  const name = () => pkg.name(r.i32(),r.i32());
  const children = pattern => {
    const n = r.u32();
    check(n <= (b.length-r.p)/4,'condition count');
    return Array.from({length:n},()=>{
      const idx = r.i32(), ref = pkg.ref(idx);
      check(idx>0 && ref && pkg.ref(ref.outer)===object && pattern.test(ref.type),'condition child');
      return {idx,type:ref.type,name:ref.name};
    });
  };
  let result;
  if (type === 'PXDynamicModifierConfig' && present==='2,4') {
    const groups = children(/^PXDynamicModifierWithRequirements$/).map(x=>x.idx);
    result = [at,'dynamic-modifier-config',{groups}];
  } else if (type === 'PXDynamicModifierWithRequirements' && ['0,1,3,5','0,1,2,3,5'].includes(present)) {
    const idx = r.i32(), ref = pkg.ref(idx), path = gamePath(pkg.ref(ref?.outer)?.name);
    check(idx<0 && ref?.type==='PXDynamicModifierType' && path,'dynamic modifier');
    const selector = tagQuery(pkg,r);
    const requirements = present.includes('2') ? children(/Requirement$/) : undefined;
    result = [at,'dynamic-modifier-group',{modifier:ref.name,path,selector,requirements,label:name()}];
  } else if (type === 'PXGeneratorModeRequirement' && present==='0' ||
             type === 'PXSoftStatusRequirement' && ['0,1','0,1,3'].includes(present)) {
    const target = name(), path = gamePath(target), asset = name();
    check(path && asset===target.split('/').at(-1) && !r.string(),'soft requirement');
    const data = {asset,path,zeroSlots:slots.filter(s=>s.zero).map(s=>s.index)};
    if (present.includes('1')) data.slot1 = r.byte();
    if (present.includes('3')) {
      check(!r.u32() && !r.byte(),'soft requirement text');
      data.text = {ns:r.string(),key:r.string()};
      r.string();
    }
    result = [at,'soft-requirement-reference',data];
  } else return;
  if (type.startsWith('PXDynamic')) {
    check(r.u32()===128,'dynamic suffix');
    r.take(128);
  }
  check(!r.u32() && r.p===b.length,'native condition trailer');
  return result;
}

export function decode(pkg, object, b, fields) {
  const r = new Reader(b, object.name.startsWith('Default__') ? 0 : 4);
  const fname = () => pkg.name(r.i32(), r.i32());
  function structure(kind, definition) {
    if (definition) {
      const members = definition(), result = {};
      for (const {index,zero} of header(r)) {
        const f = members[index];
        check(f, 'unknown member of ' + kind);
        const name = f.key.replace(/_\d+_[A-F0-9]{32}$/,'');
        check(!Object.hasOwn(result,name), 'ambiguous member of ' + kind);
        result[name] = zero ? {zeroMasked:true} : value(f);
      }
      return result;
    }
    if (['Vector','Vector2D','Vector4','Rotator','LinearColor','IntVector'].includes(kind)) {
      const n = kind === 'Vector2D' ? 2 : ['Vector4','LinearColor'].includes(kind) ? 4 : 3;
      const type = kind === 'LinearColor' ? 'FloatProperty' : kind === 'IntVector' ? 'IntProperty' : 'DoubleProperty';
      return Array.from({length:n}, () => value({type}));
    }
    if (kind === 'SoftObjectPath') return [fname(),fname(),r.string()];
    if (kind === 'GameplayTagContainer') {
      const n = r.u32();
      check(n < 10000, 'tag count');
      return Array.from({length:n}, fname);
    }
    if (kind === 'GameplayTagQuery') return tagQuery(pkg,r);
    const slots = header(r), list = slots.filter(f => !f.zero);
    if (setupLayouts.has(kind)) return setupRecord(pkg,kind,r,slots);
    const shape = list.map(s=>s.index).join();
    if (kind === 'PXDialogueNodeChoiceInstancedData' && shape === '0,1,2') {
      // Both requirement lists belong to this choice. Their roles may differ.
      const groups = list.map(({index})=>{
        const n = r.u32(), type = index === 2 ? /Action$/ : /Requirement$/;
        check(n <= (b.length-r.p)/4,'dialogue count');
        return Array.from({length:n},()=>{
          const idx = r.i32(), ref = pkg.ref(idx);
          if (!idx) return null;
          check(idx>0 && ref && pkg.ref(ref.outer)===object && type.test(ref.type),'dialogue child');
          return {idx,type:ref.type,name:ref.name};
        });
      });
      return {requirements:groups.slice(0,2),actions:groups[2]};
    }
    if (kind === 'PXCommunicationChannelsDesiresPerChoiceArray' && shape === '0') {
      const n = r.u32();
      check(n <= (b.length-r.p)/7,'desire group count');
      return Array.from({length:n},()=>{
        check(r.take(3).toString('hex')==='800706','desire group');
        return value({type:'ArrayProperty',inner:{type:'StructProperty',ref:'PXDesire'}});
      });
    }
    if (kind === 'PXOperationCost' && (shape === '1' || shape === '1,2,3')) {
      const time = timeLayout(r);
      if (list.length>1) check(!r.u64() && !r.u64(),'nonempty cost data');
      return {slot1:{timeLayout:time},zero:slots.filter(s=>s.zero).map(s=>s.index)};
    }
    // Match only complete empty native placeholders. These are not a source
    // of active scenario settings. Resume at the next declared property.
    if (kind === 'PXScenarioRuntimeSettings' && slots.length===15 && shape === '1,2,3,6,8,9,14') {
      const emptyPath = () => check(fname()==='None' && fname()==='None' && !r.i32(),'scenario path');
      check(r.take(3).toString('hex')==='800901','scenario header');
      emptyPath();
      check(r.take(6).toString('hex')==='800301800301','scenario members');
      emptyPath();
      check(!r.u32(),'scenario entry');
      emptyPath(); emptyPath();
      check(!r.u32() && r.take(2).readUInt16LE()===0x700,'scenario group');
      emptyPath();
      check(r.take(2).readUInt16LE()===0x500,'scenario options');
      emptyPath(); emptyPath();
      check(!r.u64(),'scenario suffix');
      return {skipped:kind};
    }
    if (kind === 'PXGameContext' && slots.length===22 && shape==='18,19') {
      check(r.take(3).toString('hex')==='800301' && !r.u32(),'game context');
      return {skipped:kind};
    }
    if (kind === 'PXPromiseQuestParameters' && slots.length===8 && shape==='1,3,4,5,6,7') {
      check(r.take(3).toString('hex')==='800301','promise time');
      for (let i=0; i<5; ++i) check(value({type:'TextProperty'}) === null,'promise text');
      return {skipped:kind};
    }
    if (kind === 'PXDesire' && slots.length === 12 && slots.at(-1).index === 11 &&
        list.length === 1 && list[0].index === 10) {
      const text = value({type:'TextProperty'});
      return {slot10:text,zero:slots.filter(f=>f.zero).map(f=>f.index)};
    }
    if (kind === 'PointerToUberGraphFrame' || kind === 'TimerHandle') {
      check(!list.length, 'nonempty handle');
      return null;
    }
    if (kind === 'Transform') {
      for (const {index} of list) {
        check(index < 3, 'transform member');
        r.take(index ? 24 : 32);
      }
      return {skipped:'transform'};
    }
    check(!list.length || list.length === 1 && list[0].index === 0, 'unsupported ' + kind);
    if (kind === 'PXGameTime') {
      const ticks = list.length ? r.i32() : 0;
      return {ticks, weeks:ticks / 1680};
    }
    if (kind === 'PXGameplayActionEffects') return list.length ? actionList(pkg,object,r) : [];
    if (kind === 'PXStateEntry') return list.length ? {stateId:r.take(16).toString('hex')} : null;
    if (['GameplayTag','PXAffinityEntry','PXDiggingSiteRewardsKeyEntry','PXImprintLevellingGroupEntry',
         'PXAffinityAxisEntry','PXScenarioTagEntry','PXCommunityActionCategoryEntry'].includes(kind))
      return list.length ? fname() : null;
    throw Error('unsupported struct ' + kind);
  }
  function value(f, inContainer = false) {
    switch (f.type) {
      case 'ByteProperty': return f.ref && inContainer ? fname() : r.byte();
      case 'BoolProperty': {
        const v = r.byte();
        check(v <= 1, 'boolean');
        return !!v;
      }
      case 'MulticastInlineDelegateProperty': check(!r.i32(), 'delegate'); return [];
      case 'IntProperty': return r.i32();
      case 'Int64Property': return r.take(8).readBigInt64LE().toString();
      case 'DoubleProperty': case 'FloatProperty': {
        const n = f.type === 'DoubleProperty' ? r.take(8).readDoubleLE() : r.take(4).readFloatLE();
        check(Number.isFinite(n), 'non-finite number');
        return n;
      }
      case 'SoftObjectProperty': case 'SoftClassProperty': return [fname(), fname(), r.string()];
      case 'NameProperty': return fname();
      case 'StrProperty': return r.string();
      case 'TextProperty': {
        r.take(4);
        const history = r.byte();
        if (history === 255) return r.i32() ? r.string() : null;
        check(history === 0, 'text history');
        const ns = r.string(), key = r.string();
        r.string();
        return {ns, key};
      }
      case 'EnumProperty': {
        if (!inContainer) return value(f.inner);
        const key = fname();
        check(key.startsWith(f.ref+'::'), 'enum member');
        return key;
      }
      case 'ClassProperty': case 'ObjectProperty': case 'InterfaceProperty': {
        const j = r.i32();
        if (!j) return null;
        check(pkg.ref(j), 'object reference');
        return pkg.ref(j).name;
      }
      case 'ArrayProperty': case 'SetProperty': case 'MapProperty': {
        const removed = [];
        if (f.type !== 'ArrayProperty') {
          const count = r.u32();
          check(count <= 50000 && count <= b.length - r.p, 'container removals');
          for (let i = 0; i < count; ++i) removed.push(value(f.mapKey ?? f.inner, true));
        }
        const n = r.u32();
        check(n <= 50000 && n <= b.length - r.p, 'container count');
        const entries = Array.from({length:n}, () => f.mapKey ?
          [value(f.mapKey,true), value(f.inner,true)] : value(f.inner,true));
        return removed.length ? {removed,entries} : entries;
      }
      case 'StructProperty': return structure(f.ref,f.definition);
      default: throw Error('unknown ' + f.type);
    }
  }
  const rows = [], clues = [], stream = header(r);
  for (const {index, zero} of stream) {
    const f = fields[index], at = r.p;
    if (!f) {
      const rest = stream.filter(s=>s.index>=index);
      const info = {base:fields.base, start:fields.length, slots:rest.map(s=>s.index),
                    zero:rest.filter(s=>s.zero).map(s=>s.index)};
      clues.push([at,'undeclared-slots',info]);
      try { clues.push(...nativeTail(pkg,object,r,fields.base,fields.length,rest)); }
      catch { /* A layout clue is optional. Keep every declared field. */ }
      return {rows, clues, stop:'inherited or native field ' + index};
    }
    try {
      const data = zero ? {zeroMasked:true} : value(f);
      rows.push({at, index, key:f.key, type:f.ref || f.type, value:JSON.stringify(data)});
      if (f.type === 'ByteProperty' && f.definition) {
        try {
          const label = f.definition().get(zero ? 0 : data);
          if (label) clues.push([at,'enum-label',{name:f.key,...label,zeroMasked:zero}]);
        } catch { /* Unavailable labels don't change the stored ordinal. */ }
      }
    } catch (e) { return {rows, clues, stop:f.key + ' / ' + e.message}; }
  }
  return {rows, clues, stop:null};
}
