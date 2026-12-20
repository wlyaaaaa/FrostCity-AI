/** Typed inputs to native predefined-modifier calls. Retain expressions, not script bodies. */
import { Reader, check } from './archive.mjs';
import { gamePath } from './package.mjs';
import { header } from './properties.mjs';

const methods = new Map([
  ['SetPredefinedModifierActive','set'], ['SetPredefinedModifierActiveManualTarget','targeted'],
  ['DeactivatePredefinedModifierCompletly','clearAll'], ['IsPredefinedModifierActive','check']
]);

function argument(pkg,r,depth=0) {
  check(depth<8,'nested argument');
  const code = r.byte(), next = ()=>argument(pkg,r,depth+1);
  if (code===0x17) return {self:true};
  if (code===0x27 || code===0x28) return code===0x27;
  if (code===0x1d) return r.i32();
  if (code===0x24) return r.byte();
  if (code===0x20) {
    const ref = pkg.ref(r.i32()), path = gamePath(pkg.ref(ref?.outer)?.name);
    check(ref?.type==='PXPredefinedModifier' && path,'literal modifier');
    return {asset:ref.name,path};
  }
  if (code===0 || code===1) {
    check(r.i32()===1,'field path');
    const name = pkg.name(r.i32(),r.i32()), owner = pkg.ref(r.i32());
    check(owner,'field owner');
    return {[code ? 'field' : 'local']:name,owner:owner.name};
  }
  if (code===0x19) {
    const context = next();
    check(r.u32()===9 && r.i32()===1,'context member');
    const name = pkg.name(r.i32(),r.i32()), owner = pkg.ref(r.i32()), member = next();
    check(owner && member.field===name && member.owner===owner.name,'member mismatch');
    return {context,...member};
  }
  if (code===0x69) {
    const n = r.take(2).readUInt16LE(), end = r.u32(), by = next();
    check(n>0 && n<=(r.b.length-r.p)/6,'switch size');
    const cases = Array.from({length:n},()=>{
      const is = next();
      check(r.u32()<=end,'case boundary');
      return {is,value:next()};
    });
    return {by,cases,fallback:next()};
  }
  throw Error('unsupported argument');
}

function parseCall(pkg,method,operation,r) {
  const read = ()=>argument(pkg,r);
  const context = operation==='check' ? undefined : read();
  const nation = read(), modifier = read();
  const target = operation==='targeted' ? read() : undefined;
  const active = ['set','targeted'].includes(operation) ? read() : undefined;
  check(r.byte()===0x16 && nation && modifier,'call arguments');
  return {method,operation,context,nation,modifier,target,active};
}

// JumpIfNot / PopExecutionFlowIfNot, followed by the nation lookup and the
// request itself. This proves a local true edge, not a complete execution path.
function immediateGuard(pkg,obj,b,i,previous) {
  if (i<47 || b[i+5]!==0x17 || b[i-25]!==0x5f || b[i-7]!==0x68 || b[i-2]!==0x17 || b[i-1]!==0x16 ||
      pkg.ref(b.readInt32LE(i-6))?.name!=='GetPlayerNation' ||
      !b.subarray(i-24,i-7).equals(b.subarray(i+6,i+23))) return;
  const at = b[i-47]===7 ? i-47 : b[i-43]===0x4f ? i-43 : null;
  const p = i-42;
  if (at===null || b[p]!==0 || b.readInt32LE(p+1)!==1 || pkg.ref(b.readInt32LE(p+13))!==obj) return;
  const guard = {at,ifTrue:argument(pkg,new Reader(b,p))};
  if (previous?.end===at && b[previous.at-18]===0x14 &&
      b.subarray(previous.at-17,previous.at).equals(b.subarray(p,p+17))) guard.checkAt=previous.at;
  return guard;
}

// GetOwner on a component immediately before a manual-target call. Both
// serialized destinations and the actual argument must refer to the same local.
function ownerSource(pkg,b,i,target) {
  const p = i-62;
  if (p<0 || !target?.local || b[p]!==0x5f || b[p+1]!==0 || b[p+18]!==0x19 ||
      ![0,1].includes(b[p+19]) || b.readInt32LE(p+36)!==10 || b[p+56]!==0x1c || b[p+61]!==0x16 ||
      !b.subarray(p+2,p+18).equals(b.subarray(p+40,p+56))) return;
  const fn = pkg.ref(b.readInt32LE(p+57));
  if (fn?.type!=='Function' || fn.name!=='GetOwner') return;
  const dest = argument(pkg,new Reader(b,p+1));
  if (dest.local===target.local && dest.owner===target.owner)
    target.getOwner = {at:p,component:argument(pkg,new Reader(b,p+19))};
}

function definition(pkg,obj,r) {
  const fields = header(r), at = r.p, slots = fields.map(f=>f.index).join();
  check(!fields.some(f=>f.zero) && /^(0,)?1(,2)?,5$/.test(slots),'predefined layout');
  if (fields[0].index===0) {
    r.take(4);
    const mode = r.byte();
    if (mode===255) { if (r.i32()) r.string(); }
    else { check(mode===0,'text mode'); r.string(); r.string(); r.string(); }
  }
  const modifier = r.i32(), child = pkg.ref(modifier);
  check(child && pkg.ref(child.outer)===obj && /^PX(Timed)?Modifier$/.test(child.type),'modifier owner');
  const slot2 = slots.includes('2') ? r.byte() : undefined;
  check(r.u32()===128 && r.p===r.b.length-132 && !r.b.readInt32LE(r.p+128),'predefined end');
  return [at,'predefined-layout',{modifier,slot2}];
}

// Missing magnitude is distinct from a zero magnitude. Keep payload descriptions
// on the parent so the effects view never promotes metadata to a measured value.
function sparsePayloads(pkg,obj) {
  const result = [];
  for (const [i,e] of pkg.exports.entries()) {
    if (!e.type.endsWith('ModifierEffect') || pkg.ref(e.outer)!==obj) continue;
    const r = new Reader(pkg.body(e),4), fields = header(r), size = r.b.length-r.p-4;
    const entry = {idx:i+1,at:r.p};
    if (!fields.length && size===0) result.push({...entry,stored:'no explicit fields'});
    if (fields.length!==1 || fields[0].zero) continue;
    const slot = fields[0].index;
    if (e.type==='PXFervorModifierEffect' && slot===2) result.push({...entry,slot,stored:'label only'});
    if (e.type==='PXEconomyRatioModifierEffect' && slot===5 && size===1)
      result.push({...entry,slot,code:r.byte()});
    if (/^PX(Generator|Deposit|District)ModifierEffect$/.test(e.type) && !slot && size===4)
      result.push({...entry,slot,rawInt32:r.i32()});
  }
  return result;
}

export function* modifierActions(pkg,obj,b) {
  if (obj.type==='Function') {
    if (!pkg.names.includes('PXPredefinedModifierUtils')) return;
    let previous;
    for (let i=b.indexOf(0x68); i>=0 && i+5<=b.length; i=b.indexOf(0x68,i+1)) {
      const ref = pkg.ref(b.readInt32LE(i+1)), operation = methods.get(ref?.name);
      if (!operation || ref.type!=='Function' || pkg.ref(ref.outer)?.name!=='PXPredefinedModifierUtils') continue;
      try {
        const r = new Reader(b,i+5), call = parseCall(pkg,ref.name,operation,r);
        call.guard = immediateGuard(pkg,obj,b,i,previous);
        ownerSource(pkg,b,i,call.target);
        previous = operation==='check' ? {at:i,end:r.p} : null;
        yield [i,'predefined-call',call];
      }
      catch { /* Unknown argument layouts are not calls with default arguments. */ }
    }
  } else try {
    if (obj.type==='PXPredefinedModifier') yield definition(pkg,obj,new Reader(b,4));
    if (obj.type==='PXModifier' || obj.type==='PXTimedModifier') {
      const entries = sparsePayloads(pkg,obj);
      if (entries.length) yield [4,'modifier-payloads',entries];
    }
  } catch { /* Keep independent links and values. */ }
}
