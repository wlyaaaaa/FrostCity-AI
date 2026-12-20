# Checking Frostpunk 2 mechanics against city readings

[简体中文](RUNTIME.zh-CN.md) · [Build or refresh the indexes](README.md) · [Trace game settings](MECHANICS.md) · [Inspect saves offline](../pilot/REVIEW.md)

Choose a question and supply a save copy, panel readings or hypothetical values. These offline queries read local data and issue no game commands. Story and event queries contain spoilers.

<a id="queries"></a>
## Find a question

[Run a first query](#start) · [How to establish condition order](#conditions)

| Command | What do you want to check? | Example inputs |
| --- | --- | --- |
| [`efficiency`](#efficiency) | How much does each producer make after a staffing change? | District, deposit, buildings, active effects |
| [`demand`](#demand) | How much is needed and issued daily, and when do effects expire? | Save or group sizes and consumption modifiers |
| [`heat`](#heat) | How many more heat batches and how much fuel will a cold snap require? | Save or district balances, generator and fuel order |
| [`growth`](#growth) | Why has growth stalled, and how many people can work or find shelter? | Save or growth level and progress |
| [`problems`](#problems) | What sets a problem’s target, and when might it cross a threshold? | Save or current value, target and multipliers |
| [`trust`](#trust) | Which trust, standing and tension bands apply, and how long until the deadline? | Save or panel readings |
| [`research`](#research) | How long until research finishes, and why do the counters disagree? | One or two saves, or topic, speed and ticks |
| [`ballot`](#ballot) | Whose stance changed after talks, and how did each group vote? | Saves around a vote or policies, community and promises |
| [`district`](#district) | Why is a district ability visible but unavailable? | Save and district ID, or ability and conditions |
| [`unlocks`](#unlocks) | Which check blocks a research or law branch? | Topic or law and known conditions |
| [`events`](#events) | Which event checks and timer branch apply? | Event, tags, difficulty or start weeks |
| [`modifiers`](#modifiers) | Which effects switch on or off when a choice changes? | Source and option, or modifier ID |
| [`scenario`](#scenario) | Which difficulty and expansion rules apply at the start? | Scenario, preset, difficulty overrides and expansions |
| [`logistics`](#logistics) | Which transfer exceeds capacity, and how many teams are missing? | Route, supply and expedition figures |

<a id="start"></a>
## Run a query

In **PowerShell 7** from the repository’s **`catalog` directory**, use Node.js 24+ and the [build guide](README.md) to refresh the local indexes. Set `$db = $index.db` for the main catalog. The smaller `$facts` index is for names and summaries. The following lines list the available commands, inspect one command’s scope and try hypothetical values.

~~~powershell
node runtime.mjs --list
node runtime.mjs $db research
'{"topic":"DA_HothouseCropsResearchTopic","speed":0.69,"ticks":2730}' | node runtime.mjs $db research -
~~~

- **Input.** `--list` works without a database. Omitting input passes `{}`. A final `-` reads one UTF-8 JSON object from the pipe. To read it from a file outside the repository, run `node runtime.mjs $db research $jsonFile`. Replace `research` with any command above. Each query returns a JSON object. Append `| ConvertFrom-Json -Depth 100` to inspect its fields.
- **Saves.** Lines starting with `py` require Python 3.11+. Set `$copy` to the full path of your local `.sav` copy. For comparisons, set `$earlier` and `$later` to two copies from the same playthrough in time order. Skip the save reader for package queries or hypothetical inputs. Substitute your own district IDs, asset IDs and active effects.
- **IDs.** Find candidates by name with `node catalog.mjs find $db 'Emergency Shifts' 5`. Use full paths to distinguish namesakes. An object index (`idx`) is local to its owning asset. Look it up again after an update.

<a id="conditions"></a>
## What establishes condition order?

**Identify the owner of each check.** Trace the original groups for [Emergency Shifts](MECHANICS.md#abilities), then compare with your save in [district](#district). See [events](#events) for nested checks and [modifiers](#modifiers) for activation and removal.

~~~powershell
node mechanics.mjs $db trace DA_EmergencyShifts_DistrictAbility --kind ability-layout
~~~

`priority` points to `DA_LowPriorityCategory` for the entire ability. Under `requirements`, slot 12 references three eligibility checks and slot 13 one visibility check. The ability’s priority cannot rank these four checks. Slot numbers and list order alone cannot establish which check runs first or whether the game stops at the first failure.

**Separate three kinds of evidence.** Settings give candidate values and conditions. Saves describe the state at the instant of saving. Calculations depend on assumptions such as an effect staying active and staffing holding steady. An unread field may have a default, remain undecoded or lack a match. Keep alternative explanations when several models fit the same observation.

Package examples below use Windows 1.7.1 (700526), with 1,680 ticks per week. The seven saves cited throughout follow one city, starting on 1.7.0 with six further copies on 1.7.1. These snapshots contain repeated observations. Recheck against your own version, map and expansions.

<a id="efficiency"></a>
## `efficiency` · How much does each producer make after a staffing change?

Start with `district` to see deposit choices. Add `deposit`, operating `buildings` and active `effects`. For extra deposits such as Copper, specify the active `injection` pack. Check ability eligibility in [district](#district).

~~~powershell
node runtime.mjs $db efficiency
'{"district":"DA_Food_Supply_2_Upgraded"}' | node runtime.mjs $db efficiency -
'{"district":"DA_Food_Supply_2_Upgraded","deposit":"DA_SoilDepositCategory","buildings":["DA_F_DrumHothouse_Base"],"effects":["DA_WorkCompensation_Merit_Policy","DA_Ability_ExcesiveFertilization"]}' | node runtime.mjs $db efficiency -
~~~

**Reading the result.** Each `projections` row shows one step. In `baseJobsAtLevel`, `byActor` and `effects[].recipients`, index 0 is the district, followed by buildings in input order. Positive signed amounts represent output and negative amounts represent direct inputs. `outputs` and `inputs` sum them separately in native units per day, per week or as capacity. A null percent shows only the baseline estimate. Check actual issues and inventory in [demand](#demand).

**Settings.** All 110 district and 126 building types on 1.7.1 have operating layouts. The 32 district types referencing the default schedule and four referencing the logistics schedule link to the Default and Late update stages respectively. Both schedules import 20%, 40%, 60%, 80% and 100%. Saved `CurrentLevel` values 0–4 match these five steps. Zero means 20% here. Neither schedule references the separate zero-efficiency asset. Check deactivation independently.

**Inferred order.** Apply flat changes such as a product switch, add ordinary percentage bonuses, truncate each producer’s result, then apply staffing and truncate again.

**Selecting a branch.** Inspect `{"source":"DA_Toggle_IndustrialGoodsProduction"}` for object IDs and conditions. In week 181 the expanded district used `PXModifiersWithRequirements_0`, selected on this build by including `{"source":"DA_Toggle_IndustrialGoodsProduction","modifier":21}` in `effects`. This removes 12 base Prefabs and adds 30 Goods. Do not stack the other branches in that package.

**Emergency Shifts.** For Food Districts and hothouses, add 25 percentage points to the staffing level. Add `"DA_EmergencyShifts_DistrictAbility"` to `effects` above and read `projections[].outputs.DA_Core_FoodResource`. See the same-tick comparison below. Other abilities and resources retain competing projections when the models disagree.

Estimates cover integer potential, which can stay positive while inactive. Check eligibility, extra workforce modifiers, fractional progress, maintenance, storage limits and deliveries separately. Ratios are approximated to six decimal places.

<details>
<summary>Worked observations · What changed on the same tick with Emergency Shifts?</summary>

A week 171 expanded Industrial District made 7 Prefabs from `12 × 1.15 → 13` and `13 × 0.6 → 7`. Truncating only once would give 8. Direct Materials input fell from 50 to 30 without the output bonus.

**Apply each bonus to its own recipients. Truncate each producer’s result before summing outputs.** In week 181, a Food District and its Hothouse at 60% staffing made 27 and 41 Food per day. Each had a base of 60 and Efficiency Bonuses of +15%. Cold reduced only the district's output by 40%. This gives `60 × (1 + 0.15 − 0.40) × 0.6 = 27` and `69 × 0.6 → 41`.

**Observed.** In the example, Efficiency Bonuses and Excessive Fertilisation give each producer `60 × (1 + 0.15 + 0.50) = 99`. In week 191, the combined outputs were 158 at 80% and 198 at 100%. Add `"DA_EmergencyShifts_DistrictAbility"` to `effects` for `99 × 1.25 → 123` each at full staffing. With the game paused at tick 321,650, Emergency Shifts took the district from 198 to 246 and the city from 396 to 444. Scaling the aggregate and truncating would overstate output by one.

**Reduced staffing.** We reloaded a week 191 copy on 1.7.1 and paused at tick 323,050 in week 192. District 18 and its Hothouse were operating. Other sources supplied 198 Food per day. All eight readings came from the same tick, including two observations at 80% with shifts on.

| Staffing | Shifts off, district / city | Shifts on, district / city |
| --- | --- | --- |
| 100% | 198 / 396 | 246 / 444 |
| 80% | 158 / 356 | 206 / 404 |
| 40% | 78 / 276 | 128 / 326 |
| 20% | Unmeasured | 88 / 286 |

**Why 206?** Staffing and Emergency Shifts both carry `slots[2]=1` on their `economy-ratio` effects. Adding 25 percentage points to staffing explains these readings. Each producer makes `99 × (0.80 + 0.25) → 103`, totaling 206. Enabling shifts before reducing staffing or reactivating them at 80% gave the same 206. Multiplying the two factors gives only 198. The recorded `efficiencyPct` of about 1.70 also fails as a direct multiplier of base output. The tool selects this inference for Emergency Shifts on Food Districts and hothouses (`order.model=combinedSum`) and keeps the alternatives in `comparison`. The 60% result with shifts, 168, is a projection. Other skills and resources still show competing estimates where the models disagree.

Seven copies from one city (one on 1.7.0 and six on 1.7.1) matched the projections using active effects across 186 staffing entries, 76 nonzero outputs and 21 direct inputs. We could also compare 36 entries with `ProducedResources`. The samples overlap.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-efficiency.mjs) · [简体中文](RUNTIME.zh-CN.md#efficiency)

<a id="demand"></a>
## `demand` · How much is needed and issued daily, and when do effects expire?

Set `$copy` to a local 1.7.0 or 1.7.1 save copy. The first command shows coverage and allocation rates. The next commands reconcile the save and list timed effects, including fundraising and abilities.

~~~powershell
node runtime.mjs $db demand
$r = py -3 -X utf8 -B ..\pilot\demand.py $copy | node runtime.mjs $db demand - | ConvertFrom-Json -Depth 100
$r.cities[0].demand
$r.cities[0].daily
$r.timers | Select-Object asset,community,endWeek,tickInWeek,remaining
'{"find":"FamishedNewcomers"}' | node runtime.mjs $db demand -
~~~

`cities[0]` is the first city returned. Match `cityKey` when checking a specific city. In `demand`, `Nourishment`, `Possession` and `Shelter` track food, goods and shelter needs. Use [growth](#growth) to convert shelter to places and [problems](#problems) to trace crime from a goods shortage.

For a package-only estimate, assume two per-person modifiers apply to one community alongside a fixed requirement for the main city. Each suffix after `#` selects an export `idx`. Use the full `path` for ambiguous names. Check eligibility separately.

~~~powershell
'{"groups":[{"asset":"DA_Sandbox_Dominion_CommunityType","people":22006,"effects":["DA_DL_Economy_Extreme#32","DA_C1_Food_Bohemians#18"]}],"fixed":["DA_BeaconOfHope_FamishedNewcomers_Large_PredefinedModifier#2"]}' | node runtime.mjs $db demand -
~~~

**Demand.** Food per thousand is 20 + 5 − 8 = 17 daily. Sum unrounded community amounts, truncate to 374, then add the city's 70 to reach 444. `residual` is saved demand minus the estimate. Food, goods and shelter matched in all seven snapshots, 21 readings in total. Rates were uniform within each snapshot. Mixed rates and floating-point boundaries remain unverified.

**Deliveries and stock.** For each need, `daily` lists `required`, `received` and `unmet`. `net` subtracts direct inputs and actual deliveries from supply. Missing entries in complete flow maps count as zero. Missing stock is unknown. These readings cannot establish priority when supplies fall short of competing uses.

**Duration.** `timers` sorts by projected expiry. `remaining` is in ticks. The zero-based `source` points into `sources` for object hierarchy, targets and effect fields. Short IDs in `context` are local to one save. Cancellation, refresh and stacking can change the result. Check `issues` for save gaps and `unresolved` for unmatched package data.

<details>
<summary>Save comparison · How could the city issue 444 with daily output of 199?</summary>

At week 181, food supply was 199 and the city issued 444. Stocks supplied the difference of 245 per day. That used 1,715 over seven days, taking reserves from 10,097 to 8,382. Materials fell by 1,610, covering 30 direct inputs and 200 maintenance daily. Goods issued were 75, leaving 211 unmet even with zero net flow.

Extra food for newcomers started at tick 301,280 and lasts 50,400 ticks, projecting expiry at week 209 plus 560 ticks. All 240 readings across seven saves matched a duration, including repeat observations. All 27 expected expiries between snapshots were absent by the next save.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-demand.mjs) · [简体中文](RUNTIME.zh-CN.md#demand)

<a id="heat"></a>
## `heat` · How many more heat batches and how much fuel will a cold snap require?

Look up the generator and mode. Read a save with `$copy` and use `cities[0]` for the first city returned, or enter the fuel order or temperature forecast directly.

~~~powershell
node runtime.mjs $db heat
$heat = py -3 -X utf8 -B ..\pilot\heat.py $copy | node runtime.mjs $db heat - | ConvertFrom-Json -Depth 100
$heat.cities[0].totals
$heat.cities[0].check
'{"generator":"DA_DefaultGenerator","mode":"DA_SymbiosisLevel1_GeneratorMode","power":100,"supply":{"DA_CoalResource":60,"DA_OilResource":50},"order":["DA_CoalResource","DA_OilResource"]}' | node runtime.mjs $db heat -
'{"generator":"DA_S3_Sandbox_TeslaGenerator","celsius":-40,"forecastC":-70,"districts":[{"id":3,"allocation":2,"balance":10,"delta":20,"maxLevel":5}]}' | node runtime.mjs $db heat -
node mechanics.mjs $db trace DA_S3_TeslaGenerator_Sandbox_MainDistrict --kind heat-setup
~~~

**Start with `totals` and `check`.** The reader joins the tower and its districts by component references. For each active district, add allocated batches times warmth per batch to pre-allocation `warmth`. Classify the balance by lower thresholds. Round the batches required for Livable up separately in each district, then sum and multiply by power per batch. One city provided seven snapshots from weeks 151 to 201. Demand and level matched for all 79 active district readings. City heating and warmth accounts matched at all seven points. Check other maps and shared generators in game.

**Who receives heat?** Exclude stale settings in `inactive`. A warmth demand in `withoutAllocation` cannot establish how many batches to allocate. The central district had priority 999, automatic allocation and a requirement override in both package and save, even with city auto-allocation off. Tie breaking remains unknown.

**Fuel equivalents.** The 1.7.1 package lists nine generators and twelve modes. Eleven modes have a decoded fuel map. Omitting the mode selects the configured starting mode. The mixed example uses 60 coal then 20 oil. Reversing the order would use 50 oil alone. The reader preserves saved `order`. For one fuel in use, `observedPowerPerUnit` divides actual output by intake. Override individual base `rates` by resource name. These equivalents omit integer rounding, storage and grid routing. Omitting `power` uses forecast demand, or one batch without districts.

**Forecast only the change.** Enter the current district `balance` and any new `delta`. Set `"weather":false` where the temperature filter does not apply. In the last example a 30°C drop and 20 new warmth yield −90 and a need for three more batches. You can also add `"forecastC":-50` at the top of the Python output. Look up `conditionalSteps` in `allocationConditions` and check actual caps in the district panel. Use each `sources` ID with `mechanics.mjs trace`.

<details>
<summary>Save comparison · How much of the spare power could be allocated?</summary>

At week 201 the city had 17 of 27 batches, or 510 of 810 power. Potential power of 585 left room for two more whole batches. Two power plants and two masts each counted 120 warmth demand without taking batches. This city produced 2.5 power per charge against a base of 2. Holding districts and effects fixed, the estimate at −50 °C is 1,140 power.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-heat.mjs) · [简体中文](RUNTIME.zh-CN.md#heat)

<a id="growth"></a>
## `growth` · Why has growth stalled, and how many people can work or find shelter?

Set `$copy` to a local save copy. For multiple cities, add `--city-key` and one of the listed keys after `$copy`. For growth alone, enter the level, change, progress and unlock state.

~~~powershell
node runtime.mjs $db growth
py -3 -X utf8 -B ..\pilot\growth.py $copy | node runtime.mjs $db growth -
'{"level":8,"delta":4,"progress":0.27918464,"unlocked":true}' | node runtime.mjs $db growth -
~~~

**Growth.** Start from the saved level when available and add `delta` once. Use an exact entry from the save's `GrowthLevelToSizeChangeRate` first, then the highest package threshold at or below that level. In the example, level 8 plus 4 gives `growth.projected` of 12, with one unit of progress per 60 weeks. At that pace, `growth.weeksIfUnchanged` is about 43.25. Level 8 adds zero every 10 weeks.

**Workers.** See `labour.workers` for the total and `labour.free` for idle workers. Subtract actual absences in each community before multiplying by its `PerSizeWorkforce`, then sum.

`labour.targets` estimates each target as its base plus the truncated product of city absence limit and ratio. A refreshed catalog gives 36 community types with an explicit 1 in `community-workforce-layout`, four with that slot omitted and three without a recognized table. Check the save before assigning a value to an omitted slot.

**Housing.** Read `housing.capacity` for places and `housing.shortfall` for the gap. Divide each district's and building's shelter supply by `CachedAverageCommunityShelterNeedRatio` in single precision. Truncate each result before adding up places. Use `housing.unassigned` from `UnassignedCommunitySizes` for the observed count. Check occupancy separately during redistribution, as some individual sites can exceed capacity.

<details>
<summary>Save comparison · Stalled progress, working population and shelter</summary>

Seven snapshots of one city spanned 50.5 weeks. All showed 27.91846% progress. In week 191, picking one highest reached tier per current statistic gave −4 for Squalor, −4 for Crime and −8 for Cold. Starting at 12 from slot 4 of `DA_NaturalGrowthConfig` gave −4, matching the saved level. Separately, `growth.savedEffects` traces saved references by asset path, nested object and count. Each estimate reproduced all seven levels. They describe the same effects, so adding them together would count them twice. Other laws, events or stacking rules may change the result. The saves do not establish census size or precisely when growth resumes.

In week 181, 13,263 of 22,006 people were absent. The 6,326 Doomsayers included 2,456 already counted as absent. The other 3,870 had a workforce factor of zero. That left 4,873 workers, 153 of them free. Subtraction matched the saved economic size for all 40 community observations. The resulting total matched the sum of positive workforce components in all seven saves. The unproductive outsider target was 1,100 in week 181, with just 41 currently absent in that category.

In week 181, 267 shelter units provided 16,684 places, leaving 5,322 people short. One citywide division would add three spurious places. All 83 provider observations matched. The saved `HomelessCount` read zero.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-growth.mjs) · [简体中文](RUNTIME.zh-CN.md#growth)

<a id="problems"></a>
## `problems` · What sets a problem’s target, and when might it cross a threshold?

Look up bands, rates and effects for `Cold`, `Crime`, `Hunger`, `Sickliness`, `Squalor` and `Tension`. Set `$copy` to a local Windows 1.7.0 or 1.7.1 save copy. `estimates[0]` selects the first city. Use `cityKey` to distinguish cities. The last line takes a tick, current value, target and rise and fall multipliers.

~~~powershell
node runtime.mjs $db problems
$result = py -3 -X utf8 -B ..\pilot\problems.py $copy | node runtime.mjs $db problems - | ConvertFrom-Json -Depth 100
$result.estimates[0].readings.Crime | ConvertTo-Json -Depth 8
'{"ticks":287280,"stats":{"Crime":{"current":4,"target":25,"rise":1.25,"fall":1}}}' | node runtime.mjs $db problems -
~~~

**Saved readings.** Run `py -3 -X utf8 -B ..\pilot\problems.py $copy` alone for all six gauges. The reader joins components by ID within each city, matching `TotalStatistics` to `bIsLogicActive`. Add `total` only for active sources. Compare with `base` separately. The sums matched all 42 targets across seven saves from one run. `unexplained` is the target minus the sum. `citySubtotal` groups several city effects. Raw targets can exceed the gauge range. We saw crime at 0 with a target of −1 and tension at 100 with a target of 179.

**Estimated timing.** We treat slots 3 and 4 in `statistic-layout` as rise and fall rates. Apply the respective saved multiplier (`rise` or `fall`) and take one single-precision step toward the target every 240 ticks, assuming a 0–100 range. From weeks 181 to 182, the computed cold, crime, disease and squalor readings matched all four saved floats exactly. Compare the calculated `currentBand` with the saved `trait` and its `activationTicks`. The `rules` include asset paths and raw effects such as hunger and squalor affecting disease.

`crossing.valueTicks` estimates the next threshold crossing. Rounding it up to a multiple of 70 gives `crossing.estimatedActivationTicks`. Targets and multipliers must hold steady. No time is projected without the relevant multiplier. Trait timing cannot predict a popup. See [trust](#trust) for active crisis deadlines and [events](#events) for story branches.

<details>
<summary>Save comparison · Why was the Crime target 25 and when did a reading of 4 pass 10?</summary>

At week 171, a guard tower still listed −7 crime during a protest that disabled it. A goods shortage added 43, nation size added 22 and 27 guard squads removed 40. The target was **25**. Including the inactive tower would give 18. The same protest disabled one hospital's −7 disease contribution. A second hospital still contributed −7.

**Rounding evidence.** The city received 50 of 192 goods. The coefficient in `DA_NeedFulfilment_Possession` is 50. The matching `DA_DL_Economy_Extreme` adjustment adds 20%. Truncating 50 × 142 / 192 to 36, then multiplying by 1.2 and truncating to 43 matches both saved columns. Rounding down only at the end gives 44. At −1.5 per squad in `DA_Militia_Allocation`, 27 squads give −40.5, truncated toward zero to −40. At week 182, cold, crime, disease and squalor contributed 2, 2, 19 and 19 tension. Applying the society multiplier of 1.3 and truncating each raw contribution of 2, 2, 15 and 15 individually matches those figures. Adding the city subtotal of 41 gives 83. These operations are inferred from samples.

Starting at week 171, crime reached 10.25 on day 14 and tension passed 80 on day 8. The predicted activation ticks of 290640 and 289240 match the week 181 save. From week 182, crime and cold crossed 30 with activation ticks of 310100 and 312760, matching the week 191 save. The week 182 disease target of 49 could not predict a crossing of 50 after the target rose to 79. We saw no rising hunger in this run.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-problems.mjs) · [简体中文](RUNTIME.zh-CN.md#problems)

<a id="trust"></a>
## `trust` · Which trust, standing and tension bands apply, and how long until the deadline?

Point `$copy` to a PC 1.7.0 or 1.7.1 save copy. Look up the package tables alone, supply observed readings for a band lookup, or read the standing components, single-city tension and crisis clocks directly from a copy. The last two lines list the saved groups and select one by ID.

~~~powershell
node runtime.mjs $db trust
'{"trust":-0.029,"standing":-0.5,"tension":100}' | node runtime.mjs $db trust -
$r = py -3 -X utf8 -B ..\pilot\trust.py $copy | node runtime.mjs $db trust - | ConvertFrom-Json -Depth 100
$r.saved.active | Format-Table quest,trait,dueWeek,remainingWeeks
$r.saved.groups.PSObject.Properties.Name
$r.saved.groups.DA_Sandbox_Faction_Overseers_CommunityType
~~~

**Read the deadline.** `saved.active` sorts recognized ongoing crises by due tick. `dueWeek` uses the saved start plus duration, and `remainingWeeks` gives the time left. Recheck after a change. `objectiveCounts` gives progress, maximum and optional status. See [events](#events) for scripts that can set different durations.

`observed` compares trust and standing times 100, and tension as supplied, to the raw table. Large negative first thresholds anchor the bottom bands. Engine rounding at boundaries is unknown. Trust below zero has its own `DA_Trust_Negative` band. See [problems](#problems) for the next tension threshold.

**Inspect standing.** `componentSum` adds general, affinity and absence values. For Utopia Builder at Extreme society difficulty, `modifiers.scaledSubtotal` compares positive changes × 0.8 and negative changes × 1.2 against general standing. `unexplainedGeneral` gives the residual. Run `trust.py` alone for individual sources, including repeated entries. The mapping to displayed standing and the weights in total trust remain unknown.

<details>
<summary>Save comparison · Which crisis was due first?</summary>

In 1.7.1 the tension quest template gives 60 weeks, and its story has 75- and 120-week settings. The week 201 copy recorded 75 weeks. Trust recovery started later yet was due first, in 43.83 weeks. Tension had 50.83 weeks left.

This trust objective required `DA_Trust_1` (Tolerated) or higher. The tension objective named `DA_Tension_3` (Severe). That band starts at 50 and the next at 80. A falling meter reaches Severe from the high side. Check actual completion in the quest.

Of 40 records across seven copies of one run, 28 matched. `unexplainedGeneral` was −0.03 for all seven Overseers entries and −0.18 for all five Doomsayers entries. The final `GlobalTrustOffset` was about +0.54 while live total trust was about −0.029. The offset alone cannot give total trust.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-trust.mjs) · [简体中文](RUNTIME.zh-CN.md#trust)

<a id="research"></a>
## `research` · How long until research finishes, and why do the counters disagree?

Use `$copy` for a rate breakdown and time remaining at one instant. Compare `$earlier` and `$later` from one playthrough to check progress. The final line uses only the topic, rate and elapsed ticks. For branch availability see [unlocks](#unlocks).

~~~powershell
node runtime.mjs $db research
py -3 -X utf8 -B ..\pilot\research.py $copy | node runtime.mjs $db research -
py -3 -X utf8 -B ..\pilot\research.py $earlier $later | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","speed":0.69,"ticks":2730}' | node runtime.mjs $db research -
~~~

**Saved readings.** Follow the player nation's `Research → Operation` link to the floating progress, base duration, integer timer and `ProgressScale`. Use the reciprocal of that scale as the rate. `saved.operation.weeksLeftAtSavedRate` gives base weeks times the fraction left divided by the rate. `saved.components` follows the nation's registered effects to their full object paths and multiplies each value by its saved count. `saved.savedSpeedMinusSum` compares that sum with the rate. Check `issues` and any component-level `issue` for gaps. `interval` requires the same topic, outcome and base duration, increasing ticks and progress that has not fallen.

**Look up parameters or model changes in speed.** Omit input to list curve and binding IDs. Each line below is a separate query.

~~~powershell
'{"binding":"DA_ResearchInstituteDynamicModifier","x":[-1,0.8,1,2,2.5,6,7]}' | node runtime.mjs $db research -
'{"curve":"FC_C1_DistrictsToPrefabsRefund_Curve","x":[0,9,18]}' | node runtime.mjs $db research -
'{"effect":"DA_H_Hospital_Change"}' | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","ticks":2730,"entries":[{"binding":"DA_ResearchInstituteDynamicModifier","x":0.8},{"effect":"DA_DL_Economy_Extreme"},{"effect":"DA_Children_ReasonStart_ProgressFallback"},{"effect":"DA_H_Hospital_Change","idx":38,"count":2}]}' | node runtime.mjs $db research -
'{"topic":"DA_HothouseCropsResearchTopic","progress":0.1,"phases":[{"speed":0.69,"ticks":1680},{"speed":0.77,"ticks":1680}]}' | node runtime.mjs $db research -
~~~

The build exposed 42 curves, 23 bindings and 133 topics. Sampling covers linear, held, cubic and weighted segments. Institute inputs 2, 2.5 and 6 yield about 1.30, 1.45 and 2.30. Interpreting post code 3 as linear extrapolation gives 2.50 at 7. A controller could still cap that value. The pre mode is absent, so −1 yields null. Check each binding's inputs and targets even when two controllers share a curve. In place of `speed` supply `entries` with active `{binding,x}` and `{effect,idx,count}` terms. Select the appropriate efficiency tier for each building and split phases where timed effects expire.

<details>
<summary>Save comparison · How did staffing change the rate and why did the timer fall behind?</summary>

**Rate breakdown.** Seven copies of one city covered four research topics. All base durations matched the catalog. The sum was within 0.000001 of the rate each time. With 320/400 workforce, the institute's dynamic value was 0.80. Extreme economy contributed −0.30, a children policy added 0.15, and two hospitals at 60/300 contributed 0.02 each. The result was **0.69**. At another checkpoint the hospitals were at 180/300 and 60/300, contributing 0.08 together. The city had one institute. Combining several partially staffed institutes remains unverified.

**Separate counters.** Housing insulation had a base duration of 20,520 ticks. Both copies one week apart showed a 0.77 rate. Adding `70 × rate ÷ base ticks` in single precision 24 times reproduces the move from 0.765226245 to 0.828267455. The integer timer gained only 24 × 53 = 1,272 ticks, consistent with dropping the fraction from 53.9 each step. Advanced hothouses at 0.69 after 2,730 ticks also fit this model. The 39 steps yielded 0.0560625 progress and 1,872 integer ticks. `interval` compares the actual change to holding the starting rate. Check for pauses, restarts and rate changes in between. Rounding at completion remains unverified.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-research.mjs) · [简体中文](RUNTIME.zh-CN.md#research)

<a id="ballot"></a>
## `ballot` · Whose stance changed after talks, and how did each group vote?

**Read the vote.** Set `$earlier` and `$later` to copies from one playthrough, ideally just before and after a single vote. Inspect the whole chamber first, then check one group.

~~~powershell
node runtime.mjs $db ballot
$all = py -3 -X utf8 -B ..\pilot\checkpoint.py $earlier $later --ballot | ConvertFrom-Json -Depth 100
$all | Select-Object phase,finished,requestedByCommunity,requestedPolicy,current,proposed,activeAtSave
$all.council.byAyeChance | Format-Table ayeChance,seats,actual
$vote = $all | ConvertTo-Json -Depth 100 | node runtime.mjs $db ballot - | ConvertFrom-Json -Depth 100
$vote | Select-Object status,observedSeats,emptyTextSeats
$vote.byCommunity | Format-Table community,seatsAtSave,generatedAfterVote,actual,unreadableDetails
$group = $all.byCommunity[0].community
py -3 -X utf8 -B ..\pilot\checkpoint.py $earlier $later --ballot $group | node runtime.mjs $db ballot -
~~~

- `$group` uses the first listed `community`. Substitute any listed ID. Add `--facts $facts` to the Python command for names. Omit `$earlier` for a single copy. A finished vote uses the earlier policy for `current` only when exactly one vote was added. The later `activeAtSave` may already be the new policy.
- With `finished=false`, inspect the agenda and requester. `observed` stays empty as representative details may still belong to the previous vote. Use the chamber for the current forecast.
- **Check the votes.** `seatsAtSave` counts seats in the later copy. `generatedAfterVote` counts newcomers among them. For a full ballot, read each group’s `actual` under `byCommunity`. A single-group query returns `actual` directly. `aye`, `nay` and `other` count votes with known choices for that group. `actual.unknown` counts seats linked to the group whose choice is unknown. `council.unassigned` tallies remaining votes by choice across the chamber. Leave them unallocated.
- **Check the attitudes and chances.** Some delegates have an identifiable vote but unreadable details such as attitude. Their votes still count in `actual`, with a separate count in `unreadableDetails`. The full ballot’s `observedSeats` counts only seats with readable details. Only these seats contribute to `checks` and `council.byAyeChance`. `emptyTextSeats` counts blank tooltips within this subset. For example, if a group has three confirmed Ayes but only two readable details, `actual.aye=3` and `unreadableDetails=1`. All three choices are known.
- The save reader groups seats by tooltip key, attitude, negotiation flag, chance, seat score and saved vote flag in `observed`. `resultTooltipKey=null` means the tooltip was empty. An explicit result with `savedVoted=false` counts only when all choices reconcile to the totals and no delegate was generated after the vote.
- `earlierActiveImprints` and `activeImprints` list traits active at each save. A missing field means no reading was available. Intervening states and precedence remain unknown.

**Check the settings alone.** Supply `current`, `proposed`, `community` and known promises to compare candidate attitudes for the same group.

~~~powershell
'{"config":"DA_ParliamentConfig","current":"DA_Youth_Unregulated","proposed":"DA_Youth_Tradition","community":"DA_Sandbox_Change_CommunityType","promisedVote":"Aye"}' | node runtime.mjs $db ballot -
~~~

This example compares Dutiful Youth, a Tradition proposal, with an unregulated policy for a community aligned with Reason. The ordinary rule gives Against. A promised Aye competes with it, so `commonAttitude` in `comparisons` is null. Change to `"promisedVote":"Nay"` and both alternatives agree. Use `"lawPromised":true` for a pledge to pass the law for this group and `requestedByCommunity` for the proposer.

To model an agreement, add `promisedVote` to the relevant entry of `$all.byCommunity` and pass the full chamber back. This example applies a hypothetical promise only to `$group`.

~~~powershell
$all.byCommunity | Where-Object community -eq $group | Add-Member -NotePropertyName promisedVote -NotePropertyValue Aye -Force
$all | ConvertTo-Json -Depth 100 | node runtime.mjs $db ballot -
~~~

**When does priority matter?** The three configurations agree on all 32 codes. Flags differ on 18 keys. Pair each of 13 ordinary transitions with each of four proposer or promise cases. In every configuration, 18 of the 52 pairs give the same code. Relative strength for two aligned or two opposed laws remains uncertain. Centrist, community-specific and mixed-axis cases retain alternative readings. Map order cannot settle precedence.

<details>
<summary>Three ballots · How did stances, negotiation flags and votes differ?</summary>

In week 159, the Overseers requested Infectious Badge and their policy alignment also favored it. Both explanations fit.

Before the vote on Paid Essentials, the negotiation panel described the Doomsayers as mostly hesitant. In the post-vote save, all 29 delegates had `Hesitant` as their attitude and `canNegotiate` set to true. All 29 had `ayeChance` set to 0 and voted nay. Check `actual` for votes. A group's stance, the availability of a deal and individual votes are separate readings.

On Dutiful Youth, 21 of 25 Doomsayers voted Nay and four votes were unknown. The later copy had 29 Doomsayers including eight newcomers. From weeks 191 to 201 the chamber moved to another bill, yet 95 identifiable returning delegates retained the previous result, tooltip, stance and chance.

**Week 171 rules out alignment alone for Dutiful Youth.** After negotiations, all 22 identifiable Thinker and Machinist seats recorded For, yet seven voted Nay. Ordinary transitions predict Against and Hesitant respectively. The `outsideCandidateAttitudes` count in `checks` is 22 seats. Adding the agreed Aye conditions for those two groups reduces it to zero. This supports a change in recorded attitude after talks. A general order among promises, proposers and special cases remains unknown.

**Separate the tooltip, ability to negotiate and actual vote.** Across three ballots on 1.7.1, 282 seats could be attributed. For 210 seats the tooltip key identified one of five base matrix entries. The inferred attitude and flag agreed with saved `Attitude` and `CanNegotiate` in all 210. For the other 72, the tooltip was blank. `ifAllFieldsCopied` checks the hypothesis that the game copied all three fields directly. Blank text alone cannot establish a promise. An unfinished session may retain old details, so those observations are excluded.

All 50 identifiable Doomsayer seats in the last two votes matched neutral over neutral. `CanNegotiate` was true even though the panel could lack an offer. The opposing imprint was active in the saves bracketing both votes. Its matching modifier was `[-200,200,-200]`. All 50 seats had `AyeChance` zero and voted Nay. Try `{"scenario":"NONE","modifiers":["DA_NaysayerVoting_Imprint"]}`. The imprint explicitly lists 26 keys including `NONE`. The other six have no explicit entries. A fallback to `NONE` and conversion from weights to seats remain unverified.

`factionSeatScore` compares three-axis positions. All 88 identifiable faction seats with `savedVoted` set matched the sum of the three axis fields, 1 + 10 + 100 for Overseers and −1 − 10 − 100 for Bohemians. Nine more faction seats in the first vote had explicit results with the flag unset and score zero. This supports a position code. It does not establish voting weight.

Across three votes in Windows 1.7.1 (700526), 282 individual votes could be matched. All 118 with chance 1 voted aye and all 106 with chance 0 voted nay. Of the 58 with chance 0.5, 28 voted aye and 30 voted nay. On Paid Essentials, chances of 1, 0.5 and 0 corresponded to 40, 16 and 44 seats, matching the final forecast. These observations do not establish the game's random selection algorithm.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-ballot.mjs) · [简体中文](RUNTIME.zh-CN.md#ballot)

<a id="district"></a>
## `district` · Why is a district ability visible but unavailable?

Try Emergency Shifts with hypothetical conditions. To read a save, set `$copy` to a local 1.7.1 copy and replace `4` with your district ID. List its abilities first, then set `$ability` to one of those IDs.

~~~powershell
node runtime.mjs $db district
'{"ability":"DA_EmergencyShifts_DistrictAbility","districtActive":true,"ongoing":[],"active":[],"policies":["DA_C1F_WorkerShifts_Centrist"]}' | node runtime.mjs $db district -
$districtId = 4
$district = py -3 -X utf8 -B ..\pilot\district_abilities.py $copy $districtId | ConvertFrom-Json -Depth 100
$district.components | Format-Table id,phaseName,visible,requirementsMet
$ability = 'DA_Crush_InProtest_StrengthTier1_DistrictAbility'
py -3 -X utf8 -B ..\pilot\district_abilities.py $copy $districtId $ability | node runtime.mjs $db district -
~~~

**Start with `observed` and `blocks`.** Without an ability ID, Python lists the district’s abilities, including hidden ones. Supply an exact name or full path to inspect one of them. The district number must be unique. Follow `failingRoots` in `blocks` to the corresponding IDs in `checks`. The save reports aggregate results. Individual leaf evaluations are inferences. Even if no block is listed, check the current button, resources and phase.

Pass a Pilot reading from the same district and ability as `observed` to include phase, `unlockFailures` and `costFailures` in the activation checks.

For manual input, supply complete arrays of local `active` abilities and `ongoing` actions, current `policies`, researched `outcomes` and `unlocks`. Omit arrays whose contents are unknown. Examples include `"buildings":[{"id":"DA_H_ResearchInstitute","active":true}]` and `"statistics":{"Squalor":4}`. Minimum thresholds are inferred only for comparison code 3. Policy, unlock and research checks with extra flags remain unresolved. Use `leaves` to supply known booleans by asset-local leaf ID. A `null` result is unresolved. See `disagreements` for discrepancies against the save.

**Visibility and eligibility are separate.** Among 245 abilities on 1.7.1, 219 specify visibility checks (slot 13), 188 ordinary requirements (12) and 9 separate failure conditions (20). Matching each handle by ID and owning component across seven saves gave 5,712 ability records. All 17,136 lists matched package object names and order, including empty lists and repeated states. Check `matchesSavedRoots` on your copy. Stored order cannot establish which failure the engine will report first.

**Exclusions can be directional.** In the hypothetical case, Standardised Shifts blocks Emergency Shifts even in an active district with no protest. Full-Day Shifts, Maximum Capacity Shifts and All Hands on Deck exclude Emergency Shifts in both directions. The two Volcanic Night measures check Emergency Shifts, with no matching direct reverse check. `exclusionChecks` lists only direct NONE groups under ordinary requirements. `listedDistrictPaths` traces group membership. Other abilities may be added separately by DLC.

**Use the current phase.** Use `activatedTicks` during Active and `finishedTicks` during Cooldown. Of 89 abilities with slot 9 and 31 with cooldown candidate 10, 14 have both. No sampled save captured Cooldown. Capture Wild Reindeer (`DA_C1_FeedHerd_Ability`) advertises 10 weeks but stores 5 and 15. Confirm actual delivery in play. Adding the two times cannot establish delivery.

<details>
<summary>Worked observation · Visibility, eligibility and timers</summary>

At week 171 a protest was in progress in district 4. All three responses passed visibility and failed eligibility. Quelling it required the missing Guard Enforcers law (group 28 → leaf 32). A separate resource slot listed 24 guards before adjustments. Preliminary Triage passed ordinary requirements but failed visibility on the protest (leaf 27). Inactive buildings may still count for some checks.

At week 191, inactive district 11 passed visibility and failed eligibility. District 18 passed eligibility during Excessive Fertilisation, and Emergency Shifts activated on a copy.

District 7's previous fertilisation ran from tick 215,740 to 266,140, exactly the 30 weeks in slot 9. It restarted at 305,760 with the old finish tick still present. At tick 320,880 the base estimate was 21 weeks left.

</details>

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-district.mjs) · [简体中文](RUNTIME.zh-CN.md#district)

<a id="unlocks"></a>
## `unlocks` · Which check blocks a research or law branch?

The first command lists configurations and quests. This example checks other branches of the same topic after researching Adaptive Pumps in Utopia Builder.

~~~powershell
node runtime.mjs $db unlocks
$u = '{"asset":"DA_GeneratorUpgradeLvl1ResearchTopic","sandbox":"DA_Unlocks_Extra_Config","state":{"DA_GeneratorUpgradeLvl1_Symbiosis":true,"DA_GeneratorUpgradeLvl1_Dominion":false}}' | node runtime.mjs $db unlocks - | ConvertFrom-Json -Depth 100
$u.families[0].branches | Select-Object asset,state,ifAllBaseLists
~~~

**Oil Pumps return false.** The topic checks the generator upgrade key. Oil Pumps have two further groups. Group 2 accepts either route key. Group 1 excludes a city that has researched Adaptive Pumps. The Adaptive Pumps checks still pass, but `state=true` means they are already researched. Passing these checks does not establish repeatability.

**Supplying city state.** Give `asset` a full path or unique short name. Use `state` only for simple references. Explicit state overrides the optional `sandbox` preset. For qualified building checks or other modes and counts, supply the observed leaf via `checks`. Use `asset#objectIndex` or `fullPath#objectIndex` as the key. Its `true` or `false` value takes precedence over other inputs.

Supply `affinity` by axis. Thresholds assume at least the stated value when there are no extra comparison codes. Use complete `playthroughTags` and `scenarioTags` arrays including applicable parents. Give `tools` booleans keyed by tag. Use `checks` for tool conditions that carry extra flags.

`lists` retains slots and local object IDs. The inferred group codes are omitted or 0 for all, 1 for any, 2 for not all and 3 for none. `ifAllBaseLists` assumes every listed parent and branch requirement applies. Missing data returns `null` unless another result is decisive. An empty set of checks also returns `null`. Expansion `additions` stay separate with no assumed precedence. Variable quest targets show only default candidates under `defaults`.

**The New London quest asks for 75 Oil.** Try `{"asset":"BP_S1_OilAge"}` and read `quests`. In 1.7.1, object 4 calls the resource objective at offset 398. The integer literal at 503 is 75, matching both English and Chinese quest labels. The original text in generator topic object 2 still says 50. The topic checks a key. New London flow object 59 sets it at 38121. Utopia Builder lists it among 28 keys to enable. The onboarding script also writes false at 2733 and true at 7038. The `writes` list identifies code locations. It cannot establish when those calls run or the key’s current state.

**One research outcome can lead to different policy effects.** Use `{"asset":"DA_Alcohol_LawGroup","state":{"DA_ContributionPayersResearchTopic":true,"DA_Contributions_Outcome_Merit":true}}`. Both Privatised Alcohol Production entries check the same outcome and carry a direct Trust parameter near 0.075. Follow `fallbackFrom` to action 1 on a message. It points to a replacement with an additional +4 Sickliness parameter. Keep the two versions separate. Of 45 replacement actions in 1.7.1, 2 belong to a message and 43 to a specific choice. Choice `links.slot` starts at 0.

**A 20-week Cornerstone cooldown is unreliable.** In `{"asset":"DA_IndebtedResearchTopic"}`, follow check 2 to `blueprint`. Six Cornerstone topics reference the same check. Its default spacing is 33,600 ticks (20 weeks). In 1.7.1 both branches of predicate 4 assign true at offsets 418 and 442, then return at 443. This particular function has no earlier return. The check itself does not block a second Cornerstone. Other conditions remain separate.

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-unlocks.mjs) · [简体中文](RUNTIME.zh-CN.md#unlocks)

<a id="events"></a>
## `events` · Which event checks and timer branch apply?

Start with the switch index. Examples use build 1.7.1 (700526) and hypothetical observations. Story spoilers follow.

~~~powershell
node runtime.mjs $db events
'{"asset":"BP_TensionFail","playthroughTags":["StoryArc.Tag.LongerTensionFail"],"starts":{"11.3639":100},"week":105}' | node runtime.mjs $db events -
'{"asset":"BP_DLC1_PlagueTale_Quest","difficulty":2}' | node runtime.mjs $db events -
'{"asset":"BP_BurialsChaos_WarningGhost_Consequence","starts":{"30.0":23,"30.1":28,"trigger":20},"met":{"3":true,"6":true,"5":false},"week":47}' | node runtime.mjs $db events -
'{"asset":"DA_FactionWar_SecondSpread_Lens","met":{"50":false,"48":true,"41":true,"49":false}}' | node runtime.mjs $db events -
~~~

**Identify the timer being set.** In `calls`, the `cases` within one call are mutually exclusive. For the tension crisis, `SetQuestDuration` takes 120 weeks if the playthrough tag matches, 75 otherwise. At week 105, a week 100 start leaves 115 or 70 weeks. Immunity after success has its own 25-week value. Omit `playthroughTags` if the effective list is incomplete. An empty array means none. To model a specific case, pass `select` by call key, e.g. `{"11.3639":false}`. This overrides automatic matching.

**Difficulty affects separate clocks.** Use the `difficulty` code returned to this call. Values 0 through 3 correspond to Citizen, Officer, Steward and Captain. The plague quest wait at `8.9175` uses 300, 260, 220 or 180 weeks from the referenced setup asset, overriding four zero class defaults. Look up `BP_DLC1_PlagueProtest_SA` and `BP_DLC1_PlagueRally_SA` separately. Both set failure timers of 50, 40, 30 or 20 weeks. Adding these to the initial wait would invent a fixed timeline.

**Compare gates in one story.** `conditions` preserves slots and group numbers. In the burials example, assume the Council Hall and policy checks hold continuously from weeks 23 and 28. The two groups store 20 and 30 weeks, ending at weeks 43 and 58. Slot 31 adds an exclusion. If the trigger occurred in week 20, `triggerTimes` uses the nearer parent’s minimum of 30 weeks and maximum of 300 to calculate weeks 50 and 320. These distinct checks cannot establish a popup date. Every `starts` entry assumes no reset. Use `quest` for a native quest duration. Negative `weeksLeft` means the assumed interval has elapsed.

**Inspect a choice.** `choices` keeps two arrays for each slot and separates message-wide checks. In the last example, satisfying 48 and 41 together makes the outer ANY group true in slot 0’s second array. Actual visibility and availability still depend on the game. Supply boolean leaf results in `met` by object index within the asset. Add `idx` to inspect one requirement. Unknowns return `null`. Nested groups evaluate inside out. Text on the same requirement suggests that omitted, 1, 2 and 3 mean ALL, ANY, NOT ALL and NONE. Compare `DA_S2_Mediate_Brokers_GA` 11, `DA_RecruitGuards_Prison_BuildingAbility` 16, `DA_ParliamentConfig` 10 and `DA_EnforcePeace_InFactionWar_DistrictAbility` 12. Plain arrays show both `ifAll` and `ifAny` hypotheses.

For a single tag query, supply complete effective names including applicable parents in `tags` by requirement index. For statistics, supply `readings` separately by index. Only explicit code 3 models ≥, inferred from the hint on `DA_Ability_RapidFiltration` object 24. The tension checks at 95 and 80 differ in another field. Feeding the same reading to both would require further evidence.

This build yielded 500 calls across quest, story, scenario and gameplay action folders, including six direct switches. Calls may be skipped or overridden. For instance, `BP_P3_ApocalypticWhiteout_ChallengeQuest_Child` links to an 80-week timer default but also passes the arrival timestamp field to that timer. The `layers` start with the selected asset and follow its parents. `DA_StoryBeatConfig` contains a two-week value and four lane references. Scenario, Immediate, Main, Secondary and Tertiary lane assets store 150, 120, 100, 50 and 40 in the same slot. The sort direction, tie-breaking and reset rules remain unknown.

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-events.mjs) · [简体中文](RUNTIME.zh-CN.md#events)

<a id="modifiers"></a>
## `modifiers` · Which effects switch on or off when a choice changes?

Use `source` and a zero-based `slot` to inspect one option. Use `modifier` to find callers that can change a preset.

~~~powershell
node runtime.mjs $db modifiers
'{"source":"DA_TheAlgorithm_ChangeFocus_ModalLens","slot":4}' | node runtime.mjs $db modifiers -
'{"modifier":"DA_GeneratorOff_Tension_PredefinedModifier"}' | node runtime.mjs $db modifiers -
~~~

**One of five.** In 1.7.1 each choice requests one distinct activation and four deactivations across the same five presets. The result marks this pattern as `complementary: true`. Zero-based slot 4 enables the current nation's research setting (raw value 0.5). It disables both population growth settings (+50 and −50), disease (−30) and hunger (−30) for all cities. Never sum the five. Omit `slot` to compare branches. Each choice wraps a check on its own preset in composite operator 3. This suggests a guard against reselecting it. Verify availability and visibility in the UI.

**Why a deactivation can be easy to miss.** In `records[].fields`, an instance overrides a class default. Here the class switch defaults to true. A zero-masked boolean overrides it to false. Keep `instanceFlags` separate. Even when `Can Stack` is present, this Blueprint passes only context, nation, preset and activation to the setter. The flag cannot establish a stack count. `position` is an array position. Keep message-wide `message-context` apart from the selected option.

**Find callers.** The last query identifies a template that adds 16 to tension in the main city. In object 12 of `BP_GeneratorOff_SA`, a true active check at offset 1758 leads to `clearAll` at 1845, clearing all instances of that preset. In `{"source":"BP_S3_v2_RescueLostWagon_Quest"}`, a similar check leads to `set` with false. Treat the two operations separately. Both filters accept the asset name or complete package path. Inspect same-name candidates separately.

**Scope.** Including test and debug content, 451 call sites comprise 279 ordinary sets, 149 targeted sets, 12 clears and 11 checks. For 90 targeted calls, `target.getOwner` links the receiver to a component. There are 35 immediate true branches, four directly using active checks (`guard.checkAt`). `cases` retains switch alternatives and `fallback` the unmatched branch. Runtime variables, outer gates and order across scripts remain open.

**Missing magnitudes.** `definitions` covers entire assets, including unselected branches. In `payloads`, 33 effect–target pairs without known amounts trace to 32 objects. Of those, 22 omit explicit fields, six supply only a label, one supplies only a code for two targets (`{"source":"DA_TheGreatChain_Ability"}`), and three retain a raw integer reading. Missing amounts remain unknown. The unnamed `slot2` does not establish a stacking rule.

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-modifiers.mjs) · [简体中文](RUNTIME.zh-CN.md#modifiers)

<a id="scenario"></a>
## `scenario` · Which difficulty and expansion rules apply at the start?

List scenario and expansion IDs, then supply a preset and individual overrides. This example checks protest durations, plague conditions and small coal deposits.

~~~powershell
node runtime.mjs $db scenario
'{"scenario":"DA_SandboxScenario","preset":"Extreme","levels":{"Society":"Hard"},"dlc":["DA_C1_Spectrum_DLCItem"],"serenity":true,"size":2000,"contamination":0.85,"deposit":"DA_Deposit_Coal_Small"}' | node runtime.mjs $db scenario -
~~~

**Choose each category first.** This example uses Captain with Society set to Steward. The tier keys in ascending order are `Moderate`, `Challenging`, `Hard` and `Extreme`. Omitting `preset` selects only categories named in `levels`. Use `Economy`, `Society`, `Frostland` or `Weather`. With Society unspecified, the plague table keeps candidates across tiers and marks them as unknown with `levelMatches:null`. Check the paths under `selected` and `layers`. Some S3 presets use shared category keys but point to S3 levels, so `keyMatches` and `levelListed` are separate. See `sharedTags` for duplicate tags across linked levels.

**Protests.** On 1.7.1, find `DA_Protest` under `ongoing`. The Hard Society table pairs Fervour references 0 through 3 with 30, 15, about 7.57 and about 3.57 weeks. Its size key 2000 maps to 4. Difficulty config slot 4 also references a table with 30, 20, 10 and 5 weeks and size key 2000 mapping to 3. A week is 1,680 ticks. `neighbors` only reports nearby keys. Check timer start, size lookup, inclusive boundaries and table precedence in play. New London Extreme actually references a protest table named Moderate.

**DLC and guards.** `packs[].routes` keeps direct scenario links and DLC paths with matching tags, expanding each pack once. `injections` matches the full level path. In `costs`, one protest suppression ability gives 24 × 1.25 = 30 and plague quarantine gives 10 × 1.25 = 12.5. These estimates apply one guard cost modifier in isolation. Check `Tales.Plague.ConditionsMet` under `conditions` and the in-game button for activation, availability and rounding. Including a DLC in the query only adds candidates.

**Plague.** Alternatively, set `contamination` to `{"population":1000,"vaccinated":200,"contaminated":600,"contaminatedWorkforce":80}`. Divide the two contaminated batches combined by population minus vaccinated people. Here 680 ÷ 800 gives 85%. The `IsConditionFulfilled` function in the Blueprint at `plague.source` multiplies both the ratio and threshold by 100 and rounds each before comparing integers. Bands are inferred from paired thresholds. Both sides remain candidates at a boundary. On Hard, `plague.candidates` gives both 12 and 8 weeks at 85%. Both original entries specify 75% and 100%. At 60% there is no matching band. With Society set to Extreme, 60% maps to 8 weeks. Gaps, overlaps and serialized order leave the game's choice unresolved.

**If Society is unknown.** Remove both `preset` and `levels` from the example, leaving other inputs unchanged. At 85% the five candidates give 16, 12, 12, 8 and 4 weeks. The two 12-week entries come from different Society tiers. Use `level` to distinguish them. Setting `Society` to `Hard` leaves 12 and 8 weeks. Setting it to `Extreme` leaves only 4 weeks.

**Serenity and deposits.** Here `"serenity":true` includes the conditional Economy group. Small coal has `slot4` 600000, an ordinary ratio near −20% and a conditional one near +20%. Under `deposit.hypotheses`, applying one alone gives about 480000 or 720000. Adding the ratios gives 600000 and compounding gives about 576000. To compare, change only Serenity and read the same deposit type on the same map and difficulty before mining or other modifiers. Supply a reading in the same units as `observedDeposit` to list all nearest-integer matches. A reading of 600000 fits both the unmodified amount and additive stacking.

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-scenario.mjs) · [简体中文](RUNTIME.zh-CN.md#scenario)

<a id="logistics"></a>
## `logistics` · Which transfer exceeds capacity, and how many teams are missing?

With no input, list local routes, dock efficiency levels, territories and the one-off shipment amount. This example uses the Windows 1.7.1 (700526) keyboard and mouse panel rules. Supply, travel times and active effects are example inputs.

~~~powershell
node runtime.mjs $db logistics
@'
{
  "route":[{"line":"DA_ConnectionLvl2","sections":9},{"line":"DA_ConnectionLvl1","sections":1}],
  "transfer":{
    "food":{"slider":-1,"available":300,"initial":0},
    "oil":{"slider":1,"available":160,"initial":0},
    "coal":{"slider":0.5,"available":160,"initial":200}
  },
  "stockpile":{"sending":5000,"receiving":15000,"storage":20000},
  "expedition":{"difficulty":"DA_TerritoryDifficulty_2Hard","idle":22,"approachTicks":3360,"exploreTicks":33600,"guidance":2,"modifier":0}
}
'@ | node runtime.mjs $db logistics -
~~~

- Each `route` item is a construction job on one continuous path and needs 10 teams. Nine Skyway sections and one Trail section give a projected 250 per direction. Only a complete Skyway can receive the single `dock` bonus selected by `asset` and `efficiency`. Use observed `"limits":{"toCity":600,"toColony":600}` to override the projection for parallel routes or multiple docks.
- Enter one row per resource. Negative `slider` values send to the colony, positive to the city. Each scale uses the larger of its opening target `initial` and the sender's `available` supply capped by the route. Sending 250 food out and bringing 160 oil plus 100 coal back exceeds the return limit by 10, giving `withinCapacity=false`. For a same-direction Try to Meet Demand adjustment, replace `slider` with e.g. `"meet":{"direction":"toCity","need":90,"already":30}` for the deficit and net incoming order. Capacity alone cannot establish delivered quantities.
- The separate `stockpile` check passes with exactly 5,000 in stock and 5,000 free at the destination. The button is on the receiving side.
- This territory needs 25 teams at base, so 22 idle leaves a shortage of 3. Use `panelTeams` to override the base count. Approach plus exploration gives 22 weeks at 1,680 ticks per week. For the dangerous branch, two main-city districts with Veteran’s Guidance and zero net loss modifier give 112 and 168 absences at the draw endpoints. Death calculations also need `populationPerPoint`. Stored branch order does not establish priority.
- Calculations follow `WBP_ResourceTransferPanel`, `WBP_ResourcesTransferLayout`, `WBP_UnexploredTerritoryPanel` and exploration loss Blueprints. The tool cannot determine route connectivity, active effects, actual travel speed or final casualties.

[↑ Questions](#queries) · [Input guide](#start) · [Source](run-logistics.mjs) · [简体中文](RUNTIME.zh-CN.md#logistics)
