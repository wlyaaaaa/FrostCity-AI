/** Build the local, offline planning index. Reads through an archive handle only. */
import { DatabaseSync } from 'node:sqlite';
import { existsSync } from 'node:fs';
import { dirname } from 'node:path';
import { checkDestination } from './unpack.mjs';
import { Archive, check } from './archive.mjs';
import { choices, companion, content, dictionary, literalKeys, mentions, packageData, short } from './package.mjs';
import { packageLinks, primary, selected } from './selection.mjs';
import { decode, resolver, stateRecords } from './properties.mjs';
import { facts, observations } from './evidence.mjs';
import { mapRules } from './map-rules.mjs';

function schema(db) {
  const columns = {
    files:'path TEXT PRIMARY KEY,pack,codec,encrypted,length,packed,pos',
    assets:'id INTEGER PRIMARY KEY,path TEXT UNIQUE,asset,type,base,body INTEGER',
    names:'asset_id,idx,name',
    objects:'asset_id,idx,owner,type,name,pos,length',
    links:'asset_id,target,kind',
    labels:'ns,key,source_hash,en,local,match',
    texts:'asset_id,idx,at,key',
    slots:'asset_id,idx,at,slot,key,kind',
    declarations:'asset_id,ordinal,name,type,ref,inner_type,inner_ref',
    properties:'asset_id,idx,at,ordinal,name,type,value',
    evidence:'asset_id,idx,at,kind,value',
    notes:'asset_id,idx,kind,detail',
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
      FROM objects m JOIN assets a ON +a.id=m.asset_id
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
      -- Match the untyped object key so SQLite can use by_objects for a template.
      LEFT JOIN objects x ON x.asset_id=+s.id AND x.idx>0 AND x.type LIKE '%ModifierEffect'
      LEFT JOIN evidence xv ON xv.asset_id=x.asset_id AND xv.idx=x.idx
      WHERE m.type IN ('PXModifier','PXTimedModifier');
    CREATE VIEW refs AS
      SELECT a.asset,a.path,l.kind,b.asset other,b.type,b.path target
      FROM links l JOIN assets a ON a.id=l.asset_id JOIN assets b ON b.id=l.target;
  `);
  for (const table of ['names','objects','links','texts','slots','properties','evidence','notes','declarations']) {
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

function scan(archive, write, path, id, declarations, links) {
  const asset = short(path), m = packageData(archive, path);
  const main = primary(m.exports,path,asset);
  const body = selected(path,main?.type);
  write.assets(id,path,asset,main?.type ?? null,m.ref(main?.parent)?.name ?? null,Number(body));
  if (!main) write.notes(id,null,'main','no primary export');
  links.collect(id,m);
  for (const [i,e] of m.imports.entries()) {
    write.objects(id,-1-i,e.outer,e.type,e.name,null,null);
  }
  for (const [i,name] of m.names.entries()) write.names(id,i,name);
  const hasBytes = archive.files.has(companion(path));
  if (!hasBytes) write.notes(id,null,'companion','missing uexp');
  for (const [i,e] of m.exports.entries()) {
    const idx = i + 1;
    write.objects(id,idx,e.outer,e.type,e.name,e.offset,e.size);
    if (!body || !hasBytes || e.size <= 0) continue;
    const b = m.body(e);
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
    if (e.type === 'Function' && /\/(ScenarioScripts|Quests|StoryArcs|GameplayActions|FactionEmergence|UiWidgets|DeathMeter)\//.test(path)) {
      for (const [at,kind,value] of observations(m,b)) write.evidence(id,idx,at,kind,JSON.stringify(value));
    }
    const ownDefault = e.name === 'Default__' + main?.name && e.classId > 0;
    if (e.type.endsWith('_C') && (ownDefault || (!path.includes('/UI/') && !/^W(BP|BT)_/.test(e.type)))) {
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

