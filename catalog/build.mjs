/** Build the local, offline planning index. Reads through an archive handle only. */
import { DatabaseSync } from 'node:sqlite';
import { existsSync } from 'node:fs';
import { dirname } from 'node:path';
import { checkDestination } from './unpack.mjs';
import { Archive, check } from './archive.mjs';
import { choices, companion, content, dictionary, literalKeys, mentions, packageData, short } from './package.mjs';
import { packageLinks, primary, selected, softPaths } from './selection.mjs';
import { decode, resolver, stateRecords } from './properties.mjs';
import { facts, observations } from './evidence.mjs';
import { mapRules } from './map-rules.mjs';

function schema(db) {
  const columns = {
    files:'path TEXT PRIMARY KEY,pack,codec,encrypted,length,packed,pos',
    assets:'id INTEGER PRIMARY KEY,path TEXT UNIQUE,asset,type,base,body INTEGER',
    names:'asset_id INTEGER,idx INTEGER,name',
    objects:'asset_id INTEGER,idx INTEGER,owner INTEGER,type,name,pos,length,scanned',
    call_sites:'asset_id INTEGER,idx INTEGER,at,ref INTEGER',
    links:'asset_id INTEGER,target INTEGER,kind',
    labels:'ns,key,source_hash,en,local,match',
    texts:'asset_id INTEGER,idx INTEGER,at,key',
    slots:'asset_id INTEGER,idx INTEGER,at,slot,key,kind',
    declarations:'asset_id INTEGER,ordinal,name,type,ref,inner_type,inner_ref',
    properties:'asset_id INTEGER,idx INTEGER,at,ordinal,name,type,value',
    evidence:'asset_id INTEGER,idx INTEGER,at,kind,value',
    notes:'asset_id INTEGER,idx INTEGER,kind,detail',
    settings:'key,value'
  };
  const write = {};
  for (const [table, cols] of Object.entries(columns)) {
    db.exec('CREATE TABLE ' + table + '(' + cols + ')');
    const insert = db.prepare('INSERT INTO ' + table + ' VALUES(' + cols.split(',').map(() => '?') + ')');
    write[table] = (...values) => insert.run(...values);
  }
  return write;
}

function views(db) {
  db.exec(`
    CREATE INDEX by_asset ON assets(asset);
    CREATE INDEX by_label ON labels(ns,key);
    CREATE INDEX by_target ON links(target);
    CREATE INDEX by_owner ON objects(asset_id,owner);
    CREATE INDEX by_text ON texts(key);
    CREATE INDEX by_property ON properties(name);
    CREATE VIEW wording AS
      SELECT a.asset,o.name owner,o.type,t.key,l.en,l.local,a.path,t.idx,t.at
      FROM texts t JOIN assets a ON a.id=t.asset_id
      JOIN objects o ON o.asset_id=t.asset_id AND o.idx=t.idx
      LEFT JOIN labels l ON l.ns='' AND t.key=l.key;
    CREATE VIEW options AS
      SELECT a.asset,a.type,s.slot,s.key,l.en,l.local,s.kind,a.path,s.idx,s.at
      FROM slots s JOIN assets a ON a.id=s.asset_id LEFT JOIN labels l ON l.ns='' AND s.key=l.key;
    CREATE VIEW fields AS
      SELECT a.asset,o.name owner,p.name,p.type,p.value,a.path,p.idx,p.at,p.ordinal
      FROM properties p JOIN assets a ON a.id=p.asset_id
      JOIN objects o ON o.asset_id=p.asset_id AND o.idx=p.idx;
    CREATE VIEW clues AS
      SELECT a.asset,o.name owner,o.type,e.kind,e.value,a.path,e.idx,e.at
      FROM evidence e JOIN assets a ON a.id=e.asset_id
      JOIN objects o ON o.asset_id=e.asset_id AND o.idx=e.idx;
    CREATE VIEW effects AS
      SELECT a.asset,p.idx container,p.type container_type,m.idx modifier,t.idx target_idx,
             t.type target,e.idx effect_idx,coalesce(x.type,e.type) effect,
             CASE WHEN s.id IS NULL THEN v.kind ELSE xv.kind END kind,
             CASE WHEN s.id IS NULL THEN v.value ELSE xv.value END value,a.path,
             s.path template_path,x.idx template_idx,CASE WHEN s.id IS NULL THEN v.at ELSE xv.at END at,
             CASE WHEN p.type LIKE '%WithRequirements' THEN p.idx
                  WHEN q.type='PXDifficultyLevelItemsWithRequirements' THEN q.idx END requirement_container,
             CASE WHEN v.kind='effect-template' THEN v.at END holder_at,
             CASE WHEN v.kind='effect-template' THEN json_extract(v.value,'$.attribute') END holder_attribute,
             CASE WHEN v.kind='effect-template' THEN json_extract(v.value,'$.key') END holder_key,
             CASE WHEN v.kind='effect-template' THEN json_extract(v.value,'$.code') END holder_code
      FROM objects m JOIN assets a ON a.id=m.asset_id
      LEFT JOIN objects p ON p.asset_id=m.asset_id AND p.idx=m.owner
      LEFT JOIN objects q ON q.asset_id=p.asset_id AND q.idx=p.owner
      -- Some predefined modifiers carry effects without a local target.
      LEFT JOIN objects t ON t.asset_id=m.asset_id AND t.owner=m.idx
        AND (t.type LIKE '%ModifierTarget' OR t.type IN ('PXAbilityInOngoingActionDistrictTarget',
                                                       'PXCommunitiesWithRelationToContextPolicy'))
      JOIN objects e ON e.asset_id=m.asset_id AND e.owner=m.idx
        AND (e.type LIKE '%ModifierEffect' OR e.type='PXModifierEffectTemplateHolder')
      LEFT JOIN evidence v ON v.asset_id=m.asset_id AND v.idx=e.idx
      LEFT JOIN assets s ON v.kind='effect-template' AND s.path=json_extract(v.value,'$.path')
      LEFT JOIN objects x ON x.asset_id=s.id AND x.idx>0 AND x.type LIKE '%ModifierEffect'
      LEFT JOIN evidence xv ON xv.asset_id=x.asset_id AND xv.idx=x.idx
      WHERE m.type IN ('PXModifier','PXTimedModifier');
    CREATE VIEW refs AS
      SELECT a.asset,a.path,l.kind,b.asset other,b.type,b.path target
      FROM links l JOIN assets a ON a.id=l.asset_id JOIN assets b ON b.id=l.target;
    -- Direct tokens have an object index. A method name alone cannot
    -- identify its class. Keep the signed index in the caller's package.
    CREATE VIEW calls AS
      SELECT a.asset,a.path,c.asset_id,c.idx,o.name caller,c.at,c.ref,
        f.name callee,t.name owner,p.name package,
        CASE WHEN c.ref>0 THEN 'local' WHEN p.name GLOB '/Script/*' THEN 'native'
             WHEN p.type='Package' THEN 'import' ELSE 'unknown' END binding
      FROM call_sites c JOIN assets a ON a.id=c.asset_id
      JOIN objects o ON o.asset_id=c.asset_id AND o.idx=c.idx
      JOIN objects f ON f.asset_id=c.asset_id AND f.idx=c.ref
      LEFT JOIN objects t ON t.asset_id=c.asset_id AND t.idx=f.owner
      LEFT JOIN objects p ON p.asset_id=c.asset_id AND p.idx=t.owner AND p.type='Package';
  `);
  for (const table of ['names','objects','links','texts','slots','properties','evidence','notes','declarations','call_sites']) {
    db.exec('CREATE INDEX by_' + table + ' ON ' + table + '(asset_id' +
      (['names','objects','texts','slots','properties','evidence'].includes(table) ? ',idx' : '') + ')');
  }
}

function languages(archive, write, locale) {
  const load = lang => dictionary(archive.read(content + 'Localization/Game/' + lang + '/Game.locres'));
  const en = load('en'), local = locale === 'en' ? en : load(locale);
  write.settings('locale', locale);
  for (const id of new Set([...en.keys(), ...local.keys()])) {
    const a = en.get(id), b = local.get(id), {ns,key,hash} = a ?? b;
    const match = a && b ? Number(a.hash === b.hash) : null;
    write.labels(ns,key,hash,a?.text ?? null,match === 0 ? null : b?.text ?? null,match);
  }
}

// A cooked field operand carries one FName and its owning object. Keep the
// suffix: temporaries from two calls to the same function often share a stem.
function variable(m,b,at) {
  if (at<0 || at+17>b.length || ![0,1,0x42,0x48].includes(b[at]) || b.readInt32LE(at+1)!==1) return;
  const i=b.readInt32LE(at+5), suffix=b.readInt32LE(at+9), owner=m.ref(b.readInt32LE(at+13));
  if (owner && m.names[i] && suffix>=0) return {owner:owner.name,name:m.name(i,suffix)};
}

// Only direct operations with complete operands and an end marker.
// A branch may skip the expression or replace a temporary later on.
function operation(m,b,at,op) {
  const fn=m.ref(b.readInt32LE(at+1)), library=m.ref(fn.outer);
  const module=m.ref(library?.outer)?.name;
  if (!(library?.name==='KismetMathLibrary' && module==='/Script/Engine' ||
        library?.name==='PXTimeUtils' && module==='/Script/Frostpunk2') ||
      !/^(Not_PreBool|Equal(Equal)?|NotEqual|Greater(Equal)?|Less(Equal)?|Add|Subtract|Multiply|Divide|BooleanAND|BooleanOR)(_|$)/.test(op)) return;
  let p=at+5;
  function operand() {
    const field=variable(m,b,p), code=b[p];
    if (field) {
      p+=17;
      if (code!==0x42) return field;
      const via=variable(m,b,p);
      if (!via || b[p]===0x42) return;
      p+=17;
      return {...field,via};
    }
    if ([0x27,0x28].includes(code)) { ++p; return {bool:code===0x27}; }
    if (code===0x2a) { ++p; return {object:null}; }
    if (code===0x20 && p+5<=b.length) {
      const ref=b.readInt32LE(p+1), obj=m.ref(ref);
      p+=5;
      if (obj) return {object:obj.name,ref};
    }
    if ([0x24,0x2c].includes(code) && p+2<=b.length) { p+=2; return {byte:b[p-1]}; }
    if (code===0x1d && p+5<=b.length) { p+=5; return {int:b.readInt32LE(p-4)}; }
    if (code===0x37 && p+9<=b.length) {
      const double=b.readDoubleLE(p+1);
      p+=9;
      if (Number.isFinite(double)) return {double};
    }
    if (code===0x2f && p+15<=b.length && m.ref(b.readInt32LE(p+1))?.name==='PXGameTime' &&
        b.readInt32LE(p+5)===4 && b[p+9]===0x1d && b[p+14]===0x30) {
      p+=15;
      return {ticks:b.readInt32LE(p-5)};
    }
  }
  const unary=op==='Not_PreBool', left=operand(), right=!unary && left && operand();
  if (!left || (!unary && !right) || b[p]!==0x16) return;
  const assigned=b[at-18]===0x14 || (b[at-34]===0x0f &&
    b.subarray(at-33,at-17).equals(b.subarray(at-16,at)));
  const assignedTo=assigned ? variable(m,b,at-17) : undefined;
  const branch=b[p+1], test=p+(branch===7 ? 6 : 2);
  const guarded=assignedTo && [7,0x4f].includes(branch) &&
    b.subarray(test,test+17).equals(b.subarray(at-17,at));
  const guard=guarded ? {at:p+1,ifFalse:branch===7 ? 'jump' : 'pop'} : undefined;
  return [at,unary ? 'unary-operation' : 'binary-operation',
    {library:library.name,op,...(unary ? {operand:left} : {left,right}),assignedTo,guard}];
}

// UFunction stores VM size and serialized size before the script. On this
// build the end-of-script token is followed by twelve bytes of metadata.
// Skip declaration bytes only when a unique size pair identifies the start.
export function* functionClues(m,b) {
  const end=b.length-12;
  let start=0;
  if (b[end-1]===0x53) for (let i=8;i<end;i++) {
    if (b.readInt32LE(i-4)!==end-i || b.readInt32LE(i-8)<=0) continue;
    if (start) { start=0; break; }
    start=i;
  }
  for (const [offset,kind,value] of observations(m,b.subarray(start))) {
    const at=start+offset;
    yield [at,kind,value];
    if (kind==='call-reference') {
      const result=operation(m,b,at,value);
      if (result) yield result;
    }
  }

  // Terminal If / assign bool / jump / assign bool / return. The two
  // targets count VM bytes, not serialized bytes. Earlier exits stay open.
  const at=end-84;
  if (!start || at<start || b[at]!==7 || b[at+22]!==0x14 || b[at+41]!==6 ||
      b[at+46]!==0x14 || b[at+65]!==4 || b[at+23]!==0x48 ||
      ![0x27,0x28].includes(b[at+40]) || ![0x27,0x28].includes(b[at+64])) return;
  const size=b.readInt32LE(start-8), out=b.subarray(at+23,at+40);
  if (b.readInt32LE(at+1)!==size-22 || b.readInt32LE(at+42)!==size-11 ||
      !out.equals(b.subarray(at+47,at+64)) || !out.equals(b.subarray(at+66,at+83))) return;
  const condition=variable(m,b,at+5), result=variable(m,b,at+23);
  if (condition && result && b[at+5]!==0x42) yield [at,'boolean-branches',{
    condition,result,whenTrue:b[at+40]===0x27,whenFalse:b[at+64]===0x27,
    trueAt:at+40,falseAt:at+64,returnAt:at+65}];
}

function scan(archive, write, path, id, declarations, links) {
  const asset = short(path), m = packageData(archive, path);
  const main = primary(m.exports,path,asset);
  const body = selected(m.exports);
  write.assets(id,path,asset,main?.type ?? null,m.ref(main?.parent)?.name ?? null,Number(body));
  if (!main) write.notes(id,null,'main','no primary export');
  const targets = links.collect(id,m);
  for (const [i,e] of m.imports.entries()) {
    write.objects(id,-1-i,e.outer,e.type,e.name,null,null,null);
  }
  for (const [i,name] of m.names.entries()) write.names(id,i,name);
  let hasBytes = archive.files.has(companion(path));
  if (!hasBytes) write.notes(id,null,'companion','missing uexp');
  for (const [i,e] of m.exports.entries()) {
    const idx = i + 1;
    let b;
    if (body && hasBytes && e.size>0) {
      try { b=m.body(e); }
      catch (error) {
        write.notes(id,idx,'payload',error.message);
        if (error.message!=='invalid export range') hasBytes=false;
      }
    }
    write.objects(id,idx,e.outer,e.type,e.name,e.offset,e.size,Number(!!b));
    if (!b) continue;
    for (const [at,value] of softPaths(m,b)) {
      const key=value.package.toLowerCase(), stem=m.names[b.readInt32LE(at)].toLowerCase();
      if (stem!==key && targets.get(stem)==='name') targets.delete(stem);
      if (targets.get(key)!=='import') targets.set(key,'soft');
      write.evidence(id,idx,at,'soft-reference',JSON.stringify(value));
    }
    for (const t of mentions(b)) write.texts(id,idx,t.at,t.key);
    if (e.type === 'Function') for (const t of literalKeys(b)) write.texts(id,idx,t.at,t.key);
    if (e === main) {
      for (const [slot,t] of choices(b,e.type).entries()) write.slots(id,idx,t.at,slot,t.key,t.kind);
    }
    for (const [at,kind,value] of facts(m,e,b)) write.evidence(id,idx,at,kind,JSON.stringify(value));
    if (e.type === 'PXStateGroup' || e.type === 'PXSetStateByEntryAction') {
      let entries;
      try { entries = stateRecords(m,e,b); }
      catch (error) { write.notes(id,idx,'layout',error.message); continue; }
      for (const [at,kind,value] of entries) write.evidence(id,idx,at,kind,JSON.stringify(value));
    }
    if (e.type === 'Function') {
      for (const [at,kind,value] of functionClues(m,b)) {
        write.evidence(id,idx,at,kind,JSON.stringify(value));
        if (kind==='call-reference') write.call_sites(id,idx,at,b.readInt32LE(at+1));
      }
    }
    const ownDefault = e.name === 'Default__' + main?.name && e.classId > 0;
    if (e.type.endsWith('_C')) {
      let result;
      try {
        const fields = declarations(m,e);
        if (ownDefault) for (const [ordinal,f] of fields.entries())
          write.declarations(id,ordinal,f.key,f.type,f.ref ?? null,f.inner?.type ?? null,f.inner?.ref ?? null);
        result = decode(m,e,b,fields);
      }
      catch (error) { write.notes(id,idx,'layout',error.message); continue; }
      for (const f of result.rows) write.properties(id,idx,f.at,f.index,f.key,f.type,f.value);
      for (const [at,kind,value] of result.clues) write.evidence(id,idx,at,kind,JSON.stringify(value));
      if (result.stop) write.notes(id,idx,'partial',result.stop);
    }
  }
}

export function build(folder, output, locale) {
  check(!existsSync(output), 'index exists, choose a new filename');
  checkDestination(folder,dirname(output));
  const archive = new Archive(folder);
  let db;
  try {
    db = new DatabaseSync(output);
    db.exec('PRAGMA cache_size=-32768; BEGIN');
    const write = schema(db);
    const paths = [], links = packageLinks();
    for (const f of archive.files.values()) {
      write.files(f.path,f.pack,f.codec,f.encrypted,f.length,f.packed,f.pos);
      if (!f.encrypted && /\.(uasset|umap)$/.test(f.path)) paths.push(f.path);
    }
    languages(archive, write, locale);
    const declarations = resolver(archive);
    for (const [i,path] of paths.entries()) {
      const id = i + 1;
      try { scan(archive,write,path,id,declarations,links); }
      catch (e) {
        if (e.code === 'ERR_SQLITE_ERROR') throw e;
        write.notes(id,null,'package',path + ' / ' + e.message);
      }
      if (id % 5000 === 0) console.error('Read', id, 'of', paths.length);
    }
    links.save(write.links);
    views(db);
    mapRules(archive,db,write);
    db.exec('ANALYZE; COMMIT');
  } finally {
    db?.close();
    archive.close();
  }
}

