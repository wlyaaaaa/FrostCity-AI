#!/usr/bin/env node
/** Reuse each SQLite layer until its own source inputs change. */
import { execFileSync } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, readdirSync, readFileSync, renameSync, rmSync, statSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { handbook } from './guides.mjs';

const usage = 'node refresh.mjs PAK_FOLDER LOCAL_CACHE_FOLDER [LANGUAGE]';
const source = name => readFileSync(join(import.meta.dirname,name),'utf8');
const stamp = inputs => createHash('sha256').update(JSON.stringify(inputs)).digest('hex').slice(0,20);

// Keep decoders and their helpers beside build.mjs. Standalone commands
// start with a shebang. Reserve run-*.mjs for queries on the finished catalog.
function decoderSources() {
  return readdirSync(import.meta.dirname)
    .filter(name=>name.endsWith('.mjs') && !name.startsWith('run-') &&
      name!=='guides.mjs' && name!=='unpack.mjs')
    .sort().map(name=>[name,source(name)])
    .filter(([,code])=>!code.startsWith('#!'));
}

async function refresh([folder,home,locale='zh-CN',...more]) {
  if (!folder || folder==='--help') return console.log(usage);
  if (!home || more.length) throw Error(usage);
  const { packNames } = await import('./archive.mjs');
  const { checkDestination } = await import('./unpack.mjs');
  const { build } = await import('./build.mjs');
  const packs = packNames(folder).map(name=>{
    const {size,mtimeNs} = statSync(join(folder,name),{bigint:true});
    return [name,String(size),String(mtimeNs)];
  });
  if (!packs.length) throw Error('no Windows base game packs found');
  const cache = resolve(home);
  let parent = cache;
  while (!existsSync(parent)) {
    if (parent===dirname(parent)) throw Error('Unavailable cache folder');
    parent = dirname(parent);
  }
  checkDestination(folder,parent);
  mkdirSync(cache,{recursive:true});

  const rebuilt = [];
  function ensure(layer, key, write) {
    const file = join(cache,layer+'-'+key+'.sqlite');
    if (existsSync(file)) return file;
    const temp = file+'.'+randomUUID()+'.part';
    try {
      write(temp);
      renameSync(temp,file);
      rebuilt.push(layer);
    } finally {
      rmSync(temp,{force:true});
      rmSync(temp+'-journal',{force:true});
    }
    return file;
  }
  const rawKey = stamp([locale,packs,decoderSources(),source('package-lock.json')]);
  const db = ensure('catalog',rawKey,temp=>build(folder,temp,locale));
  const docs = handbook();
  const factsKey = stamp([rawKey,source('facts.mjs'),source('guides.mjs'),docs]);
  const facts = ensure('facts',factsKey,temp=>{
    execFileSync(process.execPath,[join(import.meta.dirname,'facts.mjs'),'build',db,temp],
      {windowsHide:true,stdio:['ignore','ignore','inherit']});
  });
  console.log(JSON.stringify({db,facts,locale,packs:packs.length,handbookFiles:docs.length,rebuilt}));
}

try { await refresh(process.argv.slice(2)); }
catch (error) { console.error(error.message); process.exitCode=1; }
