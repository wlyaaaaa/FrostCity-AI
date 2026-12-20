#!/usr/bin/env node
/** Compile an offline player reference. No archive decoder or game process needed. */
import { DatabaseSync } from 'node:sqlite';
import { existsSync, readFileSync } from 'node:fs';
import { handbook, sections } from './guides.mjs';

const kinds = {
  PXResearchTopic:'tech', PXResearchOutcome:'variant', PXCornerstone:'axis',
  PXLawType:'law', PXPolicyType:'policy', PXBuildingType:'building', PXDistrictType:'district',
  PXEnhancementType:'upgrade', PXAbility:'ability', PXCommunityAction:'community-action',
  PXGameplayAction:'action', PXTrailType:'route', PXOutpostType:'outpost',
  PXGeneratorMode:'generator', PXResource:'resource', PXNeed:'need', PXCommunityType:'community',
  PXFactionType:'faction', PXTutorialType:'tutorial', PXTutorialDialog:'help', InputAction:'input',
  PXDialog:'event', PXDilemmaType:'event', PXDiggingSiteDilemmaType:'event',
  PXStatusType:'status', PXPredefinedModifier:'modifier', PXPlaythroughGoalType:'goal',
  PXDistrictExpansionType:'expansion', PXResourceAllocation:'allocation', PXNeedFulfilmentType:'fulfilment',
  PXDepositType:'deposit', PXStatistic:'statistic', PXDifficultyLevel:'difficulty',
  PXLawGroupType:'law-group', PXLawCategoryType:'law-category', PXTemperatureLevel:'temperature',
  PXWeatherLevel:'weather', PXHeatAllocationLevelType:'heat-allocation', PXHeatLevelType:'heat-level',
  PXDifficultyLevelsPreset:'preset', PXDifficultyLevelCategory:'difficulty-category',
  PXNaturalGrowthConfig:'growth', PXAbsenceType:'absence', PXAbsenceGroup:'absence-group',
  PXPeopleAllocationConfig:'people-allocation', PXHeatAllocationHolderType:'heat-holder',
  PXGeneratorType:'generator-type', PXDataInjectionPack:'scenario', PXDataInjectionConfig:'scenario',
  PXScenario:'scenario', PXScenarioStartupConfig:'scenario', PXDefaultScenarioRuntimeSettings:'scenario',
  PXCityType:'scenario', PXCityStartupRulesConfig:'scenario', PXDifficultyLevelConfig:'scenario',
  PXScriptPack:'scenario', PXScriptPacksConfig:'scenario', PXPlaythroughGoalConfig:'scenario',
  PXCityInitialSetupConfig:'scenario', ElbDlcItem:'scenario', PXCyclicalEventType:'cycle',
  PXCyclicalEventGroup:'cycle-group',
  PXTemperatureConfig:'temperature', PXWeatherConfig:'weather', PXHeatManagementConfig:'heat',
  PXGeneratorConfig:'generator-type', PXUnlockType:'unlock', PXAbilityGroup:'ability-group',
  PXFactionConfig:'faction', PXCommunityStatusType:'community-status',
  PXCellProximityType:'proximity', PXProximityType:'proximity', PXCellProximityGroup:'proximity',
  PXCellProximityRule:'proximity', PXProximityRule:'proximity', PXCityCellProximityConfig:'proximity'
};
const rowKinds = {
  'vote-matrix':'vote','vote-attitude':'vote','vote-profile':'vote','vote-modifier':'vote','vote-settings':'vote','vote-pressure':'vote',
  'law-injection':'law-injection','economy-injection':'economy-injection','affinity-row':'affinity','gameplay-tag-row':'tag',
  'predefined-amount':'amount','wear-config':'wear','wear-levels':'wear','generator-wear-requirement':'wear',
  'stockpile-exchange':'exchange','stockpile-offer':'exchange','resource-group':'resource-group',
  'nation-resources':'resource-group','allocation-config':'allocation','allocation-group':'allocation',
  'dynamic-resource':'binding','dynamic-resource-ratio':'binding',
  'curve-float':'curve','curve-binding':'binding','heat-conversion':'heat','heat-weight':'heat',
  'frostland':'frostland','frostland-reference':'frostland','community-status-injection':'community-status','utopia-node':'utopia-node',
  'proximity-injection':'proximity','utopia-thresholds':'utopia-node','community-roster':'community',
  'community-action-injection':'community-action','community-injection':'community'
};
const plain = text => (text ?? '').replace(/<[^>]*>|\u200b/g,'').replace(/\s+/g,' ').trim();
const unique = items => [...new Set(items.filter(Boolean))];
const join = items => unique(items).join(' | ');
const compact = value => JSON.stringify(value, (_,v) =>
  typeof v === 'number' ? Number(v.toPrecision(7)) : v);
const count = (n,unit) => n+' '+(n===1 ? unit : unit==='entry' ? 'entries' : unit+'s');

// Preserve the entire decoded object in detail. Preview only short values.
function preview(v) {
  const text = compact(v);
  if (text.length<=160) return text;
  if (Array.isArray(v)) return count(v.length,'entry')+' (--full)';
  if (typeof v!=='object') return text.slice(0,145)+'...';
  return Object.entries(v).slice(0,8).map(([k,x])=>k+(compact(x).length<=52 ? '='+compact(x) :
    typeof x==='string' ? '=...' : ' ('+count(Object.keys(x).length,'entry')+')')).join(', ')+' (--full)';
}

function addRules(raw, add, titles, tagsFor, wording) {
  const label = id => titles.get(id) || id;
  const names = value => unique((JSON.stringify(value).match(/DA_\w+/gi) ?? []).map(key=>titles.get(key)));
  // A quest's explicit goal anchors its title. Scripts can reference other tales'
  // setups too, so retain the source of each link and keep defaults separate.
  const sources = new Map();
  for (const {asset,path,idx,at,name,type,value} of raw.prepare(
    'SELECT * FROM fields WHERE value IS NOT NULL ORDER BY path,idx,ordinal').iterate()) {
    if (!sources.has(asset)) sources.set(asset,[]);
    sources.get(asset).push({asset,path,idx,at,name,type,value:JSON.parse(value)});
  }

  for (const key of ['BP_FirstFaction_Formed_Expert','BP_SecondFaction_Formed_Expert',
    'BP_Sandbox_Constants_BaseClass','DA_Sandbox_Extra_Config']) {
    for (const f of sources.get(key) ?? []) if (typeof f.value==='number' && /faction|affinit/i.test(f.name))
      add({kind:'faction',id:key+'#'+f.idx+'.'+f.name,name:f.name,detail:f,
        brief:'stored default '+f.value+' | '+key,priority:7});
  }
  const scripts = raw.prepare("SELECT other FROM refs JOIN assets a ON target=a.path WHERE refs.path=? AND a.base='BP_TaleParent_ScenarioScript_C'");
  for (const fields of sources.values()) {
    const goal = fields.find(f=>f.name==='ActiveChallenge');
    if (!goal) continue;
    const linked = new Map([[goal.asset,{role:'quest'}]]);
    for (const {other} of scripts.iterate(goal.path)) linked.set(other,{role:'script default'});
    for (const [id,{role,via,instance}] of linked) {
      for (const f of sources.get(id) ?? []) {
        const v = f.value;
        if (v===null || v?.skipped || Array.isArray(v) && !v.some(x=>x!==null)) continue;
        if (instance && sources.get(instance).some(x=>x.name===f.name)) continue;
        const from = id+'.'+f.name;
        if (/setup/i.test(f.name) && sources.has(v)) {
          linked.set(v,{role:'linked setup',via:from});
          linked.set(f.type.replace(/_C$/,''),{role:'class default',via:from,instance:v});
        }
        if (f.name==='HumanWavePatterns' && Array.isArray(v))
          for (const key of v) linked.set(key,{role:'wave pattern',via:from});
        const rank = role==='linked setup' ? 9 : role==='script default' ? 12 : 10;
        add({kind:'tale',id:goal.value+'#'+id+'.'+f.idx+'.'+f.name,name:label(goal.value)+' / '+f.name,
          brief:join([role,preview(v),...names(v).slice(0,4)]),tags:tagsFor(v),
          detail:{goal:goal.value,role,via,instance,...f},priority:rank});
      }
    }
  }

  const children = raw.prepare(`
    SELECT o.idx,o.type,v.kind,v.at,v.value FROM objects o LEFT JOIN evidence v USING(asset_id,idx)
    WHERE o.asset_id=? AND o.owner=? AND (o.type LIKE '%Requirement' OR o.type LIKE 'BP_%')
    UNION ALL SELECT idx,name,'field',at,value FROM properties WHERE asset_id=? AND idx=?`);
  const requirements = (id,owner) => children.all(id,owner,id,owner).map(row=>({
    ...row,value:JSON.parse(row.value),children:row.kind==='field' ? undefined : requirements(id,row.idx)
  }));
  const context = new Map(), branches = new Map();
  for (const {path,idx,at,kind,value} of raw.prepare(`
    SELECT * FROM clues WHERE kind IN ('conditional-actions','timed-modifier','modifier-links',
      'modifier-group','difficulty-group','difficulty-modifiers')`).iterate()) {
    const v = JSON.parse(value);
    if (kind==='conditional-actions') {
      for (const branch of v) for (const modifier of branch.modifiers ?? [])
        branches.set(path+'#'+modifier,{container:idx,at,...branch});
    } else {
      const key = path+'#'+idx;
      if (!context.has(key)) context.set(key,{});
      context.get(key)[kind] = {idx,at,value:v};
    }
  }
  // A single effect may address several groups, or contain multiple value rows.
  const effects = new Map();
  for (const {id,type,target_idx,target,selector,selector_at,selector_kind,...row} of raw.prepare(`
    SELECT a.id,a.type,e.*,t.value selector,t.at selector_at,t.kind selector_kind FROM effects e JOIN assets a ON a.path=e.path
    LEFT JOIN evidence t ON t.asset_id=+a.id AND t.idx=e.target_idx`).iterate()) {
    const key = row.path+'#'+row.effect_idx;
    if (!effects.has(key)) {
      const source = idx=>context.get(row.path+'#'+idx);
      const mod = source(row.modifier), group = source(row.requirement_container);
      const links = mod?.['modifier-links'], branch = branches.get(row.path+'#'+row.modifier);
      effects.set(key,{...row,type,value:JSON.parse(row.value),targets:[],links,branch,
        time:links?.value.time ?? mod?.['timed-modifier']?.value,
        group:group?.['modifier-group'] ?? group?.['difficulty-group'],
        item:source(row.container)?.['difficulty-modifiers'],
        conditions:row.requirement_container ? requirements(id,row.requirement_container) : []});
    }
    const card = effects.get(key);
    if (row.at!==card.at || row.kind!==card.kind) {
      const rows = card.rows ??= [{kind:card.kind,at:card.at,value:card.value}];
      if (!rows.some(r=>r.at===row.at && r.kind===row.kind))
        rows.push({kind:row.kind,at:row.at,value:JSON.parse(row.value)});
    }
    if (target_idx==null) continue;
    let t = card.targets.find(t=>t.idx===target_idx);
    if (!t) {
      t = {idx:target_idx,type:target,selectors:[]};
      card.targets.push(t);
    }
    if (selector_kind && !t.selectors.some(s=>s.at===selector_at && s.kind===selector_kind))
      t.selectors.push({at:selector_at,kind:selector_kind,value:JSON.parse(selector)});
  }
  for (const detail of effects.values()) {
    if (detail.rows) {
      delete detail.value;
      delete detail.at;
    }
    const {asset,effect,effect_idx,type,value,conditions,targets,template_path,branch,time,rows} = detail;
    for (const target of targets) {
      if (target.selectors.length<=1) {
        const [s] = target.selectors;
        Object.assign(target,{selector:s?.value ?? null,at:s?.at,kind:s?.kind});
        delete target.selectors;
      }
    }
    const result = rows ? rows.length+' value rows (--full)' : value===null ? 'value unknown' : preview(value);
    add({kind:'effect',id:asset+'#'+effect_idx,name:label(asset)+' / '+effect,
      brief:join([branch?.unlock,conditions.length && 'conditional',result,time && compact(time.weeks)+' wk',
        !targets.length && 'target unspecified',...names(rows ?? value).slice(0,3),...names(conditions).slice(0,3),
        ...targets.slice(0,3).map(t=>t.selectors ? t.selectors.map(s=>preview(s.value)).join(', ') :
          t.selector!=null ? preview(t.selector) : t.type)]),
      tags:[type,template_path,...tagsFor([asset,conditions,targets,branch,detail.item,detail.group,rows ?? value])],
      detail,priority:value===null ? 13 : conditions.length ? 11 : 9});
  }

  const rewards = new Map(), byModifier = new Map();
  for (const {path,modifier,effect_idx,effect,value,rows,targets,time,branch,group,conditions} of effects.values()) {
    const key = path+'#'+modifier;
    if (!byModifier.has(key)) byModifier.set(key,[]);
    byModifier.get(key).push({modifier,effect_idx,effect,value,rows,targets,time,branch,group,conditions});
  }
  const presets = new Map();
  for (const {asset,path,idx,at,value} of raw.prepare("SELECT * FROM clues WHERE kind='predefined-actions'").iterate())
    presets.set(path,{asset,path,idx,at,...JSON.parse(value)});
  function actionFields(asset,path,action,seen=new Set()) {
    const fields = (sources.get(asset) ?? []).filter(f=>f.path===path && f.idx===action.idx);
    const values = Object.fromEntries(fields.map(f=>[f.name,f.value]));
    const linked = action.modifiers?.flatMap(idx=>byModifier.get(path+'#'+idx) ?? []);
    const result = {...action,values,effects:linked}, preset = presets.get(action.referencePath);
    if (preset && !seen.has(preset.path)) {
      const stack = new Set(seen).add(preset.path);
      result.preset = {...preset,actions:preset.actions.map(a=>actionFields(preset.asset,preset.path,a,stack))};
    }
    return result;
  }
  for (const {asset,path,idx,at,value} of raw.prepare(
    "SELECT * FROM clues WHERE kind='digging-reward'").iterate()) {
    const {key,groups} = JSON.parse(value);
    const resolved = groups.map(group=>group.map(a=>actionFields(asset,path,a)));
    if (!rewards.has(key)) rewards.set(key,[]);
    rewards.get(key).push({asset,path,idx,at,groups:resolved});
  }
  const describe = ({type,values:v,reference,effects,tag,preset}) => {
    if (preset) return reference+' → '+(preset.actions.map(describe).join(', ') || 'outcome unknown');
    if (v.Resource && Number.isFinite(v.Amount)) {
      const stockpile = {BP_ChangePlayerStockpile_C:'player',BP_ChangeCityStockpile_C:'city'};
      return (stockpile[type] ?? type)+' '+label(v.Resource)+' '+v.Amount;
    }
    if (effects?.length) return effects.map(e=>e.effect+' '+(e.value===null?'?':preview(e.rows ?? e.value))
      +(e.time ? ' ('+compact(e.time.weeks)+' wk)' : '')).join(', ');
    const detail = [type.replace(/^BP_|_C$/g,''),label(reference ?? v.Type ?? v.UnitType ?? v.Policy),tag];
    for (const k of ['Cost','Resources','Optional CommunitySize','Size Change','GameplayPredefinedAction','PredefinedGameplayAction']) {
      const x = v[k];
      if (x===undefined) continue;
      detail.push(k+' '+(Array.isArray(x) ? x.map(it=>Array.isArray(it) ? label(it[0])+' '+it[1] : label(it)).join(', ') : compact(x)));
    }
    return detail.filter(Boolean).join(' ');
  };
  for (const v of presets.values()) {
    const actions = v.actions.map(a=>actionFields(v.asset,v.path,a));
    add({kind:'preset-action',id:v.asset,name:label(v.asset),detail:{...v,actions},tags:tagsFor(actions),
      brief:actions.map(describe).join(' | ') || 'outcome unknown',priority:8});
  }
  const clues = raw.prepare('SELECT kind,at,value FROM evidence WHERE asset_id=? AND idx=?');
  const gate = (id,r)=>({...r,children:requirements(id,r.idx),
    clues:clues.all(id,r.idx).map(v=>({...v,value:JSON.parse(v.value)}))});
  const messages = new Map();
  for (const {asset_id,asset,path,idx,at,value} of raw.prepare(`
    SELECT a.asset,a.path,e.* FROM evidence e JOIN assets a ON a.id=e.asset_id
    WHERE e.kind='message-context'`).iterate()) {
    const v = JSON.parse(value), actions = list=>list.map(a=>actionFields(asset,path,a));
    const detail = {asset,path,idx,at,...v,actions:actions(v.actions),requirements:v.requirements.map(r=>gate(asset_id,r))};
    if (v.alternate) {
      detail.alternate = {...v.alternate,actions:actions(v.alternate.actions),
        text:v.alternate.keys.map(key=>wording(key))};
    }
    messages.set(path+'#'+idx,detail);
    add({kind:'message',id:asset+'#'+idx,name:label(asset),detail,tags:tagsFor(detail),
      brief:join(['message scope; timing unknown',v.duration && compact(v.duration.weeks)+' wk',
        v.requirements.length && 'conditional',...detail.actions.map(describe),
        v.alternate && 'alternate group: '+detail.alternate.actions.map(describe).join(', ')]),priority:9});
  }
  for (const {asset_id,value,...row} of raw.prepare(`
    SELECT a.id asset_id,o.*,e.value FROM options o JOIN assets a ON o.path=a.path
    LEFT JOIN evidence e ON e.asset_id=+a.id AND e.idx=o.idx AND e.at=o.at AND e.kind='choice-actions'`).iterate()) {
    const {asset,path,slot,en,local} = row, name = plain(local) || plain(en);
    const data = JSON.parse(value), summary = [], tags = [plain(en),row.type,row.kind,row.key,...tagsFor(asset)];
    const messageContext = messages.get(path+'#'+row.idx);
    if (!name) summary.push('no readable caption');
    if (!data) summary.push('text only; actions unknown');
    else if (!data.actions.length) summary.push('empty action list; outcome unknown');
    if (messageContext) summary.push('separate messageContext');
    const conditions = data?.requirements.map(group=>group.map(r=>gate(asset_id,r)));
    if (conditions?.flat().length) {
      const maps = conditions.flat().flatMap(r=>r.clues.filter(c=>c.kind==='stockpile-requirement'));
      summary.push('conditional');
      for (const c of maps) summary.push('stockpile '+Object.entries(c.value.resources).map(([k,n])=>label(k)+' '+n).join(', '));
      tags.push(...tagsFor(conditions));
    }
    const details = data?.actions.map(action=>{
      const a = actionFields(asset,path,action), key = a.start?.key ?? a.values.RewardsKey;
      if (a.start) {
        summary.push(a.start.weeks+' wk');
        for (const [i,map] of Object.entries(a.start.maps))
          summary.push('map '+i+' '+Object.entries(map).map(([k,n])=>label(k)+' '+n).join(', '));
      }
      if (Array.isArray(a.values.ImmediateCancelActionEffects)) {
        a.cancel = a.values.ImmediateCancelActionEffects.map(x=>actionFields(asset,path,x));
        summary.push('cancel '+a.cancel.map(describe).join(', '));
      } else if (!a.start && !key) summary.push(describe(a));
      if (key) {
        a.candidates = rewards.get(key) ?? [];
        summary.push(key);
        for (const {groups} of a.candidates) groups.forEach((g,i)=>{
          if (g.length) summary.push('group '+i+' '+g.map(describe).join(', '));
        });
      }
      tags.push(...tagsFor(a));
      return a;
    });
    add({kind:'choice',id:asset+'#'+slot,name:name || asset,
      brief:['candidate slot '+slot,titles.get(asset),...summary].filter(Boolean).join(' | '),tags,
      detail:{...row,requirements:conditions,actions:details,messageContext},priority:8});
  }
  return effects;
}

function build(file, destination, extra) {
  if (!destination || existsSync(destination)) throw Error('Specify a new index filename');
  const {aliases={}, patches={}, cards=[]} = extra ? JSON.parse(readFileSync(extra,'utf8')) : {};
  const raw = new DatabaseSync(file,{readOnly:true}), db = new DatabaseSync(destination);
  db.exec('BEGIN; CREATE TABLE cards(kind,id,name,brief,detail,search,priority); CREATE TABLE aliases(name,kinds)');
  const alias = db.prepare('INSERT INTO aliases VALUES(?,?)');
  for (const [name,list] of Object.entries(aliases)) alias.run(name,list.join(' '));
  const insert = db.prepare('INSERT INTO cards VALUES(?,?,?,?,?,?,?)');
  function add({kind,id,name,brief,detail={},tags=[],priority=5}) {
    const body = JSON.stringify(detail);
    insert.run(kind,id,name,brief,body,join([name,id,brief,...tags]).toLowerCase(),priority);
  }
  const meanings = new Map();
  function addControl(card) {
    const hint = meanings.get(card.name);
    if (hint) card.brief = join([card.brief,'same label: '+hint.text]);
    add(card);
  }

  const entries = new Map(), titles = new Map(), english = new Map(), primaryTypes = new Map();
  for (const {id,asset,path,type} of raw.prepare('SELECT * FROM assets').iterate()) {
    primaryTypes.set(path,type);
    if (!Object.hasOwn(kinds,type)) continue;
    entries.set(id,{id:asset,kind:kinds[type],type,path,words:[],english:[],other:[],gates:[],clues:[],
      fields:[],next:[],prev:[],patch:patches[asset] ?? {}});
  }
  const byPath = new Map([...entries.values()].map(a=>[a.path,a]));
  for (const w of raw.prepare('SELECT * FROM wording ORDER BY path,idx,at').iterate()) {
    const a = byPath.get(w.path), s = plain(w.local) || plain(w.en);
    if (s && w.type===primaryTypes.get(w.path) && !['PXParliamentConfig','PXNaturalGrowthConfig'].includes(w.type)
        && !titles.has(w.asset)) {
      titles.set(w.asset,s);
      english.set(w.asset,plain(w.en));
    }
    if (!a || !s) continue;
    if (w.en && plain(w.en)!==s) a.english.push(plain(w.en));
    if (a.type === w.type || w.type === 'PlayerMappableKeySettings') {
      if (!a.words.length && w.en && plain(w.en)!==s) a.englishName = plain(w.en);
      a.words.push(s);
    }
    else if (w.type.includes('Requirement')) a.gates.push(s);
    else if (!w.type.includes('Bark')) a.other.push(s);
  }
  for (const {asset_id,target} of raw.prepare('SELECT asset_id,target FROM links').iterate()) {
    const a = entries.get(asset_id), b = entries.get(target);
    if (!a || !b) continue;
    a.next.push(b);
    b.prev.push(a);
  }
  const heatstamps = raw.prepare("SELECT local FROM labels WHERE en='Heatstamps' AND local IS NOT NULL LIMIT 1").get();
  titles.set('DA_Core_Heatnotes',heatstamps?.local || 'Heatstamps');
  english.set('DA_Core_Heatnotes','Heatstamps');
  const label = id=>titles.get(id) || id;
  const lookup = raw.prepare('SELECT local,en FROM labels WHERE ns=? AND key=?');
  const wording = (key,ns='')=>key ? lookup.get(ns,key) : undefined;
  const tagsFor = value=>{
    const text = compact(value), ids = unique(text.match(/DA_\w+/gi) ?? []);
    return [text,...ids.flatMap(id=>[titles.get(id),english.get(id)])];
  };
  const spawners = new Map(), affinities = new Map(), districts = new Map();
  const byId = new Map([...entries.values()].map(a=>[a.id,a]));
  const append = (a,k,v)=>{ if (a) (a[k] ??= []).push(v); };
  for (const row of raw.prepare("SELECT * FROM clues WHERE kind NOT LIKE '%call-reference'").iterate()) {
    const a = byPath.get(row.path);
    const {owner,kind,idx,at,asset,path} = row;
    if (!a && !Object.hasOwn(rowKinds,kind) && kind!=='deposit-spawner' && !kind.startsWith('unlock-')) continue;
    const value = JSON.parse(row.value);
    const source = {asset,path,owner,idx,at,kind};
    if (kind==='unlock-check' || kind==='unlock-action')
      append(byPath.get(value.path),kind==='unlock-check' ? 'checkedBy' : 'setBy',{...source,value});
    if (kind==='unlock-effect') for (const id of value.unlocks) append(byId.get(id),'setBy',{...source,value});
    if (kind==='district-ability-group') append(byPath.get(value.path),'districts',source);
    if (kind==='proximity-district') {
      for (const id of unique([...value.receives,...value.emits.map(x=>x.type)])) {
        if (!districts.has(id)) districts.set(id,[]);
        districts.get(id).push({...source,receives:value.receives.includes(id),emits:value.emits.filter(x=>x.type===id)});
      }
    }
    if (kind==='deposit-spawner') {
      const key = path+'#'+value.resource;
      if (!spawners.has(key)) spawners.set(key,{path,asset,resource:value.resource,components:[]});
      spawners.get(key).components.push({owner,idx,at,value});
    }
    if (Object.hasOwn(rowKinds,kind)) {
      const v = value, key = v.textKey ?? v.nameKey ?? v.sourceKey ?? v.label, text = wording(key?.key ?? key,key?.ns);
      const linkedText = kind==='stockpile-offer' ? {description:wording(v.descriptionKey)} :
        kind==='utopia-node' ? {description:wording(v.descriptionKey),effect:wording(v.effectKey)} :
        kind==='vote-pressure' ? {recount:wording(v.recount?.sourceKey),
          requirements:Object.fromEntries(Object.entries(v.requirementTextKeys ?? {}).map(([i,k])=>[i,wording(k)]))} : undefined;
      const name = plain(text?.local) || plain(text?.en) || v.tag || v.row ||
        (kind==='vote-matrix' && v.scenario) || v.attitude || label(v.law) || label(asset);
      if (kind==='affinity-row') affinities.set(v.row,{name,en:plain(text?.en)});
      const brief = kind==='curve-float' ? count(v.keys.length,'key')+' (--full)' :
        kind==='curve-binding' ? join([v.inputs.map(x=>label(x.name) || x.tag).join(', '),v.curve,v.effect]) :
        kind==='utopia-node' ? join([label(v.community),v.tag,'links '+compact(v.links)]) :
        kind==='vote-pressure' ? join([kind,v.durations && 'pressure '+preview(v.durations),
          linkedText.recount && 'recount '+(linkedText.recount.local || linkedText.recount.en),
          v.recount?.durations && 'recount '+preview(v.recount.durations),'see requirements (--full)']) :
        kind==='law-injection' ? join([asset,...v.policies.map(label)]) :
        kind==='gameplay-tag-row' ? join([v.row,v.comment]) : kind+' '+preview(v);
      add({kind:rowKinds[kind],id:asset+'#'+idx+'.'+at,name,brief,tags:[...tagsFor([asset,v,linkedText]),kind,row.type,plain(text?.en)],
        detail:{...row,value,text,linkedText},priority:kind==='vote-matrix' ? 6 : 7});
    }
    if (!a || kind==='policy-layout' && value.embedded) continue;
    a.clues.push({owner,kind,value,idx,at});
    if (a.kind === 'tech' && kind === 'requirement-reference' &&
        value.asset.startsWith('DA_Cornerstone_')) a.kind = 'cornerstone';
  }
  for (const detail of spawners.values()) {
    const {asset,resource,components} = detail;
    add({kind:'map',id:asset+'#'+(resource ?? 'unknown'),name:asset,detail,priority:7,
      brief:(label(resource) ?? 'unknown resource')+' | '+count(components.length,'spawner component')+' | yield unknown',
      tags:tagsFor(detail)});
  }
  for (const {path,owner,name,value,idx,at,type} of raw.prepare('SELECT * FROM fields').iterate())
    byPath.get(path)?.fields.push({owner,name,type,value:JSON.parse(value),idx,at});

  const effects = addRules(raw,add,titles,tagsFor,wording);
  function linkAbilities(a,districts,via=[]) {
    const c = a?.clues.find(c=>c.kind==='ability-group');
    if (!c || via.includes(a.id)) return;
    for (const id of Object.values(c.value.abilities).flat())
      append(byId.get(id),'abilityGroups',{group:a.id,path:a.path,idx:c.idx,at:c.at,districts,via});
    if (districts) for (const id of c.value.groups) linkAbilities(byId.get(id),districts,[...via,a.id]);
  }
  for (const a of entries.values()) if (a.kind==='ability-group') linkAbilities(a,a.districts);
  const title = a => a.patch.name || a.words[0] || a.id;
  const nearby = a => {
    if (a.kind === 'variant') return a.prev.filter(b=>['building','policy','ability','upgrade'].includes(b.kind) &&
      (!a.checkedBy || a.checkedBy.some(c=>c.path===b.path && c.value.containerType===b.type)));
    if (a.kind === 'law') {
      const list = a.clues.find(c=>c.kind==='law-layout')?.value.policies;
      return list ? list.map(id=>byId.get(id)).filter(Boolean) : a.next.filter(b=>b.kind==='policy');
    }
    if (a.kind === 'community-action') return a.next.filter(b=>b.kind === 'action');
    if (a.kind === 'action') return a.prev.filter(b=>b.kind === 'community-action');
    if (['tech','cornerstone'].includes(a.kind)) return a.next.filter(b=>b.kind === 'variant');
    return [];
  };
  for (const a of entries.values()) {
    const {id,kind,path,patch,words,other,gates,fields,clues,next,prev,checkedBy,setBy,abilityGroups} = a;
    const linked = nearby(a), peer = linked.length === 1 ? linked[0] : null;
    const action = kind==='community-action' && peer;
    const name = patch.name || (action && action.words[0]) || (kind==='growth' && id) || (id==='DA_Core_Heatnotes' && label(id))
      || words[0] || (peer && title(peer)) || label(clues.find(c=>c.kind==='community-status')?.value.status) || id;
    const summary = [], tags = [], formatted = obj=>Object.entries(obj ?? {}).map(([k,n])=>label(k)+' '+compact(n)).join(', ');
    const economy = clues.find(c=>c.kind==='economy-layout')?.value;
    if (abilityGroups) summary.push(count(unique(abilityGroups.map(g=>g.group)).length,'ability group')+' (--full)');
    if (checkedBy) summary.push('checked by '+unique(checkedBy.map(c=>label(c.asset))).slice(0,4).join(', '));
    if (setBy) summary.push('set actions or modifiers in '+unique(setBy.map(c=>label(c.asset))).slice(0,4).join(', '));
    let sides;
    for (const {kind:k,value:v} of clues) {
      if (k==='proximity-rule') {
        if (v.requirements.length) summary.push(join(['conditional',...(v.conditionRefs ?? []).map(r=>label(r.target))]));
        sides = v.sides.map(side=>{
          const districtsHere = districts.get(side.type) ?? [];
          const modifiers = clues.filter(c=>c.kind==='modifier-links' && side.modifiers?.includes(c.idx));
          const ids = new Set([...(side.effects ?? []),...modifiers.flatMap(c=>c.value.effects)]);
          const linked = [...ids].map(idx=>effects.get(path+'#'+idx) ?? clues.find(c=>c.idx===idx) ?? {idx});
          const areas = unique(districtsHere.map(d=>label(d.asset)));
          summary.push([side.type,...linked.map(e=>e.value==null ? 'see --full' : preview(e.value)),
            ...areas.slice(0,3),areas.length>3 && '...'].filter(Boolean).join(' '));
          return {...side,districts:districtsHere,linked};
        });
        tags.push(...tagsFor(sides));
      } else if (k==='ability-layout') {
        for (const [i,t] of Object.entries(v.time)) summary.push('time slot '+i+' '+compact(t.weeks)+' wk');
        for (const [i,m] of Object.entries(v.resources)) summary.push('resource slot '+i+' '+formatted(m));
      } else if (k==='economy-layout') {
        for (const [role,cost] of [['construction',v.construction],['upgrade',v.upgrade?.cost]]) {
          if (cost) summary.push(role+' '+[formatted(cost.resources),cost.weeks!=null && compact(cost.weeks)+' wk',
            cost.workforce!=null && 'workforce '+cost.workforce].filter(Boolean).join(', '));
        }
        for (const field of ['integer','fractional']) {
          if (v.resources?.[field]) summary.push(field+' '+formatted(v.resources[field]));
        }
        if (v.workforce!=null) summary.push('operation workforce '+v.workforce);
        if (v.needs) summary.push('needs '+formatted(v.needs));
        if (v.statistics) summary.push('statistics '+formatted(v.statistics));
        if (v.deposits) summary.push(Object.keys(v.deposits).length+' deposit entries (--full)');
      } else if (k==='community-affinity' || k==='policy-layout') {
        for (const x of v.affinities) {
          const axis = affinities.get(x.key ?? x);
          tags.push(axis?.en);
          summary.push((axis?.name ?? x.key ?? x)+(x.amount==null ? '' : ' '+x.amount));
        }
        if (v.ratio!=null) summary.push('ratio '+compact(v.ratio));
        if (v.voting) summary.push(v.voting);
      } else if (k==='research-tree') {
        summary.push(...(v.topicChecks ?? []).map(x=>'topic check '+label(x.topic)));
        summary.push('layout records '+v.layouts.length+' (--full)');
      } else if (k==='conditional-actions') summary.push('conditional branches '+v.length+' (--full)');
      else if (k==='cyclical-event-layout')
        summary.push(...v.interval.map(x=>'interval slot '+x.slot+' '+compact(x.weeks)+' wk'));
      else if (k==='research-layout' || k==='scenario-goal' || /^(weather-|temperature-|heat-|generator-|difficulty-(level|preset|category))/.test(k)
        || /^(proximity-(type|group|config|district|city)|ability-group|community-status|community-action-settings|faction-roster)/.test(k)
        || kind==='scenario' && /^(scenario-|city-|startup-|difficulty-config|injection-|dlc-|map-injection|difficulty-injection|research-injection)/.test(k))
        summary.push(k+' '+preview(v));
    }
    const grouped = clues.some(c=>['modifier-group','difficulty-group','weather-level','conditional-actions','ability-layout'].includes(c.kind));
    const values = unique(clues.map(({kind,owner,value})=>{
      if (economy && ['resource-map','construction-layout','economy-layout'].includes(kind)) return;
      if (kind==='policy-layout' || sides || kind==='cooldown-layout' && clues.some(c=>c.kind==='community-action-settings')) return;
      if (grouped && (kind==='resource-map' || kind.endsWith('effect') || /modifier|ratio/.test(kind))) return;
      if (!patch.data && (kind.endsWith('-layout') || kind==='affinity-threshold' || kind==='resource-map'))
        return kind+' '+preview(value);
      if (kind.endsWith('effect') || /^(timed-modifier|size-modifier)|ratio/.test(kind)) return owner+' '+preview(value);
    }));
    const context = linked.map(b=> {
      const children = b.kind === 'variant' && !b.words[1] ? nearby(b) : [];
      const child = children.find(c=>title(c)===title(b)) ?? (children.length===1 ? children[0] : b);
      return join([title(b),b.kind==='action' && b.patch.note,child.words.at(-1),...children.map(title),
        ...b.clues.filter(c=>c.kind==='cooldown-layout').map(c=>'cooldown '+compact(c.value))]);
    });
    const refs = kind==='law' ? [] : [...next,...prev].filter(b=>['tech','cornerstone','variant','building','policy','ability','law'].includes(b.kind));
    const primary = kind==='growth' ? [] : kind==='event' || kind==='district' ? words.slice(1) : words.slice(1).reverse();
    const options = kind==='law' ? unique(linked.map(title)).join(' / ') : '';
    const brief = join([patch.note,patch.observed,action && words[0],options,...summary,...context,...primary,
      gates.length && 'condition text: '+join(gates),
      ...(kind==='ability' ? other.slice(0,2) : []),...values.slice(0,5),
      ...fields.filter(f=>typeof f.value==='number' || f.value?.weeks!=null).slice(0,5)
        .map(f=>f.owner+'.'+f.name+'='+compact(f.value)),
      ...(!words[1] ? other : []),refs.length && 'related: '+unique(refs.map(title)).join(', ')]);
    if (name!==id && brief && ['building','district','route','tech','ability','action','policy','variant'].includes(kind)) {
      const hint = {rank:patch.priority ?? 3, text:id+' '+(brief.length>112 ? brief.slice(0,112)+'...' : brief)};
      if (!meanings.has(name) || meanings.get(name).rank>hint.rank) meanings.set(name,hint);
    }
    add({kind,id,name,brief,tags:[a.type,...tags,...tagsFor([clues,fields,checkedBy,setBy,abilityGroups,a.districts]),...words,...a.english,...(action?.english ?? []),
      ...(patch.tags ?? []),...(action?.patch?.tags ?? []),...gates,...refs.map(title),...other,...next.map(b=>b.id)],
      priority:patch.priority ?? action?.patch?.priority ?? (kind==='cornerstone' ? 1 : name===id ? 6 :
        ['tech','building','law','ability','policy'].includes(kind) ? 2 : kind==='event' ? 5 : 3),
      detail:{path,patch,words,englishName:action?.englishName ?? a.englishName,conditions:gates,fields,clues,other,
        linkedText:context,checkedBy,setBy,abilityGroups,sides,districts:a.districts,references:next.map(b=>b.id),referencedBy:prev.map(b=>b.id)}});
  }

  for (const document of handbook()) for (const card of sections(document)) add(card);
  for (const card of cards) {
    if (card.kind==='capture') addControl(card);
    else add(card);
  }
  for (const row of raw.prepare(`
    SELECT a.asset,a.path,o.idx,o.name,o.type,group_concat(coalesce(l.local,l.en),' | ') AS label
    FROM assets a JOIN objects o ON o.asset_id=a.id
    LEFT JOIN texts t ON t.asset_id=a.id AND t.idx=o.idx LEFT JOIN labels l ON l.ns='' AND l.key=t.key
    WHERE a.type='WidgetBlueprintGeneratedClass' AND o.idx>0 AND o.type!='ButtonSlot'
    AND (o.type LIKE '%Button%' OR o.type LIKE '%CheckBox%') GROUP BY a.id,o.idx`).iterate()) {
    addControl({kind:'button',id:row.asset+'.'+row.name,name:plain(row.label)||row.name,
      brief:row.type,detail:row,priority:row.label ? 4 : 7});
  }
  for (const {ns,key,local,en} of raw.prepare('SELECT ns,key,local,en FROM labels').iterate()) {
    const name = plain(local) || plain(en);
    if (name) add({kind:'label',id:ns+'#'+key,name,brief:'',tags:[plain(en)],priority:20});
  }
  db.exec('CREATE INDEX category ON cards(kind); COMMIT');
  raw.close();
  db.close();
}

const print = obj => console.log(JSON.stringify(obj));
function search(file,args) {
  const db = new DatabaseSync(file,{readOnly:true});
  const take = (flag,fallback) => {
    const i = args.indexOf(flag);
    if (i === -1) return fallback;
    const n = Number(args.splice(i,2)[1]);
    if (!Number.isSafeInteger(n) || n < (flag==='--limit' ? 1 : 0)) throw Error('Invalid '+flag);
    return n;
  };
  const full = args.includes('--full'), limit = take('--limit',full ? 1 : 5), offset = take('--offset',0);
  args = args.filter(s=>s!=='--full');
  if (!args.length || args[0]==='--stats') {
    for (const row of db.prepare(`SELECT kind,count(*) rows,sum(name!=id) named,sum(brief!='') summarized,
      sum(json_array_length(detail,'$.words')>1) multipleMainTexts FROM cards GROUP BY kind`).iterate()) print(row);
    db.close();
    return;
  }
  const query = args.join(' ');
  const alias = db.prepare('SELECT kinds FROM aliases WHERE name=?').get(args[0])?.kinds;
  const group = alias || db.prepare('SELECT kind FROM cards WHERE kind=? LIMIT 1').get(args[0])?.kind;
  const types = group ? group.split(' ') : [];
  if (group) args.shift();
  const terms = args.map(s=>s.toLowerCase()), key = terms.join(' ');
  const where = [types.length ? 'kind IN ('+types.map(()=>'?').join(',')+')' : "kind <> 'guide'",
    ...terms.map(t=>types.includes('guide') && /\d\p{Script=Han}/u.test(t) && !t.includes(' ')
      ? "instr(replace(search,' ',''),?)" : 'instr(search,?)')].join(' AND ');
  const rows = db.prepare(`SELECT kind,id,name,brief,${full ? 'detail,' : ''}count(*) over() total FROM cards WHERE ${where}
    ORDER BY CASE WHEN lower(id)=? OR lower(id)='da_'||? THEN 0 WHEN priority=20 THEN 8
    WHEN lower(name)=? OR lower(json_extract(detail,'$.englishName'))=? OR lower(json_extract(detail,'$.value.tag'))=? THEN 1 WHEN priority=0 THEN 2
    WHEN instr(lower(name),?) THEN 3 WHEN instr(lower(id),?) THEN 4 ELSE 5 END,
    priority,instr(id,'_PAD_')>0,length(name),name,id,rowid LIMIT ? OFFSET ?`).all(...types,...terms,key,key,key,key,key,key,key,limit,offset);
  const total = rows[0]?.total ?? db.prepare('SELECT count(*) n FROM cards WHERE '+where).get(...types,...terms).n;
  print({query,total,offset,shown:rows.length,scope:'offline; verify active branch, current values and controls in game'});
  for (const {kind,id,name,brief,detail} of rows) {
    const clip = value => !full && value.length>260 ? value.slice(0,260)+'...' : value;
    print({kind,id,name:clip(name),brief:clip(brief),detail:full ? JSON.parse(detail) : undefined});
  }
  db.close();
}

const [file,...args] = process.argv.slice(2);
if (file === 'build') build(...args);
else if (file && file !== '--help') {
  while (args.includes('/')) {
    search(file,args.splice(0,args.indexOf('/')));
    args.shift();
  }
  search(file,args);
}
else console.log('facts.mjs build CATALOG NEW_INDEX [LOCAL_JSON]\nfacts.mjs INDEX [[KIND] TERM ...] [--full] [--limit N] [--offset N] [/ QUERY ...]\nUnscoped searches omit handbook sections. Use KIND guide to search them.');
