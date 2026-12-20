/** Index the distributed mechanics handbook, with a citation for each section. */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';

export function handbook(folder = join(import.meta.dirname,'../docs/mechanics')) {
  if (!existsSync(folder)) return [];
  return readdirSync(folder).filter(f=>/\.md$/i.test(f) && !/^README\.md$/i.test(f))
    .sort().map(f=>({path:'docs/mechanics/'+f,body:readFileSync(join(folder,f),'utf8')}));
}

export function* sections({path,body}) {
  const lines = body.replace(/^\uFEFF/,'').split(/\r?\n/);
  const titles = [];
  let start = 0, fence = '';
  for (let i=0; i<=lines.length; ++i) {
    const line = lines[i] ?? '';
    const marker = line.match(/^ {0,3}(\x60{3,}|~{3,})/)?.[1];
    if (marker) {
      if (!fence) fence = marker;
      else if (marker.startsWith(fence)) fence = '';
    }
    const heading = !fence && line.match(/^(#{1,2})\s+(.+)$/);
    if (!heading && i<lines.length) continue;
    const text = lines.slice(start,i).join('\n').trim();
    if (text) {
      yield {kind:'guide',id:path+'#L'+(start+1),name:titles.filter(Boolean).join(' / ') || path,
        brief:text,priority:15,detail:{source:'handbook',path,line:start+1}};
    }
    if (heading) {
      titles.length = heading[1].length;
      titles[titles.length-1] = heading[2].trim();
      start = i;
    }
  }
}
