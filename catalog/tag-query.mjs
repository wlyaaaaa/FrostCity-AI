// Prefix token stream v0. Require the complete stream and compare its grouping
// and dictionary lookups with the cooked auto-description when one is present.
export function tagTree(bytes, tags, expression) {
  if (bytes?.[0] !== 0 || bytes[1] !== 1 || !tags) return null;
  let p = 2;
  function node(depth) {
    const code = bytes[p++], n = bytes[p++];
    const op = [null,'ANY','ALL','NONE','ANY','ALL','NONE'][code];
    if (!op || !n || depth > 32) return null;
    const args = [];
    for (let i=0; i<n; ++i) {
      const arg = code <= 3 ? tags[bytes[p++]] : node(depth+1);
      if (!arg) return null;
      args.push(arg);
    }
    return {op,args};
  }
  const tree = node(0);
  if (!tree || p !== bytes.length) return null;
  const format = x => typeof x === 'string' ? x : x.op+'('+x.args.map(format).join(',')+')';
  if (expression && format(tree) !== expression.replace(/\s/g,'')) return null;
  return tree;
}

// Supply the complete set of effective tag names, including applicable parents.
// Missing input or an unreadable query is not evidence for NONE.
export function matchTags(tree, tags) {
  if (!Array.isArray(tags) || !tags.every(x=>typeof x === 'string')) return null;
  const active = new Set(tags);
  function evaluate(x) {
    if (typeof x === 'string') return active.has(x);
    if (!Array.isArray(x?.args) || !x.args.length) return null;
    const values = x.args.map(evaluate);
    if (values.includes(null)) return null;
    if (x.op === 'ALL') return values.every(Boolean);
    if (x.op === 'ANY') return values.some(Boolean);
    if (x.op === 'NONE') return !values.some(Boolean);
    return null;
  }
  return tree && typeof tree === 'object' ? evaluate(tree) : null;
}
