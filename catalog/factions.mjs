/** Typed associations from the installed factions and scenario packs. A roster
 * or a tree edge alone does not imply availability in the current city. */
import { Reader, check } from './archive.mjs';
import { header, actionList } from './properties.mjs';

const types = new Set(['PXFactionType','PXFactionConfig','PXCommunitiesConfig','PXCommunityAction',
  'PXCommunityStatusType','PXCommunityStatusInjectionSetup','PXCommunityActionDataInjectionSetup',
  'PXCommunityInjectionSetup','PXUtopiaToolConfig','PXUtopiaToolInjectionSetup','PXUtopiaToolRequirement',
  'PXOngoingActionForCommunityRequirement','PXFervourNegotiationRequirement','PXParliamentConfig']);

function decode(pkg,obj,b) {
  const r = new Reader(b,4), fields = header(r), at = r.p, type = obj.type;
  const slots = fields.filter(f=>!f.zero).map(f=>f.index), has = i=>slots.includes(i);
  const zeros = fields.filter(f=>f.zero).map(f=>f.index);
  const single = (input=r) => {
    const h = header(input);
    check(h.length===1 && h[0].index===0,'single field');
    return !h[0].zero;
  };
  const name = ()=>pkg.name(r.i32(),r.i32());
  const tag = ()=>single() ? name() : null;
  const soft = ()=>{ name(); const id = name(); r.string(); return id; };
  function text(input=r) {
    input.take(4);
    const mode = input.byte();
    if (mode===255) { if (input.i32()) input.string(); return null; }
    check(!mode && !input.string(),'faction text');
    const key = input.string();
    input.string();
    return key;
  }
  const ref = cls=>{
    const idx = r.i32(), other = pkg.ref(idx);
    check(idx<0 && other?.type===cls,'faction reference');
    return other.name;
  };
  const child = pattern=>{
    const idx = r.i32(), o = pkg.ref(idx);
    check(idx>0 && o && pkg.ref(o.outer)===obj && pattern.test(o.type),'faction child');
    return idx;
  };
  const list = (read,map=false)=>{
    if (map) check(!r.i32(),'map removals');
    const n = r.u32();
    check(n<=(b.length-r.p)/2,'faction list');
    return Array.from({length:n},read);
  };
  const refs = cls=>list(()=>ref(cls));
  const requirements = ()=>list(()=>child(/Requirement$/));
  const time = (input=r)=>{
    check(single(input),'time');
    const ticks = input.i32();
    return {ticks,weeks:ticks/1680};
  };
  const query = ()=>{
    check(header(r).map(f=>f.zero ? -1 : f.index).join()==='1,2,4','query');
    list(tag);
    r.take(r.u32());
    return r.string().trim();
  };
  const end = ()=>{
    if (!obj.outer) { check(r.u32()===128,'asset suffix'); r.take(128); }
    check(r.p===b.length-4 && !r.i32(),'faction end');
  };
  const row = (kind,v)=>{ end(); return [[at,kind,v]]; };
  const community = ()=>ref('PXCommunityType');
  if (type==='PXFactionType') {
    const value = {nameKey:text(),key:r.string()};
    if (has(2)) value.code = r.i32();
    if (has(3)) value.dialog = ref('PXFactionDialog');
    ref('BP_FactionPanelParallax_TexturesData_C');
    if (has(5)) value.housingArt = soft();
    return row('faction-layout',value);
  }
  if (type==='PXFactionConfig' && has(0)) {
    const factions = refs('PXFactionType'), statistics = {};
    for (const i of [1,2]) if (has(i))
      statistics[i] = list(()=>({target:ref('PXStatistic'),amount:r.i32()}),true);
    return [[at,'faction-roster',{factions,statistics}]];
  }
  if (type==='PXCommunitiesConfig') {
    ref('PaperSprite'); ref('PaperSprite'); soft();
    if (has(4)) ref('PaperSprite');
    r.i32();
    const groups = [refs('PXCommunityType'),refs('PXCommunityType')];
    const communities = refs('PXCommunityType'), actions = refs('PXCommunityAction');
    const interval = time(), expression = query(), imprints = refs('PXImprint');
    ref('DataTable');
    r.take(8);
    const imprint = ref('PXImprint');
    const relations = list(()=>({community:community(),imprint:ref('PXImprint')}),true);
    return [[at,'community-roster',{groups,communities,actions,interval,expression,imprints,imprint,relations}]];
  }
  if (type==='PXCommunityAction') {
    const value = {action:soft(),zeros};
    if (has(1)) ref('PaperSprite');
    if (has(2)) value.code = r.byte();
    value.group = tag();
    if (has(7)) value.textKey = text();
    if (has(8)) value.axis = tag();
    if (has(9)) value.slot9 = r.i32();
    if (has(10)) value.cooldown = time();
    return row('community-action-settings',value);
  }
  if (type==='PXCommunityStatusType') {
    const status = ref('PXStatusType');
    return row('community-status',{status,requirements:has(1) ? requirements() : []});
  }
  if (type==='PXCommunityStatusInjectionSetup' && has(1)) {
    const rows = list(()=>{
      const pos = r.p, id = community();
      check(r.take(2).readUInt16LE()===0x500,'community status pair');
      const statuses = refs('PXCommunityStatusType');
      check(!r.i32(),'unknown status field');
      return [pos,'community-status-injection',{community:id,statuses}];
    },true);
    if (has(2)) r.string();
    end();
    return rows;
  }
  if (type==='PXCommunityActionDataInjectionSetup' && has(0))
    return row('community-action-injection',{actions:refs('PXCommunityAction')});
  if (type==='PXCommunityInjectionSetup') {
    const value = {};
    if (has(0)) value.communities = refs('PXCommunityType');
    if (has(1)) value.imprints = refs('PXImprint');
    if (has(2)) r.string();
    return row('community-injection',value);
  }
  if (type==='PXUtopiaToolConfig' && slots.join()==='0,2,4')
    return row('utopia-thresholds',{slot0:r.i32(),thresholds:list(()=>r.i32())});
  if (type==='PXUtopiaToolInjectionSetup') {
    const id = community(), treeKey = text();
    const rows = list(()=>{
      const pos = r.p, key = tag();
      check(key?.startsWith('UtopiaTool.') && r.take(2).readUInt16LE()===0x1500,'utopia node');
      const value = {community:id,treeKey,tag:key,links:list(tag,true),nameKey:text(),typeKey:text(),
        scopeKey:text(),descriptionKey:text(),effectKey:text()};
      soft(); soft(); soft();
      value.actions = actionList(pkg,obj,r);
      return [pos,'utopia-node',value];
    },true);
    if (has(3)) r.string();
    end();
    return rows;
  }
  if (type.endsWith('Requirement')) {
    if (!fields.length) return [];
    const value = {zeros};
    if (type==='PXUtopiaToolRequirement') {
      value.tag = tag();
      if (has(1)) value.flag = r.byte();
      if (has(2)) value.textKey = text();
    } else {
      if (has(0)) value.flag = r.byte();
      if (has(2)) value.actions = list(()=>ref('PXOngoingActionType'),true);
      if (has(3)) value.slot3 = r.byte();
    }
    return row('faction-requirement',value);
  }
  if (type!=='PXParliamentConfig') return [];
  // Locate the block by its building import and verify the complete sequence
  // through the five vote profiles and both animation references.
  const start = pkg.imports.findIndex(o=>o.type==='PXBuildingType');
  if (start<0) return [];
  const id = Buffer.alloc(4);
  id.writeInt32LE(-1-start);
  const pos = b.indexOf(id,at);
  if (pos<0) return [];
  r.p = pos;
  const building = ref('PXBuildingType'), parameters = {};
  for (const i of [9,10,11,12,13]) if (has(i)) {
    const n = r.take(4).readFloatLE();
    check(Number.isFinite(n),'vote parameter');
    parameters[i] = n;
  }
  const source = ()=>{
    const idx = child(/^PXCustomModifierSource$/), reader = new Reader(pkg.body(pkg.ref(idx)),4);
    check(reader.take(2).readUInt16LE()===0x300,'source');
    const sourceKey = text(reader), modifiers = list(()=>child(/^PXTimedModifier$/));
    const durations = modifiers.map(idx=>{
      const timed = new Reader(pkg.body(pkg.ref(idx)),4);
      const first = header(timed)[0];
      check(first?.index===0 && !first.zero,'modifier time');
      return {idx,...time(timed)};
    });
    return {source:idx,sourceKey,modifiers,durations};
  };
  const value = {building,parameters,...source(),requirements:{}};
  for (const i of [16,17,18]) if (has(i)) value.requirements[i] = requirements();
  value.expression = query();
  value.requirements[21] = requirements();
  for (let i=0;i<5;i++) ref('PXVotingBehaviourSet');
  value.recount = {requirements:requirements(),...source()};
  value.requirementTextKeys = {};
  for (const idx of Object.values(value.requirements).flat()) {
    const req = pkg.ref(idx);
    if (req.type!=='PXCompositeRequirement') continue;
    const reader = new Reader(pkg.body(req),4);
    if (header(reader).map(f=>f.zero ? -1 : f.index).join()!=='0,1,3') continue;
    reader.byte();
    reader.take(4*reader.u32());
    value.requirementTextKeys[idx] = text(reader);
  }
  r.take(16);
  ref('PXAnimationSet'); ref('PXAnimationSet');
  return [[pos,'vote-pressure',value]];
}

export function factions(pkg,obj,b) {
  if (!types.has(obj.type)) return [];
  try { return decode(pkg,obj,b); } catch { return []; } // Leave unknown layouts unclassified.
}
