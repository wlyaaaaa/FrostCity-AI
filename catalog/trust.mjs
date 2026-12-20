/** Shared trust tables. Keep native field numbers where there is no declaration. */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';

export function* trust(pkg,obj,b) {
  if (obj.outer || !['PXTrustConfig','PXTrustType'].includes(obj.type)) return;
  try {
    const r = new Reader(b,4);
    const shape = ()=>header(r).map(f=>f.index+(f.zero?'z':'')).join();
    const layout = shape();
    for (let i=0;i<2;i++) {
      r.take(4);
      check(r.byte()===0,'trust text');
      r.string(); r.string(); r.string();
    }
    const ref = type=>{
      const index = r.i32(), item = pkg.ref(index);
      check(index<0 && item?.type===type,'trust reference');
      return item.name;
    };
    const at = r.p;
    let value, kind;
    if (obj.type==='PXTrustType') {
      check(layout==='0,1,2,5,7','trust type');
      ref('PaperSprite');
      const n = r.u32();
      check(n>0 && n<=(b.length-r.p)/7,'trust levels');
      kind = 'trust-levels';
      value = {levels:Array.from({length:n},()=>{
        const row = shape();
        check(['0z,1','0,1'].includes(row),'trust level');
        return {threshold:row==='0z,1'?0:r.i32(),trait:ref('PXTraitType')};
      })};
    } else {
      check(layout==='0,1,2,3,4,5,6z,8,9,11,14','trust config');
      const rate = ()=>{
        check(shape()==='0,1','trust rate');
        const amount = r.i32();
        check(shape()==='0','trust time');
        return {amount,ticks:r.i32()};
      };
      kind = 'trust-config';
      value = {types:[ref('PXTrustType'),ref('PXTrustType')],rates:[rate(),rate()],
        slot6:0,slot8:r.take(4).readFloatLE(),curves:[ref('CurveFloat'),ref('CurveFloat')]};
    }
    check(r.u32()===128 && r.take(128) && !r.u32() && r.p===b.length,'trust suffix');
    yield [at,kind,value];
  } catch { /* Unknown native layouts are not evidence. */ }
}
