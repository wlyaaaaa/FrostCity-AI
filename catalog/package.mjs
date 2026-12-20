/** FP2 1.7 cooked package and locres v3 metadata. No extraction of script bodies. */
import { Reader, check } from './archive.mjs';

export const content = 'Frostpunk2/Content/';
export const companion = path => path.slice(0, path.lastIndexOf('.')) + '.uexp';
export const short = path => path.slice(path.lastIndexOf('/') + 1, path.lastIndexOf('.'));
export const gamePath = name => name?.startsWith('/Game/') ? content + name.slice(6) + '.uasset' : null;

export function metadata(b) {
  const int = i => b.readInt32LE(i);
  check(int(0) === -1641380927 && int(4) === -8 && int(28) === b.length && int(32) > 0,
        'unsupported package summary');
  const p = 36 + int(32), imports = [], exports = [], names = [];
  const oi = int(p + 40), oe = int(p + 32), end = int(p + 44);
  check(oi + 32 * int(p + 36) === oe && oe + 96 * int(p + 28) === end, 'unexpected table sizes');
  const r = new Reader(b, int(p + 8));
  for (let i = 0; i < int(p + 4); ++i) {
    names.push(r.string());
    r.take(4);
  }
  function name(index, n = 0) {
    check(index >= 0 && index < names.length && n >= 0, 'invalid name index');
    return names[index] + (n ? '_' + (n - 1) : '');
  }
  const fname = i => name(int(i), int(i + 4));
  for (let i = oi; i < oe; i += 32) {
    imports.push({type:fname(i + 8), outer:int(i + 16), name:fname(i + 20)});
  }
  const ref = n => n < 0 ? imports[-n - 1] : exports[n - 1];
  for (let i = oe; i < end; i += 96) {
    exports.push({classId:int(i), parent:int(i + 4), templateId:int(i + 8), outer:int(i + 12), name:fname(i + 16),
                  size:int(i + 28), offset:int(i + 36) - b.length});
  }
  for (const e of exports) e.type = ref(e.classId)?.name ?? '';
  const packageName = b.toString('utf8', 36, 35 + int(32));
  return {names, imports, exports, ref, name, packageName};
}

// A sparse override can point to another package's nested default object.
// Preserve its full owner chain. Class names or leaf names alone can collide.
export function archetype(pkg, object) {
  const idx = object.templateId;
  if (!(idx<0)) return;
  const chain = [];
  for (let ref=pkg.ref(idx); ref && chain.length<32; ref=pkg.ref(ref.outer)) {
    if (ref.type === 'Package') {
      const path = gamePath(ref.name);
      if (path && chain.length) return {idx,path,chain:chain.reverse()};
      return;
    }
    chain.push({name:ref.name,type:ref.type});
  }
}

export function packageData(archive, path) {
  const info = metadata(archive.read(path));
  let data;
  function body(e) {
    data ??= archive.read(companion(path));
    check(e.offset >= 0 && e.size >= 0 && e.offset + e.size <= data.length, 'invalid export range');
    return data.subarray(e.offset, e.offset + e.size);
  }
  return {...info, body, path};
}

export function dictionary(b) {
  check(b[16] === 3, 'expected locres version 3');
  const r = new Reader(b, 17), start = r.u64();
  r.p = start;
  const texts = Array.from({length:r.u32()}, () => {
    const s = r.string();
    r.take(4);
    return s;
  });
  check(r.p === b.length, 'locres string table length');
  r.p = 25;
  const count = r.u32(), result = new Map();
  for (let i = r.u32(); i; --i) {
    r.take(4);
    const ns = r.string();
    for (let j = r.u32(); j; --j) {
      r.take(4);
      const key = r.string(), hash = r.u32(), text = texts[r.u32()];
      check(text !== undefined, 'bad localization index');
      result.set(ns + '|' + key, {ns, key, hash, text});
    }
  }
  check(r.p === start && result.size === count, 'locres key count');
  return result;
}

// Ordinary, empty-namespace, history-base FText records.
function keyAt(b, i) {
  if (i < 0 || i + 51 > b.length || b.readUInt32LE(i) || b[i + 4] ||
      b.readInt32LE(i + 5) !== 1 || b[i + 9] || b.readInt32LE(i + 10) !== 33 || b[i + 46]) return;
  const key = b.toString('ascii', i + 14, i + 46);
  if (/^[0-9A-F]{32}$/.test(key)) return key;
}

// Inline localized text in a widget or a script can use a different encoding.
// Record the empty-namespace key and its byte position, not its source string.
export function* literalKeys(b) {
  for (const match of b.toString('latin1').matchAll(/\x1f([0-9A-F]{32})\0\x1f\0/g))
    yield {key:match[1],at:match.index + 1};
}

export function* mentions(b) {
  const head = Buffer.from([33, 0, 0, 0]);
  for (let p = 0; (p = b.indexOf(head, p)) !== -1; ++p) {
    const key = keyAt(b, p - 10);
    if (key) yield {key, at:p - 10};
  }
}

export function choices(b, type) {
  // These are individual choices, not an array on a containing event.
  if (type === 'PXAdditionalChoiceType') {
    const title = mentions(b).next().value;
    return title ? [{...title,kind:'additional-choice'}] : [];
  }
  if (type.endsWith('Dialog') || type === 'PXModal') {
    const hits = [];
    for (const {at} of mentions(b)) {
      if (at < 4) continue;
      const n = b.readInt32LE(at - 4), slots = [];
      if (n < 1 || n > 32) continue;
      let p = at;
      while (slots.length < n) {
        const key = keyAt(b, p);
        if (!key) break;
        slots.push({at:p, key, kind:'dialog-array'});
        const len = b.readInt32LE(p + 47);
        p += 51 + Math.max(len, -2 * len);
      }
      if (slots.length === n && [136,140].includes(b.length - p) && b.readInt32LE(b.length - 136) === 128)
        hits.push(slots);
    }
    return hits.length === 1 ? hits[0] : [];
  }
  const dilemma = type.endsWith('DilemmaType');
  if (!dilemma && !/(Lens|Chorister|Ghost)$/.test(type)) return [];
  const sig = dilemma ? /\x80\x1d[\x20\x30\x38\xa0\xb0\xb8]\0/g : /\x80\x19\x40\0/g;
  const offsets = Array.from(b.toString('latin1').matchAll(sig), m => m.index);
  if (!offsets.length || offsets[0] < 4 || b.readInt32LE(offsets[0] - 4) !== offsets.length) return [];
  const rows = offsets.map(at => ({at, key:keyAt(b, at + 4) ?? null, kind:dilemma ? 'dilemma-array' : 'message-array'}));
  return rows.every(s => s.key || b[s.at + 8] === 255) ? rows : [];
}
