#!/usr/bin/env node
/** Read-only queries print JSON Lines. Redirect stdout for local export. */
import { DatabaseSync } from 'node:sqlite';

const usage = `Usage: node catalog.mjs COMMAND ...
  packs PAK_FOLDER [ENTRY_PREFIX|--all]        (summary, optionally list matches)
  unpack PAK_FOLDER NEW_FOLDER ENTRY_PREFIX|--all
  build PAK_FOLDER NEW_SQLITE_FILE [LANGUAGE]   (default zh-CN, plus English)
  stats DB
  find DB TEXT [LIMIT]                         (substring, default 50)
  asset DB ASSET_OR_PATH [SECTION]
  query DB SQL [BIND_VALUE ...]                (read-only SQLite statement)

Sections: summary, text, options, fields, clues, effects, refs, incoming, objects, names, declarations, notes
All output is local JSON Lines. Field values and clues use different evidence.`;

function stats(db) {
  for (const table of ['files','assets','links','labels','texts','slots','declarations','properties','evidence']) {
    console.log(JSON.stringify({table,...db.prepare('SELECT count(*) AS rows FROM ' + table).get()}));
  }
  for (const row of db.prepare('SELECT kind,count(*) AS rows FROM notes GROUP BY kind').iterate())
    console.log(JSON.stringify({note:row.kind,rows:row.rows}));
}

function find(db, phrase, limit = '50') {
  if (!phrase || !/^\d+$/.test(limit) || Number(limit) < 1) throw Error(usage);
  const sql = `
    WITH hits AS (
      SELECT id,0 AS priority,NULL AS key FROM assets WHERE asset = ? COLLATE NOCASE
      UNION ALL
      SELECT id,1,NULL FROM assets WHERE instr(lower(asset),lower(?))
      UNION ALL
      SELECT t.asset_id,2,t.key FROM labels l JOIN texts t ON t.key=l.key
      WHERE ns='' AND (l.key=? OR instr(lower(l.en),lower(?)) OR instr(l.local,?))
      UNION ALL
      SELECT asset_id,3,NULL FROM properties WHERE instr(lower(name),lower(?))
    )
    SELECT a.asset,a.type,a.path,h.key,l.en,l.local FROM
      (SELECT id,key,min(priority) priority FROM hits GROUP BY id,key) h JOIN assets a ON h.id=a.id
      LEFT JOIN labels l ON l.ns='' AND l.key=h.key
    ORDER BY h.priority,a.asset,a.path,h.key LIMIT ?`;
  output(db,sql,[...Array(6).fill(phrase),Number(limit)]);
}

function output(db, sql, params) {
  for (const row of db.prepare(sql).iterate(...params)) console.log(JSON.stringify(row));
}

function inspect(db, target, section = 'summary') {
  if (!target) throw Error(usage);
  const hits = db.prepare('SELECT * FROM assets WHERE path=? OR asset=?').all(target,target);
  if (!hits.length) throw Error('No such asset');
  if (hits.length > 1) throw Error('Use a complete path:\n' + hits.map(h => h.path).join('\n'));
  const {path,id} = hits[0];
  const byPath = {
    text:'SELECT * FROM wording WHERE path=? ORDER BY idx,at',
    options:'SELECT * FROM options WHERE path=? ORDER BY slot',
    fields:'SELECT * FROM fields WHERE path=? ORDER BY idx,ordinal',
    clues:'SELECT * FROM clues WHERE path=? ORDER BY idx,at',
    effects:'SELECT * FROM effects WHERE path=? ORDER BY modifier,target_idx,effect_idx',
    refs:'SELECT * FROM refs WHERE path=? ORDER BY kind,other',
    incoming:'SELECT * FROM refs WHERE target=? ORDER BY kind,asset'
  };
  if (section === 'summary') {
    const counts = {};
    for (const table of ['objects','texts','slots','declarations','properties','evidence','links','notes'])
      counts[table] = db.prepare('SELECT count(*) n FROM ' + table + ' WHERE asset_id=?').get(id).n;
    console.log(JSON.stringify({...hits[0], counts}));
  } else if (Object.hasOwn(byPath,section)) output(db,byPath[section],[path]);
  else if (section === 'declarations') output(db,'SELECT * FROM declarations WHERE asset_id=? ORDER BY ordinal',[id]);
  else if (['objects','names','notes'].includes(section))
    output(db,'SELECT * FROM ' + section + ' WHERE asset_id=? ORDER BY idx',[id]);
  else throw Error(usage);
}

async function run([command, file, ...args]) {
  if (!command || command === '--help') return console.log(usage);
  if (!file) throw Error(usage);
  if (command === 'packs' || command === 'unpack') {
    if (command === 'unpack' ? args.length !== 2 || !args[0] || !args[1] : args.length > 1)
      throw Error(usage);
    const { visit } = await import('./unpack.mjs');
    return visit(file,args.at(-1),command === 'unpack' ? args[0] : null);
  }
  if (command === 'build') {
    if (!args[0] || args.length > 2) throw Error(usage);
    const { build } = await import('./build.mjs');
    build(file,args[0],args[1] ?? 'zh-CN');
    file = args[0];
    command = 'stats';
  }
  const db = new DatabaseSync(file,{readOnly:true});
  try {
    db.exec('PRAGMA query_only=ON');
    switch (command) {
      case 'stats': stats(db); break;
      case 'find': find(db,...args); break;
      case 'asset': inspect(db,...args); break;
      case 'query': if (!args.length) throw Error(usage); output(db,args[0],args.slice(1)); break;
      default: throw Error(usage);
    }
  } finally { db.close(); }
}
try { await run(process.argv.slice(2)); }
catch (error) { console.error(error.message); process.exitCode = 1; }


