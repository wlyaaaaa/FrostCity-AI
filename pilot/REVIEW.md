# Pause, hand over a city and review a run

[简体中文](REVIEW.zh-CN.md) · [Operate Pilot](README.md) · [Setup and recovery](SETUP.md)

Run the examples in PowerShell 7 from the repository root. Keep the run folder, reports and saves private. For a save alone, skip to [Identify the checkpoint](#identify-the-checkpoint). The offline commands never connect to the game.

**Taking over independently from a save?** Give `checkpoint.py` only the assigned starting copy. Compare it with saves from your own run. Leave another mayor's run folder, choices and later outcomes for review afterwards. For an ongoing session follow the handoff below to reconcile completed actions, pending inputs, commitments and deadlines.

## Switch conversations while the city stays open

1. Agree who controls the game. Stop issuing plans. If a plan is still running, use `py -3 -B .\pilot\cli.py stop`. This requests an interruption. **The clock can still run.** Look up the original plan with `py -3 -B .\pilot\cli.py result $jobId`. Check the last input and any pending request before sending anything else.
2. For an authorized handoff in a stable city with the Pilot service still attached, request a conversation pause. Check for `UserPaused` in the returned clock and confirm the actual pause on screen. If a dialog blocks the request, leave the choice open and report the clock as seen. Never assume a stop or a timeout paused the city.

~~~powershell
'{"op":"owner_pause","reason":"Change conversation","impact":"Hold orders"}' | py -3 -B .\pilot\cli.py run
py -3 -B .\pilot\handoff.py $env:PILOT_HOME
~~~

3. Leave the service attached for the incoming conversation. Pass along the repository and run folder paths, the player's current goal and limits, the last checked operation and job ID, any unverified effect, commitments and deadlines. Keep the previous operator idle. The incoming AI decides what to do next. If the player wants advice, keep it separate from pending orders. Supply the paths and goal separately when using this example.

> Read the Pilot guide and run handoff.py on this run folder. Check the clock, prompts, last input and outstanding requests. Tell me what is paused and what remains uncertain. Wait for control before issuing orders.

4. In the new shell set `$env:PILOT_HOME` to that same folder. Run `handoff.py` again. Inspect `service.ageSeconds`, `current`, `queued`, `inflight`, `stopRequested` and `pauseRecord`. A service heartbeat ages during long jobs. If it is stale or missing, check the service before reconnecting. Never start a second operator or clear a pending request by deleting files. Use the [recovery guide](SETUP.md) if the service or game closed.
5. With the service connected, no outstanding write and control returned, check the live clock and alerts. Only for the reviewed owner pause above, clear the handoff **without starting time**. For a repair or initial pause, use the recorded kind and the real resolution. A conversation change alone never authorizes resumption.

~~~powershell
'[{"op":"read","name":"time"},{"op":"alerts"}]' | py -3 -B .\pilot\cli.py run
'{"op":"resume","kind":"owner","resolution":"Control returned and queue reviewed","play":false}' | py -3 -B .\pilot\cli.py run
~~~

Check the returned clock and any pending panel. Re-read choices and prices. For a manual pause, begin a new paused batch with `pause` or use a separate `play` when ready. Resolve automatic pauses at the actual prompt. Never replay the old plan. If the game exited, preserve the final save copy through [removal](SETUP.md), then start a fresh run from that copy. Use fresh observations, references, job IDs and sequence numbers.

## Read the handoff

~~~powershell
$h = py -3 -B .\pilot\handoff.py $env:PILOT_HOME | ConvertFrom-Json -Depth 100
$h.service
$h.inflight
$h.focus
$jobId = $h.focus.lastNonClockInputJob
if ($jobId) { py -3 -B .\pilot\handoff.py $env:PILOT_HOME --job $jobId }
# Optional, after identifying a candidate save copy
py -3 -B .\pilot\handoff.py $env:PILOT_HOME --save "$saveCopy"
~~~

- Check `service.state` first. An `active` heartbeat is under eight seconds old. After that, `delayed` means the Windows service lock is still held, `stopped` means the lock is free and `unknown` means the check was inconclusive or unavailable. A missing `service` means there is no heartbeat record. For `delayed`, inspect `current`, `inflight` and `cli.py result $jobId`. Do not start a second service.
- `inflight.status` can show a pending reply (`awaiting-receipt`), expiry before dispatch (`not-dispatched`), a successful receipt (`dispatched`) or an outcome needing review (`check`). Match any `lateReceipt` in the job result or `jobs` by request ID. It covers one request. It cannot establish the effect of the whole step or restart a stopped plan.
- `focus` points into `jobs`. Compare the latest job, the last job with an input outside clock controls, and the last stopped input job. A successful read may follow a failed order. These are historical pointers. Check later evidence for resolution. `--job` includes that plan and its individual attempted inputs and replies. Inspect `lastLateWrite` separately by request ID.
- `checked` lists steps that passed Pilot's checks. `checkEffectAt` is a zero-based step requiring inspection. `unattempted` lists steps never reached. A receipt can precede a failed check. Confirm actual changes in the queue, stock, law or prompt before spending or choosing again. If `resultFound` is false, review the journal and interruption files below.
- `lastObserved` is a dated sample. `saved` stays null without a readable copy. `observedMinusSavedTicks` is simple subtraction. `candidateDifferences` shows [saved, observed] for unequal shared population, available workers, stock and selected needs when both records have one city of the same type. Missing readings are omitted. **Neither city type nor clock proves continuity.** Check the actual slot and run first. Concurrent writes can span samples. Re-read after the plan settles.
- Check top-level `issues`, `saved.issues` and `lastObserved.errors` separately. A missing journal, missing observation, damaged journal line or unreadable save gives a partial report and exit code 1. Unknowns stay unknown.

Compare three records. The save shows what reached disk, the last observations show what Pilot could read, and the journal records what Pilot tried. Keep each run's sequence numbers, object references and job IDs together. A clock value alone cannot identify a campaign or tell you who paused it.

## Identify the checkpoint

Keep the run folder and final observations through [shutdown](SETUP.md). Match the chosen save slot and final save confirmation to the new or changed `.sav` files from that run. After removal, use the campaign retained under `results`. Synchronization can change file timestamps. If the candidates disagree, report them separately.

Run the following against an already available local **copy** of each relevant candidate. The standalone reader uses only Python's standard library and writes no files.

~~~powershell
$review = (Resolve-Path .\pilot).Path  # From the repository root
$s = py -3 -B "$review/checkpoint.py" "$saveCopy" | ConvertFrom-Json -Depth 100
$s | Select-Object version,startup,type,week,ticks,key,requiredDlcIds,issues
$s.cities | ConvertTo-Json -Depth 8
$s.deathEventLog.byWeek | Format-Table week,entries,count
$s.specialCauseDeaths
~~~

The short key identifies the compressed body, independent of the display name. Read version, startup, type, week and ticks first. A week has 1,680 ticks, a day 240. Use ticks from the same uninterrupted campaign to order evidence. The same week or tick does not establish identical state. A player can spend resources while paused. A readable save still needs a successful load in the game to confirm compatibility.

- Review issues and city identity first. City keys are local to one save. Check population, groups, free workers, stock, needs fulfilled versus required, temperature level, five problems, tension and their targets per city. Compare conditions to the last observed HUD and resource rates. Heating and shelter totals cannot establish residential warmth.
- `enabledDlc` and `requiredDlcIds` are the two ID lists stored in the header. Check the local installation and the game's load screen for compatibility. A missing or unreadable list leaves the requirement unknown.
- `needBalance` subtracts required from fulfilled only for needs with both readings. Negative means unmet in this snapshot. It cannot predict days left. `unfinishedDistricts` and `unfinishedBuildings` count in-progress units by saved type for a recognized single-city inventory.
- An empty `TargetDemand` object (`{}`) means the save recorded zero entries. A missing map is reported in `issues`. The live resource view can list zero demand for each resource while `stockpileDemand` and `NeedsRequired` remain positive. Use observed stock changes and update periods to estimate depletion. Target supply and demand alone exclude other uses.
- Active quest IDs come from the active list joined to quest instances. `researchInProgress` uses the current outcome and associated operation. `constructionInProgress` covers recognized jobs still underway. Compare them to the visible tasks, timers, queue and last reads. A missing value, empty match or unresolved ID cannot rule out work. The death event log is separate from the displayed counter. Never certify zero deaths from a save.
- A single save's `deathEventLog` covers all retained rows. Each item in `events` gives a tick, week and count. Even identical rows at the same tick are kept separately. `byWeek` groups rows and people by week. Read `specialCauseDeaths` separately. An empty map has no listed causes. It cannot establish zero counts. The map does not link causes to individual rows. Never add its counts to the log or assign them to a particular week.
- The reader accepts PC 1.5.0, 1.5.1, 1.7.0 and 1.7.1 saves. Checks covered single-city Utopia copies on all four versions and Tesla story copies on 1.7.0. The 1.5.x samples lacked the recognized death event log. Empty settlements and multiple cities still need confirmation.

## Compare two saves offline

Use two local copies in the order you played them. A run folder is optional. From the repository root in PowerShell, substitute the paths to the earlier and later copies.

~~~powershell
$pair = py -3 -B .\pilot\checkpoint.py "$earlier" "$later" | ConvertFrom-Json -Depth 100
$pair.before, $pair.after
$pair.status
$pair.versionWarning
$pair.skipped
$pair.changes | ConvertTo-Json -Depth 8
$pair.changes.votingHistory | Format-Table ticks,policy,passed,aye,nay,other
$v = $pair.changes.latestVote
$v | Select-Object ticks,policy,passed,aye,nay,other,status,unknown,unassigned,reason
$v.byCommunity | Format-Table community,aye,nay,other,unknown
$d = $pair.changes.deathEventLog
$d | Select-Object afterTicks,throughTicks,entries,sumCounts,firstTicks,lastTicks,atStartTick
$d.byWeek | Format-Table week,entries,count
$d.events | Format-Table week,ticks,count
~~~

Read `status` first. `compared` requires a matching playthrough ID and increasing ticks. `sameTick` shows differences in argument order only. Both saves can come from a pause. Different or unknown playthroughs, duplicate bodies and reversed ticks return a reason without changes.

Use matching save versions or **1.7.0 → 1.7.1** in that order. We checked that upgrade on a single-city Utopia run saved again after loading the older copy. For this pair, read `versionWarning` and `skipped`. Loading and game updates can change values independently of player actions. Compare only shared readings and check each missing field in the individual reports. Other mixed versions return `differentVersion` when the reader supports both files.

The playthrough ID survives a reload. For each action, voting or death history readable in both saves, the earlier records must match the start of the later list. If records conflict, shrink or add events before the earlier save, `historyMismatch` withholds changes and identifies the list in `history`. A branch or a shortened log can cause this. Matching histories still leave room for a branch, especially when a history is in `skipped`.

**Who backed the proposal?** Keep configured attitudes, negotiation forecasts and actual votes separate. For the clearest breakdown, save while paused just before voting and again as soon as voting finishes. Compare copies of those saves. When the interval adds votes, `changes.latestVote` covers the last one. See `changes.votingHistory` for the totals of all new votes.

To distinguish **negotiation stance, chance of voting for the bill and the recorded vote**, run `py -3 -B .\pilot\checkpoint.py "$earlier" "$later" --ballot` on the same pair of saves. [Check the ballot](../catalog/RUNTIME.md#ballot) against the policies, promises and group conditions. A pending agenda may still have delegate records from the previous vote.

For in-game names, build a [Catalog facts database](../catalog/README.md) for the same game build in your preferred language. Pass the returned `$facts` path to `--facts` from the repository root.

~~~powershell
$pair = py -3 -B .\pilot\checkpoint.py "$earlier" "$later" --facts "$facts" | ConvertFrom-Json -Depth 100
$v = $pair.changes.latestVote
$v | Select-Object policyName,policy,passed,aye,nay,other,status,unknown,unassigned,reason
$v.byCommunity | Format-Table communityName,aye,nay,other,unknown,community
~~~

For either one or two saves, `--facts` also adds `policyName` to `votingHistory` and `communityName` to `communityActions`. Each lookup requires one usable title for the exact category and ID. Missing or ambiguous entries keep just the ID. Vote counts still come from the saves.

- `byCommunity` lists confirmed aye, nay and other counts by community or faction asset ID. A `complete` result accounts for every vote. With `partial`, read each count as a lower bound. With `unavailable`, use only the totals and check `reason`.
- An earlier copy at the ballot tick can identify the groups of representatives replaced since the vote. A row's `unknown` counts members whose votes are missing. The overall `unknown` already includes these votes and may include votes with no known group. `unassigned` splits this overall gap by vote choice. Avoid double counting and never interpret a gap as abstention.
- The reader checks the finished vote flag, agenda and counts against the last record. A full set of explicit representative results can reconcile with all totals even when some `Voted` flags are unset. For incomplete records, the reader only counts explicit results marked `Voted`. It excludes members generated after the vote and never fills gaps from attitudes or current seat counts.

**Use `changes.deathEventLog` for the interval.** It counts newly retained rows strictly after the earlier tick through the later tick, inclusive. Any new rows at the starting tick appear separately under `atStartTick`. `entries` counts rows. When present, `sumCounts` totals the people in them and `firstTicks` and `lastTicks` mark the first and last rows. Equal save ticks or an unreadable log on either side skip this comparison.

**Fictional example.** The week 30 and week 40 saves retain the same two rows totaling 12 people. Report “no new death records” for that interval. This cannot establish zero deaths. The week 50 save adds two rows, three people in week 43 and four in week 46. For weeks 40 to 50, report two new rows totaling seven people. The final total of 19 includes 12 already on record.

Most changes are pairs of earlier and later values. Read each copy separately for the full inventory, current challenges where recorded, research progress and construction queue. Inspect both issue lists and `skipped` before drawing conclusions. A missing key on one side of a law or city map stays unknown.

| Field | What the comparison establishes |
| --- | --- |
| `finishedDistricts` and `finishedBuildings` | Counts by saved type in one city. A unit ID and type must belong to the same actor as a finished construction component. Counts include initial objects, district hubs and upgraded variants. An upgrade can reduce one count and increase another. Check output separately for staffing and shutdowns. |
| `unfinishedDistricts` and `unfinishedBuildings` | Counts of units under construction. A drop can mean completion or cancellation. Inspect the finished counts and queue. |
| `activeQuestIds` and `currentChallenges` | Added and removed entries, including repeated IDs. Disappearance alone cannot establish success. |
| `activePolicies` | The player's current choice for each matching law, including defaults and unregulated states. The independent nation's policy map can contain the same law with a different value. |
| `votingHistory` | Newly retained votes with their saved ticks, proposed policy, outcome and counts. The `passed` flag comes from the record. `other` is the third count. A failed proposal can appear repeatedly while the law stays unchanged. |
| `communityActions` | Additional actions recorded by the game, with ticks and the community type where resolved. A missing community name appears as `null`. Count repeated requests individually. A funding request alone cannot establish the amount collected. |
| `researchedOutcomes` | Added and removed outcomes from the player nation's researched lists. An outcome can be granted by the scenario. Topics, unlock references and work still in progress are separate. |
| `territoryStates` | Counts from current exploration components. The map also stores initial states. A territory can start charted, so use the counts to track map coverage only. |
| `outpostConnections` | Counts by outpost type and current connection type. A connection alone cannot establish operation, output or delivery. |
| `city` | Changes in matching fields for a single city of the same type, including groups, labour, stocks, needs and supply targets. These are endpoint values. Check intervening events before attributing a gain to a building or law. |

Single-copy histories show all retained records. The game may omit events. For a funding review, group the records by action and community, then compare their timing with stock, votes and any recorded receipts.

~~~powershell
$pair.changes.communityActions | Group-Object action,community | Select-Object Count,Name
$pair.changes.votingHistory | Format-Table ticks,policy,passed,aye,nay,other
~~~

Use the asset names in a local [Catalog](../catalog/README.md) for labels and rule references. Check the game version first. A current rule can differ from the rule used by an older save.

## Find the last observed state

Use the same Pilot code and the archived run directory. These commands read local files even after shutdown. Substitute the actual paths for the variables. No service is needed.

~~~powershell
$tool = $review
py -3 -B "$tool/cli.py" --home "$pilotHome" status --short --sections hud quests wilds
$last = py -3 -B "$tool/cli.py" --home "$pilotHome" status --full | ConvertFrom-Json -Depth 100
$last | Select-Object seq,observed,errors,current,inflight,interrupted,lastDisplay,firstPositiveDisplay,lastSource,firstPositiveSource
$last.data.world.time
$last.data.world.hud
$last.data.politics.council
Get-Content -LiteralPath "$pilotHome/changes.jsonl" -Tail 16
Get-Content -LiteralPath "$pilotHome/journal.jsonl" -Tail 35
~~~

Use `observed` in `snapshot.json` to date each section. Offline, `ageSeconds` includes time since shutdown. The HUD, world, politics, energy, districts, wilds, abilities and alerts have independent observation times. Check `errors` and partial readings. Recover gaps from earlier job results, `changes.jsonl` and the last visible city frame. For a longer interval use `status --since N` with the last reviewed sequence number from that run. Compare recorded changes with `active` and the latest readings to find conditions still present.

| Question | Evidence to compare |
| --- | --- |
| Could residents meet their needs? | Match the selected city and time. Compare the HUD balances with district heat, residents, homelessness and the relevant need. A resource can show zero stock and zero change while supply falls short. Check the update period before projecting a deadline. |
| Was there time for another vote? | Read the council phase, agenda, vote state and promise objectives. Use the recess clock only during recess. A full interval can appear during agenda selection. Check the active law and remaining promises after the results screen closes. |
| Did an expedition or outpost recover? | Compare the specific territory, site, choice and post with their own weather and stop reasons. Check the expedition report, returning teams, route, production and actual stock. Keep digging crews distinct from scouts. |
| Did construction or an ability finish? | A new construction job establishes a start. Check the finished district and its output. For abilities, compare the same owner and phase over advancing ticks. A previous finish time or an estimated cooldown alone cannot prove availability. |

For the death counter, compare `death-hud.jsonl`, `firstPositiveDisplay`, `firstPositiveSource` and `lastDisplay`. Record the counting period, visibility, tick and any blind interval. Never sum intermediate animation values or substitute a hidden source value for a visible one. Check the two saved `deathEventLog` summaries separately. The logs may omit events or cover different periods.

## Reconcile an interrupted plan

For a [pace request](README.md#orders-and-alerts-in-one-call), look up each ID in `jobs` in order. Label resolution can add an initial read. A timed wait can add a separate `pauseJob`. The last job may only read the prompts and clock. If the client exited early, find the matching `begin` entry in the journal. Set `$jobId` to the ID of the plan you are reviewing.

~~~powershell
$plan = py -3 -B "$tool/cli.py" --home "$pilotHome" result $jobId | ConvertFrom-Json -Depth 100
$plan | Select-Object ok,step,error,unresolved,pending,lateReceipt
$plan.done | Select-Object op,elapsed
Get-Content -LiteralPath "$pilotHome/journal.jsonl" | Select-String -SimpleMatch $jobId
~~~

1. Read the journal in order within the job. A `step` gives its zero-based index. An `action` records an attempt and the following `receipt` carries the reply, including `reply.id`. One step can issue several inputs. `observed` means the step passed its programmed checks. Inspect `done[index].result` for the returned evidence. Each `elapsed` value is cumulative from plan start.
2. On a stop, `pending` includes the unfinished step, which may already have affected the game. Inspect `unresolved.name`, `args`, `status` and `detail`. A `dispatched` input received a successful reply. Look for its effect in later observations. If a result is missing, check `current.json`, `interrupted-*.json`, `unstarted-*.json`, `inflight.json` and any matching `late` reply. Allow for direct player input between samples. Never replay an uncertain input.
3. Separate the control event from the outcome. In a fictional example, a button returns `OnButtonClicked` but the panel check times out. A later `alerts` result shows an open prompt. Check the current choices and any earlier receipts before acting.
4. Check the clock after an interruption. A `watch` stopped by a new signal can list a `Speed1Button` press in `unresolved` because the monitor requested a slowdown during the wait. Match `automatic-slowdown`, the press receipt and the next clock sample. Check for a separate pause and its reasons. A stopped plan does not freeze time.

## Summarize the handoff

Report the **saved state**, the **last observed state** with its timestamp and any later gap, then the **last confirmed change, unresolved changes and first priorities on return**. Separate post-save gains and losses from loadable progress. Compare open choices, deadlines, research, funding and cooldowns with the shortest danger window, especially exposure or heating loss. For a later authorized return, use a fresh run. Verify the loaded city, clock, choices, costs, queue and controls before acting. Leave old references and requests behind.

**Sample player report (fictional)**

> I loaded the week 52 save in the game. Research was still underway. In the previous session, the screen showed it completed in week 54, but I never saved that progress. Resume from the research progress shown in week 52.

The first release trial covered branching from a relay save, switching AI conversations and saving again. **After playing**, see the [comparison of the original runs](../lab/compare.md) in Chinese. Keep the trial branch separate from those runs.
