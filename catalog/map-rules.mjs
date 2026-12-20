/** Native research lists, diagram geometry and placed deposit components. */
import { Reader, check } from './archive.mjs';
import { gamePath, packageData } from './package.mjs';
import { header } from './properties.mjs';
import { frostlandPlacement, siteReferences } from './frostland.mjs';

function list(r, read) {
  const n = r.u32();
  check(n <= (r.b.length - r.p) / 4, 'array count');
  return Array.from({length:n}, read);
}

function reference(m, r, type) {
  const obj = m.ref(r.i32());
  check(obj?.type === type, 'expected ' + type);
  return obj.name;
}

function payload(m, e) {
  const r = new Reader(m.body(e),4);
  const fields = header(r).filter(v => !v.zero).map(v => v.index);
  if (e.type==='PXIdeaTreeNodeDataStorage') return {r,fields};
  for (const slot of fields) {
    if (slot >= 2) break;
    r.take(4);
    const history = r.byte();
    if (history === 255) { if (r.i32()) r.string(); }
    else {
      check(history === 0,'text history');
      r.string(); r.string(); r.string();
    }
  }
  return {r, fields};
}

// Follow the actual three arrays. A topic check can belong to a nested group.
// Preserve the slot and root without guessing visibility, exclusion or AND/OR.
function research(m, e) {
  const {r,fields} = payload(m,e);
  const requirements = [], topicChecks = [];
  function visit(idx,slot,root) {
    const obj = m.ref(idx);
    if (!['PXResearchTopicRequirement','PXCompositeRequirement'].includes(obj.type)) return;
    const inner = new Reader(m.body(obj),4);
    const present = header(inner).filter(v=>!v.zero).map(v=>v.index);
    if (obj.type==='PXResearchTopicRequirement') {
      if (present[0]===0)
        topicChecks.push({idx,root,slot,topic:reference(m,inner,'PXResearchTopic')});
    } else if (present.includes(1)) {
      if (present.includes(0)) inner.byte();
      for (const child of list(inner,()=>inner.i32())) {
        check(child>0 && m.ref(child)?.outer===idx,'research group');
        visit(child,slot,root);
      }
    }
  }
  let at;
  for (const slot of fields) {
    if (slot < 2) continue;
    if (slot>=8) at ??= r.p;
    if (slot <= 3) reference(m,r,'PaperSprite');
    else if (slot === 4) {
      for (const v of header(r)) {
        check(v.index === 0,'research time');
        if (!v.zero) r.i32();
      }
    } else if (slot === 5) r.byte();
    else if (slot === 6) {
      check(!r.u32(),'research cost removals');
      list(r,()=>{ reference(m,r,'PXResource'); r.i32(); });
    } else if (slot >= 8 && slot <= 10) {
      const children = list(r,()=>{
        const idx = r.i32(), obj = m.ref(idx);
        check(idx>0 && obj?.type.endsWith('Requirement') && m.ref(obj.outer)===e,'research condition');
        return idx;
      });
      requirements.push({slot,children});
      for (const child of children) visit(child,slot,child);
    } else if (slot === 11) {
      const outcomes = list(r,()=>reference(m,r,'PXResearchOutcome'));
      return {at,requirements,outcomes,topicChecks};
    } else break;
  }
  throw Error('unknown research layout');
}

// A location is a pair of serialized floats. Do not round or search nearby.
// Older subobject names may no longer exist in the referenced map.
function diagram(m, e, idx, nodes) {
  const r = new Reader(m.body(e),4);
  const fields = header(r).filter(v=>!v.zero).map(v=>v.index);
  const group = m.ref(e.outer), level = m.ref(group.outer);
  check(fields[0]===0 && level.type==='Level','diagram object');
  if (e.type==='PXIdeaTreeNode') {
    const at = r.p, bytes = r.take(8), x = bytes.readFloatLE(), y = bytes.readFloatLE(4);
    const key = [m.path,level.name,group.name,bytes.toString('hex')].join('|');
    nodes.set(key,nodes.has(key) ? null : {node:e.name,nodeIdx:idx});
    return [at,'diagram-node',{x,y}];
  }
  check(fields.join()==='0,1,2,3,4,5','diagram link');
  r.take(16); r.string();
  const points = [r.take(8),r.take(8)], at = r.p;
  const endpoints = points.reverse().map(point=>{
    const n = r.i32(), node = m.ref(n);
    check(node?.type==='PXIdeaTreeNode' && node.outer===e.outer,'link node');
    const src = new Reader(m.body(node),4);
    header(src);
    check(src.take(8).equals(point),'link coordinates');
    return n;
  });
  return [at,'diagram-link',{endpoints}];
}

function layout(m, e, nodes, topic) {
  const {r,fields} = payload(m,e);
  const name = ()=>m.name(r.i32(),r.i32());
  const readTopic = ()=>reference(m,r,'PXResearchTopic');
  function positions(category) {
    return list(r,()=>{
      const at = r.p;
      check(r.take(2).readUInt16LE()===0x700,'diagram binding');
      const xy = r.take(8).toString('hex'), path = gamePath(name())?.replace(/\.uasset$/,'.umap');
      const world = name(), parts = r.string().split('.'), stored = parts.pop();
      const entry = nodes.get([path,...parts,xy].join('|'));
      const match = !entry ? 'unresolved' : entry.node===stored ? 'exact' : 'coordinates';
      return [readTopic(),{source:e.name,category,at,world,stored,match,...entry}];
    });
  }
  let rows;
  if (e.type==='PXResearchSubCategory') {
    check(['0,2,3,5,6,7,9,11','0,2,3,4,5,6,9,11'].includes(fields.join()),'subcategory layout');
    r.i32();
    const members = list(r,readTopic);
    if (fields.includes(4)) r.byte();
    for (const slot of [5,6]) topic(readTopic()).categorySlots.push({category:e.name,slot});
    if (fields.includes(7)) list(r,()=>reference(m,r,'PXCommunityType'));
    rows = positions(e.name);
    members.forEach((id,slot)=>topic(id).listed.push({category:e.name,slot}));
  } else {
    check(fields.join()==='0,2' && !r.u32(),'layout removals');
    rows = list(r,()=>{
      const category = reference(m,r,'PXResearchSubCategory');
      check(r.take(2).readUInt16LE()===0x300,'layout category');
      return positions(category);
    }).flat();
  }
  for (const [id,binding] of rows) topic(id).layouts.push(binding);
}

// A placed component overrides its matching Blueprint component, even if
// explicitly zero. A template is a candidate default, not a spawned deposit.
function spawner(m, e, deposits, load) {
  const actor = m.ref(e.outer);
  const info = {actor:actor.name,actorIdx:e.outer};
  let src=m, object=e, cls=m.ref(actor.classId);
  for (let i=0; i<32; ++i) {
    if (object) {
      const r = new Reader(src.body(object),4), first = header(r)[0];
      if (first?.index===0) {
        const at = r.p;
        if (first.zero) return [at,'deposit-spawner',{...info,source:'zero'}];
        const deposit = reference(src,r,'PXDepositType');
        const origin = src===m ? {source:'instance'} :
          {source:'template',templatePath:src.path,templateIdx:src.exports.indexOf(object)+1,templateAt:at};
        return [src===m ? at : 4,'deposit-spawner',{...info,...origin,deposit,...deposits.get(deposit)}];
      }
    }
    const path = gamePath(src.ref(cls?.outer)?.name);
    if (!path) break;
    src = load(path);
    const owner = src.exports.find(v=>v.name===cls.name);
    object = src.exports.find(v=>v.type===e.type && v.name===e.name+'_GEN_VARIABLE');
    cls = src.ref(owner?.parent);
  }
  throw Error('no matching deposit component');
}

export function mapRules(archive,db,write) {
  siteReferences(archive,db,write);
  const nodes = new Map(), categories = new Map(), deposits = new Map(), templates = new Map();
  const topics = new Map();
  function topic(id) {
    if (!topics.has(id)) topics.set(id,{listed:[],categorySlots:[],layouts:[]});
    return topics.get(id);
  }
  function load(path) {
    if (!templates.has(path)) templates.set(path,packageData(archive,path));
    return templates.get(path);
  }
  const rows = db.prepare(`SELECT a.id,a.path,a.type FROM assets a WHERE a.type IN
    ('PXResearchTopic','PXResearchSubCategory','PXIdeaTreeNodeDataStorage','PXDepositCategory','PXDepositType')
    OR (a.type='World' AND EXISTS (SELECT 1 FROM objects o WHERE o.asset_id=+a.id AND o.idx>0
      AND o.type IN ('PXIdeaTreeNode','PXIdeaTreeLink','PXDepositSpawnerComponent',
                     'PXTerritoryComponent','PXSpawnerComponent')))
    ORDER BY CASE a.type WHEN 'PXDepositCategory' THEN 1 WHEN 'PXDepositType' THEN 2
      WHEN 'World' THEN 3 WHEN 'PXResearchTopic' THEN 5 ELSE 4 END`).all();
  const mark = db.prepare('UPDATE assets SET body=1 WHERE id=?');
  for (const {id,path,type} of rows) {
    let m;
    try { m=packageData(archive,path); }
    catch (err) { write.notes(id,null,'map-layout',err.message); continue; }
    if (type==='World') mark.run(id);
    for (const [i,e] of m.exports.entries()) {
      const frostland = type==='World' && ['PXTerritoryComponent','PXSpawnerComponent'].includes(e.type);
      if (type==='World' ? !frostland && !['PXDepositSpawnerComponent','PXIdeaTreeNode','PXIdeaTreeLink'].includes(e.type)
                        : e.type!==type) continue;
      let result;
      try {
        if (e.type==='PXDepositCategory') {
          const {r,fields} = payload(m,e);
          if (fields.includes(2)) r.i32();
          if (fields.includes(3)) r.byte();
          if (fields.includes(4)) categories.set(e.name,reference(m,r,'PXResource'));
        } else if (e.type==='PXDepositType') {
          const {r,fields} = payload(m,e), at=r.p;
          check(fields.includes(2) && fields.includes(3),'deposit layout');
          const category = reference(m,r,'PXDepositCategory');
          const data = {category,resource:categories.get(category),slot3:r.i32(),slot4:fields.includes(4)?r.i32():null};
          deposits.set(e.name,data);
          result = [at,'deposit-config',data];
        } else if (e.type==='PXDepositSpawnerComponent') result = spawner(m,e,deposits,load);
        else if (frostland) result = frostlandPlacement(m,e);
        else if (type==='World') result = diagram(m,e,i+1,nodes);
        else if (type==='PXResearchTopic') {
          const {at,...data} = research(m,e);
          result = [at,'research-tree',{...data,...topic(e.name)}];
        } else layout(m,e,nodes,topic);
      } catch (err) { write.notes(id,i+1,'map-layout',err.message); }
      if (result) write.evidence(id,i+1,result[0],result[1],JSON.stringify(result[2]));
    }
  }
}
