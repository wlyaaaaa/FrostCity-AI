/** A research outcome can itself carry conditions, actions and modifiers.
 * Consumers check an outcome or an unlock key by object reference. Neither
 * a package import nor a parent condition by itself establishes availability. */
import { Reader, check } from './archive.mjs';
import { actionList, header } from './properties.mjs';
import { gamePath } from './package.mjs';

function list(r,read) {
  const n = r.u32();
  check(n <= (r.b.length-r.p)/4,'array count');
  return Array.from({length:n},read);
}

function imported(pkg,r,type) {
  const idx = r.i32(), ref = pkg.ref(idx);
  check(idx<0 && ref?.type===type && !ref.name.startsWith('Default__'),'import type');
  const path = gamePath(pkg.ref(ref.outer)?.name);
  check(path,'package path');
  return {asset:ref.name,type,path};
}

function text(r,data,field) {
  r.take(4);
  const history = r.byte();
  if (history===255) {
    if (r.i32()) data[field] = r.string();
  } else {
    check(history===0,'text history');
    const ns = r.string(), key = r.string();
    data[field+'Key'] = ns ? {ns,key} : key;
    data[field] = r.string();
  }
}

function layout(r,expected) {
  check(header(r).map(v=>v.zero ? 'zero' : v.index).join()===expected,'nested layout');
}

function actionDetails(pkg,action) {
  const r = new Reader(pkg.body(pkg.ref(action.idx)),4);
  let detail;
  if (action.type==='PXChangeStateAffinityAction') {
    layout(r,'0');
    check(!r.u32(),'affinity removals');
    const changes = list(r,()=>{
      layout(r,'0');
      const axis = pkg.name(r.i32(),r.i32());
      layout(r,'0');
      check(!r.u32(),'bucket removals');
      const buckets = list(r,()=>({bucket:imported(pkg,r,'PXAffinityBucket').asset,amount:r.i32()}));
      return {axis,buckets};
    });
    detail = {changes};
  } else if (action.type==='PXSetStatusAction') {
    layout(r,'0,2');
    detail = {status:imported(pkg,r,'PXStatusType').asset,slot2:r.byte()};
  } else return;
  check(r.p===r.b.length-4 && !r.u32(),'action boundary');
  Object.assign(action,detail);
}

// These attribute rows belong to the displayed explanation. Preserve their
// values independently of what the linked action actually applies.
function display(pkg,r) {
  const read = type=>imported(pkg,r,type).asset;
  layout(r,'0,1,2,7');
  const order = read('PXSortOrderType'), mode = read('PXValueDisplayModeGroup'), sign = read('PXValueSignGroup');
  const rows = list(r,()=>{
    layout(r,'0,1,2,3,4');
    const ability = read('PXAbility'), slot1 = r.i32(), category = read('PXAttributeCategory');
    const type = pkg.ref(r.b.readInt32LE(r.p))?.type;
    check(['PXResource','PXAttributeType'].includes(type),'attribute type');
    const target = read(type), amount = r.take(4).readFloatLE();
    check(Number.isFinite(amount),'attribute amount');
    return {ability,slot1,category,type,target,amount};
  });
  return {order,mode,sign,rows};
}

function outcome(pkg,obj,r,fields) {
  const data = {};
  const children = pattern=>list(r,()=>{
    const idx = r.i32(), child = pkg.ref(idx);
    check(idx>0 && child && pkg.ref(child.outer)===obj && pattern.test(child.type),'outcome child');
    return {idx,type:child.type};
  });
  for (const {index,zero} of fields) {
    check(!zero,'unexpected masked field');
    switch (index) {
      case 0: text(r,data,'title'); break;
      case 1: data[data.title ? 'rawTitle' : 'title'] = r.string(); break;
      case 2: text(r,data,'description'); break;
      case 3: data[data.description ? 'rawDescription' : 'description'] = r.string(); break;
      case 4: data.statistics = list(r,()=>imported(pkg,r,'PXStatistic').asset); break;
      case 5: layout(r,'0'); data.affinity = pkg.name(r.i32(),r.i32()); break;
      case 6: data.modifiers = children(/^PX(Timed)?Modifier$/); break;
      case 7:
        data.actions = actionList(pkg,obj,r);
        for (const action of data.actions) {
          try { actionDetails(pkg,action); } catch { /* Preserve the validated action link. */ }
        }
        break;
      case 8: data.requirements = children(/Requirement$/); break;
      case 9: text(r,data,'detail'); break;
      case 10: data.display = display(pkg,r); break;
      case 11: data.label = r.string(); break;
      case 12: data.decal = imported(pkg,r,'MaterialInstanceConstant').asset; break;
      case 13: r.take(16); break; // diagram geometry
      case 15: suffix(r); break;
      default: throw Error('outcome field');
    }
  }
  return data;
}

function suffix(r) {
  check(r.u32()===128,'asset trailer');
  r.take(128);
}

// Resolve each enclosing group via its actual list, keeping siblings and
// raw operator codes. A condition on a modifier is not a building prerequisite.
function ancestry(pkg,obj) {
  const owner = obj.outer, groups = [];
  let root = pkg.exports.indexOf(obj)+1, container = owner, parent = pkg.ref(owner);
  while (parent?.type==='PXCompositeRequirement') {
    check(groups.length<pkg.exports.length,'cyclic requirement');
    const r = new Reader(pkg.body(parent),4), fields = header(r);
    const has = slot=>fields.some(f=>f.index===slot && !f.zero);
    check(has(1),'missing group');
    const operator = has(0) ? r.byte() : null;
    const children = list(r,()=>r.i32());
    check(children.includes(root) && children.every(i=>i>0 && pkg.ref(i)?.outer===container),'group member');
    groups.push({idx:container,operator,children});
    root = container;
    container = parent.outer;
    parent = pkg.ref(container);
  }
  check(parent && root>0,'missing container');
  return {owner,root,container,containerType:parent.type,groups:groups.length ? groups : undefined};
}

// Pack-specific maps are separate from the topic's base outcomes. The two
// map roles and the order of the condition lists do not imply precedence.
function injection(pkg,obj,r,fields) {
  const rows = [];
  const ref = type=>imported(pkg,r,type).asset;
  for (const {index:slot,zero} of fields) {
    check(!zero && slot<=1 && !r.u32(),'research injection map');
    const topics = new Set();
    for (let n=r.u32(); n; --n) {
      const at = r.p, topic = ref('PXResearchTopic'), value = {topic,slot};
      check(!topics.has(topic),'duplicate injection');
      topics.add(topic);
      if (slot===0) {
        layout(r,'0');
        value.outcomes = list(r,()=>ref('PXResearchOutcome'));
      } else {
        layout(r,'0,1,2,3,4,5');
        check(!r.u32(),'resource removals');
        value.resources = Object.fromEntries(list(r,()=>[ref('PXResource'),r.i32()]));
        check(!r.u32() && !r.u32(),'unsupported research overrides');
        value.requirementLists = Array.from({length:4},()=>list(r,()=>{
          const idx = r.i32(), child = pkg.ref(idx);
          check(idx>0 && child?.type.endsWith('Requirement') && pkg.ref(child.outer)===obj,'injected condition');
          return idx;
        }));
      }
      rows.push([at,'research-injection',value]);
    }
  }
  return rows;
}

function decode(pkg,obj,b) {
  const r = new Reader(b,4), fields = header(r), at = r.p;
  const {type} = obj;
  const rows = [];
  if (type==='PXResearchOutcome') {
    rows.push([at,'research-outcome',outcome(pkg,obj,r,fields)]);
  } else if (type==='PXResearchInjectionSetup') {
    rows.push(...injection(pkg,obj,r,fields));
  } else if (type==='PXUnlockType') {
    const data = {key:obj.name};
    for (const {index,zero} of fields) {
      check(!zero,'masked key');
      if (index===3) { suffix(r); continue; }
      check(index<2,'unlock key');
      text(r,data,index ? 'description' : 'title');
    }
    rows.push([at,'unlock-key',data]);
  } else {
    if (fields[0]?.index!==0 || fields[0].zero) return [];
    const data = ancestry(pkg,obj);
    const isAction = type==='PXSetUnlockAction';
    const kind = isAction ? 'unlock-action' : 'unlock-check';
    const target = type==='PXResearchOutcomeRequirement' ? 'PXResearchOutcome' : 'PXUnlockType';
    Object.assign(data,imported(pkg,r,target));
    for (const {index,zero} of fields.slice(1)) {
      if (index===1) data.flag = zero ? 0 : r.byte();
      else if (index===2 && !isAction && !zero) text(r,data,'text');
      else throw Error('unlock link');
    }
    rows.push([at,kind,data]);
  }
  const guid = r.u32();
  check((guid===0 || guid===1) && r.p+guid*16===b.length,'object boundary');
  return rows;
}

// Direct calls only. Match all arguments through EX_EndFunctionParms.
// Keep field references separate from constants, even for quest amounts.
function call(pkg,b,at,fn) {
  const r = new Reader(b,at+5), owner = pkg.ref(fn.outer)?.name;
  const field = ()=>{
    const opcode = r.byte();
    if (opcode===0x17) return {self:true};
    check(opcode<=1 && r.u32()===1,'variable');
    const name = pkg.name(r.i32(),r.i32()), idx = r.i32();
    check(pkg.ref(idx),'variable owner');
    return {field:name,idx};
  };
  const literal = type=>{
    const targetAt = r.p;
    check(r.byte()===0x20,'object constant');
    return {targetAt,...imported(pkg,r,type)};
  };
  const callee = fn.name;
  if (owner==='PXUnlockUtils' && (callee==='SetUnlockActive' || callee==='IsUnlockActive')) {
    if (callee==='SetUnlockActive') field();
    field();
    const target = literal('PXUnlockType');
    let active;
    if (callee==='SetUnlockActive') {
      const code = r.byte();
      check(code===0x27 || code===0x28,'boolean');
      active = code===0x27;
    }
    if (r.byte()===0x16) return [at,'unlock-call',{callee,...target,active}];
  } else if (owner==='PXQuestUtils' && callee==='AddResourceQuestObjective') {
    field(); field();
    const readText = ()=>{
      if (b[r.p]!==0x29) return field();
      r.byte();
      const history = r.byte(), text = {};
      check(history<=1,'text literal');
      if (history) for (let i=0;i<3;i++) {
        check(r.byte()===0x1f,'string literal');
        const end = b.indexOf(0,r.p);
        check(end>=0,'string boundary');
        if (i===1) text.key = b.toString('utf8',r.p,end);
        r.p = end+1;
      }
      return history ? text : undefined;
    };
    const title = readText(), detail = readText();
    const city = field(), resource = b[r.p]===0x20 ? literal('PXResource') : field();
    const amountAt = r.p, amount = b[r.p]===0x1d ? (r.byte(),r.i32()) : field();
    if (r.byte()===0x28 && r.byte()===0x24) {
      const mode = r.byte();
      if (r.byte()===0x2a && r.byte()===0x16)
        return [at,'quest-resource-call',{callee,title,detail,city,resource,amountAt,amount,mode}];
    }
  }
}

export function* unlocks(pkg,obj,b) {
  if (obj.type==='Function') {
    for (let i=0;(i=b.indexOf(0x68,i))>=0 && i+5<=b.length;i++) {
      const fn = pkg.ref(b.readInt32LE(i+1));
      if (fn?.type!=='Function') continue;
      try {
        const row = call(pkg,b,i,fn);
        if (row) yield row;
      } catch { /* Unsupported call argument. */ }
    }
    return;
  }
  if (!/^PX(ResearchOutcome(Requirement)?|ResearchInjectionSetup|Unlock(Type|Requirement)|SetUnlockAction)$/.test(obj.type)) return;
  try { yield* decode(pkg,obj,b); }
  catch { /* Retain independent references when the complete layout is unknown. */ }
}
