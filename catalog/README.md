# FrostCity Catalog

[简体中文](README.zh-CN.md) · [Look up rules by question](MECHANICS.md) · [Calculate with city readings](RUNTIME.md) · [Authors’ analysis in Chinese (optional after play)](../docs/mechanics/README.md)

Use Catalog to look up requirements, costs and timing in your Windows installation of Frostpunk 2. It reads supported unencrypted Pak v11 archives, decompresses selected packages in memory and builds two local SQLite indexes.

**In v0.3.0**, you can follow a condition into a Blueprint function or [supply your own readings](RUNTIME.md) to check a calculation. Catalog works offline, independently of Pilot. It takes no game actions and requires no mod or save. Queries can reveal spoilers and inactive branches.

## Build or update both indexes

Use Node.js 24+ with npm and your own licensed PC installation. Only process files you have permission to read and unpack. Run the examples in **PowerShell from this catalog directory**. Replace the placeholder with the Paks folder in your installation. Close the game and let any updates finish first.

~~~powershell
npm ci --ignore-scripts
$packs = (Resolve-Path 'path\to\Frostpunk2\Content\Paks').Path
$catalogHome = Join-Path $env:LOCALAPPDATA 'FrostCity\Catalog'
node catalog.mjs packs $packs
$index = node refresh.mjs $packs $catalogHome en | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw 'Catalog refresh failed' }
$db = $index.db
$facts = $index.facts
node catalog.mjs stats $db
node facts.mjs $facts 'Raise Funds'
node runtime.mjs --list
~~~

Use `zh-CN` or another value listed under `languages` instead of `en` for a second language alongside English. Search summaries with `$facts`. Use `$db` for [source records](MECHANICS.md) and [offline calculations](RUNTIME.md). The last command lists available calculations. You can skip extraction entirely.

**After a patch, tool upgrade or handbook change**, rerun the block from `$index =` through the assignments. In a new shell, set `$packs` and `$catalogHome` first. After a dependency change, rerun npm first. `$index.rebuilt` reports which files were created. A change in base Pak names, sizes, modification times, locale or decoder code generates a new catalog and facts pair. An edited handbook or facts builder regenerates just facts. Changing only a `run-*.mjs` calculation reuses both indexes. An empty list means both were reused. The check uses file metadata. For a forced rebuild, choose a new cache folder. Old files stay usable. After closing readers, remove obsolete generated files from your dedicated cache. Never keep them in the game or project folder.

**Verified on Windows with DLC.** Node.js 26.13.1 read all 114,866 directory entries in nine packs from `1.7.1 - 700526`. All entries could be unpacked. The catalog includes headers for 44,861 assets and 218 maps. The builder read 19,713 package bodies, including all 218 maps. The other 25,366 entries are header-only, mostly textures, static meshes and sprites. No entries in this installation were encrypted.

**How far did the scan get?** Of those 19,713 packages, 9,572 yielded at least one explicit field or structural clue. Of the remaining 10,141, another 6,678 had references to follow. The 5,850 packages with partial reads overlap these groups. All 27,174 functions were scanned and 6,166 yielded structural clues. A call site can show where a function is used. When a calculation runs in native game code, its name alone cannot reveal the algorithm. These counts do not measure the percentage of gameplay rules recovered.

**What if I get no results?** Check the [coverage breakdown](#from-all-assets-to-a-single-rule) and [trace settings and conditions](MECHANICS.md) for the relevant map, mode, difficulty and DLC. A search can miss a rule because the object was skipped, its layout is unfamiliar, or it inherits a value or calls another function. An empty result leaves the rule open.

`files` lists archive entries. `assets` covers readable `.uasset` and `.umap` headers. `body=0` means header only. The builder sets `body=1` if any exported object qualifies for a payload scan. It checks every mount, including plugins, and can pick up a function embedded in a map or media package. Selection covers gameplay classes, Blueprints, tables, curves, input, worlds and sequences. A curve can also control the camera, color or vibration.

For an individual export, `objects.scanned=1` means the builder read its bytes. Look at `fields`, `clues` and `notes` to see what it could interpret. In `refs`, a package import (`import`) takes precedence over a matching serialized soft path (`soft`), then a name-table match (`name`). This ranks the evidence for a link. It says nothing about execution order. The reader preserves numbered names and keeps their original stems in `names`.

## Optional local unpacking

Only base files named `pakchunk<digits>-Windows.pak` with a public Pak v11 directory are supported. Keep the source archives read-only. No decryption, Unreal installation or running game is involved. The command below selects a case-sensitive path prefix, relative to the archive root. To unpack one file, use its complete path from the listing and check the number of matches first. The parent folder must exist, and the destination must be new and outside the game and project. Keep any output private.

~~~powershell
$prefix = 'Frostpunk2/Content/Localization/Game/en/'
node catalog.mjs packs $packs $prefix
$dest = Join-Path $env:TEMP 'fp2-local-selection'
node catalog.mjs unpack $packs $dest $prefix
~~~

`packs` alone prints totals and installed languages. Give it `--all` to list every entry. To unpack **all supported entries**, first check the uncompressed `bytes` total and free space. The installation above required about 28 GB plus filesystem overhead.

~~~powershell
$dest = Join-Path $env:TEMP 'fp2-local-full'
node catalog.mjs unpack $packs $dest --all
~~~

**Full export verified on 1.7.1 - 700526.** All 114,866 entries across nine packs were written with no skips or failures. The on-disk count and total size matched the directory records (27,913,110,166 bytes). The largest file was 235,642,692 bytes. We checked file counts and sizes only. This installation had no encrypted entries.

Check `ignored` for names outside the base pattern. Encrypted directories and unsupported archives are reported as failed packs. Extraction streams uncompressed, Oodle or Zlib entries and skips protected or unsupported data. Inspect `skipped`, `error` and the last row. A nonzero exit means the selection was empty or incomplete, or a fatal error occurred. Successful files remain in place. Recheck space, paths and archive compatibility before retrying in a new folder. Remove local copies when finished. Index creation stops on conflicting paths or an unreadable directory and records only directory metadata for encrypted entries.

## From all assets to a single rule

Which buildings mention cores in their construction tables? Restrict the resource search to the construction clue itself to avoid matching a separate maintenance or output table in the same asset. Follow the first match by path.

~~~powershell
node mechanics.mjs $db coverage --by type
node mechanics.mjs $db coverage --type PXBuildingType --by kind
$buildings = node mechanics.mjs $db list --type PXBuildingType --kind construction-layout --value DA_CoresResource --limit 5 | ConvertFrom-Json
$buildings
node mechanics.mjs $db trace $buildings[1].path --kind construction-layout --value DA_CoresResource
node mechanics.mjs $db list --type PXGameplayAction --find 'Raise Funds'
node mechanics.mjs $db trace DA_RequestFunds_GA --kind incoming
node mechanics.mjs $db trace DA_RequestFunds_CA --kind cooldown-layout
node mechanics.mjs $db trace DA_RequestFunds_GA --kind gap
~~~

The first line summarizes the results. Use `nextOffset` as the next `--offset`. Coverage lists all groups by default. List and trace return up to 20 rows by default. If the result count is zero, adjust the filters before following a match. Keep separate layouts at different object IDs or offsets apart. Summing them can overstate the cost.

- **Find a type or field.** Group with `--by type` (primary class), `base` (parent), `domain` (folder group), `kind` (evidence kind), `field` (field name) or `export` (exported class). Coverage and list accept filters with those names, e.g. `--domain Configs/Buildings`. Filters select assets. A case-sensitive `--value` substring in stored JSON, including keys, must occur on the same row as the supplied `--field` or `--kind`.
- **Read the counts.** `files` covers archive entries and `indexed` counts indexed assets. Under `matched`, `header` counts header-only assets and `body` counts attempted body scans. `data` counts each asset with direct fields or structural clues once. Fields include explicit references and zero masks but exclude nulls and skipped values. Structural clues can be as limited as a script constant. Use `--has unread` for body scans with neither, or `--has referenceOnly` for the subset with reference clues or outgoing links. Text, names and imports alone cannot establish behavior. `--has notes` finds assets with decoding issues. Earlier values can still be useful.
- **Trace an asset.** Use its short name, complete path or database-local numeric ID. Check `entries` for the source pack, `idx` and `owner` for object context, and `uexpOffset` for the position in the companion file. Use `--kind note` for decoding issues. Follow `import`, `soft` or `name` links, or look up `incoming` links and follow `neighbor.path`. Check cooldown, amount and eligibility in the current city.

<a id="functions"></a>
### Did the scan reach the function?

~~~powershell
node mechanics.mjs $db coverage --by export --export Function
node mechanics.mjs $db trace BPFL_LocalPopulation_FunctionLibrary --kind call-reference --value GetActorTotalWorkforce
node mechanics.mjs $db trace DA_NomadsAreaExpander --kind soft-reference --value ZoomStoryRoot
node catalog.mjs query $db "SELECT idx,caller,at,owner,callee,package,binding FROM calls WHERE asset='BPFL_PolicyUtils' AND idx IN (11,20) ORDER BY idx,at"
~~~

`--export Function` selects assets containing functions. In the first query, `matched` counts assets. The next line counts individual function exports. On the build above, the reader reached all 27,174 function bodies in 3,930 packages. A single operation or time constant can qualify for `withData`. Use `trace --kind unscanned` for exports whose bytes the reader skipped and `--kind gap` for scanned exports without decoded fields or structural clues. If `scanned` is null on an old index, refresh it.

In a sickness calculation, export 25 references `PXWorkforceUtils.GetActorTotalWorkforce` at offset 612. The `calls` view resolves a direct call's object index (`ref`) to its class and module. A `native` binding points to `/Script/`. The call identifies the interface but leaves the calculation of total workforce open. A `local` target belongs to this package, an `import` to another one. See `named-call-reference` for calls known only by name. The third query distinguishes soft paths ending in `_2` and `_3` that share a stem. For a worked example of tracing a decision, see [negotiation filters](MECHANICS.md#negotiation).

## Search compact summaries

Use the `$facts` returned above. Only Node.js is needed to query either database.

~~~powershell
node facts.mjs $facts --stats
node facts.mjs $facts 'Raise Funds' / button StartResearchButton
node facts.mjs $facts cornerstone --limit 6
node facts.mjs $facts tech --offset 5 --limit 5
node facts.mjs $facts DA_RequestFunds_GA --full
node facts.mjs $facts Housing
~~~

Use a category from the statistics as the optional first word. All remaining terms must occur in the searchable summary, labels, IDs or tags. A standalone slash starts another query. Each query prints counts and up to five matches. `--full` defaults to one match and adds the available source path, conditions, linked text, field owners, offsets and references between indexed categories. Use the original catalog below to inspect other dependencies.

Research topics with a cornerstone unlock reference appear under `cornerstone` instead of `tech`. Look up branches under `variant`, policies under `policy` and button names under `button`. In statistics, named counts titles different from the ID, summarized counts nonempty previews and multipleMainTexts counts entries with more than one main text. These figures measure indexing only. A preview may contain only a widget class, a related reference or a possible restriction. A matching label suggests a lookup and does not establish the button's behavior. Check current controls, costs and active effects in the game.

Default searches omit the handbook. The housing example above searches only the local index.

**Optional author commentary. Skip this by default during a match.** To read the authors’ analysis and examples on housing in the Chinese handbook, run `node facts.mjs $facts guide 住房 --full` separately. With `--full` you get the Markdown, table headers, filename and source line. Numbers next to Chinese units can match even across a space. If `$index.handbookFiles` is zero, the other categories remain available.

For custom filenames or local annotations, use the lower-level steps in a writable directory outside the game and source tree. Both commands require **new** filenames. Omit the last argument for an unannotated facts index. If a manual build fails, remove its incomplete output before retrying.

~~~powershell
node catalog.mjs build $packs $newDb en
node facts.mjs build $newDb $newFacts $localJson
~~~

The optional JSON keys are `aliases` (category alias to array of kinds), `patches` (asset ID to an object with optional name, note and tags) and `cards` (array of objects with kind, id, name and brief). Include sources and uncertainty in notes. Keep annotations and results private. Automatic refresh does not apply local annotations.

### Follow a choice to its settings

Start with `node facts.mjs $facts --stats` to see the available categories. All search terms must match. Use `--full` for complete tables, parameters and sources. A resource can appear in a cost, condition or refund. Check its field before using a number.

~~~powershell
node facts.mjs $facts building Coal Prefabs / building DA_E_AdvancedCoalMine_Base --full
node facts.mjs $facts tech DA_S3_QuestResearch_Dome_ResearchTopic --full
node facts.mjs $facts choice DA_FactionWar_SecondSpread_Lens --full / message DA_FactionWar_SecondSpread_Lens
node facts.mjs $facts effect DA_RequestFunds_GA Moderate --full / vote PromisedAye
node facts.mjs $facts scenario Horizon / map Copper / frostland DA_ConnectionLvl1
node facts.mjs $facts statistic Hunger / cycle Hunger / growth --full
node facts.mjs $facts weather DA_S3_StormEffects_Blackout --full / temperature DA_TemperatureLevel4
node facts.mjs $facts binding Reindeer / curve FC_ResearchSpeedCurve --full
node facts.mjs $facts proximity 'Housing District' Warmth / proximity DA_Extraction DA_Squalor --full --limit 2
node facts.mjs $facts ability DA_Extraction DA_EmergencyShifts_DistrictAbility --full / faction 'Earliest Week' / utopia-node UtopiaTool.Bohemians.NewAction
node facts.mjs $facts unlock DA_Extreme_Merit --full / variant DA_GeneratorUpgradeLvl1_Dominion --full
~~~

- **Construction and research.** Separate construction, upgrades, repairs, dismantling and operation in `economy-layout`. It retains negative workforce values. The earlier `construction-layout` reports positive headcounts. Both may describe the same workforce. Research `topicChecks` identify condition references. The `layouts` describe UI positions. Lines in the tree cannot establish prerequisites.
- **Events and conditions.** In `choice`, `actions` belong to the slot. Follow nested `preset` actions or query `preset-action` by ID. The `messageContext` field and the separate `message` query cover the whole message. The `alternate` text and action group has unknown timing. A blank caption, an empty list or a text-only slot leaves consequences open. On an `effect` card, check `branch`, `group`, `conditions` and `targets`. Multiple filters appear under `selectors` and multiple value records under `rows`. The `inferredAttitude` in a `vote` record is an interpretation. Check the current ballot in play.
- **Setup and change.** Use `scenario` for starting references. The `map` category counts deposit spawner components per map asset and resource. Counts cannot establish reserves. Compare `cycle-group` lists for different cities and colonies. Follow the dynamic modifier's `binding` to the referenced `curve` ID. Verify active branches, yields and timing in the game.
- **Capacity, wear and maps.** Search `effect AllStockpileLimits` for storage capacity, `exchange` for offers, `amount` for explicit values and `wear` for wear settings. Use `scenario DA_Sandbox_SP` for script packs and `frostland` for pools, levels and sites.
- **Adjacency and unlocks.** Inspect `sides` in `proximity` for each side's districts, incoming and outgoing settings and linked effects. Two extraction district squalor rules store 2 and 1. Compare research conditions before using either. Follow `abilityGroups` back to district references. The `checkedBy` and `setBy` fields identify checks and assignments. Checks can exclude a competing branch. Law options come from `law-layout`. Other references remain in the details. When the reader cannot resolve a local target, `effect` shows `target unspecified`.

## Compare choices with the same label

After updating the tool, rerun `refresh.mjs` and use both new paths. Queries against the old files still return the old results. Search `choice` by event, caption, resource or ID. Use `--full` to compare actions and conditions for each slot.

~~~powershell
node facts.mjs $facts choice DA_Dilemma_BigCommunityDominion_SatteliteLostScoutsSaved --full --limit 3
node facts.mjs $facts choice DA_Sandbox_SFD_DiggingSite_01_LVL1_Finished
node facts.mjs $facts choice DS_01_Sandbox_LVL3
node facts.mjs $facts choice DA_MartialLaw_Third_Modal_SmallLens PXStockpileRequirement
node catalog.mjs asset $db DA_Sandbox_SFD_DiggingSite_01_LVL3_Finished clues
~~~

On the verified build, the first query shows two identically labelled choices to send a shipment to the city. Slot 1 lists 5 cores and slot 2 lists 2,500 prefabs. Both reference `DA_Challenge_DepletedCores`. Only slot 1 explicitly sets `ChallengeAbsent=true`. Check your active challenge and the visible options. Never combine these shipments or use a stored slot as a click target.

The second query shows a five-week and a ten-week digging option. Check `cancel` on an in-progress expedition separately from a similarly worded choice at the end of a stage. Compare the starting resource maps in `start.maps` with reward configurations matched by key under `candidates`. The `city` and `player` prefixes identify different stockpile actions. The three reward groups retain their original order. Their activation rules are unknown. These values alone cannot establish a net gain or success probability.

The compensation option shows a stockpile check involving 120 heatstamps and a separate player stockpile change of −120. The two requirement arrays retain their original order. Stored stockpile values and flags alone cannot establish the direction of a check. Missing fields, empty arrays or a caption alone leave script behavior open.

For each `choice`, inspect its own `actions` and two `requirements` groups first. The enclosing message may have separate actions, requirements, a time constant, or a separate text group with its own actions. See `messageContext`. The trigger timing is unknown. Do not add these effects to every option. For example, the choices in `DA_FactionWar_SecondSpread_Lens` share one message. Look up `DA_C1_GatherRelics_Choice` for a standalone additional choice. Slot 0 only means the first entry in that asset.

This installation yielded 1,703 message choices, 738 Frostland dilemma choices and 6 standalone choices. Of these 2,447 slots, 1,613 list direct actions, 552 have requirements and 455 have both. Of the 834 slots with an empty direct action list, 97 still have requirements. Another 569 dialog slots contain text records alone. Their effects cannot be determined from those records. Some slots may be placeholders, have dynamic text or belong to inactive content.

In the main index, match `choice-actions` in `clues` to `options` by path, object index and offset. Look up `message-context` by path and object index. Follow `referencePath` to `predefined-actions` for a preset. An `omitted` flag means this record omits the array. Of 183 expedition starts and reward additions, 182 specify keys that each match a `digging-reward` record. The remaining start has no decoded key, which leaves other rewards open. In expanded results, `wrapper` identifies a wrapper action and `idx` is the object index within its own asset.

## Check a tale, a policy or a city modifier

The current builder includes shared effect templates and conditional groups. These queries also work with a translated index. Replace an ID with the title in your selected language to compare branches with the same label.

~~~powershell
node facts.mjs $facts tale ApocalypticWhiteout Captain
node facts.mjs $facts tale PlagueBossDuration --full
node facts.mjs $facts effect DA_Children_TraditionStart Absence --full --limit 4
node facts.mjs $facts effect DA_DL_Economy_Extreme Shelter
node facts.mjs $facts effect PXPolicyType Maintenance --limit 10
~~~

**Tales.** Start with `goal` for the description. Each `tale` result follows a quest's explicit ActiveChallenge field to a goal, then shows a quest field, script default, linked setup, wave pattern or class default. A setup class supplies a candidate default only where its instance has no decoded field with that name. A script may refer to another tale's setup. Check `via`, the source asset, type and offset in `--full`. Times in weeks are converted from game ticks. A plain number has no assumed unit. Script initialization and the live timer can supersede defaults.

**Effects.** Use `effect` with a title, resource, tag, target or asset type such as PXPolicyType or PXDifficultyLevel. Each card groups the targets of one effect. Compare IDs for alternate branches. Inspect `conditions` in `--full` for a requirement group attached to the modifier, including nested policy, unlock or affinity clues. An empty list leaves eligibility open. The index cannot decide whether a requirement is inverted, whether two bonuses stack or which branch the city selected.

The `value` is a layout clue in stored units. A missing value is unknown. For economy ratios the supply and demand labels are inferred from field slots 0 and 1 and the corresponding named templates. Tag slots are retained as numbers. Keep a flat amount separate from a size modifier, a ratio or a change to storage capacity. Use the city's production and consumption panels to establish actual rates.

## Look up a player action

Commands write JSON Lines to stdout. Redirect stdout to save a local result. Diagnostics go to stderr. Substring search covers asset names, field names, exact localization keys and linked player text. Search the labels table directly for strings without a known owner.

~~~powershell
node catalog.mjs find $db 'Raise Funds'
node catalog.mjs asset $db DA_RequestFunds_CA clues
node catalog.mjs asset $db DA_RequestFunds_GA fields
node catalog.mjs asset $db DA_RequestFunds_GA effects
node catalog.mjs asset $db DA_RequestFunds_GA text
node catalog.mjs asset $db DA_RequestFunds_GA incoming
~~~

The action and its gameplay effect are separate packages. Follow `refs` for outgoing links and `incoming` for the reverse direction. For Raise Funds, the `soft-reference` in `DA_RequestFunds_CA` at offset 13 points to `DA_RequestFunds_GA`. Compare the path with `community-action-path`. Check the active branch in the city.

An asset lookup accepts an exact short asset ID or complete indexed path. If an ID is ambiguous, repeat the command with one of the listed paths. Omit the final section for a summary. Other sections include options, objects, names, declarations and notes.

## Inspect a rule or widget

~~~powershell
node catalog.mjs asset $db DA_S3_QuestResearch_Dome_ResearchTopic clues
node catalog.mjs asset $db DA_ApocalypticWhiteout_ChallengeSetup fields
node catalog.mjs asset $db WBP_CommunityPanelNew declarations
node catalog.mjs query $db "SELECT asset, name, value FROM fields WHERE name LIKE ? ORDER BY asset" '%Cooldown%'
node catalog.mjs query $db "SELECT asset, value FROM clues WHERE kind='research-layout' ORDER BY asset" > (Join-Path $catalogHome 'research.jsonl')
node catalog.mjs query $db "SELECT asset, slot, en, local FROM options WHERE asset=? ORDER BY slot" 'DA_Example'
node catalog.mjs query $db "SELECT ns,key,en,local FROM labels WHERE instr(en,?) LIMIT 10" 'Generator'
~~~

Replace DA_Example with a result from the options view. A convenient starting query is SELECT DISTINCT asset FROM options LIMIT 10. Query parameters after the SQL argument bind as strings. The query connection is read-only. Use SQLite json_extract on value for numeric comparisons. Both the CLI and standard SQLite clients can open the index.

## Interpret the evidence

| Table or view | What a row means |
| --- | --- |
| files, assets | Archive entries and indexed package headers, including maps. Check `assets.body` for package selection and `objects.scanned` for each export. |
| names, objects | Package-local names and imports or exports. Negative object indices are imports. Positive indices are exports. Join owner to idx in the same asset. |
| declarations | Typed Blueprint fields, including resolvable Blueprint parents. Some native members remain unidentified. |
| fields | An explicitly serialized field recovered using the class declarations. Values are JSON strings. Game times include ticks and weeks at 1,680 ticks per week. |
| labels, wording | Localization dictionary and linked base-history text. English and local texts with different source hashes are never paired. Automatic links cover empty-namespace hexadecimal keys in base text records and inline function literals. |
| options | Candidate slots in counted modal, dialog, dilemma and message arrays. Slots start at zero. Hidden choices, dynamic text and runtime ordering must be checked in the game. |
| refs | Links between indexed packages from imports, soft paths or name matches. |
| calls | Direct calls with caller, offset, signed target index, method, owning class and module where resolved. |
| clues | Recognized native layouts, requirement groups, resource maps, timing literals, tag expressions and function-local references. These use structural matches and can be incomplete or ambiguous. |
| effects | One row per target and effect pairing under a modifier. For a shared template, effect_idx identifies the local holder and at belongs to template_idx in template_path. Otherwise at belongs to effect_idx in path. A single effect can occur on several rows. |
| notes | Per-object layout failures and partial decodes. Unrecognized native or inherited fields terminate that stream. Earlier decoded fields remain available. |

**Can I use a partial result?** Run `node catalog.mjs asset $db DA_Food_Progress fields` and repeat with `notes` in place of `fields`. Match rows by `idx` within this asset. On the tested build, object 1 has a readable `Cornerstone` reference before decoding stops. Use it to identify which cornerstone to investigate. Check the active condition in the game. A reference alone cannot tell you whether the cornerstone is required or excluded.

In the base tables, asset_id joins assets.id. Offsets in fields, wording, options and clues are relative to the owning export. Add objects.pos to get an offset within the companion export data. File offsets in files refer to the archive.

Sparse fields omitted by an asset may inherit class defaults. Check both the asset and its class. A zeroMasked marker denotes a serialized zero value with no payload. Container changes may list removals and entries separately. An explicit initial value can still be replaced during startup.

A resource map may describe construction, repairs, production, maintenance or another action. A missing map is unknown. A requirement reference can be an exclusion. Check the enclosing group, player wording, mode and difficulty before treating it as a prerequisite. Scalar effects retain their stored units. Never blindly add or multiply all effects in one package. Conditions and mutually exclusive modes can share the same file.

Function scans can recover individual calls, operands, comparisons and some branches. Other branches can bypass a call or replace its result. Use the current player-facing panel to confirm what is available.

## Distribution and scope

This directory contains the reader and dependency metadata only. The Oodle decoder is the external npm package [ooz-wasm](https://www.npmjs.com/package/ooz-wasm), version 2.0.0, licensed GPL-3.0-or-later. No decoder binary is bundled. The public Pak format reference is [repak](https://github.com/trumank/repak). This is an independent, unofficial tool.

Keep all game files, databases, extracted text and query exports private and out of source control. The optional exporter preserves cooked bytes. It does not convert media or reconstruct source code. Layouts are specific to the tested build and may change in another version.
