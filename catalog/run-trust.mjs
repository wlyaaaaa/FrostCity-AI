/** Saved components, lookup tables and active clocks. Do not estimate total trust. */
const rounded = v=>Number(v.toFixed(6));

export function run(db,input={}) {
  const paths = {};
  function path(id) {
    const rows = db.prepare('SELECT path FROM assets WHERE asset=?').all(id);
    if (rows.length!==1) throw Error('Missing or ambiguous asset '+id);
    return paths[id] = rows[0].path;
  }
  function clue(id,kind,type=null) {
    const rows = db.prepare('SELECT value,type FROM clues WHERE path=? AND kind=?').all(path(id),kind)
      .filter(r=>!type || r.type===type);
    if (rows.length!==1) throw Error('Missing or ambiguous '+id+' '+kind+'. Refresh the catalog.');
    return JSON.parse(rows[0].value);
  }
  const config = clue('DA_TrustConfig','trust-config'), scales = {}, curves = {}, observed = {};
  for (const id of [...config.types,'DA_Tension']) {
    const {levels} = clue(id,id==='DA_Tension'?'statistic-layout':'trust-levels');
    scales[id] = levels.map(({trait,threshold},i)=>{
      const label = db.prepare('SELECT en,local FROM wording WHERE path=? ORDER BY idx,at LIMIT 1').get(path(trait));
      for (const k of Object.keys(label??{})) label[k] = label[k]?.replace(/<[^>]*>/g,'');
      return {trait,threshold,nextThreshold:levels[i+1]?.threshold,...label};
    });
  }
  for (const id of config.curves)
    curves[id] = clue(id,'curve-float').keys.map(({x,y,interpolation})=>({x,y,interpolation}));
  for (const [key,id] of [['trust','DA_OverallTrustType'],['standing','DA_CommunityTrustType'],['tension','DA_Tension']]) {
    if (!(key in input)) continue;
    if (!Number.isFinite(input[key])) throw Error(key+' must be numeric');
    const value = input[key], levels = scales[id], scale = key==='tension'?1:100;
    observed[key] = {value,rawBand:levels.findLast(r=>r.threshold/scale<=value)??null,
      next:levels.find(r=>r.threshold/scale>value)??null};
  }
  const templates = {};
  for (const id of ['BP_TensionFailSimple_Quest','BP_TrustWarning_Quest','BP_TrustFail_VoteOfConfidence_Quest']) {
    const {ticks,weeks} = clue(id,'quest-time');
    const defaults = db.prepare('SELECT name,value FROM fields WHERE path=?').all(paths[id])
      .filter(f=>['Trait','Minimum Acceptable Trust Trait','Keep the Steward Policy'].includes(f.name));
    templates[id] = {ticks,weeks,...Object.fromEntries(defaults.map(f=>[f.name,JSON.parse(f.value)]))};
  }
  const scripts = {};
  for (const id of ['BP_TensionFail','BP_TrustWarning_SA','BP_TrustFail_SA']) {
    const fields = db.prepare('SELECT name,value FROM fields WHERE path=?').all(path(id));
    scripts[id] = Object.fromEntries(fields.filter(f=>/Duration|Immunity|Trait|Threshold|Tag Query|Quest Class/i.test(f.name))
      .map(f=>[f.name,JSON.parse(f.value)]));
  }
  const result = {paths,config,scales,curves,observed,templates,scripts,
    limits:['Raw bands use unrounded readings. The exact engine rounding at a boundary is unknown.',
      'GlobalTrustOffset is not total trust. Point sums and scale checks are not the displayed standing.',
      'Saved duration overrides template time. A deadline alone does not predict success or defeat.']};
  if (!input.communities) return result;
  const active = input.crises?.map(r=>({...r,templateTicks:templates[r.quest]?.ticks,
    dueWeek:r.dueTicks/1680,remainingWeeks:r.remainingTicks/1680,
    targetBand:Object.values(scales).flat().find(l=>l.trait===r.trait)})).sort((a,b)=>a.dueTicks-b.dueTicks);
  const groups = {};
  result.saved = {ticks:input.ticks,GlobalTrustOffset:input.GlobalTrustOffset,active,groups};
  let scale;
  const extreme = 'DA_DL_Society_Extreme_Sandbox';
  if (input.difficultyLevels?.includes(extreme)) {
    const base = clue(extreme,'difficulty-level').relatedLevel;
    if (base==='DA_DL_Base_Society_Extreme') {
      const {slots:s} = clue(base,'parameter-effect','PXTrustScaleModifierEffect');
      if (s[0]===s[2] && s[1]===s[3] && Number.isFinite(s[0]) && Number.isFinite(s[1]))
        scale = result.saved.scaleCheck = {base,positive:rounded(1+s[0]),negative:rounded(1+s[1])};
    }
  }
  function summarize(modifiers) {
    if (!modifiers) return;
    let positive = 0, negative = 0;
    for (const {value} of modifiers) {
      if (!Number.isFinite(value)) throw Error('Invalid trust modifier');
      if (value>0) positive+=value;
      else negative+=value;
    }
    return {count:modifiers.length,positive:rounded(positive),negative:rounded(negative),
      scaledSubtotal:scale && rounded(positive*scale.positive+negative*scale.negative)};
  }
  const global = summarize(input.modifiers);
  result.saved.modifiers = global;
  if (global && scale && Number.isFinite(input.GlobalTrustOffset))
    result.saved.unexplainedOffset = rounded(input.GlobalTrustOffset-global.scaledSubtotal);
  for (const [id,row] of Object.entries(input.communities)) {
    const {GeneralStanding,AffinityStanding,AbsenceStanding,size,fervor} = row;
    const components = [GeneralStanding,AffinityStanding,AbsenceStanding];
    if (!components.every(Number.isFinite)) throw Error('Missing standing component for '+id);
    const modifiers = summarize(row.modifiers);
    groups[id] = {size,fervor,GeneralStanding,AffinityStanding,AbsenceStanding,modifiers,
      componentSum:rounded(GeneralStanding+AffinityStanding+AbsenceStanding),
      unexplainedGeneral:modifiers && scale && rounded(GeneralStanding-modifiers.scaledSubtotal)};
  }
  return result;
}
