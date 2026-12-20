/** Narrow native layout recognition. Keep independent evidence separate from named fields. */
import { council } from './council.mjs';
import { factions } from './factions.mjs';
import { trust } from './trust.mjs';
import { Reader, check } from './archive.mjs';
import { header, actionList, nativeConditions, nativeTagQueries } from './properties.mjs';
import { archetype, choices, gamePath } from './package.mjs';
import { tableFacts } from './tables.mjs';
import { economy, constructionRole } from './economy.mjs';
import { conditions } from './conditions.mjs';
import { modifierActions } from './modifier-actions.mjs';
import { weather } from './weather.mjs';
import { scenarios } from './scenarios.mjs';
import { frostland } from './frostland.mjs';
import { population } from './population.mjs';
import { unlocks } from './unlocks.mjs';
import { proximity } from './proximity.mjs';
import { triggers } from './triggers.mjs';
const build = Buffer.from('010401030003','hex');

// A serialized map begins with a zero removal count. Require every pair to be a
// distinct imported resource, with a complete value, to avoid reading adjacent IDs.
function resourceMap(pkg, b, at, floating = false) {
  if (at < 0 || at + 8 > b.length || b.readInt32LE(at)) return;
  const n = b.readInt32LE(at + 4), pairs = new Map();
  if (n <= 0 || n > 128 || at + 8 + n * 8 > b.length) return;
  for (let i = 0, p = at + 8; i < n; ++i, p += 8) {
    const ref = pkg.ref(b.readInt32LE(p));
    if (!ref || !['PXResource','PXNeed'].includes(ref.type) || pairs.has(ref.name)) return;
    const value = floating ? b.readFloatLE(p + 4) : b.readInt32LE(p + 4);
    if (!Number.isFinite(value)) return;
    pairs.set(ref.name, value);
  }
  return {values:Object.fromEntries(pairs), end:at + 8 + n * 8};
}

// Template holders and stockpile modifiers share the same optional suffix.
function modifierDetails(pkg,r,present) {
  try {
    const extra = {};
    if (present.includes(1)) {
      const attr = pkg.ref(r.i32());
      check(attr?.type==='PXAttributeType','modifier attribute');
      extra.attribute = attr.name;
    }
    if (present.includes(2)) extra.key = optionText(r);
    if (present.includes(3)) extra.code = r.byte();
    if (r.p===r.b.length-4) return extra;
  } catch { /* Keep the independent template or resource map. */ }
}

// Native classes have no cooked field declarations. Match bounded substructures
// and retain raw operator codes. A single imported topic can be an exclusion.
function* native(pkg, obj, b) {
  const r = new Reader(b, 4), type = obj.type;
  const fields = header(r);
  const present = fields.filter(v => !v.zero).map(v => v.index);
  const at = r.p;
  if (type === 'PXCompositeRequirement' && present.includes(1) && r.p + 5 <= b.length) {
    const operator = present.includes(0) ? r.byte() : null;
    const count = r.u32();
    if (!count || r.p + count * 4 > b.length - 4) return;
    const children = Array.from({length:count}, () => r.i32());
    if (children.every(n => n > 0 && pkg.ref(n)?.type.includes('Requirement')))
      yield [at,'requirement-group',{operator,children}];
  } else if (['PXStatisticRequirement','PXNeedRequirement'].includes(type) && present[0]===0 && at+8<=b.length) {
    const idx = r.i32(), other = pkg.ref(idx);
    if (idx>=0 || !other || type!==other.type+'Requirement') return;
    const value = {idx,asset:other.name,type:other.type};
    const zeroSlots = fields.filter(v=>v.zero).map(v=>v.index);
    if (zeroSlots.length) value.zeroSlots = zeroSlots;
    if (present.includes(1) && r.p+4<=b.length-4) {
      const n = type==='PXStatisticRequirement' ? r.i32() : r.take(4).readFloatLE();
      if (Number.isFinite(n)) value.threshold = n;
    }
    if (present.includes(2) && r.p<b.length-4) value.slot2 = r.byte();
    yield [at,'requirement-reference',value];
  } else if (type === 'PXPlayerAffinityRequirement' && present.join() === '0,2' &&
             at + 14 <= b.length && b.readUInt16LE(at) === 0x300) {
    const axis = pkg.names[b.readInt32LE(at + 2)];
    if (axis && b.readInt32LE(at + 6) === 0)
      yield [at,'affinity-threshold',{axis,amount:b.readInt32LE(at + 10)}];
  } else if (type === 'PXPolicyRequirement' && present[0] === 1 && at + 8 <= b.length) {
    const idx = r.i32(), ref = pkg.ref(idx);
    if (ref?.type === 'PXPolicyType')
      yield [at,'requirement-reference',{idx,asset:ref.name,type:ref.type,flag:present.includes(2) ? r.byte() : null}];
  } else if (type === 'PXStockpileRequirement' && present[0]===0) {
    const map = resourceMap(pkg,b,at);
    if (map) yield [at,'stockpile-requirement',{resources:map.values,
      flag:present[1]===1 && map.end<b.length-4 ? b[map.end] : undefined}];
  } else if (type === 'PXBuildingWithTagRequirement' && present[0] === 0) {
    const n = r.u32();
    if (!n || n*8+r.p+4 > b.length) return;
    const tags = Array.from({length:n},()=>[pkg.names[r.i32()],r.i32()]);
    if (tags.every(([name,suffix])=>!suffix && name?.includes('.'))) {
      const value = {tags:tags.map(([name])=>name)};
      for (const {index,zero} of fields) {
        if (index===1 || index===2) value['slot'+index] = zero ? 0 : index===1 ? r.byte() : r.i32();
      }
      yield [at,'building-tag-requirement',value];
    }
  } else if (type.endsWith('Requirement') && present[0] === 0 && at + 4 <= b.length) {
    const idx = r.i32(), other = pkg.ref(idx);
    // A positive count can accidentally resolve to an unrelated local export.
    if (idx < 0 && other?.name.startsWith('DA_') || idx > 0 && type === 'PXBlueprintRequirement' &&
        other && pkg.ref(other.outer) === obj)
      yield [at,'requirement-reference',{idx,asset:other.name,type:other.type}];
    if (type==='PXDiggingSiteExpeditionStateRequirement' && other?.type==='PXDiggingSiteType' &&
        present[1]===1 && r.p+8<=b.length && !r.i32()) {
      const n = r.u32(), start = r.p;
      if (!n || start+n*8+5>b.length) return;
      const states = Array.from({length:n},()=>[pkg.names[r.i32()],r.i32()]);
      if (states.every(([s,i])=>!i && s?.startsWith('EPXDiggingExpeditionState::')))
        yield [start,'expedition-states',{states:states.map(([s])=>s),flag:present[2]===2 ? r.byte() : undefined}];
    }
  } else if (type === 'PXEconomySizeModifierEffect') {
    const map = resourceMap(pkg,b,at,true);
    if (map) yield [at,'size-modifier',map.values];
  } else if (type === 'PXModifierEffectTemplateHolder' && present[0] === 0 && at + 8 <= b.length) {
    const template = pkg.ref(r.i32());
    if (template?.type === 'PXModifierEffectTemplate') {
      const path = gamePath(pkg.ref(template.outer)?.name);
      if (!path) return;
      // These belong to the local holder, not the shared effect's value.
      yield [at,'effect-template',{path,...modifierDetails(pkg,r,present)}];
    }
  } else if (/^PX(Stockpile|NeedRequired)ModifierEffect$/.test(type) && present[0] === 0) {
    const map = resourceMap(pkg,b,at);
    if (!map) return;
    r.p = map.end;
    const extra = type==='PXStockpileModifierEffect' && modifierDetails(pkg,r,present);
    if (extra) yield [at,'stockpile-effect',{resources:map.values,...extra}];
    else yield [at,'resource-map',map.values];
  } else if (/^PX(NaturalGrowth|Fervor)ModifierEffect$/.test(type) && present[0] === 0 && b.length === at + 8) {
    yield [at,'integer-effect',r.i32()];
  } else if (/^PX(Trust|CommunityTrust|WorkforceRatio|ExplorationSpeed|ResearchTime|Unit|DepositRatio|ProductionEfficiency)ModifierEffect$/.test(type)
             && present[0] === 0 && at + 8 <= b.length) {
    const amount = b.readFloatLE(at);
    if (Number.isFinite(amount)) yield [at,'scalar-effect',amount];
  } else if ((type === 'PXNeedFulfilmentModifierTarget' || type === 'PXDepositModifierTarget') &&
             at + 8 <= b.length && r.i32() === 0) {
    const count = r.u32();
    if (count && count * 4 + r.p === b.length - 4) {
      const targets = Array.from({length:count}, () => pkg.ref(r.i32())?.name);
      if (targets.every(name => name?.startsWith('DA_'))) yield [at,'modifier-targets',targets];
    }
  } else if (type === 'PXTimedModifier' && at + 6 <= b.length && b.readUInt16LE(at) === 0x300) {
    const ticks = b.readInt32LE(at + 2);
    yield [at,'timed-modifier',{ticks,weeks:ticks / 1680}];
  }
}

const slots = r => header(r).filter(f=>!f.zero).map(f=>f.index);
function rewardKey(pkg,r) {
  check(slots(r).join() === '0', 'reward key layout');
  return pkg.name(r.i32(),r.i32());
}

function digStart(pkg,idx) {
  const r = new Reader(pkg.body(pkg.ref(idx)),4);
  check(slots(r).join() === '0,1', 'expedition layout');
  const site = pkg.ref(r.i32()), setup = slots(r);
  check(site?.type === 'PXDiggingSiteType', 'expedition site');
  let key = null;
  if (setup[0]===0) { key = rewardKey(pkg,r); setup.shift(); }
  check(setup[0]===2 && setup[1]===3 &&
    slots(r).join() === '0,1,2,3,4', 'expedition links');
  r.take(4);
  const links = Array.from({length:4},()=>pkg.ref(r.i32()));
  check(links.every(x=>x?.type === 'PXDiggingSiteDilemmaType'), 'dilemma references');
  const cost = slots(r), maps = {};
  check(['1','1,2','1,2,3'].includes(cost.join()) && slots(r).join() === '0', 'expedition time');
  const ticks = r.i32();
  for (const slot of cost.slice(1)) {
    const map = resourceMap(pkg,r.b,r.p);
    check(map, 'expedition resource map');
    maps[slot] = map.values;
    r.p = map.end;
  }
  return {site:site.name,key,links:links.map(x=>x.name),ticks,weeks:ticks/1680,maps};
}

// Leave an action intact if its native parameters use another layout.
function choiceList(pkg,obj,r) {
  const actions = actionList(pkg,obj,r);
  const targets = {PXSetUnlockAction:'PXUnlockType',PXSpawnOutpostAction:'PXOutpostType',
    PXSpawnDilemmaAction:'PXDilemmaType',PXSetStatusAction:'PXStatusType',
    PXStartScenarioScriptAction:'BlueprintGeneratedClass',PXScenarioScriptTagAction:'BlueprintGeneratedClass',
    PXChangeCommunityAction:'PXCommunityType',PXStartCutsceneGameplayAction:'PXPlayerContext'};
  for (const a of actions) {
    if (a.type==='PXPredefinedGameplayAction' && a.reference) {
      // actionList validated the single imported reference. Join on its
      // package path, since an asset name alone need not be unique.
      const effect = pkg.ref(pkg.body(pkg.ref(a.idx)).readInt32LE(6));
      a.referencePath = gamePath(pkg.ref(effect.outer)?.name);
    }
    if (a.reference || !targets[a.type]) continue;
    const b = pkg.body(pkg.ref(a.idx)), inner = new Reader(b,4);
    try {
      const fields = header(inner), layout = fields.filter(f=>!f.zero).map(f=>f.index).join();
      if (!layout.startsWith('0')) continue;
      const id = inner.i32(), ref = pkg.ref(id);
      if (id>=0 || ref?.type!==targets[a.type]) continue;
      const data = {reference:ref.name};
      if (a.type==='PXScenarioScriptTagAction' && layout==='0,1' && slots(inner).join()==='0')
        data.tag = pkg.name(inner.i32(),inner.i32());
      if (a.type==='PXChangeCommunityAction' && ['0,2','0,1,2'].includes(layout)) {
        if (layout==='0,1,2') data.mode = inner.byte();
        data.amount = inner.i32();
      }
      if (fields.some(f=>f.zero)) data.zeroMasked = fields.filter(f=>f.zero).map(f=>f.index);
      if (inner.p===b.length-4) Object.assign(a,data);
    } catch { /* Keep the validated object reference. */ }
  }
  return actions;
}

function predefinedActions(pkg,obj,b) {
  const r = new Reader(b,4), layout = slots(r).join(), at = r.p;
  check(layout==='0,2' || layout==='2', 'predefined layout');
  const omitted = layout==='2';
  const actions = omitted ? [] : choiceList(pkg,obj,r);
  check(r.p===b.length-136 && r.i32()===128, 'predefined end');
  return [at,'predefined-actions',{actions,omitted}];
}

// The three arrays have no serialized role names. Preserve their boundaries
// and order, including empty ones. Don't accept a partially traversed map.
function digRewards(pkg,obj,b) {
  const r = new Reader(b,4), keys = new Set();
  check(slots(r)[0] === 0 && !r.i32(), 'reward map');
  const count = r.u32();
  check(count <= b.length / 24, 'reward count');
  return Array.from({length:count},()=>{
    const at = r.p, key = rewardKey(pkg,r);
    check(!keys.has(key) && slots(r).join() === '0,1,2', 'reward groups');
    keys.add(key);
    const groups = Array.from({length:3},()=>choiceList(pkg,obj,r));
    return [at,'digging-reward',{key,groups}];
  });
}

function optionText(r) {
  r.take(4);
  const history = r.byte();
  if (history === 255) { if (r.i32()) r.string(); return null; }
  check(history === 0, 'option text');
  r.string();
  const key = r.string();
  r.string();
  return key;
}

function requirementList(pkg,obj,r) {
  const n = r.u32();
  check(n <= (r.b.length-r.p)/4, 'requirement count');
  return Array.from({length:n},()=>{
    const idx = r.i32(), ref = pkg.ref(idx);
    check(idx>0 && ref && pkg.ref(ref.outer)===obj && ref.type.endsWith('Requirement'), 'option requirement');
    return {idx,type:ref.type};
  });
}

function additionalChoice(pkg,obj,b,at) {
  const r = new Reader(b,4), list = slots(r);
  check(r.p===at && /^0,1,(2,)?4,5,(6,)?9,11$/.test(list.join()), 'additional choice');
  for (const i of list) if (i<3) optionText(r);
  const actions = choiceList(pkg,obj,r);
  const requirements = [requirementList(pkg,obj,r),list.includes(6) ? requirementList(pkg,obj,r) : []];
  r.string();
  check(r.p===b.length-136 && r.i32()===128, 'additional choice end');
  return {slot:0,actions,requirements};
}

function optionActions(pkg,obj,r,slot,message) {
  const list = slots(r);
  check(message ? list.join()==='0,1,2,3,4,5,7,8,9,10,11' :
    /^0,1,2,(3,)?(4,)?6,(7,)?8,9,10,11,12,13$/.test(list.join()), 'option layout');
  for (let i=0; i<(message ? 5 : 3); i++) optionText(r);
  let actions;
  if (message) {
    r.take(16);
    check(!r.u32(), 'message prefix');
  } else {
    for (const i of [3,4]) if (list.includes(i)) r.byte();
    actions = choiceList(pkg,obj,r);
    if (list.includes(7)) r.byte();
  }
  const requirements = Array.from({length:2},()=>requirementList(pkg,obj,r));
  if (message) {
    check(!r.u32(), 'message suffix');
    actions = choiceList(pkg,obj,r);
  }
  const trailer = r.u32();
  check([0x027f1580,0x027d1580].includes(trailer), 'option trailer');
  if (message) {
    if (trailer===0x027d1580) r.i32();
    check(!r.u32() && r.byte()===1, 'message option end');
  }
  for (const a of actions) if (a.type==='PXStartDiggingSiteExpeditionActionEffect') a.start = digStart(pkg,a.idx);
  return {slot,actions,requirements};
}

// Fields following the entire options array belong to the message. Their
// trigger timing and the role of the separate text group are not serialized.
function messageContext(pkg,obj,r) {
  const base = obj.type.endsWith('Lens') ? 8 : 7;
  const list = slots(new Reader(r.b,4)).filter(i=>i>=base).map(i=>i-base);
  check(list[0]===0 && list.at(-1)===12, 'message layout');
  const context = {actions:[],requirements:[]};
  for (const field of list.slice(1,-1)) {
    if (field===1) context.actions = choiceList(pkg,obj,r);
    else if (field===3) {
      const fields = slots(r);
      check(['0,3,4,10','0,3,4','0,10'].includes(fields.join()), 'message text group');
      const keys = fields.filter(i=>i!==10).map(()=>optionText(r));
      context.alternate = {keys,actions:fields.includes(10) ? choiceList(pkg,obj,r) : []};
    } else if (field===5) {
      check(slots(r).join()==='0', 'message time');
      const ticks = r.i32();
      context.duration = {ticks,weeks:ticks/1680};
    } else if (field===6) context.requirements = requirementList(pkg,obj,r);
    else if ([7,8,9].includes(field)) r.take(20);
    else if (field===10) r.byte();
    else throw Error('unknown message field');
  }
  check(r.p===r.b.length-136 && r.i32()===128, 'message end');
  return context;
}

export function* facts(pkg, obj, b) {
  yield* modifierActions(pkg,obj,b);
  yield* unlocks(pkg,obj,b);
  yield* council(pkg,obj,b);
  yield* factions(pkg,obj,b);
  yield* trust(pkg,obj,b);
  const {type} = obj;
  if (['CurveFloat','DataTable','PXHeatLevelConversionTable','PXDynamicModifierType'].includes(type))
    yield* tableFacts(pkg,obj,b);
  if (type === 'PXPredefinedGameplayActionEffect') {
    try { yield predefinedActions(pkg,obj,b); } catch { /* Unknown action table. */ }
  }
  const layout = economy(pkg,obj,b);
  if (layout) yield [layout.at,layout.kind,layout.value];
  yield* conditions(pkg,obj,b,resourceMap);
  yield* weather(pkg,obj,b);
  yield* scenarios(pkg,obj,b);
  yield* frostland(pkg,obj,b,resourceMap);
  yield* population(pkg,obj,b,resourceMap);
  yield* proximity(pkg,obj,b,choiceList);
  yield* triggers(pkg,obj,b,resourceMap);
  if (type === 'PXDiggingSitesConfig') {
    try { yield* digRewards(pkg,obj,b); } catch { /* Unrecognized native map. */ }
  }
  if (/DilemmaType$|Lens$|Chorister$|Ghost$|^PXAdditionalChoiceType$/.test(type)) {
    const options = choices(b,type);
    for (const [slot,{at,kind}] of options.entries()) {
      const r = new Reader(b,at), message = kind==='message-array';
      try {
        const data = kind==='additional-choice' ? additionalChoice(pkg,obj,b,at) : optionActions(pkg,obj,r,slot,message);
        yield [at,'choice-actions',data];
        if (message && slot===options.length-1) yield [r.p,'message-context',messageContext(pkg,obj,r)];
      }
      catch { /* Keep the independently indexed option text. */ }
    }
  }
  if (type.startsWith('PX') && /Requirement$|Modifier(Effect|EffectTemplateHolder|Target)?$/.test(type) && b.length >= 10)
    yield* native(pkg,obj,b);
  if (type === 'PXResearchTopic') {
    for (let i = 4; i + 7 < b.length; ++i) {
      const tag = b.readUInt16LE(i);
      if (tag !== 0x300 && tag !== 0x380) continue;
      const icon = pkg.ref(b.readInt32LE(i - 4))?.type === 'PaperSprite';
      const zero = tag === 0x380 && b[i + 2] === 1;
      if (tag === 0x380 && !zero) continue;
      const ticks = zero ? 0 : b.readInt32LE(i + 2);
      if ((!zero && ticks < 168) || ticks > 1680 * 500) continue;
      const end = i + (zero ? 3 : 6);
      const costs = resourceMap(pkg, b, end + 1) ?? resourceMap(pkg, b, end);
      if (!icon && !costs) continue;
      yield [i, 'research-layout', {weeks:ticks / 1680, resources:costs?.values ?? null}];
      break;
    }
  }
  if (type === 'PXDistrictType' || type === 'PXBuildingType') {
    for (let at = 0; (at = b.indexOf(build, at)) >= 0; ++at) {
      const map = resourceMap(pkg, b, at + 10);
      if (!map || map.end + 4 > b.length) continue;
      const ticks = b.readInt32LE(at + 6), change = b.readInt32LE(map.end);
      if (ticks <= 0 || change >= 0 || change < -100000) continue;
      yield [at, 'construction-layout', {role:constructionRole(layout,at),weeks:ticks / 1680, workforce:-change, resources:map.values}];
    }
  }
  if (/^PX(CityInitialSetup|DistrictType|BuildingType|OutpostType|Ability|ResearchTopic|GameplayAction|EconomyModifierEffect|NeedModifierEffect)$/.test(type)) {
    for (let at = 4; at + 16 <= b.length; ++at) {
      if (layout && at < layout.end && !layout.integerMaps.has(at)) continue;
      const map = resourceMap(pkg, b, at);
      if (!map) continue;
      yield [at, type === 'PXCityInitialSetup' ? 'initial-resources' : 'resource-map', map.values];
      at = map.end - 1;
    }
  }
  if (type === 'PXCommunityAction' && b.length >= 146 && b.readInt32LE(b.length - 136) === 128 &&
      b.readUInt16LE(b.length - 142) === 0x300) {
    const ticks = b.readInt32LE(b.length - 140);
    yield [b.length - 142, 'cooldown-layout', {ticks, weeks:ticks / 1680}];
  }
  if (type.endsWith('_C') || type.endsWith('Requirement')) {
    const template = archetype(pkg,obj);
    // This index belongs to the export table, not the companion payload.
    if (template) yield [null,'archetype-reference',template];
  }
  if (type.startsWith('PX')) {
    if (b.length>=32) yield* nativeTagQueries(pkg,b);
    try {
      const entry = nativeConditions(pkg,obj,b);
      if (entry) yield entry;
    } catch { /* Keep other clues if only the enclosing layout is unknown. */ }
  }
  if (type.endsWith('Requirement') || type.includes('ModifierTarget')) {
    for (const match of b.toString('latin1').matchAll(/ *(?:ANY|ALL|NONE)\( [ -~]+?\)\0/g))
      yield [match.index, 'tag-expression', match[0].trimStart().slice(0, -1)];
  }
}

// Function-local clues only. Detect serialized field paths, function references and
// literal game times, without exporting program text or reconstructing control flow.
export function* observations(pkg, b) {
  for (let i = 0; i + 5 <= b.length; ++i) {
    const code = b[i], k = b.readInt32LE(i + 1), ref = pkg.ref(k);
    if (code === 0x2f && ref?.name === 'PXGameTime' && i + 15 <= b.length &&
        b.readInt32LE(i + 5) === 4 && b[i + 9] === 0x1d && b[i + 14] === 0x30) {
      const ticks = b.readInt32LE(i + 10);
      yield [i, 'literal-time', {ticks, weeks:ticks / 1680}];
      i += 14;
    } else if ([0x45,0x1b].includes(code) && i + 9 <= b.length &&
               pkg.names[k] && b.readInt32LE(i + 5) === 0) {
      yield [i, 'named-call-reference', pkg.names[k]];
      i += 8;
    } else if ([0x68,0x1c,0x46].includes(code) && ref?.type === 'Function') {
      yield [i, 'call-reference', ref.name];
      i += 4;
    } else if (k === 1 && i + 17 <= b.length && b.readInt32LE(i + 9) === 0) {
      const name = pkg.names[b.readInt32LE(i + 5)], owner = pkg.ref(b.readInt32LE(i + 13));
      if (!name || !owner || /^(K2Node|Temp_|CallFunc_|As |__WorldContext|ReturnValue)/.test(name)) continue;
      yield [i, 'field-reference', {owner:owner.name, name}];
      i += 16;
    }
  }
}
