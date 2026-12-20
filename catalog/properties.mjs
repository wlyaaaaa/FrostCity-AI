/** Sparse unversioned properties. Only declarations present in a cooked class are used.
 * Unknown native layouts stop that object. No guessed field names or extrapolated defaults.
 */
import { Reader, check } from './archive.mjs';
import { gamePath, packageData } from './package.mjs';

export function header(r) {
  let index = 0, bits = 0, fragment;
  const entries = [];
  do {
    fragment = r.take(2).readUInt16LE();
    index += fragment & 127;
    for (let j = fragment >>> 9; j; --j) {
      entries.push({index:index++, bit:fragment & 128 ? bits++ : -1});
    }
  } while (!(fragment & 256));
  const mask = r.take(bits <= 8 ? Number(bits > 0) : bits <= 16 ? 2 : Math.ceil(bits / 32) * 4);
  for (const item of entries)
    item.zero = item.bit >= 0 && !!(mask[item.bit >> 3] & (1 << (item.bit & 7)));
  return entries;
}

function definition(pkg, e) {
  const r = new Reader(pkg.body(e), 4);
  const fields = header(r);
  // A blueprint may have a component list and an event graph before UStruct.
  // Widget classes have their own layout. Only use an exact, unique parent
  // and list of child exports as the start of a widget declaration table.
  if (e.type === 'WidgetBlueprintGeneratedClass') {
    const children = pkg.exports.flatMap((x,i) => pkg.ref(x.outer) === e &&
      x.type === 'Function' ? [i + 1] : []);
    const positions = [];
    const parent = Buffer.alloc(4);
    parent.writeInt32LE(e.parent);
    for (let p = r.p; (p = r.b.indexOf(parent,p)) !== -1; ++p) {
      if (p < 4 || p + 12 + 4 * children.length > r.b.length ||
          r.b.readInt32LE(p - 4) || r.b.readInt32LE(p + 4) !== children.length) continue;
      const list = new Set(children);
      for (let j = 0; j < children.length; ++j) list.delete(r.b.readInt32LE(p + 8 + 4*j));
      if (!list.size) positions.push(p - 4);
    }
    check(positions.length === 1, 'widget class layout');
    r.p = positions[0];
  } else for (const f of fields) {
    if (f.zero) continue;
    if ([2,3,4].includes(f.index)) r.take(4 * r.u32());
    else if ([7,8,9].includes(f.index)) r.take(4);
    else throw Error('class header');
  }
  r.take(4);
  check(r.i32() === e.parent, 'class parent mismatch');
  r.take(r.u32() * 4);
  const count = r.u32();
  check(count <= 10000, 'declaration count');
  const name = () => pkg.name(r.i32(), r.i32());
  function field() {
    const type = name(), key = name();
    check(type.endsWith('Property'), 'property layout');
    r.take(4);
    check(r.i32() === 1, 'fixed size property array');
    r.take(4 + 8 + 2);
    name();
    r.take(1);
    const f = {type, key};
    switch (type) {
      case 'ArrayProperty': case 'SetProperty': f.inner = field(); break;
      case 'MapProperty': f.mapKey = field(); f.inner = field(); break;
      case 'ClassProperty': case 'SoftClassProperty': r.take(4); f.ref = pkg.ref(r.i32())?.name; break;
      case 'ByteProperty': case 'StructProperty': case 'ObjectProperty': case 'SoftObjectProperty':
      case 'InterfaceProperty': case 'DelegateProperty': case 'MulticastInlineDelegateProperty':
      case 'MulticastDelegateProperty': f.ref = pkg.ref(r.i32())?.name; break;
      case 'EnumProperty': f.ref = pkg.ref(r.i32())?.name; f.inner = field(); break;
      case 'BoolProperty': r.take(6); break;
      case 'NameProperty': case 'IntProperty': case 'Int64Property': case 'DoubleProperty':
      case 'FloatProperty': case 'StrProperty': case 'TextProperty': break;
      default: throw Error('unrecognized declaration ' + type);
    }
    return f;
  }
  return Array.from({length:count}, field);
}

export function resolver(archive) {
  const cache = new Map();
  return function lookup(pkg, object, depth = 0) {
    check(depth < 32, 'class hierarchy');
    const cls = pkg.ref(object.classId);
    const path = object.classId > 0 ? pkg.path : gamePath(pkg.ref(cls.outer)?.name);
    check(path, 'missing class package');
    const id = path + '#' + cls.name;
    if (cache.has(id)) return cache.get(id);
    const source = path === pkg.path ? pkg : packageData(archive, path);
    const e = source.exports.find(v => v.name === cls.name);
    check(['BlueprintGeneratedClass','WidgetBlueprintGeneratedClass'].includes(e?.type), 'unsupported class');
    const fields = definition(source, e);
    if (source.ref(e.parent)?.name.endsWith('_C')) {
      // Parent declarations follow locally added fields in the sparse stream.
      try { fields.push(...lookup(source, {classId:e.parent}, depth + 1)); }
      catch { /* A missing parent is reported if the stream reaches it. */ }
    }
    cache.set(id, fields);
    return fields;
  };
}

export function decode(pkg, object, b, fields) {
  const r = new Reader(b, object.name.startsWith('Default__') ? 0 : 4);
  const fname = () => pkg.name(r.i32(), r.i32());
  function structure(kind) {
    if (kind === 'GameplayTagContainer') {
      const n = r.u32();
      check(n < 10000, 'tag count');
      return Array.from({length:n}, fname);
    }
    if (kind === 'GameplayTagQuery') {
      const list = header(r).filter(f => !f.zero);
      const result = {};
      for (const {index} of list) {
        if (index === 0) result.version = r.byte();
        else if (index === 1) {
          const count = r.u32();
          check(count < 10000, 'query tag count');
          result.tags = Array.from({length:count}, () => structure('GameplayTag'));
        } else if (index === 2) r.take(r.u32());
        else if (index === 3 || index === 4) result[index === 3 ? 'label' : 'expression'] = r.string();
        else throw Error('unknown query member');
      }
      return result;
    }
    const list = header(r).filter(f => !f.zero);
    if (kind === 'PointerToUberGraphFrame' || kind === 'TimerHandle') {
      check(!list.length, 'nonempty handle');
      return null;
    }
    if (kind === 'Transform') {
      for (const {index} of list) {
        check(index < 3, 'transform member');
        r.take(index ? 24 : 32);
      }
      return {skipped:'transform'};
    }
    check(!list.length || list.length === 1 && list[0].index === 0, 'unsupported ' + kind);
    if (kind === 'PXGameTime') {
      const ticks = list.length ? r.i32() : 0;
      return {ticks, weeks:ticks / 1680};
    }
    if (kind === 'GameplayTag' || kind === 'PXAffinityEntry') return list.length ? fname() : null;
    throw Error('unsupported struct ' + kind);
  }
  function value(f, inContainer = false) {
    switch (f.type) {
      case 'ByteProperty': return f.ref && inContainer ? fname() : r.byte();
      case 'BoolProperty': {
        const v = r.byte();
        check(v <= 1, 'boolean');
        return !!v;
      }
      case 'MulticastInlineDelegateProperty': check(!r.i32(), 'delegate'); return [];
      case 'IntProperty': return r.i32();
      case 'Int64Property': return r.take(8).readBigInt64LE().toString();
      case 'DoubleProperty': case 'FloatProperty': {
        const n = f.type === 'DoubleProperty' ? r.take(8).readDoubleLE() : r.take(4).readFloatLE();
        check(Number.isFinite(n), 'non-finite number');
        return n;
      }
      case 'SoftObjectProperty': case 'SoftClassProperty': return [fname(), fname(), r.string()];
      case 'NameProperty': return fname();
      case 'StrProperty': return r.string();
      case 'TextProperty': {
        r.take(4);
        const history = r.byte();
        if (history === 255) return r.i32() ? r.string() : null;
        check(history === 0, 'text history');
        const ns = r.string(), key = r.string();
        r.string();
        return {ns, key};
      }
      case 'EnumProperty': return value(f.inner);
      case 'ClassProperty': case 'ObjectProperty': case 'InterfaceProperty': {
        const j = r.i32();
        if (!j) return null;
        check(pkg.ref(j), 'object reference');
        return pkg.ref(j).name;
      }
      case 'ArrayProperty': case 'SetProperty': case 'MapProperty': {
        const removed = [];
        if (f.type !== 'ArrayProperty') {
          const count = r.u32();
          check(count <= 50000 && count <= b.length - r.p, 'container removals');
          for (let i = 0; i < count; ++i) removed.push(value(f.mapKey ?? f.inner, true));
        }
        const n = r.u32();
        check(n <= 50000 && n <= b.length - r.p, 'container count');
        const entries = Array.from({length:n}, () => f.mapKey ?
          [value(f.mapKey,true), value(f.inner,true)] : value(f.inner,true));
        return removed.length ? {removed,entries} : entries;
      }
      case 'StructProperty': return structure(f.ref);
      default: throw Error('unknown ' + f.type);
    }
  }
  const rows = [];
  for (const {index, zero} of header(r)) {
    const f = fields[index], at = r.p;
    if (!f) return {rows, stop:'inherited or native field ' + index};
    try {
      const data = zero ? {zeroMasked:true} : value(f);
      rows.push({at, index, key:f.key, type:f.ref || f.type, value:JSON.stringify(data)});
    } catch (e) { return {rows, stop:f.key + ' / ' + e.message}; }
  }
  return {rows, stop:null};
}
