#!/usr/bin/env node
/** Cross-package evidence survey and provenance. No derived database. */
import { DatabaseSync } from 'node:sqlite';
import { parseArgs } from 'node:util';

const usage = `node mechanics.mjs DB COMMAND [--limit N] [--offset N]
  coverage [--by type|base|domain|kind|field|export]  (all groups by default)
  list                                  (default 20 assets)
    Filters for either command:
    --type TYPE --export TYPE --base BASE --domain DOMAIN --kind KIND --field FIELD --value TEXT
    --type matches primary assets. --export matches positive object types.
    --has body|header|data|fields|structures|references|referenceOnly|unread|notes
    --find TEXT   (path, field name, English or local text)
  trace ID_OR_PATH [--kind KIND] [--field FIELD] [--value TEXT]  (default 20 records)
    --value searches stored JSON on the same field or clue, including keys.
    KIND includes field, empty-field, note, import, soft, name and clue kinds.
    Trace also supports incoming, unscanned and gap (scanned without field or structure data).
    Numeric IDs are local to this database. Use a path for ambiguous names.`;

const print = row => console.log(JSON.stringify(row));
const metrics = ['body','header','data','fields','structures','references','referenceOnly','unread','notes'];
const groups = ['type','base','domain','kind','field','export'];
const fieldKind = `CASE WHEN value='null' OR json_type(value,'$.skipped') IS NOT NULL
  THEN 'empty-field' ELSE 'field' END`;
// Some clue families mix reference-only groups with measured values.
const refsOnly = `CASE WHEN kind='story-conditions' THEN instr(value,'"ticks":')=0
  WHEN kind='frostland' THEN json_type(value,'$.trails')='array' OR
    json_type(value,'$.difficulties')='array' OR json_type(value,'$.groups')='array'
  ELSE 0 END`;

function domain(path) {
  if (!path.startsWith('Frostpunk2/Content/')) return path.split('/Content/')[0];
  const parts = path.split('/').slice(2,-1);
  if (['DLC','Scenarios'].includes(parts[0])) parts.splice(0,2);
  return parts[0]?.match(/^(Configs|Blueprints.*)$/) ? parts.slice(0,2).join('/') : parts[0] || '(root)';
}

function category(kind, ref) {
  if (kind==='field') return 'fields';
  if (kind==='note' || kind==='table-layout-unknown') return 'notes';
  if (['empty-field','undeclared-slots','enum-label','gameplay-tag-row','story-tags',
       'vote-attitude','heat-level','state-label','unlock-key','diagram-node','diagram-link'].includes(kind)) return 'metadata';
  if (ref || ['name','import','soft','modifier-targets','effect-template','curve-binding','scenario-config','quest-link',
       'scenario-start','scenario-defaults','city-rules','scenario-script-pack','scenario-script-config',
       'scenario-goal','scenario-goal-config','injection-script-packs','injection-goals',
       'community-action-path','community-injection','community-action-injection','community-roster',
       'faction-roster','proximity-city','proximity-group','vote-settings','district-ability-group',
       'ability-group','unlock-check','unlock-action','unlock-effect','law-injection',
       'nation-resources','resource-group','allocation-group','allocation-config',
       'dynamic-resource','dynamic-resource-ratio'].includes(kind) ||
      /-references?$/.test(kind)) return 'references';
  return 'structures';
}

// Count only the selected assets. Trace needs one hop, even for large catalogs.
function survey(db, assets, all=false) {
  const index = new Map();
  for (const row of assets) {
    const body = row.body ?? 1;
    index.set(row.id,{...row,body,header:1-body,domain:domain(row.path),fields:0,structures:0,
      references:0,notes:0,metadata:0,kinds:{}});
  }
  const where = all ? '' : ' WHERE asset_id IN (SELECT value FROM json_each(?))';
  const params = all ? [] : [JSON.stringify([...index.keys()])];
  const sources = {properties:fieldKind,evidence:'kind',notes:"'note'",links:'kind'};
  for (const [table,kind] of Object.entries(sources)) {
    const flag = table==='evidence' ? refsOnly : '0';
    const sql = `SELECT asset_id,${kind} k,${flag} ref,count(*) n
      FROM ${table}${where} GROUP BY 1,2,3`;
    for (const {asset_id,k,ref,n} of db.prepare(sql).iterate(...params)) {
      const a = index.get(asset_id);
      if (!a) continue;
      a.kinds[k] = (a.kinds[k] ?? 0)+n;
      a[category(k,ref)] += n;
    }
  }
  for (const a of index.values()) {
    a.data = Boolean(a.fields || a.structures);
    a.unread = Boolean(a.body && !a.data);
    a.referenceOnly = a.unread && a.references>0;
  }
  return index;
}

function page(rows, meta, {offset=0,limit=20}) {
  const end = Number(offset)+Number(limit);
  print({...meta,total:rows.length,offset:Number(offset),nextOffset:end<rows.length ? end : null});
  for (const row of rows.slice(Number(offset),end)) print(row);
}

function tally(rows) {
  const counts = {assets:rows.length};
  for (const key of metrics) counts[key] = rows.reduce((n,a)=>n+Number(Boolean(a[key])),0);
  return counts;
}

// Attribute evidence to its own export, never to every child in an asset.
// Older catalogs have package selection flags but no per-export scan record.
const scanColumn = db => db.prepare("SELECT 1 FROM pragma_table_info('objects') WHERE name='scanned'").get()
  ? 'scanned' : 'NULL';

function exportsByType(db, rows, type) {
  const kinds = db.prepare('SELECT DISTINCT kind FROM evidence').all().map(r=>r.kind);
  const of = group => JSON.stringify(kinds.filter(k=>category(k)===group));
  return db.prepare(`WITH selected AS (
      SELECT asset_id,idx,type,${scanColumn(db)} scanned FROM objects
      WHERE idx>0 AND asset_id IN (SELECT value FROM json_each(?)) AND (? IS NULL OR type=?)
    ), cluesByObject AS (
      SELECT asset_id,idx,max(field) field,max(structure) structure,max(ref) ref FROM (
        SELECT asset_id,idx,1 field,0 structure,0 ref FROM properties WHERE (${fieldKind})='field'
        UNION ALL
        SELECT asset_id,idx,0,kind IN (SELECT value FROM json_each(?)) AND NOT (${refsOnly}),
          kind IN (SELECT value FROM json_each(?)) OR (${refsOnly}) FROM evidence
      ) GROUP BY asset_id,idx
    )
    SELECT type AS export,count(DISTINCT s.asset_id) assets,count(*) exports,sum(scanned) scanned,
      count(*) FILTER (WHERE field OR structure) withData,
      count(*) FILTER (WHERE field) withFields,count(*) FILTER (WHERE structure) withStructures,
      count(*) FILTER (WHERE ref AND NOT (field OR structure)) referenceOnly
    FROM selected s LEFT JOIN cluesByObject USING(asset_id,idx)
    GROUP BY type`).all(JSON.stringify(rows.map(a=>a.id)),type??null,type??null,of('structures'),of('references'));
}

function breakdown(db, rows, by, type) {
  if (by==='export') return exportsByType(db,rows,type);
  if (by==='field') {
    return db.prepare(`SELECT name field,count(DISTINCT asset_id) assets,count(*) records,
      sum((${fieldKind})='empty-field') empty FROM properties
      WHERE asset_id IN (SELECT value FROM json_each(?)) GROUP BY name`)
      .all(JSON.stringify(rows.map(a=>a.id)));
  }
  const buckets = new Map();
  for (const a of rows) {
    for (const key of by==='kind' ? Object.keys(a.kinds) : [a[by] ?? '(none)']) {
      if (!buckets.has(key)) buckets.set(key,[]);
      buckets.get(key).push(a);
    }
  }
  return [...buckets].map(([key,items])=>by==='kind' ?
    {kind:key,category:['story-conditions','frostland'].includes(key) ? 'mixed' : category(key),
      assets:items.length,records:items.reduce((n,a)=>n+a.kinds[key],0)} :
    {[by]:key,...tally(items)});
}

function browse(db, command, opt) {
  const all = db.prepare('SELECT * FROM assets').all();
  const ids = (sql,...args) => new Set(db.prepare(sql).all(...args).map(x=>x.asset_id));
  const owners = opt.export && ids('SELECT DISTINCT asset_id FROM objects WHERE idx>0 AND type=?',opt.export);
  const matches = (opt.field || opt.value) && ids(`SELECT asset_id FROM (
      SELECT asset_id,name,${fieldKind} kind,value FROM properties
      UNION ALL SELECT asset_id,NULL,kind,value FROM evidence
    ) WHERE (? IS NULL OR name=?) AND (? IS NULL OR kind=?) AND instr(value,?)`,
    opt.field ?? null,opt.field ?? null,opt.kind ?? null,opt.kind ?? null,opt.value ?? '');
  const text = opt.find?.toLowerCase();
  const hits = text && ids(`SELECT asset_id FROM properties WHERE instr(lower(name),?)
    UNION SELECT t.asset_id FROM labels l JOIN texts t ON t.key=l.key
    WHERE ns='' AND (instr(lower(l.en),?) OR instr(lower(l.local),?))`,text,text,text);
  const selected = all.filter(a=>
    ['type','base'].every(k=>!opt[k] || (a[k] ?? '(none)')===opt[k]) &&
    (!opt.domain || domain(a.path)===opt.domain) && (!owners || owners.has(a.id)) &&
    (!matches || matches.has(a.id)) && (!text || a.path.toLowerCase().includes(text) || hits.has(a.id)));
  const rows = [...survey(db,selected,selected.length===all.length).values()].filter(a=>
    (!opt.kind || Object.hasOwn(a.kinds,opt.kind)) && (!opt.has || a[opt.has]));
  if (command==='list') return page(rows.sort((a,b)=>a.id-b.id),{matched:tally(rows)},opt);
  const files = db.prepare(`SELECT count(DISTINCT pack) packs,count(*) entries,
    sum(path LIKE '%.uasset') uassets,sum(path LIKE '%.umap') maps FROM files`).get();
  const by = opt.by ?? 'type', results = breakdown(db,rows,by,opt.export);
  results.sort((a,b)=>b.assets-a.assets || a[by].localeCompare(b[by]));
  page(results,{files,indexed:all.length,matched:tally(rows),by},{limit:results.length,...opt});
}

function trace(db, target, opt) {
  const matches = db.prepare('SELECT id,path FROM assets WHERE path=? OR asset=? OR id=?')
    .all(target,target,target);
  if (!matches.length) throw Error('No such asset');
  if (matches.length>1) throw Error('Use a full path:\n'+matches.map(x=>x.path).join('\n'));
  const [{id,path}] = matches;
  const links = db.prepare(`SELECT kind,target other,0 incoming FROM links WHERE asset_id=?
    UNION ALL SELECT kind,asset_id,1 FROM links WHERE target=? ORDER BY 3,1,2`).all(id,id);
  const ids = JSON.stringify([id,...links.map(l=>l.other)]);
  const index = survey(db,db.prepare('SELECT * FROM assets WHERE id IN (SELECT value FROM json_each(?))').iterate(ids));
  const source = index.get(id);
  const file = db.prepare('SELECT path,pack,pos FROM files WHERE path=?');
  const entries = [file.get(path),file.get(path.replace(/\.(uasset|umap)$/,'.uexp'))].filter(Boolean);
  const objects = new Map(db.prepare(`SELECT idx,name,type,owner,pos,length,${scanColumn(db)} scanned
    FROM objects WHERE asset_id=? AND idx>0`)
    .all(id).map(o=>[o.idx,o]));
  const calls = new Map();
  if (db.prepare("SELECT 1 FROM sqlite_schema WHERE name='calls'").get())
    for (const row of db.prepare('SELECT idx,at,ref,owner,package,binding FROM calls WHERE asset_id=?').iterate(id)) {
      const {idx,at,...target}=row;
      calls.set(idx+'#'+at,target);
    }
  const records = [];
  for (const row of db.prepare(`SELECT idx,at,ordinal,name,type,value,${fieldKind} kind
    FROM properties WHERE asset_id=? ORDER BY idx,ordinal`).iterate(id)) {
    records.push({...row,category:category(row.kind)});
  }
  for (const {idx,kind,detail} of db.prepare('SELECT * FROM notes WHERE asset_id=? ORDER BY idx').iterate(id))
    records.push({idx,kind:'note',category:'notes',issue:kind,detail});
  for (const {idx,at,kind,value,ref} of db.prepare(`SELECT *,${refsOnly} ref FROM evidence
    WHERE asset_id=? ORDER BY idx,at,kind`).iterate(id)) {
    records.push({idx,at,kind,category:category(kind,ref),value,
      target:kind==='call-reference' ? calls.get(idx+'#'+at) : undefined});
  }
  const withData = new Set(records.filter(r=>['fields','structures'].includes(r.category)).map(r=>r.idx));
  for (const {idx,pos,length,scanned} of objects.values()) {
    if (scanned===0 || !(scanned??source.body))
      records.push({idx,kind:'unscanned',category:'gaps',uexpOffset:pos,length});
    else if (!withData.has(idx)) records.push({idx,kind:'gap',category:'gaps',uexpOffset:pos,length});
  }
  for (const {kind,other,incoming} of links) {
    const neighbor = index.get(other);
    if (neighbor) records.push({kind:incoming ? 'incoming' : kind,via:kind,category:'links',neighbor});
  }
  const order = ['fields','notes','structures','links','metadata','references','gaps'];
  const rows = records.filter(r=>(!opt.kind || opt.kind===r.kind) && (!opt.field || r.name===opt.field) &&
    (!opt.value || r.value?.includes(opt.value)));
  rows.sort((a,b)=>order.indexOf(a.category)-order.indexOf(b.category));
  for (const row of rows) {
    if (row.value!=null) row.value = JSON.parse(row.value);
    const obj = objects.get(row.idx);
    if (!obj) continue;
    row.object = obj.name;
    row.objectType = obj.type;
    row.owner = obj.owner;
    if (row.at!=null) row.uexpOffset = obj.pos+row.at;
  }
  const gaps = source.body ? records.filter(r=>r.kind==='gap').length : null;
  const text = db.prepare(`SELECT (SELECT count(*) FROM texts WHERE asset_id=?) texts,
    (SELECT count(*) FROM slots WHERE asset_id=?) options`).get(id,id);
  const scanned = scanColumn(db)==='NULL' ? null : [...objects.values()].filter(o=>o.scanned).length;
  page(rows,{source,entries,exports:objects.size,scanned,gaps,...text,incoming:links.filter(l=>l.incoming).length},opt);
}

function main([file,command,...args]) {
  if (!file || file==='--help') return console.log(usage);
  const keys = ['limit','offset','field','kind','value'];
  if (command==='coverage') keys.push('by');
  if (command!=='trace') keys.push('type','export','base','domain','find','has');
  const {values:o,positionals:p} = parseArgs({args,allowPositionals:true,
    options:Object.fromEntries(keys.map(k=>[k,{type:'string'}]))});
  if (!['coverage','list','trace'].includes(command) || p.length!==Number(command==='trace') ||
      (o.by && !groups.includes(o.by)) || (o.has && !metrics.includes(o.has)) ||
      !/^\d+$/.test(o.offset ?? '0') || !/^[1-9]\d*$/.test(o.limit ?? '1')) throw Error(usage);
  const db = new DatabaseSync(file,{readOnly:true});
  try {
    if (command==='trace') trace(db,p[0],o);
    else browse(db,command,o);
  } finally { db.close(); }
}

try { main(process.argv.slice(2)); }
catch (error) { console.error(error.message); process.exitCode=1; }
