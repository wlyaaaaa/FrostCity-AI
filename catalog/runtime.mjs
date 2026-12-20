#!/usr/bin/env node
import { readdirSync, readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';

const usage = `node runtime.mjs --list
node runtime.mjs DB TASK [INPUT.json|-]`;

async function main([file,task,path,...extra]) {
  if (!file || file==='--help') return console.log(usage);
  const tasks = readdirSync(import.meta.dirname,{withFileTypes:true})
    .filter(f=>f.isFile() && /^run-[a-z][a-z0-9]*(?:-[a-z0-9]+)*\.mjs$/.test(f.name))
    .map(f=>f.name.slice(4,-4)).sort();
  if (file==='--list' && task===undefined) return console.log(JSON.stringify(tasks));
  if (!task || extra.length) throw Error(usage);
  if (!tasks.includes(task)) throw Error(`Unknown task "${task}". Available: ${tasks.join(', ')}`);

  const input = path===undefined ? {} : JSON.parse(readFileSync(path==='-' ? 0 : path,'utf8').replace(/^\uFEFF/,''));
  if (!input || typeof input!=='object' || Array.isArray(input)) throw Error('Expected a JSON object');
  const { run } = await import(`./run-${task}.mjs`);
  const db = new DatabaseSync(file,{readOnly:true});
  try { console.log(JSON.stringify(await run(db,input))); }
  finally { db.close(); }
}

try { await main(process.argv.slice(2)); }
catch (error) { console.error(error.message); process.exitCode=1; }
