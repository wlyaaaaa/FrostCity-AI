import { content } from './package.mjs';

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

// Index every package header. Select payloads by exported class across the
// base game and DLC, including types without a standard filename prefix.
export function selected(path, type) {
  return path.startsWith(content) && (
    /^(PX|Elb|Input|UserDefined|Curve)/.test(type) ||
    /(DataTable|CurveTable|_C)$/.test(type) ||
    /^(Widget)?BlueprintGeneratedClass$/.test(type) ||
    type === 'LevelSequence'
  );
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
      for (const [name, kind] of names) pending.push([id, name, kind]);
    },
    save(write) {
      for (const [id, name, kind] of pending) {
        const target = ids.get(name);
        if (target) write(id, target, kind);
      }
    }
  };
}
