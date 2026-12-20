/** Cooked frostland layouts. All indices below are local to one package.
 * Keep alternatives separate, especially requirements and expedition outcomes. */
import { Reader, check } from './archive.mjs';
import { header, actionList } from './properties.mjs';
import { gamePath, packageData } from './package.mjs';

function array(r, read) {
  const count = r.u32();
  check(count <= r.b.length - r.p, 'array length');
  return Array.from({length:count},read);
}

function skipText(r) {
  r.take(4);
  const history = r.byte();
  if (history === 255) { r.string(); return; }
  check(!history, 'unexpected text history');
  r.string(); r.string(); r.string();
}

function readLayout(pkg, obj, r, resourceMap) {
  const {type} = obj, b = r.b;
  const slots = header(r).filter(x=>!x.zero).map(x=>x.index);
  const has = i=>slots.includes(i);
  const at = r.p;
  const result = value=>[at,'frostland',value];
  const names = ()=>array(r,()=>pkg.name(r.i32(),r.i32()));
  const soft = ()=>{
    const path = pkg.name(r.i32(),r.i32()), name = pkg.name(r.i32(),r.i32());
    check(path.endsWith('/'+name) && !r.string(), 'frostland asset path');
    return {name,path:gamePath(path)};
  };
  const reference = expected=>{
    const ref = pkg.ref(r.i32());
    check(ref?.type === expected, expected);
    return ref.name;
  };
  const requirements = ()=>array(r,()=>{
    const idx = r.i32(), req = pkg.ref(idx);
    check(idx>0 && req?.type.endsWith('Requirement') && pkg.ref(req.outer)===obj, 'requirement owner');
    return idx;
  });
  const resources = ()=>{
    const map = resourceMap(pkg,b,r.p);
    check(map,'resource table');
    r.p = map.end;
    return map.values;
  };
  const duration = ()=>{
    check(r.take(2).readUInt16LE()===0x300, 'game time');
    const ticks = r.i32();
    return {ticks,weeks:ticks/1680};
  };
  const number = ()=>{
    const f = r.take(4).readFloatLE();
    check(Number.isFinite(f), 'invalid float');
    return f;
  };
  const end = ()=>check(r.p===b.length-136 && r.u32()===128, 'unexpected data asset tail');

  if (type==='PXTerritoryDifficulty') {
    check(/^0,1,2,(3,)?(4,)?(5,)?(6,|7,)?8,9,(10,)?12$/.test(slots.join()), 'difficulty layout');
    skipText(r);
    r.take(4); // sprite
    skipText(r);
    if (has(3)) skipText(r);
    const effects = {};
    for (const slot of [4,5]) if (has(slot)) effects[slot] = array(r,()=>{
      const idx = r.i32();
      check(pkg.ref(idx)?.type.endsWith('ModifierEffect'), 'modifier effect');
      return idx;
    });
    const cost = has(6) ? {resources:resources()} : has(7) ? {slot7:r.i32()} : {};
    const time = duration(), tags = names();
    const branches = !has(10) ? [] : array(r,()=>{
      const at = r.p;
      check(r.take(2).readUInt16LE()===0x900, 'branch header');
      skipText(r);
      r.take(4);
      return {at,requirements:requirements(),actions:actionList(pkg,obj,r)};
    });
    end();
    return result({...cost,...time,tags,effects,branches});
  }
  if (type==='PXTerritoryType') {
    if (has(0)) skipText(r);
    if (has(1)) array(r,()=>skipText(r));
    if (has(2)) skipText(r);
    check(has(3) && has(5), 'territory names');
    const alternatives = array(r,()=>skipText(r)).length;
    const difficultySlot = has(4) ? r.i32() : null;
    r.take(20); // soft illustration path
    if (has(6)) skipText(r);
    check(!has(7) && !has(8), 'territory flags');
    const tags = has(9) ? names() : [];
    check(r.take(2).readUInt16LE()===0x300, 'territory suffix');
    const priority = reference('PXPriorityCategory');
    end();
    return result({alternatives,difficultySlot,tags,priority});
  }
  if (type==='PXTerritoryConfig') {
    check(slots[0]===0 && slots[1]===1, 'territory list');
    reference('PXDeactivationReasonType');
    return result({difficulties:array(r,()=>reference('PXTerritoryDifficulty'))});
  }
  if (type==='PXTerritoryExplorationType') {
    check(slots.join()==='0,1,3', 'exploration groups');
    const groups = [requirements(),requirements()];
    end();
    return result({groups});
  }
  if (type==='PXTrailConfig') {
    check(slots.slice(0,5).join()==='0,1,3,4,5', 'connection types');
    r.take(8);
    const trail = ()=>reference('PXTrailType');
    return result({trails:array(r,trail),internal:trail(),construction:trail()});
  }
  if (type==='PXTrailType') {
    if (!has(17)) return; // internal and construction placeholders
    check(/^0,(1,)?2,3,4,5,8,(9,)?10,11,12,13,14,(15,)?17,20,22,/.test(slots.join()), 'trail layout');
    skipText(r);
    if (has(1)) skipText(r);
    skipText(r);
    const tier = r.i32();
    r.take(24);
    const capacity = r.i32(), ratio = has(9) ? number() : undefined;
    const gates = requirements();
    r.take(16);
    if (has(15)) r.byte();
    const teams = resources(), time = duration(), price = resources();
    check(capacity>0 && r.p<=b.length-136, 'trail budget');
    return result({tier,capacity,ratio,requirements:gates,teams,...time,resources:price});
  }
  if (type==='PXTrailCapacityModifierEffect') {
    check(slots.join()==='0,1,2,3' && b.length===at+20, 'trail effect');
    const owner = pkg.ref(obj.outer)?.outer;
    const efficiency = pkg.exports.flatMap(req=>{
      if (!owner || req.outer!==owner || req.type!=='PXDistrictEfficiencyRequirement') return [];
      const input = new Reader(pkg.body(req),4);
      if (input.take(2).readUInt16LE()!==0x300) return [];
      const level = pkg.ref(input.i32());
      return level?.type==='PXEfficiencyLevel' ? [level.name] : [];
    });
    return result({trail:reference('PXTrailType'),capacity:r.i32(),ratio:number(),
      attribute:reference('PXAttributeType'),efficiency});
  }
  if (type==='PXDilemmaTypesPool') {
    check(slots.join()==='0,2','dilemma pool');
    // Keep the order and duplicates. Membership alone says nothing about odds.
    const dilemmas = array(r,soft);
    end();
    return result({count:dilemmas.length,dilemmas});
  }
  if (type==='PXClusterDilemmaType') {
    check(slots.join()==='0,1,4','dilemma cluster');
    const primary = reference('PXDilemmaType'), linked = array(r,()=>reference('PXDilemmaType'));
    end();
    return [at,'frostland-reference',{primary,linked}];
  }
  if (type==='PXColonyPathDilemmaType' || type==='PXSpawnCitySpawnerAction') {
    const action = type==='PXSpawnCitySpawnerAction';
    check(action ? slots.join()==='0,1,2' : /^1,2,3,4,(6,)?8$/.test(slots.join()),'colony site');
    const areas = [reference('PXCityAreaType')];
    if (!action) areas.push(reference('PXCityAreaType'));
    const city = reference('PXCityType'), target = pkg.ref(r.i32());
    check(target?.type==='PXSiteType','colony site type');
    const site = target.name, sitePath = gamePath(pkg.ref(target.outer)?.name);
    const linked = has(6) ? array(r,()=>reference('PXDilemmaType')) : undefined;
    if (action) check(r.p===b.length-4 && !r.u32(),'city spawner tail');
    else end();
    return [at,'frostland-reference',{areas,city,site,sitePath,linked}];
  }
  if (type==='PXFrostlandScenario' && has(0)) {
    check(slots.join()==='0,1,3','static frostland');
    const tile = ()=>reference('PXFrostlandTileType');
    const placements = array(r,()=>{
      const fields = header(r);
      check(fields.map(f=>f.index).join()==='0,1' && !fields[1].zero,'tile entry');
      const cell = fields[0].zero ? [0,0] : [r.i32(),r.i32()];
      return {cell,tile:tile()};
    });
    const tiles = array(r,tile);
    end();
    return result({placements,tiles});
  }
  if (type==='PXFrostlandTileType' || type==='PXFrostlandGridType') {
    // A composite grid embeds the same tile layout two slots later. Its
    // additional records need not cover every cell in the bounding rectangle.
    const grid = type==='PXFrostlandGridType', value = {};
    if (grid) {
      check(slots[0]===0 && slots[1]===1,'grid size');
      value.width = r.u32();
      value.height = r.u32();
      value.entries = array(r,()=>{
        const fields = header(r).filter(f=>!f.zero).map(f=>f.index);
        check(/^0,1(,2)?$/.test(fields.join()) && r.byte()===1,'grid entry');
        const tags = names(), tile = fields.includes(2) ? reference('PXFrostlandTileType') : undefined;
        return {tags,tile};
      });
    }
    const layout = grid ? slots.slice(2).map(i=>i-2) : slots;
    check(/^(0,)?(1,)?(2,)?(3,)?(5,)?(10,)?(11,)?13$/.test(layout.join()),'tile layout');
    for (const i of [0,1]) if (layout.includes(i)) skipText(r);
    if (layout.includes(2)) value.tags = names();
    const levels = {};
    for (const i of [3,5]) if (layout.includes(i)) {
      const {path} = soft();
      levels[grid ? i+2 : i] = path.replace(/\.uasset$/,'.umap');
    }
    if (layout.includes(10)) r.byte();
    if (layout.includes(11)) number();
    end();
    return [at,grid?'frostland':'frostland-reference',{...value,levels}];
  }
  if (type==='PXFrostlandGridSetup') {
    check(slots.join()==='0,1,3', 'grid layout');
    const width = r.u32(), height = r.u32();
    const tiles = array(r,()=>{
      check(r.take(2).readUInt16LE()===0x300, 'tile container');
      return names();
    });
    check(tiles.length===width*height, 'grid size');
    end();
    return result({width,height,tiles});
  }
  if (type==='PXFrostlandRandomizationConfig') {
    const grids = has(0) ? array(r,()=>soft().name) : [];
    const scenario = reference('PXFrostlandScenario'), level = soft().name;
    const generators = has(4) ? array(r,()=>pkg.ref(r.i32()).name) : [];
    if (has(5)) check(!r.u32(), 'pass map removals');
    const byDifficulty = !has(5) ? undefined : array(r,()=>{
      const difficulty = reference('PXDifficultyLevelType');
      check(r.take(2).readUInt16LE()===0x300, 'pass list');
      return {difficulty,passes:array(r,()=>reference('PXSiteRandomizationPass'))};
    });
    if (has(6)) r.take(8);
    r.take(16);
    end();
    return result({grids,scenario,level,generators,byDifficulty});
  }
  if (type==='PXSiteRandomizationPass') {
    function query(input) {
      const members = header(input).filter(x=>!x.zero).map(x=>x.index);
      check(['1,2,3,4','1,2,4'].includes(members.join()), 'tag query');
      array(input,()=>{check(input.take(2).readUInt16LE()===0x300,'tag'); input.take(8);});
      input.take(input.u32());
      if (members.includes(3)) input.string();
      return input.string();
    }
    const expression = query(r);
    const steps = !has(1) ? [] : array(r,()=>{
      const idx = r.i32(), step = pkg.ref(idx);
      check(step?.type.endsWith('RandomizationStep') && pkg.ref(step.outer)===obj, 'site step');
      const input = new Reader(pkg.body(step),4);
      const fields = header(input).filter(x=>!x.zero).map(x=>x.index);
      const target = pkg.ref(input.i32());
      check(fields[0]===0 && target?.name.startsWith('DA_'), 'site reference');
      const item = {idx,type:step.type,target:target.name,targetType:target.type,
        targetPath:gamePath(pkg.ref(target.outer)?.name)};
      const path = /^PX(ColonyPath|ClusterDilemma)/.test(step.type);
      if (!path && fields.includes(1)) item.slot1 = input.i32();
      if (fields.includes(2)) item.expression = query(input);
      if (fields.includes(path ? 1 : 3)) item.label = pkg.name(input.i32(),input.i32());
      check(input.p===input.b.length-4, 'site step tail');
      return item;
    });
    const gates = has(2) ? requirements() : [];
    end();
    return result({expression,steps,requirements:gates});
  }
  // Traffic assets share a word with shipment mechanics. The stored values
  // have no declared unit here and cannot establish cargo limits or ETAs.
  if (type==='PXTransportGroup' && slots.join()==='0,2') {
    const slot0 = r.i32();
    end();
    return result({slot0});
  }
  if (type==='PXTransportConfig') {
    check(slots.join()==='2,3,4,5,7' && b.length===at+200, 'transport settings');
    return result({slot2:number()});
  }
}

export function* frostland(pkg,obj,b,resourceMap) {
  if (!/^PX(Territory(Difficulty|Type|Config|ExplorationType)|Trail(Type|Config|CapacityModifierEffect)|Frostland(GridSetup|GridType|TileType|Scenario|RandomizationConfig)|SiteRandomizationPass|DilemmaTypesPool|(ColonyPath|Cluster)DilemmaType|SpawnCitySpawnerAction|Transport(Config|Group))$/.test(obj.type)) return;
  try {
    const row = readLayout(pkg,obj,new Reader(b,4),resourceMap);
    if (row) yield row;
  } catch { /* Unknown layouts still have the ordinary index and references. */ }
}

// Map exports are read by mapRules, outside the general asset scan. Follow
// the component's own context, including the intervening condition, if any.
export function frostlandPlacement(pkg,obj) {
  const actor = pkg.ref(obj.outer);
  const territory = obj.type==='PXTerritoryComponent';
  if (actor?.type!==(territory?'BP_Territory_C':'BP_FrostlandSpawner_C')) return;
  const r = new Reader(pkg.body(obj),4);
  const layout = input=>header(input).filter(f=>!f.zero).map(f=>f.index).join();
  const fields = layout(r), at = r.p;
  const value = {actor:actor.name,actorIdx:obj.outer};
  if (territory) {
    check(/^4,(5,)?(14,)?27,35$/.test(fields),'territory component');
    const target = pkg.ref(r.i32());
    check(target?.type==='PXTerritoryType','territory type');
    value.territory = target.name;
  } else {
    check(fields==='0,9,17','frostland spawner');
    function child(input,owner) {
      const idx = input.i32(), item = pkg.ref(idx);
      check(idx>0 && pkg.ref(item?.outer)===owner,'spawner owner');
      return {idx,item,input:new Reader(pkg.body(item),4)};
    }
    function finish(input) {
      check(input.p===input.b.length-4 && !input.u32(),'spawner tail');
    }
    let context = child(r,obj);
    if (context.item.type==='PXConditionalSpawnerContext') {
      const {idx,item,input} = context;
      check(layout(input)==='0,1','conditional spawner');
      context = child(input,item);
      value.conditionalIdx = idx;
      value.requirements = array(input,()=>{
        const req = child(input,item);
        check(req.item.type==='PXBlueprintRequirement' && layout(req.input)==='0','spawner requirement');
        const test = child(req.input,req.item);
        finish(req.input);
        check(layout(test.input)==='0,1','goal check');
        const goal = pkg.ref(test.input.i32()), slot1 = test.input.byte();
        check(goal?.type==='PXPlaythroughGoalType','spawner goal');
        finish(test.input);
        return {idx:req.idx,testIdx:test.idx,goal:goal.name,slot1};
      });
      finish(input);
    }
    const {idx,item,input} = context;
    check(layout(input)==='0','spawn target');
    const target = pkg.ref(input.i32());
    finish(input);
    check(item.type==='PXOutpostSpawnerContext' && target?.type==='PXOutpostType' ||
          item.type==='PXDilemmaSpawnerContext' && target?.type.endsWith('DilemmaType'),'spawn type');
    Object.assign(value,{contextIdx:idx,target:target.name,targetType:target.type,
      targetPath:gamePath(pkg.ref(target.outer)?.name)});
  }
  return [at,'frostland-reference',value];
}

// Resolve both numbered FNames in a serialized soft path. A package link
// alone loses the number and can conflate an event with a nested action.
export function siteReferences(archive,db,write) {
  const sites = new Map(db.prepare("SELECT path,asset FROM assets WHERE type='PXSiteType'")
    .all().map(row=>[row.path,row.asset]));
  const rows = db.prepare(`SELECT id,path,type FROM assets WHERE type IN
    ('PXDilemmaType','PXDiggingSiteDilemmaType','PXPotentialOutpostDilemmaType','PXOutpostType')`);
  for (const {id,path,type} of rows.iterate()) {
    try {
      const pkg = packageData(archive,path);
      for (const [i,obj] of pkg.exports.entries()) {
        if (obj.type!==type && obj.type!=='PXFrostlandPlaceType') continue;
        const b = pkg.body(obj), r = new Reader(b,4);
        header(r);
        const end = b.length-(obj.outer?4:136);
        for (let at=r.p; at+20<=end; ++at) {
          if (b.readUInt32LE(at+16)!==0) continue; // only whole assets
          const p = b.readUInt32LE(at), n = b.readUInt32LE(at+8);
          if (!pkg.names[p]?.startsWith('/Game/') || n>=pkg.names.length) continue;
          const sitePath = gamePath(pkg.name(p,b.readUInt32LE(at+4))), site = sites.get(sitePath);
          if (!site || pkg.name(n,b.readUInt32LE(at+12))!==site) continue;
          write.evidence(id,i+1,at,'frostland-reference',JSON.stringify({site,sitePath}));
        }
      }
    } catch (err) {
      if (err.code==='ERR_SQLITE_ERROR') throw err;
      write.notes(id,null,'map-layout',err.message);
    }
  }
}
