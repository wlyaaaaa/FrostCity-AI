// Some maps have an actor with the same name as their world. A few media
// packages have a single top-level export whose name differs from the file.
export function primary(exports, path, asset) {
  if (path.endsWith('.umap')) return exports.find(e => e.type === 'World');
  const match = exports.find(e => e.name === asset || e.name === asset + '_C') ??
                exports.find(e => e.name.toLowerCase() === asset.toLowerCase());
  if (match) return match;
  const roots = exports.filter(e => !e.outer);
  return roots.length === 1 ? roots[0] : undefined;
}

// A level, plugin or media package can own a gameplay object or a function.
// Select by all exports, independently of the mount and the primary asset.
export function selected(exports) {
  return exports.some(({type}) =>
    /^(PX|Elb|Input|UserDefined|Curve)/.test(type) ||
    /(DataTable|CurveTable|BlueprintGeneratedClass|_C)$/.test(type) ||
    ['World','Function','LevelSequence'].includes(type));
}

// Candidate top-level soft paths are two FNames plus an empty subobject
// string. Validate the package leaf against the object (or generated class)
// and keep the suffix of each FName. A matching name alone is weaker.
export function* softPaths(m, b) {
  for (let at=0; at+20<=b.length; ++at) {
    if (b[at+16] || b.readInt32LE(at+16)) continue;
    const i=b.readInt32LE(at), j=b.readInt32LE(at+8);
    if (!m.names[i]?.startsWith('/') || !m.names[j] || m.names[i].startsWith('/Script/')) continue;
    const a=b.readInt32LE(at+4), n=b.readInt32LE(at+12);
    if (a<0 || n<0) continue;
    const path=m.name(i,a), name=m.name(j,n);
    if (!path.endsWith('/'+name) && !(name.endsWith('_C') && path.endsWith('/'+name.slice(0,-2)))) continue;
    yield [at,{package:path,name}];
    at+=19;
  }
}

// Resolve the cooked package names after all headers have been read. Plugin
// mounts can differ from directory names, and a target can be a map.
export function packageLinks() {
  const ids = new Map(), pending = [];
  return {
    collect(id, m) {
      const own = m.packageName.toLowerCase();
      ids.set(own, ids.has(own) ? null : id);
      const names = new Map();
      for (const name of m.names) {
        if (name.startsWith('/') && !name.startsWith('/Script/')) names.set(name.toLowerCase(), 'name');
      }
      // A numbered FName stores its suffix separately. The bare stem in the
      // name table does not establish another link to an unnumbered package.
      const imports = m.imports.filter(e => e.type === 'Package').map(e => e.name.toLowerCase());
      for (const name of [own, ...imports]) names.delete(name.replace(/_\d+$/, ''));
      for (const name of imports) if (!name.startsWith('/script/')) names.set(name, 'import');
      names.delete(own);
      pending.push([id,names]);
      return names;
    },
    save(write) {
      for (const [id,names] of pending) for (const [name,kind] of names) {
        const target = ids.get(name);
        if (target && target!==id) write(id, target, kind);
      }
    }
  };
}
