/** Structural evidence for native economy settings in the 1.7 cooked layout.
 * Read forward from the sparse header. A resource key also occurs in sets,
 * rate maps and cost maps: only the enclosing record distinguishes them.
 */
import { Reader, check } from './archive.mjs';
import { header } from './properties.mjs';

const kinds = {
  PXBuildingsInjectionSetup:'economy-injection', PXExtractionDataInjectionSetup:'economy-injection',
  PXResourceGroupInjectionSetup:'economy-injection',
  PXPredefinedAmount:'predefined-amount', PXWearLevelConfig:'wear-levels',
  PXGeneratorWearRequirement:'generator-wear-requirement', PXWearConfig:'wear-config',
  PXNationType:'nation-resources', PXResourceGroup:'resource-group',
  PXResourceAllocationGroup:'allocation-group', PXResourceAllocationConfig:'allocation-config',
  PXEconomyDynamicModifierEffectType:'dynamic-resource',
  PXEconomyResourceRatioDynamicModifierEffectType:'dynamic-resource-ratio',
  PXStockpileExchangeConfig:'stockpile-exchange', PXStockpileExchangeAction:'stockpile-offer',
  PXBuildingType:'economy-layout', PXDistrictType:'economy-layout', PXOutpostType:'economy-layout',
  PXDistrictExpansionType:'expansion-layout', PXGeneratorMode:'generator-layout',
  PXNeedFulfilmentType:'fulfilment-layout', PXResourceAllocation:'allocation-layout'
};

class Layout extends Reader {
  integerMaps = new Set();
  slots(max) {
    const slots = header(this).filter(f=>!f.zero).map(f=>f.index);
    check(slots.every(i=>i<=max), 'unknown subfield');
    return slots;
  }
  array(read) {
    const n = this.u32();
    check(n <= (this.b.length-this.p)/4, 'array length');
    return Array.from({length:n}, read);
  }
  imported(type) {
    const idx = this.i32(), ref = this.pkg.ref(idx);
    check(idx<0 && ref?.type===type, 'expected '+type);
    return ref.name;
  }
  local(suffix) {
    return this.array(()=>{
      const idx = this.i32(), ref = this.pkg.ref(idx);
      check(idx>0 && this.pkg.ref(ref?.outer)===this.owner && ref.type.endsWith(suffix), 'local '+suffix);
      return idx;
    });
  }
  text() {
    this.take(4);
    const h = this.byte();
    if (h===255) { if (this.i32()) this.string(); }
    else {
      check(h===0,'text history');
      this.string();
      const key = this.string();
      this.string();
      return key;
    }
  }
  tags() { return this.array(()=>this.pkg.name(this.i32(),this.i32())); }
  entries(read) {
    check(!this.i32(),'container removals');
    return this.array(read);
  }
  numbers(type, floating=false) {
    if (!floating && (type==='PXResource'||type==='PXNeed')) this.integerMaps.add(this.p);
    const pairs = this.entries(()=>{
      const key = this.imported(type);
      const n = floating ? this.take(4).readFloatLE() : this.i32();
      check(Number.isFinite(n),'map amount');
      return [key,n];
    });
    check(new Set(pairs.map(([k])=>k)).size===pairs.length,'repeated key');
    return Object.fromEntries(pairs);
  }
  resources() {
    const at = this.p, result = {at};
    for (const i of this.slots(1))
      result[i ? 'fractional' : 'integer'] = this.numbers('PXResource',i===1);
    return result;
  }
  deposits() {
    const result = {};
    for (const i of this.slots(2)) {
      if (i===2) result.slot2 = this.i32();
      else result[i ? 'categories' : 'resources'] =
        this.entries(()=>this.imported(i ? 'PXDepositCategory' : 'PXResource'));
    }
    return result;
  }
  affinities() {
    return this.entries(()=>{
      check(this.slots(0).join()==='0','affinity');
      const axis = this.pkg.name(this.i32(),this.i32());
      check(this.slots(0).join()==='0','bucket');
      return {axis,buckets:this.numbers('PXAffinityBucket')};
    });
  }
  modifiers() {
    check(this.slots(0).join()==='0','modifier list');
    return this.local('ModifiersWithRequirements');
  }
  priority() {
    const result = {};
    for (const i of this.slots(1)) {
      if (i===0) result.category = this.imported('PXPriorityCategory');
      else result.slot1 = this.i32();
    }
    return result;
  }
  cost() {
    const result = {at:this.p};
    for (const i of this.slots(4)) {
      if (i===0) result.slot0 = this.byte();
      else if (i===1) {
        check(this.slots(0).join()==='0','time');
        result.ticks = this.i32();
        result.weeks = result.ticks/1680;
      } else if (i===2 || i===3) result[i===2?'resources':'slot3'] = this.numbers('PXResource');
      else if (i===4) result.workforce = this.i32();
    }
    return result;
  }
  task() {
    const result = {at:this.p};
    for (const i of this.slots(2)) {
      if (i===0) Object.assign(result,this.cost());
      if (i===1) result.priority = this.priority();
      if (i===2) result.actions = this.local('Action');
    }
    return result;
  }
  repairOrDismantle(repair) {
    const result = {at:this.p};
    for (const i of this.slots(repair?5:3)) {
      if (i===0) Object.assign(result,this.cost());
      else if (i===1) result.priority = this.priority();
      else if (i===2 && repair) result.curve = this.imported('CurveFloat');
      else if (i===2) result.refund = this.numbers('PXResource');
      else if (i===3 && !repair) result.blockages = this.entries(()=>this.imported('PXDeconstructionBlockage'));
      else if (i===5) result.slot5 = this.byte();
      else throw Error('repair layout');
    }
    return result;
  }
  activity() {
    const result = {};
    for (const i of this.slots(3)) {
      if (i===0) result.slot0 = this.byte();
      if (i===1) result.reasons = this.entries(()=>this.imported('PXDeactivationReasonType'));
      if (i===2) result.blockages = this.entries(()=>this.imported('PXPlayerDeactivationBlockage'));
      if (i===3) result.controllers = this.entries(()=>this.imported('PXActivityControllersPack'));
    }
    return result;
  }
  actions() {
    check(this.slots(0).join()==='0','actions');
    this.entries(()=>{
      this.imported('PXActionType');
      check(this.slots(0).join()==='0','blockage');
      this.entries(()=>this.imported('PXBlockageReason'));
    });
  }
  building(i,v) {
    switch (i) {
      case 2: case 3: v['requirements'+i] = this.local('Requirement'); break;
      case 4: v.tags = this.tags(); break;
      case 5: v.gameplay = this.imported('BlueprintGeneratedClass'); break;
      case 6: v.needs = this.numbers('PXNeed'); break;
      case 7: v.statistics = this.numbers('PXStatistic'); break;
      case 8: v.affinities = this.affinities(); break;
      case 9: v.workforce = this.i32(); break;
      case 10: v.resources = this.resources(); break;
      case 11:
        for (const n of this.slots(1)) {
          if (!n) v.modifierGroups = this.modifiers();
          else v.modifierSlot1 = this.entries(()=>this.i32());
        }
        break;
      case 12: v.depositFilter = this.deposits(); break;
      case 13:
        v.upgrade = {};
        for (const n of this.slots(2)) {
          if (!n) v.upgrade.category = this.imported('PXUpgradeCategory');
          if (n===1) v.upgrade.level = this.i32();
          if (n===2) v.upgrade.cost = this.cost();
        }
        break;
      case 14: v.activity = this.activity(); break;
      case 15: this.actions(); break;
      case 16:
        check(this.slots(0).join()==='0','task classes');
        v.tasks = this.entries(()=>this.imported('Class'));
        break;
      case 17: v.construction = this.task(); break;
      case 18: v.dismantling = this.repairOrDismantle(false); break;
      case 19: v.priority = this.priority(); break;
      default: throw Error('building slot');
    }
  }
  district(i,v) {
    switch (i) {
      case 2: v.category = this.imported('PXDistrictCategory'); break;
      case 3: case 4: this.imported('PXConstructionElementCategory'); break;
      case 5: v.tags = this.tags(); break;
      case 6:
        v.depositTags = Object.fromEntries(this.entries(()=>[this.imported('PXDepositCategory'),this.tags()]));
        break;
      case 7: this.byte(); break;
      case 8: this.i32(); break;
      case 9:
        for (const n of this.slots(1)) {
          if (!n) v.buildings = this.entries(()=>this.imported('PXBuildingType'));
          else v.buildingSlots = this.i32();
        }
        break;
      case 10: v.cells = this.i32(); break;
      case 11: this.byte(); break;
      case 12: case 13: case 14: v['requirements'+i] = this.local('Requirement'); break;
      case 15: v.gameplay = this.imported('BlueprintGeneratedClass'); break;
      case 16: v.resources = this.resources(); break;
      case 17:
        v.deposits = Object.fromEntries(this.entries(()=>[this.imported('PXDepositCategory'),this.resources()]));
        break;
      case 18: v.needs = this.numbers('PXNeed'); break;
      case 19: v.statistics = this.numbers('PXStatistic'); break;
      case 20: v.workforce = this.i32(); break;
      case 21: v.affinities = this.affinities(); break;
      case 22: v.modifierGroups = this.modifiers(); break;
      case 23: check(!this.slots(0).length,'district slot 23'); break;
      case 24: v.priority = this.priority(); break;
      case 25: v.activity = this.activity(); break;
      case 26: this.actions(); break;
      case 27: v.depositFilter = this.deposits(); break;
      case 28: v.actions28 = this.local('Action'); break;
      case 29: v.construction = this.task(); break;
      case 30: v.dismantling = this.repairOrDismantle(false); break;
      case 31: v.repair = this.repairOrDismantle(true); break;
      default: throw Error('district slot');
    }
  }
  outpost(i,v) {
    switch (i) {
      case 2: case 4: case 5: this.text(); break;
      case 3: case 6: case 12: this.take(20); break;
      case 7: v.gameplay = this.imported('BlueprintGeneratedClass'); break;
      case 8: v.tags = this.tags(); break;
      case 9: v.requirements9 = this.local('Requirement'); break;
      case 14: v.resources = this.resources(); break;
      case 17: case 18: v['slot'+i] = this.i32(); break;
      case 19: v.community = this.imported('PXCommunityType'); break;
      case 20: v.deposit = this.imported('PXDepositType'); break;
      case 21: v.depositFilter = this.deposits(); break;
      case 22: v.modifierGroups = this.modifiers(); break;
      case 23: v.construction = this.task(); break;
      case 24: v.priority = this.priority(); break;
      case 25: v.linkedOutpost = this.imported('PXOutpostType'); break;
      default: throw Error('outpost slot');
    }
  }
  expansion(v) {
    v.stages = this.array(()=>{
      const at = this.p;
      check(this.slots(3).join()==='0,1,2,3','stage layout');
      const cells = this.i32(), cost = this.cost(), target = this.imported('PXDistrictType');
      return {at,cells,cost,target,slot3:this.array(()=>this.i32())};
    });
    v.priority = this.priority();
  }
  injection(v,slots) {
    check(this.pkg.ref(this.owner.outer)?.type==='PXDataInjectionPack','injection owner');
    if (this.owner.type==='PXResourceGroupInjectionSetup') {
      check(slots.join()==='0','resource injection');
      v.nations = this.entries(()=>{
        const nation = this.imported('PXNationType');
        check(this.slots(0).join()==='0','injected resources');
        return {nation,resources:this.array(()=>this.imported('PXResource'))};
      });
    } else if (this.owner.type==='PXBuildingsInjectionSetup') {
      for (const i of slots) {
        check(i<=1,'building injection');
        v[i?'buildingRequirements':'districtBuildings'] = Object.fromEntries(this.entries(()=>{
          const key = this.imported(i?'PXBuildingType':'PXDistrictType');
          check(this.slots(0).join()==='0','injected list');
          return [key,i ? this.local('Requirement') : this.array(()=>this.imported('PXBuildingType'))];
        }));
      }
    } else {
      check(slots.join()==='0','extraction injection');
      v.extraction = this.array(()=>{
        const at = this.p;
        check(this.slots(2).join()==='0,1,2','extraction group');
        const targets = this.entries(()=>{
          const type = this.pkg.ref(this.b.readInt32LE(this.p))?.type;
          check(['PXBuildingType','PXDistrictType'].includes(type),'extraction target');
          return this.imported(type);
        });
        check(this.slots(3).join()==='0,1,3','injected filter');
        const resources = this.entries(()=>this.imported('PXResource'));
        const categories = this.entries(()=>this.imported('PXDepositCategory'));
        check(!this.i32() && !this.i32(),'injected filter extension');
        const deposits = Object.fromEntries(this.entries(()=>[this.imported('PXDepositCategory'),this.resources()]));
        return {at,targets,resources,categories,deposits};
      });
    }
    check(this.p+4===this.b.length && !this.i32(),'injection trailer');
  }
  nation(v,slots) {
    if (slots.includes(0)) this.text();
    if (slots.includes(1)) {
      check(this.slots(1).join()==='1','deactivation reasons');
      this.entries(()=>this.imported('PXDeactivationReasonType'));
    }
    this.imported('PXNaturalGrowthConfig');
    if (slots.includes(3)) this.imported('PXTerritoryExplorationType');
    v.group = this.imported('PXResourceGroup');
    v.tradeZone = this.imported('PXTradeZoneType');
    if (!slots.includes(6)) return;
    const sub = this.slots(1);
    if (sub.includes(0)) v.requirements = this.entries(()=>{
      const resource = this.imported('PXResource');
      check(this.slots(0).join()==='0','resource conditions');
      return {resource,requirements:this.local('Requirement')};
    });
    if (sub.includes(1)) v.availability = this.array(()=>this.imported('PXAvailabilityTypeGroup'));
    this.array(()=>this.imported('PXLawCategoryType'));
  }
  float() {
    const n = this.take(4).readFloatLE();
    check(Number.isFinite(n),'number');
    return n;
  }
  exchange(v) {
    // Keep the two tables separate. Their positions do not tell us which
    // way an exchange runs, nor whether a band includes its endpoints.
    const bound = ()=>{
      const fields = header(this);
      check(fields.map(f=>f.index).join()==='0,1','range bound');
      const type = fields[0].zero ? 0 : this.byte();
      check(type<=2,'bound type');
      return {type,value:fields[1].zero ? {zeroMasked:true} : this.float()};
    };
    v.bands = this.entries(()=>{
      const key = this.float();
      check(this.slots(1).join()==='0,1','range');
      return {key,lower:bound(),upper:bound()};
    });
    const asset = ()=>{
      const name = ()=>this.pkg.name(this.i32(),this.i32());
      const path = name(), id = name();
      check(path.endsWith('/'+id) && !this.string(),'exchange asset');
      return id;
    };
    v.cities = this.entries(()=>{
      const city = asset();
      check(this.slots(1).join()==='0,1','city exchange');
      const resources = this.entries(asset);
      check(this.slots(1).join()==='0,1','exchange maps');
      return {city,resources,slot0:this.numbers('PXResource',true),slot1:this.numbers('PXResource',true)};
    });
    for (const i of [3,4]) {
      check(this.slots(0).join()==='0','exchange list');
      v['offers'+i] = this.local('PXStockpileExchangeAction');
    }
    v.times = [7,8,9].map(slot=>{
      check(this.slots(0).join()==='0','exchange time');
      const ticks = this.i32();
      return {slot,ticks,weeks:ticks/1680};
    });
    v.slot11 = this.entries(()=>[this.i32(),this.i32()]);
    for (let i=12;i<=18;++i) this.text();
  }
  offer(v,slots) {
    check(this.pkg.ref(this.owner.outer)?.type==='PXStockpileExchangeConfig','exchange owner');
    v.textKey = this.text();
    v.descriptionKey = this.text();
    v.slot2 = this.i32();
    if (slots.includes(3)) v.requirements3 = this.local('Requirement');
    v.requirements4 = this.local('Requirement');
    if (slots.includes(5)) {
      check(this.slots(0).join()==='0','exchange tag');
      v.tag = this.pkg.name(this.i32(),this.i32());
    }
    v.actions = this.local('Action');
  }
  settings(kind,v,slots) {
    const layout = slots.join();
    if (kind==='predefined-amount' && layout==='0,2') {
      v.amount = this.i32();
    } else if (kind==='wear-config' && layout==='0,2,3,4,5,7') {
      check(this.slots(4).join()==='1,2,4','wear query');
      v.tags = this.array(()=>{
        check(this.slots(0).join()==='0','wear tag');
        return this.pkg.name(this.i32(),this.i32());
      });
      this.take(this.u32());
      v.query = this.string();
      v.reason = this.imported('PXDeactivationReasonType');
      v.status = this.imported('PXStatusType');
      v.slot4 = this.float();
      check(this.slots(0).join()==='0','wear config suffix');
      this.take(16);
    } else if (kind==='wear-levels' && layout==='0,2') {
      v.levels = this.array(()=>{
        const fields = header(this);
        check(fields.map(f=>f.index).join()==='0,1' && !fields[1].zero,'wear level');
        return {slot0:fields[0].zero ? 0 : this.i32(),amountRef:this.imported('PXPredefinedAmount')};
      });
    } else if (kind==='generator-wear-requirement' && layout==='0,1') {
      v.wear = this.float();
      v.code = this.byte();
    } else if (kind==='resource-group' && layout==='0,2') {
      v.resources = this.entries(()=>this.imported('PXResource'));
    } else if (kind==='allocation-group' && layout==='0,2') {
      v.allocations = this.entries(()=>this.imported('PXResourceAllocation'));
    } else if (kind==='allocation-config' && layout==='0,1,4') {
      v.levels = this.array(()=>this.imported('PXFulfillmentLevel'));
      v.needs = this.entries(()=>({resource:this.imported('PXResource'),need:this.imported('PXNeed')}));
    } else if (kind==='dynamic-resource' && layout==='0,3') {
      v.resource = this.imported('PXResource');
    } else if (kind==='dynamic-resource-ratio' && layout==='0,3') {
      v.resources = this.array(()=>this.imported('PXResource'));
    } else if (kind==='stockpile-exchange' && layout==='0,2,3,4,7,8,9,11,12,13,14,15,16,17,18,20') {
      this.exchange(v);
    } else if (kind==='stockpile-offer' && /^0,1,2,(3,)?4,(5,)?7$/.test(layout)) {
      this.offer(v,slots);
    } else throw Error('unknown economy settings');
    if (!this.owner.outer) {
      check(this.u32()===128,'asset trailer');
      this.take(128);
    }
    check(this.p+4===this.b.length && !this.i32(),'settings trailer');
  }
}

export function economy(pkg,owner,b) {
  const kind = kinds[owner.type];
  if (!kind) return;
  const r = new Layout(b,4), value = {};
  r.pkg = pkg;
  r.owner = owner;
  try {
    const fields = header(r), at = r.p;
    const slots = fields.filter(f=>!f.zero).map(f=>f.index);
    const has = n=>slots.includes(n);
    if (kind==='economy-layout') {
      const district = owner.type==='PXDistrictType', building = owner.type==='PXBuildingType';
      const last = district ? 31 : building ? 19 : 25;
      for (const i of slots.filter(i=>i<=last)) {
        if (i<2) r.text();
        else if (district) r.district(i,value);
        else if (building) r.building(i,value);
        else r.outpost(i,value);
      }
      check(value.gameplay && value.construction?.priority?.category,'task boundary');
      if (district) value.expansionRefs = pkg.imports.filter(x=>x.type==='PXDistrictExpansionType').map(x=>x.name);
      value.zeroMasked = fields.filter(f=>f.zero && f.index<=last).map(f=>f.index);
    } else if (kind==='economy-injection') {
      if (!slots.length) return;
      r.injection(value,slots);
    } else if (kind==='expansion-layout') {
      check(slots.join()==='0,1,3','expansion layout');
      r.expansion(value);
    } else if (kind==='allocation-layout') {
      check(/^0,3,(4,|5,)?6,8$/.test(slots.join()),'allocation layout');
      r.text();
      value.resource = r.imported('PXResource');
      if (has(4)) value.needs = r.numbers('PXNeed');
      if (has(5)) value.statistics = r.numbers('PXStatistic',true);
    } else if (kind==='fulfilment-layout') {
      check(/^0,(1,)?2,4$/.test(slots.join()),'fulfilment layout');
      value.need = r.imported('PXNeed');
      if (has(1)) value.statistics = r.numbers('PXStatistic');
    } else if (kind==='generator-layout') {
      for (const i of [0,1,2]) if (has(i)) r.text();
      check(has(3),'generator layout');
      r.imported('PaperSprite');
      if (has(4)) value.fuels = r.numbers('PXResource',true);
      if (has(5)) value.statistics = r.numbers('PXStatistic',true);
    } else if (kind==='nation-resources') {
      check(/^(0,)?(1,)?2,(3,)?4,5,(6,7,)?9,/.test(slots.join()),'nation layout');
      r.nation(value,slots);
    } else r.settings(kind,value,slots);
    return {kind,at,value,end:r.p,integerMaps:r.integerMaps};
  } catch { /* Unknown native layout. Retain independent clues only. */ }
}

export function constructionRole(layout,at) {
  const v = layout?.value;
  if (v?.construction?.at===at) return 'construction';
  if (v?.upgrade?.cost?.at===at) return 'upgrade';
  if (v?.repair?.at===at) return 'repair';
  if (v?.dismantling?.at===at) return 'dismantling';
}
