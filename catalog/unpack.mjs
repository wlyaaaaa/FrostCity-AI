/** Optional local export. Indexing never needs this copy. */
import { closeSync, mkdirSync, openSync, readdirSync, realpathSync, unlinkSync, writeFileSync } from 'node:fs';
import { dirname, isAbsolute, join, relative, resolve, sep } from 'node:path';
import { Archive, check, packNames } from './archive.mjs';

const print = data => console.log(JSON.stringify(data));

// Use an existing parent for a new folder, or the folder itself for a cache.
export function checkDestination(folder, directory) {
  const packs = realpathSync(folder);
  const game = /[\\/]Content[\\/]Paks$/i.test(packs) ? resolve(packs,'../..') : packs;
  for (const root of [game,resolve(import.meta.dirname,'..')]) {
    const path = relative(root,realpathSync(directory));
    check(isAbsolute(path) || path === '..' || path.startsWith('..'+sep),
      'Choose a location outside the game and source tree');
  }
}

function extract(archive, file, output) {
  // The output root must be new. Reject Windows devices, stream names, path
  // traversal and trailing aliases. Never overwrite a case-colliding entry.
  const parts = file.path.split('/');
  for (const part of parts) {
    check(part && !/[<>:"\\|?*\x00-\x1f]|[. ]$/.test(part) &&
      !/^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)/i.test(part),'unsafe filename');
  }
  const target = join(output,...parts);
  mkdirSync(dirname(target),{recursive:true});
  const handle = openSync(target,'wx');
  try {
    try {
      for (const block of archive.chunks(file)) writeFileSync(handle,block);
    } finally { closeSync(handle); }
  } catch (error) {
    unlinkSync(target);
    throw error;
  }
}

export function visit(folder, prefix, output) {
  const packs = packNames(folder);
  for (const name of readdirSync(folder))
    if (/\.pak$/i.test(name) && !packs.includes(name)) print({ignored:name,reason:'outside base pack pattern'});
  check(packs.length,'no Windows base game packs found');
  if (output) {
    checkDestination(folder,dirname(resolve(output)));
    mkdirSync(output);
  }
  const totals = {matched:0,bytes:0,encrypted:0,unsupported:0,failed:0,failedPacks:0,extracted:0};
  const languages = [];
  for (const pack of packs) {
    let archive;
    try {
      archive = new Archive(folder,[pack]);
      const counts = {pack,entries:archive.files.size,matched:0,bytes:0};
      for (const file of archive.files.values()) {
        const {path,codec,length,encrypted} = file;
        const language = path.match(/^Frostpunk2\/Content\/Localization\/Game\/([^/]+)\/Game\.locres$/);
        if (language && !encrypted) languages.push(language[1]);
        if (prefix && prefix !== '--all' && !path.startsWith(prefix)) continue;
        counts.matched++;
        totals.matched++;
        counts.bytes += length;
        totals.bytes += length;
        if (encrypted || !['None','Oodle','Zlib'].includes(codec)) {
          const reason = encrypted ? 'encrypted' : 'unsupported';
          totals[reason]++;
          print({pack,path,codec,skipped:reason});
        } else if (output) {
          try { extract(archive,file,output); totals.extracted++; }
          catch (error) {
            if (error.code === 'ENOSPC') throw error;
            print({pack,path,error:error.message});
            totals.failed++;
          }
        } else if (prefix) print({pack,path,codec,length});
      }
      print(counts);
    } catch (error) {
      if (error.code === 'ENOSPC') throw error;
      print({pack,error:error.message});
      totals.failedPacks++;
    } finally { archive?.close(); }
  }
  print({...totals,languages:languages.sort()});
  if (!totals.matched || totals.failedPacks || output && totals.extracted !== totals.matched)
    process.exitCode = 1;
}
