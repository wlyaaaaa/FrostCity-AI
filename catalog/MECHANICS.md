# Looking up Frostpunk 2 mechanics in your game files

[简体中文](MECHANICS.zh-CN.md) · [Build or refresh the indexes](README.md) · [Calculations and condition order](RUNTIME.md) · [Authors’ analysis in Chinese (optional after play)](../docs/mechanics/README.md)

A neutral proposal can gain or lose support depending on the law it replaces. Start with the existing policy, the proposal and the group's affinities. The middle column below names records in the local index. The last column links to [v0.3.0 calculations](RUNTIME.md) you can run with your own readings. A dash means this guide covers the lookup alone.

The examples use a Windows installation of `1.7.1 - 700526` with DLC. Counts describe the named sets in that build. The authors’ handbook also includes examples from 1.7.0. **Queries can reveal stories, locations and rewards in advance.**

| Question | Records to start with | Check with city readings |
| --- | --- | --- |
| [Why did my starting stockpile, buildings or laws change?](#start) | `scenario-start`, `scenario-config`, `injection-pack` | [scenario](RUNTIME.md#scenario) |
| [Did I count materials twice? What does expansion add?](#cost) | `economy-layout`, `expansion-layout` | [demand](RUNTIME.md#demand) · [efficiency](RUNTIME.md#efficiency) |
| [How much does a depot hold? When does the Generator warn me?](#capacity) | `stockpile-effect`, `stockpile-offer`, `predefined-amount` | — |
| [Where can a hub help? Which districts can cause squalor?](#proximity) | `proximity-district`, `proximity-rule` | — |
| [When will the population grow? Where did my workers go?](#people) | `growth-layout`, `statistic-layout`, `absence-layout` | [growth](RUNTIME.md#growth) · [problems](RUNTIME.md#problems) |
| [How much more heat will I need? What shuts down in a whiteout?](#heat) | `temperature-level`, `weather-level`, `heat-allocation` | [heat](RUNTIME.md#heat) |
| [How many teams will I need? What can a route carry?](#frostland) | `frostland`, `economy-layout`, `choice-actions` | [logistics](RUNTIME.md#logistics) |
| [Why is an idea locked? What deposits could appear?](#maps) | `research-tree`, `deposit-spawner` | [unlocks](RUNTIME.md#unlocks) · [scenario](RUNTIME.md#scenario) |
| [Which buildings check a research outcome?](#unlock) | `research-outcome`, `unlock-check`, `unlock-call` | [unlocks](RUNTIME.md#unlocks) |
| [Who might oppose replacing a law?](#council) | `policy-layout`, `community-affinity`, `vote-matrix` | [ballot](RUNTIME.md#ballot) |
| [When do negotiations relax a filter?](#negotiation) | `binary-operation`, `unary-operation`, `boolean-branches` | — |
| [When can factions appear? What limits Guided Voting?](#factions) | `faction-layout`, `utopia-node`, `vote-pressure` | — |
| [What does raising funds cost in trust? How does difficulty matter?](#actions) | `gameplay-action-layout`, `conditional-actions`, `difficulty-preset` | [trust](RUNTIME.md#trust) · [scenario](RUNTIME.md#scenario) |
| [Why are Emergency Shifts unavailable?](#abilities) | `district-ability-group`, `ability-layout` | [district](RUNTIME.md#district) |
| [When does the timer start? Which conditions go together?](#story) | `story-conditions`, `story-call`, `story-schedule` | [events](RUNTIME.md#events) |
| [Did I count the same bonus twice?](#effects) | `modifier-links`, `effect-template`, `predefined-call` | [modifiers](RUNTIME.md#modifiers) |
| [Which targets pass a filter?](#filters) | `tag-query`, `dynamic-modifier-group`, `archetype-reference` | [Condition order](RUNTIME.md#conditions) |
| [What does another Research Institute add? What if fields are missing?](#evidence) | `curve-binding`, `curve-float`, `undeclared-slots` | [research](RUNTIME.md#research) |

<a id="lookup"></a>
## Find one record or survey a whole category

Use PowerShell in the **catalog directory**. Follow the [setup guide](README.md) to set `$db` for the main index and `$facts` for summaries. After updating the game or tools, run `refresh.mjs` again and use both paths it returns. Queries work offline without opening a save or extracting the full archives. Keep the JSON Lines output local.

`node runtime.mjs --list` shows the available calculations. Use `node runtime.mjs $db ballot` to see what you can check for a vote. By default, `facts.mjs` searches the local index without the handbook. After play, you can specify `guide` for the authors’ commentary.

~~~powershell
node facts.mjs $facts --stats
node catalog.mjs find $db 'Raise Funds' 5
node mechanics.mjs $db coverage --by type
node mechanics.mjs $db coverage --type PXBuildingType --by kind
$buildings = node mechanics.mjs $db list --type PXBuildingType --kind construction-layout --value DA_CoresResource --limit 5 | ConvertFrom-Json
$buildings
node mechanics.mjs $db trace $buildings[1].path --kind construction-layout --value DA_CoresResource
node mechanics.mjs $db trace DA_RequestFunds_GA --kind incoming
~~~

- **Survey a category.** `coverage` groups assets by type or record kind. Drop `--type PXBuildingType` for all kinds across the index. Run `node mechanics.mjs $db list --kind research-tree` to list every asset with a decoded research tree record. Substitute any other kind from the table. The example looks for buildings with a Core ID in a construction record. `--value` matches case-sensitive substrings, including JSON keys.
- **Follow a match.** The first line from `mechanics.mjs` is a summary, so `$buildings[1].path` holds the first result. Skip that trace if there are no hits. For `list` and `trace`, pass each `nextOffset` back as `--offset` until it is `null`. Give `trace` the full `path` and optionally filter by `--kind`. Use `incoming` to find who references the asset. Follow `neighbor.path` to the other asset. A name match alone is weak evidence of use.
- **Locate the source.** Run `node catalog.mjs asset $db DA_Production clues` to see every structural clue in one asset. Substitute the full package path for ambiguous names. Replace `clues` with `objects` for objects, `fields` for serialized fields, `text` for linked wording, `refs` for outgoing links or `notes` for decoding issues. Match `idx` **within one path** and use the offset `at` to distinguish records for the same object. `catalog.mjs` often returns `value` as a JSON string. `trace` expands it.
- **Apply it to a city.** Keep the build, mode, path, object and condition group with each value. Separate stored values, calculations and live observations. For game durations in `ticks`, 1,680 ticks equal one week. Keep unnamed slots in their original units. Missing values, empty references and explicit zeroes have different meanings.

<a id="start"></a>
## Why did my starting stockpile, buildings or laws change?

~~~powershell
node facts.mjs $facts scenario DA_Sandbox_WinterhomeStartupConfig --full
node catalog.mjs asset $db DA_Sandbox_WinterhomeStartupConfig clues
node catalog.mjs asset $db DA_SandboxScenario clues
node catalog.mjs asset $db DA_TeslaGenerator_SandboxScenario clues
~~~

**Identify the map and mode separately.** Follow `links` in `scenario-start` to the city type and any separate starting setup. Winterhome references both a shared city and a map-specific setup. Compare the `city-initial` resources and statistics separately. `rawI32` is the stored integer. Adding the two inventories would treat both candidates as grants. Follow `city-rules` to `startup-rules` for needs, district types and expansion options.

Look under `configs` in `scenario-config` for difficulty and content packs. The regular and Tesla sandboxes share a difficulty configuration. Their respective `injection-config` records list five and eight packs. Follow child packs and `setups` in `injection-pack`, then check `economy-injection` for additional buildings and `law-injection` for additional policies.

Map packs list 14 of 23 startup configurations. The rest comprise three story starts, one default and five store placeholders. `referencesOnly` marks a read limited to links. Defaults, `dummy`, `debug` and `dlc-injection` entries cannot establish which content a player owns or activated. Verify the settings, override behavior and actual inventory in the city.

**Can a cold-related story appear in a standard sandbox?** It is listed as a candidate. Follow `scenario-config.scripts` to `DA_Sandbox_SP`. Within `scenario-script-pack`, follow `packs` through `DA_Shared_SP`, `DA_ConsequenceArcs_SP` and `DA_CityConditionsArcs_SP`. Use the cold story's `path` in `stories` to look up its conditions. Here `story-conditions` points to object 8 in the same asset. Its `requirement-reference` points to `DA_Cold_4`. This establishes a link. Reaching a particular level does not guarantee a trigger.

~~~powershell
node mechanics.mjs $db trace DA_CityConditionsArcs_SP --kind scenario-script-pack
node catalog.mjs asset $db BP_CatastrophicCold_Consequences_Arc clues
node mechanics.mjs $db trace DA_S1_PacksToUnlock --kind scenario-script-config
node mechanics.mjs $db trace DA_Challenge_ApocalypticWhiteout --kind scenario-goal
~~~

The 85 script packs on this installation contain 425 story references to 407 distinct paths. The standard sandbox's direct packs and their children lead to 207 distinct stories. Of these, 183 have decoded condition groups. The two script lists, `scripts` and `slot2`, are kept separate. One soft audio script reference could not be matched to an indexed asset.

**Check other routes separately.** Follow the scenario's `configs` to `scenario-script-config` for `packs` and `byUnlock`. The latter pairs unlocks with packs, including separate entries for the New London and Nomads phases. Follow the two goal lists in `scenario-goal-config` to `scenario-goal` for quest, script pack and startup links. Match DLC entries in `injection-script-packs` and `injection-goals` to `injection-pack.setups` by object index within the same path. Confirm actual selection, loading and activation in the game.

<a id="cost"></a>
## Did I count materials twice? What does expansion add?

~~~powershell
node catalog.mjs asset $db DA_Production clues
node catalog.mjs asset $db DA_ProductionExpansion clues
node catalog.mjs asset $db DA_Extraction clues
node catalog.mjs asset $db DA_TeslaGenerator_InjectionPack clues
node catalog.mjs asset $db DA_MaintenanceAllocation clues
node catalog.mjs asset $db DA_NeedFulfilment_Maintenance clues
~~~

**Separate operation from construction.** An Industrial District takes 50 materials as direct input and needs another 50 for maintenance. If the supply figure already reflects the input, check how maintenance is allocated. Subtracting both amounts again from net supply overstates the cost by 50.

| What to compare | Where to look |
| --- | --- |
| Inputs, outputs and workers | `resources.integer`, `resources.fractional` and `workforce` in `economy-layout` keep their signs. Negative workforce consumes workers. Check `needs` separately. |
| Maintenance and unmet demand | `allocation-layout` links resources to needs or statistics. `fulfilment-layout` identifies the statistics tied to a need. |
| Building, upgrading, refunds and repairs | Compare `construction`, `upgrade`, `dismantling` and `repair`. `construction-layout` gives worker counts as positive numbers. Check `role` to avoid counting one task twice. |
| Net gain from expansion | Follow `expansionRefs` to `expansion-layout`. Inspect cells, cost and `target` in `stages`. Subtract the old district totals from the new totals and account for buildings separately. |
| Different deposits or modes | Pick the recipe for the deposit category in `deposits`. `depositFilter` lists eligible deposits. Compare `buildings` with additions from active packs. Keep alternative recipes separate. |

Check staffing and actual efficiency on the district panel, then confirm the time unit and inventory change on the resource panel in your city.

<a id="capacity"></a>
## Stockpile limits, exchange offers and Generator wear

~~~powershell
node mechanics.mjs $db trace DA_Sandbox_StockpileOutpost --kind stockpile-effect
node mechanics.mjs $db trace DA_NewLondonNation_NLScenario --kind nation-resources
node mechanics.mjs $db trace DA_ResourceAllocationConfig --kind allocation-config
node mechanics.mjs $db trace PDA_GeneratorUIConfig --field GeneratorWearToNotification
node mechanics.mjs $db trace DA_CriticalGeneratorWear --kind predefined-amount
node mechanics.mjs $db trace DA_OverdriveCyclicalEvent --kind generator-wear-requirement
node mechanics.mjs $db trace DA_StockpileExchangeConfig --kind stockpile-offer
~~~

**How much capacity does a depot add?** Check the attribute in `stockpile-effect`. For `DA_Sandbox_StockpileOutpost` in Utopia Builder, `AllStockpileLimits` lists 100,000 each for coal, food and materials, 25,000 for oil and 50,000 for goods. These values modify capacity. Do not count them as deliveries. If the attribute is absent, check the target, conditions and current city panel. After refreshing an older catalog, read these modifiers from `resources` in `stockpile-effect`. They previously appeared as `resource-map`.

**Which resources are available?** Follow `nation-resources` to `resource-group` and check the expansion packs’ `economy-injection` entries. New London links oil and steam to separate unlock requirements. The `allocation-config` record links heat to the heating need. Check `allocation-layout` and `fulfilment-layout` for individual rules. In the Aurora negotiations, three land offers share a localized title but have relation values of 60, 70 and 80. Match `requirements3` in `stockpile-offer` to `ability-condition` by object index in the same asset, then inspect actions. The two resource tables in `stockpile-exchange` alone do not tell you which way the exchange runs.

**When does the Generator warn you?** The notification settings refer to danger, critical and malfunction presets of 80, 95 and 100. The scan found no explicit value for the stable preset. The overdrive event separately stores a wear check of 100 with comparison code 3. These records alone establish neither the comparison direction nor a guaranteed breakdown at 100.

<a id="proximity"></a>
## Check proximity before placing a district

~~~powershell
node facts.mjs $facts proximity DA_Housing DA_Warmth --full
node facts.mjs $facts proximity DA_Extraction DA_Squalor --full --limit 2
node catalog.mjs asset $db DA_SteamHub clues
node catalog.mjs asset $db DA_CellProximityRule_Squalor_OneWay clues
~~~

Start with `proximity-district`. The tool infers `receives` from a set of types and `emits` from a map with depth values. Match each type to a side of a `proximity-rule`. The Heating Hub emits a heat type at depth 2. The Housing District receives its counterpart. The receiving side of the one-way rule stores a Heat Demand value of 10. Two Squalor rules linking Extraction and Housing store 2 and 1 and refer to the same research outcome through different condition groups. Do not add them together.

This installation yielded 79 district configurations, 79 cell rules and 11 other proximity rules. The 13 groups directly list only 57 distinct cell rules. Check `proximity-city`, `proximity-group` and `proximity-injection` for city settings and optional additions. A type's `parameter` is an unnamed integer or null when omitted. Neither it nor depth establishes contact thresholds, stacking or actual savings. Check the placement preview.

<a id="people"></a>
## When will the population grow? Where did my workers go?

~~~powershell
node facts.mjs $facts statistic Hunger / cycle Hunger / growth --full
node catalog.mjs asset $db DA_Sandbox_Tradition_CommunityType clues
node catalog.mjs asset $db DA_NaturalGrowthConfig clues
node catalog.mjs asset $db DA_Hunger clues
node catalog.mjs asset $db DA_HealPeopleFromHospitalsCyclicalEvent clues
node catalog.mjs asset $db DA_HealPeopleFromHospitalsCyclicalEvent fields
~~~

**Growth.** Check `tiers` in `growth-layout` for thresholds, amounts and times. The separate `display` entries describe interface levels. Use the current growth tier and progress already earned to estimate the remaining time. Compare community needs in `community-needs-layout` and workforce factors in `community-workforce-layout`. An `explicit=false` factor remains unknown. Check needs, communities and heat levels in `people-allocation-layout`. For Hunger and other statistics, `statistic-layout` gives `rates` and trait thresholds under `levels`.

**Sickness and absences.** Look up absence types in `absence-group-layout` and parameters in `absence-layout`. Distinguish headcounts from ratio adjustments. In the last two queries, match `actions[].idx` in `cyclical-event-layout` to `fields.idx` within the same asset. Base, Teaching and Recovery Hospitals have healing amounts of 40, 60 and 60. The two stored times are 5 and about 7.29 weeks. These numbers alone cannot guarantee 40 recoveries every five weeks.

The 194 recurring events contain 382 time values, 309 direct requirements and 247 actions. Times retain their stored order, which can differ from ascending order. Keep the two lists in `cyclical-group-layout` separate and use `cyclical-event-switch` to find the linked event. Check which events are active in your city or colony and compare the number of absentees before and after treatment.

<a id="heat"></a>
## How much more heat will I need? What shuts down in a whiteout?

~~~powershell
node catalog.mjs query $db "SELECT c.value->>'celsius' celsius,e.value->>'target' target,e.value->>'amount' amount FROM clues c,json_each(c.value,'$.effects') e WHERE c.kind='temperature-level' AND e.value->>'type'='PXNeedModifierEffect' ORDER BY celsius DESC"
node catalog.mjs asset $db DA_S3_StormEffects_Blackout clues
node catalog.mjs asset $db BP_WeatherTimeline_Sandbox fields
node catalog.mjs asset $db DA_S3_Sandbox_TeslaGenerator clues
node catalog.mjs asset $db DA_HeatConversionTable_Default clues
~~~

1. **Calculate the change.** The first query lists need modifiers by temperature. For the same `target`, compare `amount` at the current and forecast temperatures. If the cold increases warmth demand, subtract that increase from the current district warmth balance. In `weather-level`, each `query.expression` applies only to the `effects` in its group. Temperature shifts in `levels` count steps. Check the timeline's candidate storms against the actual forecast.
2. **Find available heating levels.** Follow `allocations` in `generator-type` to `heat-holder` and its `allocations` list. Check the requirements of each `heat-allocation`. Follow `modes` to `generator-layout` for fuels. `heat-conversion` pairs six district heat levels with stored values. `tooltips` in `heat-level` are interface text. `heat-weight` gives filters and weights. Check `heat-setup` for district automation flags and priority values. How the game breaks priority ties remains open.
3. **Check occupied districts.** Check your city’s heating and grid readings for remaining allocation levels, actual generator output and line loads on the same subnet. Citywide surplus power can still leave one district cold.

<a id="frostland"></a>
## How many teams will I need? What can a route carry?

~~~powershell
node catalog.mjs asset $db DA_TerritoryDifficulty_2Hard clues
node catalog.mjs asset $db DA_FRC_SandboxMain clues
node catalog.mjs asset $db DA_SRP_MAIN02_InnerTileA_Extreme clues
node catalog.mjs asset $db DA_ConnectionLvl1 clues
node catalog.mjs asset $db DA_L_ReloadingTerminal_Dominion clues
node facts.mjs $facts choice DS_01_Sandbox_LVL3
~~~

In the first five queries, look for `frostland` records and use `type` to distinguish territory difficulty, site placement and routes.

- **Exploration.** A hard territory takes 25 teams for 25 base weeks. Its three `branches` describe different outcomes. Match `requirements` by index in the same asset, then follow `actions[].reference` to the effect. `difficultySlot` is a tentative territory rating. Check the current threat before departure.
- **Sites.** Choose the matching level in `byDifficulty` and inspect its placement passes and `steps`. Prefer `target` when the label differs. `slot1` cannot establish spawn odds or actual counts.
- **Routes.** `teams` covers construction. Multiply `resources` and `weeks` by the number of segments. `capacity` is the base value on a route and an increase at one efficiency level on a terminal effect. Pick the applicable one of five levels. Compare the outpost’s `economy-layout` with readings from the site and receiving city to confirm ongoing team assignments and actual deliveries.
- **Dig sites.** The last query finds choices by reward key. Append `--full` to compare actions and requirements. Match `choice-actions` to `options` by path, `idx` and `at`. The groups in `digging-reward` retain their stored order. Their triggers are uncertain, so adding them could overstate deliveries.

### Trace frostland candidates and map placements

In a `PXSiteRandomizationPass`, look for a step whose `targetType` is `PXDilemmaTypesPool`. Follow `targetPath` to the pool. The first query lists each candidate dilemma and its site. On the tested build, the goods pool has 11 entries for seven distinct events. Repeated entries are preserved. The array alone does not establish the odds.

```powershell
$pool = @'
SELECT e.key AS position, e.value->>'name' AS dilemma, s.value->>'site' AS site
FROM clues p, json_each(p.value,'$.dilemmas') e
LEFT JOIN clues s ON s.path=e.value->>'path' AND s.kind='frostland-reference'
  AND s.value->>'site' IS NOT NULL
WHERE p.asset=? AND p.kind='frostland' ORDER BY e.key
'@
node catalog.mjs query $db $pool DA_DilemmasPool_SandboxStockpile_Goods
```

A tile can also reference levels directly. The next query follows the exact paths in `levels` to placed dilemma and outpost spawners. It found six on this tile, one with a challenge check. Flags in `checks` retain their stored values. The direction of the check remains unknown. Randomization steps, placed spawners and site slots cannot be added together to predict a playthrough's site count.

```powershell
$placed = @'
SELECT m.asset, m.idx, m.value->>'target' AS target, m.value->>'requirements' AS checks
FROM clues t, json_each(t.value,'$.levels') l
JOIN clues m ON m.path=l.value AND m.type='PXSpawnerComponent'
WHERE t.asset=? AND m.kind='frostland-reference' ORDER BY m.asset,m.idx
'@
node catalog.mjs query $db $placed DA_NewLondonSandbox_x1y1_MainTileNewLondon
```

This build lists 101 entries across 19 pools, with 302 steps in 51 randomization passes. The 92 tiles and 25 grids have 202 level references in total. We located 181 dilemma spawners and 46 outpost spawners. The 636 site references point to 93 of 94 site types. The remaining site type has no match in this set of references.

<a id="maps"></a>
## Why is an idea locked? What deposits could appear?

~~~powershell
node facts.mjs $facts scenario Horizon / map Copper / frostland DA_ConnectionLvl1
node catalog.mjs asset $db DA_CoalByproductsTopic clues
node catalog.mjs asset $db DA_CoalByproductsTopic text
node catalog.mjs query $db "SELECT json_extract(value,'$.resource') resource,count(*) components FROM clues WHERE asset='NeutralGood6_Gameplay_MainTile' AND kind='deposit-spawner' GROUP BY 1"
~~~

**Check the condition groups.** `research-layout` gives base time and cost. In `research-tree`, `requirements` preserves slots, children and groups. Follow `topicChecks` to other topics. In group 1 of `DA_CoalByproductsTopic`, object 3 points to the first generator upgrade. Match sibling 4 by `idx` to its wording and you'll also see a condition involving oil access. Other topics may include exclusions. Compare `outcomes` separately and check the research panel for the available branch.

Across 133 topics, 34 of 90 topic checks are nested in groups. Category lists (`listed`) and placements (`layouts`) together identify 127 topics. Of 135 placements, 47 match by name and coordinates. The other 88 match unique coordinates under the same map and parent. `stored` retains the original name. `nodeIdx` identifies the map's `diagram-node`. `diagram-link` describes crack geometry and cannot establish research order.

**Count components separately from deposits.** The last query groups one map's spawners by resource. Of 2,198 components across 50 maps, 67 set a deposit directly, 2,125 use a Blueprint component or parent template, and six explicitly clear it. The resource is unresolved for some toxic gas configurations. Follow `deposit` to `deposit-config` for the category and check `templatePath` and `templateIdx` for inherited values. Multiple components can share a location. Maps include test and story variants. Confirm actual spawns, reserves and yields on the map and in the Extraction District.

The quick index groups 127 topics under `tech` and six under `cornerstone`. Together these account for all 133 topic records.

<a id="unlock"></a>
## Following a research branch

~~~powershell
node catalog.mjs query $db "SELECT asset, json_extract(value,'$.outcomes') AS variants FROM clues WHERE kind='research-tree' LIMIT 5"
$variantPath = (node catalog.mjs query $db "SELECT json_extract(value,'$.path') AS path FROM clues WHERE kind='unlock-check' AND type='PXResearchOutcomeRequirement' LIMIT 1" | ConvertFrom-Json).path
node catalog.mjs query $db "SELECT asset,idx,at,value FROM clues WHERE kind='unlock-check' AND json_extract(value,'$.path')=? " $variantPath
~~~

The first command lists branches for a few topics. The next two pick a branch with a known check and find objects that check it. For a specific branch, assign its full asset path to `$variantPath`. A coal mine checks the basic coal mining outcome. Another generator upgrade can check for an incompatible branch. A check alone does not establish availability.

In `research-outcome`, follow `actions`, `modifiers` and `requirements` by `idx` within that asset. `statistics` lists related metrics and `display` contains presentation values. An `unlock-key` is just a marker. `unlock-check` tests a marker or an outcome. `unlock-action` and `unlock-effect` describe a setting action and a modifier respectively. Use `containerType` to distinguish the main object from a conditional modifier. Trace outer conditions through `root` and `groups`. Package names cannot resolve missing targets, polarity or how checks combine. `research-injection` lists pack-specific branches, resources and condition lists. Verify whether that configuration applies to the current game.

`unlock-call` separates a direct `IsUnlockActive` check from a `SetUnlockActive` write. For `BP_S1_OilAge`, use `node mechanics.mjs $db trace BP_S1_OilAge --kind quest-resource-call` to trace the resource and amount passed into a quest. A literal amount and a variable that can change in play require different evidence. See [unlock examples](RUNTIME.md#unlocks).

<a id="council"></a>
## Who might oppose replacing a law?

~~~powershell
node catalog.mjs query $db "SELECT asset,value FROM clues WHERE kind='vote-matrix' AND asset='DA_ParliamentConfig' AND json_extract(value,'$.scenario') LIKE 'ProposedNeutralOver%'"
node catalog.mjs query $db "SELECT asset,value FROM clues WHERE kind='policy-layout' AND json_extract(value,'$.embedded')=0 AND json_extract(value,'$.factionRequirements') IS NOT NULL"
node catalog.mjs asset $db DT_AffinityEntries clues
~~~

**Compare the proposal and the existing law.** The first query finds neutral proposals. A group tends to oppose replacing a policy it favors, support replacing one it opposes, and hesitate if both policies are neutral. In `vote-matrix`, `scenario` and `code` come from the package. The promised aye and nay entries suggest 1 for support, 2 for opposition and 0 for hesitation. This interpretation appears as `inferredAttitude`. Separate cases cover promises, sponsors, centrists and community-specific policies. In the [ballot comparison](RUNTIME.md#ballot), `flag` matched the saved `CanNegotiate` value where a unique hint identified the row. That match alone cannot establish which cases take precedence or what the Council will offer.

**Check eligibility.** Follow `law-layout` from categories and groups to laws and policies, then check `law-injection`. Together they reference 245 of 246 standalone policies, including test content. The second query excludes 84 embedded objects and finds 16 standalone policies with direct faction requirements. Compare `policy-layout` and `community-affinity`. Use `affinity-row` for opposite values on each axis. Only 32 of 43 communities list explicit affinities. Treat the rest as unknown.

**Trace the effects.** In `links`, slots 6 and 7 hold modifiers, 8 and 11–13 hold conditions, and 9 and 10 hold actions. Some policies specify a `voting` profile. `vote-settings` gives the ordered Council references. `vote-attitude` supplies text keys. The weights in `vote-profile` needn't total 100, and `vote-modifier` adjustments can be negative. `ratio` may relate to a threshold. Check the Council panel for actual votes, thresholds and outcomes.

Each of the three voting configurations lists 31 named cases and a `NONE` entry.

**Compare the forecast and votes in your city.** Record the forecast on the negotiation screen and save a copy before and after the same vote. Use [Pilot's offline comparison](../pilot/REVIEW.md#compare-two-saves-offline) to check the recorded votes. Add `--facts` for localized names. Use the same pair of saves for the [ballot calculation](RUNTIME.md#ballot) to distinguish negotiation stance, chance of voting aye and actual vote. Keep unassigned votes separate when representatives have changed.

<a id="negotiation"></a>
## How predicted votes add up and when negotiations relax a filter

~~~powershell
node catalog.mjs query $db "SELECT idx,at,kind,value FROM clues WHERE asset='BPFL_FactionDemandAction_Utils' AND idx IN (3,13) AND kind IN ('named-call-reference','binary-operation','unary-operation','literal-time') ORDER BY idx,at"
node catalog.mjs query $db "SELECT idx,at,kind,value FROM clues WHERE asset='BPFL_PolicyUtils' AND idx IN (11,15,20,23) AND kind IN ('named-call-reference','binary-operation') ORDER BY idx,at"
node mechanics.mjs $db trace BP_TimeSinceLastCornerstone_Requirement --kind boolean-branches
~~~

**Separate totals.** Export 11 of `BPFL_PolicyUtils` iterates through community types in the main city and calls `GetPredictedVoteResultForCommunityType`. Offsets 1973, 2454 and 2935 accumulate ayes, nays and hesitant votes separately. The three additions leave the final decisions of hesitant delegates open.

**Two passes.** Export 3 of `BPFL_FactionDemandAction_Utils` checks candidates in input order, keeps unique entries and returns once it has enough. If the retained count is below both the requested count and the original candidate count, it keeps the results, enables `Ignore Optional?` and scans from the start again. The comparisons and AND are at 7023, 7081 and 7139. A separate check of this build confirmed the assignment at 7297 and the jump at 7298 back to the loop reset at 3505. Upstream logic determines the original order.

- **Seven checks can be relaxed on the second pass.** They cover the blacklist, policy reversals, a law already promised, the same law as another desire, a combined adversary or community action check involving whiteout or city problems, completed research and regulated laws.
- **The other seven still apply.** They check community-specific policies, UI support, potential broken promises, compromise desires, radicalism, the next agenda and the Generator.

**The reversal filter includes the 100-week boundary.** In the faction utility, export 13 stores 168,000 ticks at offset 478 and checks desire type code 1 at 568. In the policy utility, export 20 requires a match in the voting history query AND current time minus last activation ≤ the lookback window. Export 23 also checks alternatives in the same fallback group. At offset 853, export 15 requires recent activation on both sides, the proposed policy and the opposing affinity within the same law. Exactly 100 weeks qualifies. One extra tick exceeds this window. In the faction utility, export 3 negates the result at 4921 and combines it with the relaxation flag using OR at 4962. This constrains first-pass candidates. It cannot establish a universal 100-week law cooldown.

`binary-operation` records both operands and `unary-operation` captures negation. `assignedTo` is the receiving field. A `guard` identifies an immediate conditional jump or return to a saved execution point. `boolean-branches` covers terminal assignments followed by a return. Both branches in the last example give true. Check other functions for earlier exits.

<a id="factions"></a>
## When can a faction appear, and what limits its actions?

~~~powershell
node facts.mjs $facts faction "Earliest Week for 1st Faction"
node facts.mjs $facts utopia-node UtopiaTool.Bohemians.NewAction
node facts.mjs $facts community-status DA_C1_Loyal_CommunityStatus --limit 10
node facts.mjs $facts vote vote-pressure DA_ParliamentConfig --full
~~~

The first sandbox faction script sets week 50 as the earliest week. Actual timing depends on the active scenario and conditions. The 16 factions in `faction-layout` have 17 community references in `community-affinity`. Follow `action` from `community-action-settings` to the gameplay action and its requirements. A roster entry or cooldown alone cannot establish availability.

The eight Utopia trees contain 97 records. Searching for a tag also finds nodes that reference it. Rubble Fairs links to Rage Week and Push District Boundaries. Disorderly links to Rubble Fairs. Of 159 tool requirements, 13 refer to tags we could not match to the decoded nodes. Avoid matching by similar names. The community assignments cover 60 of the 66 community statuses. Loyal lists the six ordinary affinity groups and the Overseers themselves.

The base `vote-pressure` record separates the 75-week Guided Voting modifier from a 100-week group. See `linkedText.requirements` for the charter law and the promise against negotiations during granted sessions. Match `modifiers` to `effects` in the same asset to check targets. The S3 Machine’s Guidance group also lists +8 main-city tension for 50 weeks. Unnamed parameters alone cannot establish vote counts, costs or odds.

<a id="actions"></a>
## What does raising funds cost in trust? How does difficulty matter?

~~~powershell
node catalog.mjs asset $db DA_RequestFunds_CA clues
node catalog.mjs asset $db DA_RequestFunds_GA clues
node catalog.mjs asset $db DA_DLP_Extreme_Sandbox clues
node facts.mjs $facts effect DA_DL_Base_Society_Extreme ParliamentVoting --full
node facts.mjs $facts effect DA_RequestFunds_GA Moderate --full / vote PromisedAye
~~~

**Follow the button to its effect.** All 93 community entry points link to actions via `community-action-path`. A path only establishes a link. The 285 `gameplay-action-layout` records contain 635 child actions and 452 condition references. Follow `idx` within the same asset. Keep `requirements` slots 5 and 6 separate. Verify the comparison direction and current eligibility on the panel.

**Pick the active branch.** Nine of 16 `conditional-actions` maps branch on Society difficulty. Each of the four Raise Funds branches points to a modifier of −0.12 community trust for 100 weeks in this build. Select the applicable `branch` in the effect summary. Use `modifier-links` for targets, effects and duration, `modifier-group` for related conditions and `cooldown-layout` for cooldowns. Check the live button for the amount raised and when the action will be available again.

**Check custom difficulty by category.** Choose the matching category and level from `levels` in `difficulty-preset`. Inspect `items` and `groups` in `difficulty-level`. Follow `difficulty-group` to the conditions and `difficulty-modifiers` to the modifiers. For weather, site generation and ongoing actions, check `difficulty-weather`, `difficulty-sites` and `difficulty-action`. This build has 18 presets, 15 categories and 60 level configurations. Resolve empty levels from the actual settings. A Council voting `parameter-effect` stores a pair each for support, opposition and hesitation. Those pairs cannot establish vote counts or probabilities.

Follow `difficulty-script` to its pack. Use `ongoing-values` for durations and their requirements and `ongoing-size` for size limits. Two rows can share a time and still have different conditions. Preserve both until you identify the active table. For trust thresholds and rates, compare `trust-levels` and `trust-config`.

<a id="abilities"></a>
## Check district abilities and their costs

~~~powershell
node catalog.mjs asset $db DA_Extraction clues
node catalog.mjs asset $db DA_AbilityGroup_NotHousing clues
node catalog.mjs asset $db DA_EmergencyShifts_DistrictAbility clues
node catalog.mjs asset $db DA_EmergencyShifts_DistrictAbility text
node catalog.mjs asset $db DA_S3_CavediggerTraining_Ability clues
~~~

Follow `district-ability-group` from the extraction district to the group. In `ability-group`, `abilities` lists direct members and `groups` links to nested groups. In `ability-layout`, requirements, actions, modifiers, time and resources retain their original slot numbers. Object indices are local to the asset. The training example lists 5 weeks in time slot 9 and 150 Heatstamps in resource slot 21. Separate resource slots may represent different uses of resources.

Emergency Shifts references district activity, other shift abilities, the Standardized Shifts policy, local protests and faction war. Match each action’s `idx` to notification text to distinguish starting, ending and interruption for this ability. Group membership, numeric condition codes and omitted defaults cannot confirm eligibility or activation. Check district status, output and notifications in play.

`ability-condition` also covers traits, statuses, research topics, trail types, deposit categories, trust and city temperature. Run `node mechanics.mjs $db trace DA_StatisticBased_ConditionalVoiceOver --kind ability-condition`. Objects 20 and 21 pair trust values 71 and 14 with codes 3 and 1 respectively. Keep the raw codes until you can establish the comparison direction for that condition.

This build decoded 245 abilities, 95 groups and 108 district-to-group references. Of the abilities, 231 list conditions, 128 include resource maps and 106 specify time values. Counts include expansions, scenarios and test configurations.

<a id="story"></a>
## When does the timer start? Which conditions go together?

~~~powershell
node catalog.mjs asset $db BP_BurialsChaos_WarningGhost_Consequence clues
node catalog.mjs asset $db BP_P3_ApocalypticWhiteout_ChallengeQuest_Child clues
node catalog.mjs asset $db BP_P3_SpecialTimer_ApocalypticWhiteout clues
node catalog.mjs asset $db BP_S1_FlowHUB fields
node facts.mjs $facts tale PlagueBossDuration --full
node facts.mjs $facts choice DA_FactionWar_SecondSpread_Lens --full / message DA_FactionWar_SecondSpread_Lens
~~~

In the first asset, slot 30 in `story-conditions` separates a building check and a policy check. The adjacent times are 20 and 30 weeks. Slot 31 has another composite condition. Follow each group's `refs` by `idx` in the same asset's `objects` and `clues`. Adding the two values would invent a 50-week wait. See `slot-references` and `story-tags` for linked objects and tags.

In the second asset, `quest-link` points to the third asset, a timer storing 80 weeks in `quest-time`. A `story-call` also passes the whiteout arrival time to the timer. A stored duration can be replaced. As with `story-time` and class defaults in `tale`, check when the countdown starts or resets. Check `story-schedule` for lanes and timing. Their stored order alone cannot determine which event runs first. In your game, record the week the quest appeared, the first people arrived or the first infection occurred. Compare that week with the countdown shown at the time.

The fourth query lists cities, nations and supported resources by chapter. `MainCitySetup`, `ColoniesSetup` and `ResearchOutcomes` in a chapter skip preset apply only to that preset. The last query separates each choice's actions and conditions from the enclosing `messageContext`. Check visibility, display order and actual outcomes in play.

<a id="effects"></a>
## Compare effect targets

The same effect can have several targets in `effects`. Identify the effect by `path` and `effect_idx`, then compare `modifier` and `target_idx`. A null `target_idx` leaves the local target unresolved. Check the scope before applying anything citywide. For a shared template, `at` and the value belong to `template_idx` in `template_path`. The local holder has its own offset, attribute, text key and raw code in `holder_at`, `holder_attribute`, `holder_key` and `holder_code`. Extra fields remain in `value.slots`, with `zeroSlots` identifying explicitly zeroed slots. Do not count them as additional bonuses.

Run `node facts.mjs $facts effect DA_Ability_MartialLaw PXAbilityCostRatioModifierEffect --full --limit 4` to compare resources, attributes and ability lists. Run `node facts.mjs $facts effect DA_L_ReloadingTerminal_Dominion PXTrailCapacityModifierEffect --full --limit 5` to compare capacity changes and ratios by district efficiency. Check the active tier in the game.

Trace `predefined-call` for activation, deactivation, a check or a request to clear all instances. `predefined-layout` identifies the modifier. `modifier-payloads` distinguishes a label, a raw number and an object with no explicit fields. A missing magnitude remains unknown.

<a id="filters"></a>
## Which targets pass a filter?

Read the whole query tree and check other requirements on the same object.

~~~powershell
node mechanics.mjs $db trace DA_NewWorkModel_Adaptation --kind tag-query
node mechanics.mjs $db trace DA_DynamicModifierConfig --kind dynamic-modifier-group
node mechanics.mjs $db trace BP_DLC1_PlagueTale_Intro_StoryArc_Child --kind archetype-reference
node mechanics.mjs $db trace BP_S3_TeslaBot_Stage2_DialogueDefinition --kind field --limit 100
node mechanics.mjs $db trace PDA_FRP_VolcanicTile_Customizable --kind frostland-grid-pass
~~~

- Object 5 in the first example requires a district or building tag and excludes steam hubs. A set containing only `District` passes. Adding `District.Hub.SteamHub` makes it fail. The `tag-query` reader reconstructs `tree` from the binary expression and checks it against the stored description. The `tags` dictionary alone does not specify which names are required. A separate `tag-expression` text record can describe the same filter.
- Declared `GameplayTagQuery` fields also expose `tree`. Supply the complete set of effective names, including applicable parents, to `matchTags(tree,tags)` in `tag-query.mjs`. Matching uses exact names. An `omitted`, `empty` or `unresolved` stream has no usable local tree. It cannot establish that a condition passes.
- All 22 decoded dynamic modifier groups have target paths and selectors. Four list further requirements. Object 4 in the second example links the research institute modifier to the nation. Objects 5 and 13 each include a composite requirement. Follow `requirements[].idx` within that package. The order in `dynamic-modifier-config.groups` records storage order only. A `soft-requirement-reference` identifies a generator mode or status by full path. Raw flags alone do not establish polarity.
- The overrides decoded for object 13 in the third example cover the tags and description. Follow `archetype-reference.path` and match `chain` from outermost owner to nested object in the parent story. A matching leaf name alone is ambiguous. This reference comes from the export table and has no payload offset.
- After two requirement groups and the actions on each choice, the fourth example gives a standard research time of 15 weeks and a reduction factor near 0.8. These fields cannot establish whether to multiply by 0.8 or subtract 80%. A `skipped` placeholder marks a recognized layout and cannot tell you the current game settings.
- The fifth example stores 36 position records on a 5×5 grid. They cover nine distinct coordinates with four codes each. Eleven passes contain 63 candidate references and 262 position records. Pool sizes, order and codes cannot establish placement odds.

<a id="evidence"></a>
## What does another Research Institute add? What if fields are missing?

~~~powershell
node catalog.mjs asset $db DA_ResearchInstituteDynamicModifier clues
node catalog.mjs asset $db FC_ResearchSpeedCurve clues
node catalog.mjs query $db "SELECT asset,kind,count(*) n FROM clues WHERE kind IN ('curve-float','curve-binding','heat-conversion','affinity-row','gameplay-tag-row','table-layout-unknown') GROUP BY asset,kind"
node mechanics.mjs $db trace DA_RequestFunds_GA --kind gap
~~~

**Start at the caller.** `curve-binding` identifies inputs, curve path, targets and effect. Follow the actual path to `curve-float`. The Research Institute curve outputs about 1, 1.3 and 1.6 at inputs 1, 2 and 3. If the input is the number of effective institutes, going from two to three adds 0.3 to the output, about 23% relative to 1.3. Before estimating completion, check which institutes are operational, how other modifiers stack and the displayed research speed.

The 42 gameplay curves have 203 keys. There are 23 explicit dynamic modifier bindings. `keys` preserves coordinates, tangents and interpolation codes. Leave out-of-range behavior open when extrapolation modes are missing. The third query also covers `gameplay-tag-row` for building, district and Frostland tile tags and `table-layout-unknown` for layout mismatches in selected tables.

| What you found | What to check next |
| --- | --- |
| A name with no parameters | `body` reports selection for the package. Use `trace --kind unscanned` to find exports without a payload scan, `--kind gap` for scanned exports without decoded fields or structural data, and `--kind note` for interruptions. Follow `soft-reference` paths, templates and [function calls](README.md#functions). |
| An unfamiliar enum or state | `enum-label` gives the key, display text and source path. Match the `stateId` in `state-reference` or `PXStateEntry` to `state-label`. Different groups can share an ID. |
| A partial read | `undeclared-slots` gives the parent, declaration count `start`, unknown `slots` and zero-masked subset `zero`. When both lists match, the remaining slots lack payloads. Names and types remain unknown. |
| A nested value | `nativeSlots`, `slot10` and `timeLayout` use inferred layouts. `rawU32` and `rawByte` are unsigned values. Keep their original paths and leave units and script behavior open. |

[Back to lookup](#lookup) · [Catalog guide](README.md) · [Calculations](RUNTIME.md)
