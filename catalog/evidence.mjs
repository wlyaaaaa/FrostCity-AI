/** Narrow native layout recognition. Keep independent evidence separate from named fields. */
import { Reader } from './archive.mjs';
import { header } from './properties.mjs';
import { gamePath } from './package.mjs';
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

// Native classes have no cooked field declarations. Match bounded substructures
// and retain raw operator codes. A single imported topic can be an exclusion.
function* native(pkg, obj, b) {
  const r = new Reader(b, 4), type = obj.type;
  const present = header(r).filter(v => !v.zero).map(v => v.index);
  const at = r.p;
  if (type === 'PXCompositeRequirement' && present.includes(1) && r.p + 5 <= b.length) {
    const operator = present.includes(0) ? r.byte() : null;
    const count = r.u32();
    if (!count || r.p + count * 4 > b.length - 4) return;
    const children = Array.from({length:count}, () => r.i32());
    if (children.every(n => n > 0 && pkg.ref(n)?.type.includes('Requirement')))
      yield [at,'requirement-group',{operator,children}];
  } else if (type === 'PXPlayerAffinityRequirement' && present.join() === '0,2' &&
             at + 14 <= b.length && b.readUInt16LE(at) === 0x300) {
    const axis = pkg.names[b.readInt32LE(at + 2)];
    if (axis && b.readInt32LE(at + 6) === 0)
      yield [at,'affinity-threshold',{axis,amount:b.readInt32LE(at + 10)}];
  } else if (type === 'PXPolicyRequirement' && present[0] === 1 && at + 8 <= b.length) {
    const idx = r.i32(), ref = pkg.ref(idx);
    if (ref?.type === 'PXPolicyType')
      yield [at,'requirement-reference',{idx,asset:ref.name,type:ref.type,flag:present.includes(2) ? r.byte() : null}];
  } else if (type.endsWith('Requirement') && present[0] === 0 && at + 4 <= b.length) {
    const idx = r.i32(), other = pkg.ref(idx);
    if (idx < 0 && other?.name.startsWith('DA_') || idx > 0 && other?.type.endsWith('Requirement_C'))
      yield [at,'requirement-reference',{idx,asset:other.name,type:other.type}];
  } else if (type === 'PXEconomySizeModifierEffect') {
    const map = resourceMap(pkg,b,at,true);
    if (map) yield [at,'size-modifier',map.values];
  } else if (type === 'PXModifierEffectTemplateHolder' && present[0] === 0 && at + 8 <= b.length) {
    const template = pkg.ref(r.i32());
    if (template?.type === 'PXModifierEffectTemplate') {
      const path = gamePath(pkg.ref(template.outer)?.name);
      if (path) yield [at,'effect-template',{path}];
    }
  } else if (/^PX(Stockpile|NeedRequired)ModifierEffect$/.test(type) && present[0] === 0) {
    const map = resourceMap(pkg,b,at);
    if (map) yield [at,'resource-map',map.values];
  } else if (/^PX(Statistic|StatisticRatio|NeedRatio|AbsenceRatio|EconomyResourceRatio|AbilityCostRatio)ModifierEffect$/.test(type)
             && present[0] === 0 && at + 20 <= b.length && r.i32() === 0 && r.i32() === 1) {
    const ref = pkg.ref(r.i32()), integer = type === 'PXStatisticModifierEffect';
    const amount = integer ? r.i32() : b.readFloatLE(r.p);
    if (['PXStatistic','PXNeed','PXAbsenceType','PXResource'].includes(ref?.type) && Number.isFinite(amount))
      yield [at,integer ? 'statistic-effect' : type === 'PXStatisticRatioModifierEffect' ? 'statistic-ratio' : 'ratio-effect',
        {target:ref.name,amount}];
  } else if (type === 'PXTagValueModifierEffect' && present[0] === 0 && [1,3].includes(present[1])
             && at + 18 <= b.length && b.readUInt16LE(at) === 0x300 && !b.readInt32LE(at+6)) {
    const tag = pkg.names[b.readInt32LE(at+2)], amount = b.readFloatLE(at+10);
    if (tag && Number.isFinite(amount)) yield [at,'tag-effect',{tag,slot:present[1],amount}];
  } else if (/^PX(NaturalGrowth|Fervor)ModifierEffect$/.test(type) && present[0] === 0 && b.length === at + 8) {
    yield [at,'integer-effect',r.i32()];
  } else if (/^PX(Trust|CommunityTrust|EconomyRatio|WorkforceRatio|ExplorationSpeed|ResearchTime|Unit|DepositRatio|ProductionEfficiency)ModifierEffect$/.test(type)
             && (present[0] === 0 || type === 'PXEconomyRatioModifierEffect' && present[0] === 1)
             && at + 8 <= b.length) {
    const amount = b.readFloatLE(at);
    const attribute = present[1] === 3 && at + 12 <= b.length ? pkg.ref(b.readInt32LE(at+4)) : null;
    if (!Number.isFinite(amount)) return;
    if (type === 'PXEconomyRatioModifierEffect') {
      const both = present[0] === 0 && present[1] === 1;
      if (both && at + 12 > b.length) return;
      const values = both ? [amount,b.readFloatLE(at+4)] : [amount];
      if (values.every(Number.isFinite)) yield [at,'economy-ratio',{
        ...Object.fromEntries(values.map((v,i)=>[present[i] ? 'demand' : 'supply',v])),
        attribute:attribute?.type === 'PXAttributeType' ? attribute.name : undefined}];
    } else yield [at,'scalar-effect',amount];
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

export function* facts(pkg, obj, b) {
  const {type} = obj;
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
      yield [at, 'construction-layout', {weeks:ticks / 1680, workforce:-change, resources:map.values}];
    }
  }
  if (/^PX(CityInitialSetup|DistrictType|BuildingType|OutpostType|Ability|ResearchTopic|GameplayAction|EconomyModifierEffect|NeedModifierEffect)$/.test(type)) {
    for (let at = 4; at + 16 <= b.length; ++at) {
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
  if (type.endsWith('Requirement') || type.includes('ModifierTarget')) {
    for (const match of b.toString('latin1').matchAll(/ *(?:ANY|ALL|NONE)\( [ -~]+?\)\0/g))
      yield [match.index, 'tag-expression', match[0].trimStart().slice(0, -1)];
  }
  // A package may contain unselected branches. These are serialized effects,
  // not a prediction of the result when playing.
  if (type === 'PXStatisticRateModifierEffect' && [18,21].includes(b.length)) {
    const ref = pkg.ref(b.readInt32LE(b.length === 18 ? 6 : 8));
    const at = b.length === 18 ? 10 : b.length - 9;
    const amount = b.readFloatLE(at);
    if (ref?.type === 'PXStatistic' && Number.isFinite(amount))
      yield [at, 'scalar-effect', {target:ref?.name, amount}];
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
