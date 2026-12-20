/** Cooked council data. These layouts describe settings, never a live ballot. */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';

const slots = r => header(r).filter(x => !x.zero).map(x => x.index);
const layouts = new Set(['PXPolicyType','PXCommunityType','PXPolicyInjectionSetup',
  'PXLawCategoryType','PXLawGroupType','PXLawType','PXParliamentConfig',
  'PXVotingBehaviourSet','PXCommunityVotingRatioModifierEffect']);

function text(r) {
  r.take(4);
  const history = r.byte();
  if (history === 255) {
    if (r.i32()) r.string();
    return null;
  }
  check(!history && !r.string(), 'council text');
  const key = r.string();
  r.string();
  return key;
}

function list(r, read) {
  const n = r.u32();
  check(n <= (r.b.length - r.p) / 4, 'council array');
  return Array.from({length:n},read);
}

function decode(pkg, obj, b) {
  const r = new Reader(b,4), fields = slots(r), at = r.p;
  const has = n => fields.includes(n);
  const name = () => pkg.name(r.i32(),r.i32());
  const ref = type => {
    const target = pkg.ref(r.i32());
    check(target?.type === type, 'council reference');
    return target.name;
  };
  const nested = expected => check(slots(r).join() === expected,'council substructure');
  const map = read => {
    check(!r.u32(),'council map');
    return list(r,read);
  };
  const row = (kind,value) => [at,kind,value];
  const {type} = obj;
  const indices = () => list(r,()=>{
    const idx = r.i32();
    check(idx>0 && pkg.ref(idx),'council child');
    return idx;
  });
  if (type === 'PXCommunityType') {
    if (!has(6)) return [];
    for (let i=0;i<4;i++) text(r);
    map(()=>{ name(); text(r); });
    const start = r.p, faction = has(5) ? ref('PXFactionType') : undefined;
    const affinities = map(()=>{
      nested('0');
      const key = name();
      text(r);
      return key;
    });
    return [[start,'community-affinity',{faction,affinities}]];
  }
  if (type === 'PXPolicyType') {
    text(r);
    if (has(1)) text(r);
    const tags = has(2) ? list(r,name) : [];
    for (const i of [3,4]) if (has(i)) r.byte();
    const affinities = has(5) ? list(r,()=>{
      nested('0,1'); nested('0,1,2'); nested('0');
      const key = name(), amount = r.i32();
      text(r);
      return {key,amount,bucket:ref('PXAffinityBucket')};
    }) : [];
    const links = {}, factionRequirements = [];
    for (const i of fields.filter(n=>n>=6 && n<=13)) links[i] = indices();
    for (const idx of links[8] ?? []) {
      const req = pkg.ref(idx);
      if (req.type!=='PXFactionRequirement') continue;
      const child = new Reader(pkg.body(req),4);
      if (slots(child).join()!=='0') continue;
      const target = pkg.ref(child.i32());
      if (target?.type==='PXFactionType') factionRequirements.push({idx,faction:target.name});
    }
    check(!has(14) && !has(15) && !has(17),'policy layout');
    if (has(16)) r.i32();
    const value = {tags,affinities,links,embedded:!!obj.outer};
    if (factionRequirements.length) value.factionRequirements = factionRequirements;
    if (has(18)) {
      const ratio = r.take(4).readFloatLE();
      check(ratio>0 && ratio<=1,'policy ratio');
      value.ratio = Number(ratio.toPrecision(7));
    }
    if (has(19)) value.voting = ref('PXVotingBehaviourSet');
    if (has(20)) value.centrist = r.byte();
    if (has(21)) value.communitySpecific = r.byte();
    return [row('policy-layout',value)];
  }
  const category = () => ref('PXLawCategoryType'), group = () => ref('PXLawGroupType');
  const law = () => ref('PXLawType'), policy = () => ref('PXPolicyType');
  if (type.startsWith('PXLaw')) {
    text(r);
    if (type === 'PXLawGroupType') return [row('law-layout',{laws:list(r,law)})];
    if (has(1)) r.byte();
    if (type === 'PXLawCategoryType') return [row('law-layout',{groups:list(r,group)})];
    const requirements = {};
    if (has(2)) requirements[2] = indices();
    if (has(3)) r.byte();
    if (!has(4)) return [];
    const policies = list(r,policy);
    if (has(5)) requirements[5] = indices();
    return [row('law-layout',{policies,requirements})];
  }
  if (type === 'PXPolicyInjectionSetup') {
    const rows = fields.flatMap(slot=>map(()=>{
      const start = r.p;
      if (slot===0) {
        const id = law();
        nested('0,1,2');
        return [start,'law-injection',{law:id,category:category(),group:group(),policies:list(r,policy)}];
      }
      check(slot===1,'injection type');
      const id = policy();
      nested('0,1,2,3');
      const communities = list(r,()=>ref('PXCommunityType'));
      return [start,'law-injection',{communities,category:category(),group:group(),law:law(),policies:[id]}];
    }));
    check(r.p===b.length-4,'injection end');
    return rows;
  }
  const weights = () => {
    const order = header(r);
    check(order.map(x=>x.index).join()==='0,1,2','voting weights');
    return order.map(x=>x.zero ? 0 : r.i32());
  };
  const enumKey = prefix => {
    const key = name();
    check(key.startsWith(prefix),'voting enum');
    return key.slice(prefix.length);
  };
  const matrix = 'EPXAffinityBasedVoteMatrix::';
  if (type==='PXCommunityVotingRatioModifierEffect') {
    const mode = has(0) ? r.byte() : undefined;
    const scenarios = map(()=>({at:r.p,scenario:enumKey(matrix),weights:weights()}));
    const target = has(2) ? policy() : undefined;
    check(r.p===b.length-4,'voting modifier end');
    return [row('vote-modifier',{mode,policy:target,scenarios})];
  }
  if (type==='PXVotingBehaviourSet') {
    const rows = [];
    for (const slot of [0,1]) {
      const keys = slots(r);
      check(['0,1,2','1,2'].includes(keys.join()),'profile layout');
      if (keys.includes(0)) rows.push(...map(()=>[r.p,'vote-profile',{
        slot,attitude:enumKey('EPXVoteAttitude::'),weights:weights()}]));
      r.take(8);
    }
    return rows;
  }
  const rows = [];
  // These five consecutive voting references have no serialized role names.
  for (let p=at;p+20<=b.length;p++) {
    if (pkg.ref(b.readInt32LE(p))?.type!=='PXVotingBehaviourSet') continue;
    const targets = Array.from({length:5},(_,i)=>pkg.ref(b.readInt32LE(p+4*i)));
    if (targets.every(t=>t?.type==='PXVotingBehaviourSet')) {
      rows.push([p,'vote-settings',{profiles:targets.map(t=>t.name)}]);
      break;
    }
  }
  // Match both complete maps by their serialized enum keys. The named
  // PromisedAye and PromisedNay rows anchor our interpretation of codes.
  for (const prefix of [matrix,'EPXCommunityPolicyAttitude::']) {
    const n = pkg.names.filter(s=>s.startsWith(prefix)).length;
    if (!n) continue;
    const head = Buffer.alloc(8);
    head.writeUInt32LE(n,4);
    for (let p=at;(p=b.indexOf(head,p))>=0;p++) {
      if (p+12>b.length || !pkg.names[b.readInt32LE(p+8)]?.startsWith(prefix)) continue;
      r.p = p;
      const entries = map(()=>{
        const start = r.p, key = enumKey(prefix);
        if (prefix!==matrix) return [start,'vote-attitude',{attitude:key,textKey:text(r)}];
        const order = header(r);
        check(order.map(x=>x.index).join()==='0,1,2' && !order[1].zero,'vote scenario');
        const code = order[0].zero ? 0 : r.byte();
        const textKey = text(r), flag = order[2].zero ? 0 : r.byte();
        return [start,'vote-matrix',{scenario:key,code,textKey,flag}];
      });
      const keys = entries.map(([, ,v])=>v.scenario ?? v.attitude);
      check(new Set(keys).size===n,'duplicate voting key');
      if (prefix===matrix && entries.some(([, ,v])=>v.scenario==='PromisedAye' && v.code===1) &&
          entries.some(([, ,v])=>v.scenario==='PromisedNay' && v.code===2)) {
        for (const [, ,v] of entries) if (v.scenario!=='NONE')
          v.inferredAttitude = ['Hesitant','For','Against'][v.code];
      }
      rows.push(...entries);
      break;
    }
  }
  return rows;
}

export function council(pkg,obj,b) {
  if (!layouts.has(obj.type)) return [];
  try { return decode(pkg,obj,b); } catch { return []; } // Unknown native layouts stay unclassified.
}
