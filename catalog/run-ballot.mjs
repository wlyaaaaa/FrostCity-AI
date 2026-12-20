/** Compare a ballot with the cooked vote matrix. The map has no execution order. */
const unique = xs => [...new Set(xs)];
const common = xs => xs.length && unique(xs).length === 1 ? xs[0] : null;
const names = rows => rows.map(r => r.scenario);
const attitudes = ['Core','Neutral','Opposite'];

function select(rows, id, kind) {
  const matches = rows.filter(r => id === r.path || id === r.asset);
  if (unique(matches.map(r => r.path)).length !== 1)
    throw Error(`Expected one ${kind} for ${id}. Use the full catalog path.`);
  return matches;
}

function evidence(db) {
  const items = db.prepare(`SELECT asset, path, kind, idx, at, value FROM clues
    WHERE kind IN ('vote-matrix','policy-layout','law-layout','law-injection',
      'community-affinity','affinity-row','vote-modifier')`).all()
    .map(({value,...r}) => ({...r,...JSON.parse(value)}));
  const by = kind => items.filter(r => r.kind === kind);
  return {
    configs:Object.values(Object.groupBy(by('vote-matrix'), r => r.path)),
    policies:by('policy-layout').filter(r => r.embedded === false),
    laws:[...by('law-layout'),...by('law-injection')].filter(r => r.policies),
    communities:by('community-affinity'), axes:by('affinity-row'), modifiers:by('vote-modifier'),
    groups:db.prepare("SELECT asset,path FROM assets WHERE type='PXCommunityType'").all()
  };
}

function coverage({configs, policies, communities, modifiers}) {
  const all = Object.entries(Object.groupBy(configs.flat(), r => r.scenario));
  const ordinary = /^Proposed(?:(?:Core|Neutral|Opposite)Over|Lesser|Greater|Equal)(?:Core|Neutral|Opposite)$/;
  const special = ['PromisedAye','PromisedNay','ProposedByThem','ProposedIsPromisedToThem'];
  return {
    configurations:configs.map(rs => {
      const regular = rs.filter(r => ordinary.test(r.scenario));
      const pairs = rs.filter(r => special.includes(r.scenario)).flatMap(r =>
        regular.map(o => o.code === r.code));
      return {path:rs[0].path, entries:rs.length, flagSet:rs.filter(r => r.flag === 1).length,
        promiseOrProposerVsOrdinary:{pairs:pairs.length, equalCode:pairs.filter(Boolean).length}};
    }),
    policies:policies.length, communitiesWithAffinities:communities.length,
    sameCodeAcrossConfigs:all.filter(([,rs]) => rs.length === configs.length &&
      common(rs.map(r => r.code)) !== null).length,
    differentFlags:all.filter(([,rs]) => unique(rs.map(r => r.flag)).length > 1).map(([k]) => k),
    modifierEntries:modifiers.map(r => ({asset:r.asset, idx:r.idx, keys:r.scenarios.length,
      includesNONE:r.scenarios.some(x => x.scenario === 'NONE')})),
    input:'Use community, current and proposed IDs or a scenario key. Optionally add config, requestedByCommunity, lawPromised, promisedVote, independent, modifiers or observed.'
  };
}

function alignment(policy, group, axes) {
  if (!policy) return [];
  if (!policy.affinities.length) return ['Neutral'];
  if (!group?.affinities) return [];
  const signs = new Set();
  for (const {key,amount} of policy.affinities) {
    const pair = axes.filter(a => a.row === key);
    if (pair.length !== 1 || amount <= 0) return attitudes;
    if (group.affinities.includes(key)) signs.add('Core');
    if (group.affinities.includes(pair[0].opposite)) signs.add('Opposite');
  }
  return signs.size > 1 ? attitudes : signs.size ? [...signs] : ['Neutral'];
}

function policyInfo(data, id, group) {
  if (!id) return null;
  const [p] = select(data.policies, id, 'policy');
  const {path,asset,idx,at,affinities,centrist,communitySpecific,voting,factionRequirements} = p;
  const laws = data.laws.filter(r => r.policies.includes(asset)).map(r => ({
    law:r.law ?? r.asset, source:r.path, idx:r.idx, at:r.at, communities:r.communities
  }));
  const targets = unique([...(factionRequirements ?? []).map(r => r.faction),
    ...laws.flatMap(r => r.communities ?? [])]);
  let own;
  if (communitySpecific && group && targets.length)
    own = targets.includes(group.asset) || targets.includes(group.faction);
  return {asset,path,idx,at,affinities,centrist,centristTag:p.tags.includes('Policy.Centrist'),
    communitySpecific,voting,targets,own,laws,
    inferredStances:alignment(p,group,data.axes)};
}

// Include competing explanations rather than taking the first true predicate.
// Amounts describe policy affinities. They need not be the engine's rank.
function candidates(input, group, current, proposed, notes) {
  if (input.scenario) return [input.scenario];
  const options = new Set();
  const add = s => options.add(s);
  if (input.promisedVote) {
    if (!['Aye','Nay'].includes(input.promisedVote)) throw Error('Use promisedVote Aye or Nay');
    add('Promised' + input.promisedVote);
  }
  if (input.lawPromised === true) add('ProposedIsPromisedToThem');
  if (group && [group.asset,group.path].includes(input.requestedByCommunity)) {
    const same = !input.requestedPolicy || [proposed?.asset,proposed?.path].includes(input.requestedPolicy);
    if (input.requested !== false && same) add('ProposedByThem');
    else notes.push('Request inactive or for a different policy. Proposer condition omitted.');
  }
  if (!current || !proposed || !group) {
    notes.push('No full policy pair and community. Only explicit conditions and saved evidence are compared.');
    return [...options];
  }
  if (current.asset === proposed.asset) throw Error('Supply the policy before this proposal as current');
  if (current.laws.length && proposed.laws.length &&
      !current.laws.some(a => proposed.laws.some(b => a.law === b.law)))
    throw Error('The supplied policies have no common indexed law');
  if (proposed.communitySpecific && proposed.own !== false) add('ProposedCommunitySpecificToThatCommunity');
  if (current.communitySpecific && current.own !== false) add('ProposedAnythingOverCommunitySpecificToThatCommunity');
  const old = current.inferredStances, next = proposed.inferredStances;
  if (!old.length || !next.length) notes.push('Missing affinity data. No neutral stance assumed.');
  if (old.length > 1 || next.length > 1) notes.push('Mixed or unknown affinities. No assumed weighting.');
  for (const a of old) for (const b of next) {
    if (a !== b || a === 'Neutral') add(`Proposed${b}Over${a}`);
    else for (const rank of ['Equal','Greater','Lesser']) add(`Proposed${rank}${a}`);
  }
  const wasCentrist = !!current.centrist || current.centristTag;
  const isCentrist = !!proposed.centrist || proposed.centristTag;
  if (wasCentrist || isCentrist) {
    if ([current,proposed].some(p => !!p.centrist !== p.centristTag))
      notes.push('Centrist slot and tag disagree. Both regular and centrist readings are retained.');
    if (group.faction || !group.affinities) {
      if (isCentrist) for (const a of old) add(`ProposedCentristOver${a}ToFaction`);
      if (wasCentrist) for (const b of next) add(`Proposed${b}OverCentristToFaction`);
    }
    if (!group.faction) {
      const kinds = input.independent ? [input.independent] : ['Hesitant','Supportive'];
      for (const kind of kinds) {
        if (!['Hesitant','Supportive'].includes(kind)) throw Error('Use independent Hesitant or Supportive');
        if (isCentrist) add(`ProposedCentristTo${kind}Independents`);
        if (wasCentrist && kind === 'Supportive') add('ProposedAnythingOverCentristToSupportiveIndependent');
        if (wasCentrist && kind === 'Hesitant')
          for (const b of next) add(`Proposed${b}OverCentristToHesitantIndependent`);
      }
    }
  }
  return [...options];
}

function observation(matrix, predicted, row) {
  const {resultTooltipKey:key, attitude, canNegotiate, ayeChance, seats, actual, seatScore, savedVoted} = row;
  const keyed = key ? matrix.filter(r => r.textKey === key) : [];
  const fit = r => (attitude == null || r.inferredAttitude === attitude) &&
    (canNegotiate == null || r.flag === Number(canNegotiate));
  // Empty text does not identify a branch. Keep the conditional copy check separate.
  const copied = matrix.filter(r => r.scenario !== 'NONE' && r.textKey === key && fit(r));
  return {seats,attitude,canNegotiate,ayeChance,seatScore,savedVoted,actual,resultTooltipKey:key,
    keyMatches:keyed.map(({scenario,at,code,flag}) => ({scenario,at,code,flag})),
    attitudeAndFlagAgree:keyed.length === 1 && attitude != null && canNegotiate != null ? fit(keyed[0]) : null,
    ifAllFieldsCopied:names(copied),
    consistentWithSavedAttitude:names(predicted.filter(r => attitude != null && r.inferredAttitude === attitude)),
    inconsistentWithSavedAttitude:names(predicted.filter(r =>
      attitude != null && r.inferredAttitude && r.inferredAttitude !== attitude))};
}

function compare(matrix, scenarios, observations) {
  const predicted = matrix.filter(r => scenarios.includes(r.scenario));
  const missing = scenarios.filter(s => !predicted.some(r => r.scenario === s));
  return {
    config:matrix[0].path, idx:matrix[0].idx, missing,
    candidates:predicted.map(({scenario,code,inferredAttitude,flag,textKey,at}) =>
      ({scenario,code,inferredAttitude,flag,textKey,at})),
    commonAttitude:missing.length ? null : common(predicted.map(r => r.inferredAttitude ?? null)),
    commonFlag:missing.length ? null : common(predicted.map(r => r.flag)),
    observed:observations.map(o => observation(matrix,predicted,o))
  };
}

function modifierInfo(effect, keys, proposed, input) {
  const {path,idx,at,mode,policy,scenarios} = effect;
  const hits = scenarios.filter(r => keys.includes(r.scenario));
  const missing = keys.filter(k => !hits.some(r => r.scenario === k));
  const active = list => list?.some(id => id === effect.asset || id === path);
  const imprint = [input.earlierActiveImprints,input.activeImprints].some(active)
    ? {earlier:active(input.earlierActiveImprints),later:active(input.activeImprints)} : undefined;
  return {path,idx,at,mode,policy,imprint,policyMatches:policy && proposed ? policy === proposed.asset : null,
    entries:hits, missing,
    commonWeights:!missing.length && hits.length && common(hits.map(r => JSON.stringify(r.weights)))
      ? hits[0].weights : null};
}

// Saved totals cover more seats than the subset with readable vote details.
// Keep them separate from every calculation over observed signatures.
const sessionFields = [
  'ticks','snapshotTicks','earlierTicks','phase','finished','agenda','status','reason','council',
  'requested','forced','requestIssue','requestedByCommunity','requestedPolicy','newVotes',
  'currentSource','law','activeAtSave','currentName','proposedName','activeAtSaveName',
  'requestedByCommunityName','requestedPolicyName'
];
const groupFields = [
  'communityName','seatsAtSave','actual','unreadableDetails','generatedAfterVote',
  'activeImprints','earlierActiveImprints'
];
const saved = (row, fields) => Object.fromEntries(fields.filter(k => Object.hasOwn(row,k)).map(k => [k,row[k]]));

function one(data, input) {
  const notes = [];
  let community;
  if (input.community) {
    const [group] = select(data.groups,input.community,'community');
    community = data.communities.find(r => r.path === group.path) ?? group;
  }
  const current = policyInfo(data,input.current,community);
  const proposed = policyInfo(data,input.proposed,community);
  const keys = unique([current,proposed].flatMap(p => p?.affinities.map(a => a.key) ?? []));
  const axes = data.axes.filter(a => keys.includes(a.row) || community?.affinities?.includes(a.row))
    .map(({path,idx,at,row,axis,opposite,slot6}) => ({path,idx,at,row,axis,opposite,slot6}));
  const scenarios = candidates(input,community,current,proposed,notes);
  if (scenarios.length > 1)
    notes.push('Competing conditions or rank alternatives. Common results apply only to the listed candidates.');
  if (scenarios.includes('NONE')) notes.push('NONE has no confirmed attitude or fallback behavior.');
  const observed = input.finished === false ? [] : input.observed ?? [];
  const parts = axes.filter(a => community?.affinities?.includes(a.row));
  let factionSeatScore;
  if (community?.faction && parts.length === 3 && unique(parts.map(a => a.axis)).length === 3 &&
      parts.every(a => Number.isInteger(a.slot6))) {
    const slot6Sum = parts.reduce((sum,r) => sum + r.slot6, 0);
    factionSeatScore = {slot6Sum, checks:observed.filter(r => r.seatScore != null)
      .map(({savedVoted,seatScore,seats}) => ({savedVoted,seatScore,seats,agrees:seatScore === slot6Sum}))};
    notes.push('The faction sum may encode a position on the three axes. Vote weights are separate.');
  }
  if (input.finished === false) notes.push('Unfinished session. Representative details may belong to an earlier vote.');
  if (observed.length) notes.push('Check nonempty keys against the matrix. Blank text alone cannot establish a promise. Flag checks use saved CanNegotiate. Other conditions may block talks.');
  const configs = input.config ? [select(data.configs.flat(),input.config,'configuration')] : data.configs;
  const comparisons = configs.map(rs => compare(rs,scenarios,observed));
  const keyed = observed.filter(o => o.resultTooltipKey);
  const compatibleConfigs = keyed.length ? comparisons.filter(c =>
    c.observed.every(o => !o.resultTooltipKey || o.keyMatches.length)).map(c => c.config) : null;
  const relevant = unique([...scenarios,...comparisons.flatMap(c =>
    c.observed.flatMap(o => names(o.keyMatches)))]);
  const imprints = [...input.earlierActiveImprints ?? [],...input.activeImprints ?? []];
  const ids = [...input.modifiers ?? [],...imprints.filter(id =>
    data.modifiers.some(r => r.asset === id || r.path === id))];
  const modifiers = unique(ids.flatMap(id => select(data.modifiers,id,'modifier')))
    .map(effect => modifierInfo(effect,relevant,proposed,input));
  if (modifiers.length) notes.push('Imprint states refer to the save times. Activation during the vote, stacking, omitted keys and conversion to seats are unresolved.');
  notes.push('Attitude describes a position. It does not determine individual votes.');
  const {ticks,snapshotTicks,finished,requestedByCommunity,requestedPolicy,lawPromised,promisedVote,independent} = input;
  const context = {ticks,snapshotTicks,earlierTicks:input.earlierTicks,finished,
    requestedByCommunity,requestedPolicy,lawPromised,promisedVote,independent};
  return {...saved(input,sessionFields),...saved(input,groupFields),
    context,community,current,proposed,axes,factionSeatScore,compatibleConfigs,comparisons,modifiers,notes};
}

export function run(db, input = {}) {
  const data = evidence(db);
  if (!Object.keys(input).length) return coverage(data);
  if (!input.byCommunity) return one(data,input);

  const {byCommunity, ...shared} = input;
  for (const k of ['lawPromised','promisedVote','independent','modifiers','scenario'])
    if (k in shared) throw Error(`Place ${k} inside the relevant byCommunity entry`);
  const observed = shared.finished === false ? [] : byCommunity.flatMap(g => g.observed ?? []);
  const keys = unique(observed.map(o => o.resultTooltipKey).filter(Boolean));
  const configs = shared.config ? [select(data.configs.flat(),shared.config,'configuration')] : data.configs;
  const matches = configs.filter(rs => keys.every(k => rs.some(r => r.textKey === k)));
  // Companion groups with blank tooltips can share a configuration identified by a different group.
  if (matches.length === 1 && keys.length) shared.config = matches[0][0].path;
  const groups = byCommunity.map(group => one(data,{...group,...shared}));
  const sum = rows => rows.reduce((n,r) => n + r.seats,0);
  const checks = groups[0]?.comparisons.map(({config}) => {
    const rows = groups.flatMap(g => g.comparisons.find(c => c.config === config).observed);
    return {config,uniqueKeySeats:sum(rows.filter(o => o.keyMatches.length === 1)),
      attitudeAndFlagAgree:sum(rows.filter(o => o.attitudeAndFlagAgree === true)),
      attitudeAndFlagConflict:sum(rows.filter(o => o.attitudeAndFlagAgree === false)),
      outsideCandidateAttitudes:sum(rows.filter(o =>
        o.inconsistentWithSavedAttitude.length && !o.consistentWithSavedAttitude.length))};
  });
  return {...saved(shared,sessionFields),current:shared.current,proposed:shared.proposed,
    observedSeats:sum(observed),emptyTextSeats:sum(observed.filter(o => o.resultTooltipKey === null)),
    compatibleConfigs:keys.length ? matches.map(rs => rs[0].path) : null,checks,
    byCommunity:groups.map(g => ({...saved(g,groupFields),community:g.community.asset,currentStances:g.current?.inferredStances,
      proposedStances:g.proposed?.inferredStances,factionSeatScore:g.factionSeatScore,comparisons:g.comparisons,
      modifiers:g.modifiers})),notes:unique(groups.flatMap(g => g.notes))};
}
