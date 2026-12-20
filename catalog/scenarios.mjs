/** Serialized scenario links and option sets. Matching a tag or finding a pack
 * is not proof of a runtime selection, entitlement, override order or effect. */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';
import { gamePath } from './package.mjs';

const kinds = {
  PXScenario:'scenario-config', PXScenarioStartupConfig:'scenario-start',
  PXScriptPack:'scenario-script-pack', PXScriptPacksConfig:'scenario-script-config',
  PXDataInjectionScriptPacksSetup:'injection-script-packs',
  PXPlaythroughGoalType:'scenario-goal', PXPlaythroughGoalConfig:'scenario-goal-config',
  PXPlaythroughGoalInjectionSetup:'injection-goals',
  PXDefaultScenarioRuntimeSettings:'scenario-defaults', PXCityType:'city-rules',
  PXCityStartupRulesConfig:'startup-rules', PXCityInitialSetup:'city-initial',
  PXDifficultyLevelConfig:'difficulty-config', ElbDlcItem:'dlc-injection',
  PXDataInjectionConfig:'injection-config', PXDataInjectionPack:'injection-pack',
  PXMapDataInjectionSetup:'map-injection', PXCityTypeDataInjectionSetup:'city-injection',
  PXDifficultyLevelDataInjectionSetup:'difficulty-injection',
  PXDifficultyLevelScriptPackItem:'difficulty-script',
  PXOngoingActionValues:'ongoing-values', PXOngoingActionLimitRule_SizeBased:'ongoing-size'
};

const slots = r => header(r).filter(f=>!f.zero).map(f=>f.index);

// A top-level soft path stores two unnumbered FNames and an empty subpath.
// The name must match the package leaf. Keep both the path and byte offset.
function soft(pkg,b,at,end) {
  if (at+20>end || b.readInt32LE(at+4) || b.readInt32LE(at+12) || b.readInt32LE(at+16)) return;
  const path = gamePath(pkg.names[b.readInt32LE(at)]), name = pkg.names[b.readInt32LE(at+8)];
  if (name && path?.endsWith('/'+name+'.uasset')) return {at,name,path};
}

function read(pkg,obj,r,fields,end) {
  const {type} = obj, b = r.b, layout = fields.join();
  const expect = ok => check(ok,'scenario layout');
  function list(fn) {
    const n = r.u32();
    expect(n*4<=end-r.p);
    return Array.from({length:n},()=>fn());
  }
  function map(fn) {
    expect(!r.i32());
    return list(fn);
  }
  function ref(pattern,local=false) {
    const at = r.p, idx = r.i32(), o = pkg.ref(idx);
    expect(o && (typeof pattern==='string' ? o.type===pattern : pattern.test(o.type)));
    const {name,type} = o;
    if (local) {
      expect(idx>0 && pkg.ref(o.outer)===obj);
      return {at,idx,type,name};
    }
    const path = gamePath(pkg.ref(o.outer)?.name);
    expect(idx<0 && path);
    return {at,name,type,path};
  }
  const name = () => pkg.name(r.i32(),r.i32());
  function tag() {
    const key = name();
    expect(key.startsWith('Scenario.'));
    return key;
  }
  // Only offsets with matching serialized references are clues. The native
  // text and nested nation structures between them have no field names.
  function paths() {
    const links = [];
    for (let i=r.p; i+20<=end; i++) {
      const link = soft(pkg,b,i,end);
      // Level package names can denote .umap files, not .uasset files.
      if (link?.name.startsWith('DA_')) links.push(link);
    }
    return links;
  }
  function single(target) {
    const hits = [];
    for (let i=r.p; i+4<=end; i++) {
      const idx = b.readInt32LE(i);
      if (idx<0 && pkg.ref(idx)?.type===target) hits.push(i);
    }
    if (!hits.length) return;
    expect(hits.length===1);
    r.p = hits[0];
    return ref(target);
  }
  const dummy = pkg.path.includes('/DummyAssets/') || pkg.path.includes('_DO_NOT_USE') || undefined;
  // Soft class paths refer to generated classes. Keep the serialized name
  // (including _C) and the package path separately, even for absent targets.
  function softClass() {
    const at = r.p, target = name(), id = name(), path = gamePath(target);
    expect(path && id===target.split('/').at(-1)+'_C' && !r.i32());
    return {at,name:id,path};
  }
  const pack = () => ref('PXScriptPack');
  const goal = () => ref('PXPlaythroughGoalType');
  if (type==='PXDifficultyLevelScriptPackItem') {
    const link = soft(pkg,b,r.p,end);
    expect(layout==='0,1' && link);
    r.take(20);
    return {pack:link,key:name()};
  }
  if (type==='PXOngoingActionLimitRule_SizeBased') {
    expect(layout==='0');
    return {entries:map(()=>({size:r.i32(),limit:r.i32()}))};
  }
  if (type==='PXOngoingActionValues') {
    // Preserve repeated times. Requirements on different entries with the
    // same ticks are separate, and map order need not be dispatch order.
    const value = {};
    expect(fields.at(-1)===10);
    for (const slot of fields) {
      if (slot===0) value.trait = ref('PXTraitType');
      else if (slot===1) value.modifiers = list(()=>ref('PXModifier',true));
      else if (slot===2 || slot===5 || slot===8) value['slot'+slot] = r.i32();
      else if (slot===4 || slot===7) value['slot'+slot] = ref('PXOngoingActionLimitRule_SizeBased',true);
      else if (slot===6) value.branches = map(()=>{
        const at = r.p;
        expect(slots(r).join()==='0');
        const ticks = r.i32();
        expect(slots(r).join()==='0');
        return {at,ticks,weeks:ticks/1680,requirements:list(()=>ref(/Requirement$/,true))};
      });
      else expect(slot===10);
    }
    return value;
  }
  if (type==='PXScriptPack') {
    expect(/^(0,)?(1,)?(2,)?(3,)?5$/.test(layout));
    return {slots:fields,packs:fields.includes(0)?list(pack):undefined,
      scripts:fields.includes(1)?list(softClass):undefined,
      slot2:fields.includes(2)?list(softClass):undefined,
      stories:fields.includes(3)?list(()=>ref('BlueprintGeneratedClass')):undefined};
  }
  if (type==='PXScriptPacksConfig') {
    expect(/^0,(1,)?3$/.test(layout));
    return {packs:map(pack),byUnlock:fields.includes(1)
      ?map(()=>({unlock:ref('PXUnlockType'),pack:pack()})):undefined};
  }
  if (type==='PXPlaythroughGoalConfig') {
    expect(/^(0,)?(1,)?3$/.test(layout));
    return {slots:fields,slot0:fields.includes(0)?list(goal):undefined,slot1:fields.includes(1)?list(goal):undefined};
  }
  if (type==='PXDataInjectionScriptPacksSetup' || type==='PXPlaythroughGoalInjectionSetup') {
    const scripts = type==='PXDataInjectionScriptPacksSetup';
    expect(scripts ? /^0(,1)?$/.test(layout) : /^1(,2)?$/.test(layout));
    const links = scripts ? {packs:list(pack)} : {goals:list(goal)};
    if (fields.length===2) r.string();
    return links;
  }
  if (type==='PXPlaythroughGoalType') {
    // A challenge may link a quest, a set of packs, or both. The other
    // linked goals and starting options are not necessarily prerequisites.
    const value = {dummy};
    expect(fields.at(-1)===21);
    for (const slot of fields) {
      if (slot<=4) {
        r.take(4);
        expect(!r.byte());
        r.string(); r.string(); r.string();
      } else if (slot<=7) ref('PaperSprite');
      else if (slot===8) value.quest = softClass();
      else if (slot===9) value.packs = map(()=>{
        const link = soft(pkg,b,r.p,end);
        expect(link);
        r.take(20);
        return link;
      });
      else if (slot===10) value.slot10 = r.byte();
      else if (slot===11 || slot===17) r.string();
      else if (slot===12 || slot===18 || slot===19) r.take(20);
      else if (slot===13) value.communities = list(()=>ref('PXCommunityType'));
      else if (slot===14) value.starts = list(()=>ref('PXScenarioStartupConfig'));
      else if (slot===15) value.goals = list(goal);
      else if (slot===16) value.district = ref('PXDistrictType');
      else expect(slot===21);
    }
    return value;
  }
  if (type==='PXScenario') {
    const tags = [];
    if (fields.includes(0)) {
      expect(slots(r).join()==='0');
      tags.push(tag());
    }
    // The config block has one reference per present slot. A soft path
    // occupies slot 37. Walk back from the validated asset trailer.
    const block = fields.filter(i=>i>=16 && i<=48);
    const start = end - 4*block.length - (block.includes(37)?16:0) -
      (fields.includes(49)?8:0) - (fields.includes(50)?4:0);
    expect(start>=r.p);
    const links = paths().filter(link=>link.at<start);
    r.p = start;
    const configs = block.map(slot=>{
      if (slot!==37) return {slot,...ref(/^PX.*Config$/)};
      const link = soft(pkg,b,r.p,end);
      expect(link);
      r.take(20);
      return {slot,...link};
    });
    const scripts = fields.includes(49) ? list(()=>ref('PXScriptPack')) : undefined;
    const slot50 = fields.includes(50) ? r.i32() : undefined;
    return {tags,configs,links,scripts,slot50};
  }
  if (type==='PXScenarioStartupConfig' || type==='PXDefaultScenarioRuntimeSettings') {
    const links = paths();
    const startup = type==='PXDefaultScenarioRuntimeSettings' ? single('PXScenarioStartupConfig') : undefined;
    return {referencesOnly:true,dummy,debug:pkg.path.includes('/AutomatedTests/')||undefined,links,startup};
  }
  if (type==='PXCityType') {
    const rules = single('PXCityStartupRulesConfig');
    return rules && {referencesOnly:true,rules};
  }
  if (type==='PXCityInitialSetup') {
    expect(/^0(,1)?(,3)?$/.test(layout));
    const values = keyType=>map(()=>({key:ref(keyType),rawI32:r.i32()}));
    return {dummy,owner:obj.outer,district:ref('PXDistrictType'),
      resources:fields.includes(1)?values('PXResource'):undefined,
      statistics:fields.includes(3)?values('PXStatistic'):undefined};
  }
  if (type==='PXCityStartupRulesConfig') {
    expect(/^0,1,2,3(,7)?,9$/.test(layout));
    return {statistics:list(()=>ref('PXStatistic')),needs:list(()=>ref('PXNeed')),
      districts:list(()=>ref('PXDistrictType')),expanders:list(()=>ref('PXAreaExpanderType')),
      slot7:fields.includes(7)?r.byte():undefined};
  }
  if (type==='PXDifficultyLevelConfig') {
    expect(/^(0,)?1,2,4,6$/.test(layout));
    const slot0 = fields.includes(0)?ref('PXDifficultyLevelsPreset'):undefined;
    const keyed = (prefix,target)=>map(()=>{
      const key = name();
      expect(key.startsWith(prefix+'::'));
      return {key,value:ref(target)};
    });
    const presets = keyed('EPXDifficultyLevel','PXDifficultyLevelsPreset');
    const categories = keyed('EPXDifficultyLevelCategoryType','PXDifficultyLevelCategory');
    expect(slots(r).join()==='1,2,4');
    return {slot0,presets,categories,slot4:{1:ref('PXDifficultyLevelType'),2:ref('PXDifficultyLevelType'),
      4:map(()=>({action:ref('PXOngoingActionType'),values:ref('PXOngoingActionValues')}))}};
  }
  if (type==='ElbDlcItem' && fields.includes(5)) {
    const links = paths();
    expect(links.length);
    r.p = links[0].at-6;
    expect(slots(r).join()==='0,1');
    function config() {
      const link = soft(pkg,b,r.p,end);
      expect(link);
      r.take(20);
      return link;
    }
    return {groups:[list(config),list(config)]};
  }
  if (type==='PXDataInjectionConfig') {
    expect(/^0(,1)?,3$/.test(layout));
    return {tags:list(tag),packs:fields.includes(1)?map(()=>ref('PXDataInjectionPack')):undefined};
  }
  if (type==='PXDataInjectionPack') {
    expect(/^(0,)?(1,)?3$/.test(layout));
    return {packs:fields.includes(0)?map(()=>ref('PXDataInjectionPack')):undefined,
      setups:fields.includes(1)?list(()=>ref(/(Setup|InjectionConfig)$/,true)):undefined,
      slots:fields};
  }
  if (type==='PXMapDataInjectionSetup') {
    expect(layout==='0,1');
    return {starts:list(()=>ref('PXScenarioStartupConfig')),passes:map(()=>{
      const pass = ref(/_C$/);
      expect(slots(r).join()==='0');
      return {pass,tiles:list(()=>ref(/^PXFrostland(Grid|Tile)Type$/))};
    })};
  }
  if (type==='PXCityTypeDataInjectionSetup' || type==='PXDifficultyLevelDataInjectionSetup') {
    expect(layout==='0');
    const city = type==='PXCityTypeDataInjectionSetup';
    return {entries:map(()=>{
      const key = ref(city?'PXCityType':'PXDifficultyLevel');
      expect(slots(r).join()==='0,1');
      if (city) return {key,statistics:map(()=>ref('PXStatistic')),absenceGroups:map(()=>ref('PXAbsenceGroup'))};
      return {key,groups:[0,1].map(()=>list(()=>ref(/^PXDifficultyLevel.*Item$/,true)))};
    })};
  }
}

export function* scenarios(pkg,obj,b) {
  const kind = kinds[obj.type];
  if (!kind) return;
  try {
    const r = new Reader(b,4), fields = slots(r), at = r.p;
    const end = b.length-(obj.outer?4:136);
    if (at>end || b.readInt32LE(b.length-4) || !obj.outer && b.readInt32LE(end)!==128) return;
    const value = read(pkg,obj,r,fields,end);
    if (value && (value.referencesOnly || r.p===end)) yield [at,kind,value];
  } catch { /* Other layouts retain their generic object and path records. */ }
}
