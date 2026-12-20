#!/usr/bin/env node
/** Compile an offline player reference. No archive decoder or game process needed. */
import { DatabaseSync } from 'node:sqlite';
import { existsSync, readFileSync } from 'node:fs';
import { handbook, sections } from './guides.mjs';

const kinds = {
  PXResearchTopic:'tech', PXResearchOutcome:'variant', PXCornerstone:'axis',
  PXLawType:'law', PXPolicyType:'policy', PXBuildingType:'building', PXDistrictType:'district',
  PXEnhancementType:'upgrade', PXAbility:'ability', PXCommunityAction:'community-action',
  PXGameplayAction:'action', PXTrailType:'route', PXOutpostType:'outpost',
  PXGeneratorMode:'generator', PXResource:'resource', PXNeed:'need', PXCommunityType:'community',
  PXFactionType:'faction', PXTutorialType:'tutorial', PXTutorialDialog:'help', InputAction:'input',
  PXDialog:'event', PXDilemmaType:'event', PXDiggingSiteDilemmaType:'event',
  PXStatusType:'status', PXPredefinedModifier:'modifier', PXPlaythroughGoalType:'goal'
};
const plain = text => (text ?? '').replace(/<[^>]*>|\u200b/g,'').replace(/\s+/g,' ').trim();
const unique = items => [...new Set(items.filter(Boolean))];
const join = items => unique(items).join(' | ');
const compact = value => JSON.stringify(value, (_,v) =>
  typeof v === 'number' ? Number(v.toPrecision(7)) : v);

function addRules(raw, add, titles) {
  const label = id => titles.get(id) || id;
  const names = value => unique((JSON.stringify(value).match(/DA_\w+/g) ?? []).map(key=>titles.get(key)));
  // A quest's explicit goal anchors its title. Scripts can reference other tales'
  // setups too, so retain the source of each link and keep defaults separate.
  const sources = new Map();
  for (const {asset,path,idx,at,name,type,value} of raw.prepare(
    'SELECT * FROM fields WHERE value IS NOT NULL ORDER BY path,idx,ordinal').iterate()) {
    if (!sources.has(asset)) sources.set(asset,[]);
    sources.get(asset).push({asset,path,idx,at,name,type,value:JSON.parse(value)});
  }
  const scripts = raw.prepare("SELECT other FROM refs JOIN assets a ON target=a.path WHERE refs.path=? AND a.base='BP_TaleParent_ScenarioScript_C'");
  for (const fields of sources.values()) {
    const goal = fields.find(f=>f.name==='ActiveChallenge');
    if (!goal) continue;
    const linked = new Map([[goal.asset,{role:'quest'}]]);
    for (const {other} of scripts.iterate(goal.path)) linked.set(other,{role:'script default'});
    for (const [id,{role,via,instance}] of linked) {
      for (const f of sources.get(id) ?? []) {
        const v = f.value;
        if (v===null || v?.skipped || Array.isArray(v) && !v.some(x=>x!==null)) continue;
        if (instance && sources.get(instance).some(x=>x.name===f.name)) continue;
        const from = id+'.'+f.name;
        if (/setup/i.test(f.name) && sources.has(v)) {
          linked.set(v,{role:'linked setup',via:from});
          linked.set(f.type.replace(/_C$/,''),{role:'class default',via:from,instance:v});
        }
        if (f.name==='HumanWavePatterns' && Array.isArray(v))
          for (const key of v) linked.set(key,{role:'wave pattern',via:from});
        const rank = role==='linked setup' ? 9 : role==='script default' ? 12 : 10;
        add({kind:'tale',id:goal.value+'#'+id+'.'+f.idx+'.'+f.name,name:label(goal.value)+' / '+f.name,
          brief:join([role,compact(v),...names(v)]),detail:{goal:goal.value,role,via,instance,...f},priority:rank});
      }
    }
  }

  const children = raw.prepare(`
    SELECT o.idx,o.type,v.kind,v.value FROM objects o LEFT JOIN evidence v USING(asset_id,idx)
    WHERE o.asset_id=? AND o.owner=? AND (o.type LIKE '%Requirement' OR o.type LIKE 'BP_%')
    UNION ALL SELECT idx,name,'field',value FROM properties WHERE asset_id=? AND idx=?`);
  const requirements = (id,owner) => children.all(id,owner,id,owner).map(row=>({
    ...row,value:JSON.parse(row.value),children:row.kind==='field' ? undefined : requirements(id,row.idx)
  }));
  // A single effect may address several groups. Show it once with all its targets.
  const effects = new Map();
  for (const {id,type,target_idx,target,selector,...row} of raw.prepare(`
    SELECT a.id,a.type,e.*,t.value selector FROM effects e JOIN assets a ON a.path=e.path
    LEFT JOIN evidence t ON t.asset_id=+a.id AND t.idx=e.target_idx`).iterate()) {
    const key = row.path+'#'+row.effect_idx;
    if (!effects.has(key)) effects.set(key,{...row,type,value:JSON.parse(row.value),targets:[],
      conditions:row.requirement_container ? requirements(id,row.requirement_container) : []});
    effects.get(key).targets.push({idx:target_idx,type:target,selector:JSON.parse(selector)});
  }
  for (const detail of effects.values()) {
    const {asset,effect,effect_idx,type,value,conditions,targets,template_path} = detail;
    const result = value===null ? 'value unknown' : compact(value);
    add({kind:'effect',id:asset+'#'+effect_idx,name:label(asset)+' / '+effect,
      brief:join([conditions.length && 'conditional',result,...names(value),...names(conditions),
        ...targets.map(t=>t.selector ? compact(t.selector) : t.type)]),
      tags:[type,template_path,compact(conditions),...names(conditions),...targets.map(t=>t.type)],
      detail,priority:value===null ? 13 : conditions.length ? 11 : 9});
  }
}

function build(file, destination, extra) {
  if (!destination || existsSync(destination)) throw Error('Specify a new index filename');
  const {aliases={}, patches={}, cards=[]} = extra ? JSON.parse(readFileSync(extra,'utf8')) : {};
  const raw = new DatabaseSync(file,{readOnly:true}), db = new DatabaseSync(destination);
  db.exec('BEGIN; CREATE TABLE cards(kind,id,name,brief,detail,search,priority); CREATE TABLE aliases(name,kinds)');
  const alias = db.prepare('INSERT INTO aliases VALUES(?,?)');
  for (const [name,list] of Object.entries(aliases)) alias.run(name,list.join(' '));
  const insert = db.prepare('INSERT INTO cards VALUES(?,?,?,?,?,?,?)');
  function add({kind,id,name,brief,detail={},tags=[],priority=5}) {
    const body = JSON.stringify(detail);
    insert.run(kind,id,name,brief,body,join([name,id,brief,...tags]).toLowerCase(),priority);
  }
  const meanings = new Map();
  function addControl(card) {
    const hint = meanings.get(card.name);
    if (hint) card.brief = join([card.brief,'same label: '+hint.text]);
    add(card);
  }

  const entries = new Map(), titles = new Map(), primaryTypes = new Map();
  for (const {id,asset,path,type} of raw.prepare('SELECT * FROM assets').iterate()) {
    primaryTypes.set(path,type);
    if (!Object.hasOwn(kinds,type)) continue;
    entries.set(id,{id:asset,kind:kinds[type],type,path,words:[],english:[],other:[],gates:[],clues:[],
      fields:[],next:[],prev:[],patch:patches[asset] ?? {}});
  }
  const byPath = new Map([...entries.values()].map(a=>[a.path,a]));
  for (const w of raw.prepare('SELECT * FROM wording ORDER BY path,idx,at').iterate()) {
    const a = byPath.get(w.path), s = plain(w.local) || plain(w.en);
    if (s && w.type===primaryTypes.get(w.path) && !titles.has(w.asset)) titles.set(w.asset,s);
    if (!a || !s) continue;
    if (w.en && plain(w.en)!==s) a.english.push(plain(w.en));
    if (a.type === w.type || w.type === 'PlayerMappableKeySettings') {
      if (!a.words.length && w.en && plain(w.en)!==s) a.englishName = plain(w.en);
      a.words.push(s);
    }
    else if (w.type.includes('Requirement')) a.gates.push(s);
    else if (!w.type.includes('Bark')) a.other.push(s);
  }
  for (const {asset_id,target} of raw.prepare('SELECT asset_id,target FROM links').iterate()) {
    const a = entries.get(asset_id), b = entries.get(target);
    if (!a || !b) continue;
    a.next.push(b);
    b.prev.push(a);
  }
  for (const row of raw.prepare("SELECT * FROM clues WHERE kind NOT LIKE '%call-reference'").iterate()) {
    const a = byPath.get(row.path);
    if (!a) continue;
    const {owner,kind,idx,at} = row, value = JSON.parse(row.value);
    a.clues.push({owner,kind,value,idx,at});
    if (a.kind === 'tech' && kind === 'requirement-reference' &&
        value.asset.startsWith('DA_Cornerstone_')) a.kind = 'cornerstone';
  }
  for (const {path,owner,name,value,idx,at} of raw.prepare(
    "SELECT * FROM fields WHERE json_type(value) IN ('integer','real') OR json_extract(value,'$.weeks') IS NOT NULL"
  ).iterate()) byPath.get(path)?.fields.push({owner,name,value:JSON.parse(value),idx,at});

  const title = a => a.patch.name || a.words[0] || a.id;
  const nearby = a => {
    if (a.kind === 'variant') return a.prev.filter(b=>['building','policy','ability','upgrade'].includes(b.kind));
    if (a.kind === 'law') return a.next.filter(b=>b.kind === 'policy');
    if (a.kind === 'community-action') return a.next.filter(b=>b.kind === 'action');
    if (a.kind === 'action') return a.prev.filter(b=>b.kind === 'community-action');
    if (['tech','cornerstone'].includes(a.kind)) return a.next.filter(b=>b.kind === 'variant');
    return [];
  };
  for (const a of entries.values()) {
    const {id,kind,path,patch,words,other,gates,fields,clues,next,prev} = a;
    const linked = nearby(a), peer = linked.length === 1 ? linked[0] : null;
    const action = kind==='community-action' && peer;
    const name = patch.name || (action && action.words[0]) || words[0] || (peer && title(peer)) || id;
    const values = unique(clues.map(({kind,owner,value})=>{
      if (!patch.data && (kind.endsWith('-layout') || kind==='affinity-threshold' || kind==='resource-map'))
        return kind+' '+compact(value);
      if (kind.endsWith('effect') || /modifier|ratio/.test(kind)) return owner+' '+compact(value);
    }));
    const context = linked.map(b=> {
      const children = b.kind === 'variant' && !b.words[1] ? nearby(b) : [];
      const child = children.find(c=>title(c)===title(b)) ?? (children.length===1 ? children[0] : b);
      return join([title(b),b.kind==='action' && b.patch.note,child.words.at(-1),...children.map(title),
        ...b.clues.filter(c=>c.kind==='cooldown-layout').map(c=>'cooldown '+compact(c.value))]);
    });
    const refs = [...next,...prev].filter(b=>['tech','cornerstone','variant','building','policy','ability','law'].includes(b.kind));
    const primary = kind==='event' || kind==='district' ? words.slice(1) : words.slice(1).reverse();
    const options = kind==='law' ? unique(linked.map(title)).join(' / ') : '';
    const brief = join([patch.note,patch.observed,action && words[0],options,...context,...primary,
      gates.length && 'condition text: '+join(gates),
      ...(kind==='ability' ? other.slice(0,2) : []),...values,
      ...fields.map(f=>f.owner+'.'+f.name+'='+compact(f.value)),
      ...(!words[1] ? other : []),refs.length && 'related: '+unique(refs.map(title)).join(', ')]);
    if (name!==id && brief && ['building','district','route','tech','ability','action','policy','variant'].includes(kind)) {
      const hint = {rank:patch.priority ?? 3, text:id+' '+(brief.length>112 ? brief.slice(0,112)+'...' : brief)};
      if (!meanings.has(name) || meanings.get(name).rank>hint.rank) meanings.set(name,hint);
    }
    add({kind,id,name,brief,tags:[...a.english,...(action?.english ?? []),...(patch.tags ?? []),...(action?.patch?.tags ?? []),...gates,...refs.map(title),...other,...next.map(b=>b.id)],
      priority:patch.priority ?? action?.patch?.priority ?? (kind==='cornerstone' ? 1 : name===id ? 6 :
        ['tech','building','law','ability','policy'].includes(kind) ? 2 : kind==='event' ? 5 : 3),
      detail:{path,patch,words,englishName:action?.englishName ?? a.englishName,conditions:gates,fields,clues,other,
        linkedText:context,references:next.map(b=>b.id),referencedBy:prev.map(b=>b.id)}});
  }

  const heatstamps = raw.prepare("SELECT local FROM labels WHERE en='Heatstamps' AND local IS NOT NULL LIMIT 1").get();
  if (heatstamps) titles.set('DA_Core_Heatnotes',heatstamps.local);
  addRules(raw,add,titles);
  for (const document of handbook()) for (const card of sections(document)) add(card);
  for (const card of cards) {
    if (card.kind==='capture') addControl(card);
    else add(card);
  }
  for (const row of raw.prepare('SELECT asset,path,slot,idx,at,key,local,en FROM options').iterate()) {
    const name = plain(row.local) || plain(row.en);
    if (name) addControl({kind:'choice',id:row.asset+'#'+row.slot,name,brief:'candidate slot '+row.slot,tags:[plain(row.en)],detail:row,priority:8});
  }
  for (const row of raw.prepare(`
    SELECT a.asset,a.path,o.idx,o.name,o.type,group_concat(coalesce(l.local,l.en),' | ') AS label
    FROM assets a JOIN objects o ON o.asset_id=a.id
    LEFT JOIN texts t ON t.asset_id=a.id AND t.idx=o.idx LEFT JOIN labels l ON l.ns='' AND l.key=t.key
    WHERE a.type='WidgetBlueprintGeneratedClass' AND o.idx>0 AND o.type!='ButtonSlot'
    AND (o.type LIKE '%Button%' OR o.type LIKE '%CheckBox%') GROUP BY a.id,o.idx`).iterate()) {
    addControl({kind:'button',id:row.asset+'.'+row.name,name:plain(row.label)||row.name,
      brief:row.type,detail:row,priority:row.label ? 4 : 7});
  }
  for (const {ns,key,local,en} of raw.prepare('SELECT ns,key,local,en FROM labels').iterate()) {
    const name = plain(local) || plain(en);
    if (name) add({kind:'label',id:ns+'#'+key,name,brief:'',tags:[plain(en)],priority:20});
  }
  db.exec('CREATE INDEX category ON cards(kind); COMMIT');
  raw.close();
  db.close();
}

const print = obj => console.log(JSON.stringify(obj));
function search(file,args) {
  const db = new DatabaseSync(file,{readOnly:true});
  const take = (flag,fallback) => {
    const i = args.indexOf(flag);
    if (i === -1) return fallback;
    const n = Number(args.splice(i,2)[1]);
    if (!Number.isSafeInteger(n) || n < (flag==='--limit' ? 1 : 0)) throw Error('Invalid '+flag);
    return n;
  };
  const full = args.includes('--full'), limit = take('--limit',full ? 1 : 5), offset = take('--offset',0);
  args = args.filter(s=>s!=='--full');
  if (!args.length || args[0]==='--stats') {
    for (const row of db.prepare(`SELECT kind,count(*) rows,sum(name!=id) named,sum(brief!='') summarized,
      sum(json_array_length(detail,'$.words')>1) multipleMainTexts FROM cards GROUP BY kind`).iterate()) print(row);
    db.close();
    return;
  }
  const query = args.join(' ');
  const alias = db.prepare('SELECT kinds FROM aliases WHERE name=?').get(args[0])?.kinds;
  const group = alias || db.prepare('SELECT kind FROM cards WHERE kind=? LIMIT 1').get(args[0])?.kind;
  const types = group ? group.split(' ') : [];
  if (group) args.shift();
  const terms = args.map(s=>s.toLowerCase()), key = terms.join(' ');
  const where = [types.length && 'kind IN ('+types.map(()=>'?').join(',')+')',
    ...terms.map(t=>types.includes('guide') && /\d\p{Script=Han}/u.test(t) && !t.includes(' ')
      ? "instr(replace(search,' ',''),?)" : 'instr(search,?)')].filter(Boolean).join(' AND ') || '1';
  const rows = db.prepare(`SELECT kind,id,name,brief,${full ? 'detail,' : ''}count(*) over() total FROM cards WHERE ${where}
    ORDER BY CASE WHEN lower(id)=? OR lower(id)='da_'||? THEN 0 WHEN priority=20 THEN 8
    WHEN lower(name)=? OR lower(json_extract(detail,'$.englishName'))=? THEN 1 WHEN priority=0 THEN 2
    WHEN instr(lower(name),?) THEN 3 WHEN instr(lower(id),?) THEN 4 ELSE 5 END,
    priority,instr(id,'_PAD_')>0,length(name),name,id,rowid LIMIT ? OFFSET ?`).all(...types,...terms,key,key,key,key,key,key,limit,offset);
  const total = rows[0]?.total ?? db.prepare('SELECT count(*) n FROM cards WHERE '+where).get(...types,...terms).n;
  print({query,total,offset,shown:rows.length,scope:'offline; verify active branch, current values and controls in game'});
  for (const {kind,id,name,brief,detail} of rows) {
    const clip = value => !full && value.length>260 ? value.slice(0,260)+'...' : value;
    print({kind,id,name:clip(name),brief:clip(brief),detail:full ? JSON.parse(detail) : undefined});
  }
  db.close();
}

const [file,...args] = process.argv.slice(2);
if (file === 'build') build(...args);
else if (file && file !== '--help') {
  while (args.includes('/')) {
    search(file,args.splice(0,args.indexOf('/')));
    args.shift();
  }
  search(file,args);
}
else console.log('facts.mjs build CATALOG NEW_INDEX [LOCAL_JSON]\nfacts.mjs INDEX [[KIND] TERM ...] [--full] [--limit N] [--offset N] [/ QUERY ...]');
