# FrostCity Catalog

[简体中文](README.zh-CN.md) · [Mechanics handbook in Chinese](../docs/mechanics/README.md)

Catalog is a command-line reference for players and planners with their own Windows installation of Frostpunk 2. It reads the base game's unencrypted Pak v11 files, decompresses selected cooked packages in memory and builds a local SQLite index. Use it to look up interface bindings, compare translations, follow references, and investigate requirements, costs and timing.

Catalog runs independently of the controller. It never opens a running game, reads saves, installs a mod or issues commands. An offline index can reveal spoilers. Keep planning data separate from live observations.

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
~~~

Use `zh-CN` or another value listed under `languages` instead of `en` for a second language alongside English. The raw catalog holds decoded data and structural clues. The smaller facts database holds searchable summaries. The builder decompresses selected packages in memory. You can skip extraction entirely.

**After a patch or handbook change**, rerun the block from `$index =` through the assignments. In a new shell, set `$packs` and `$catalogHome` first. After a dependency change, rerun npm first. `$index.rebuilt` reports which files were created. A change in base Pak names, sizes, modification times, locale or decoder code generates a new catalog and facts pair. An edited handbook or facts builder regenerates just facts. An empty list means both were reused. The check uses file metadata. For a forced rebuild, choose a new cache folder. Old files stay usable. After closing readers, remove obsolete generated files from your dedicated cache. Never keep them in the game or project folder.

**Verified on Windows with DLC.** The main menu showed `1.7.1 - 700526`. Using Node.js 26.13.1, we indexed nine packs with 114,866 entries. The scan yielded 20,638 assets, 40,168 localization keys, 18,821 fields and 300,200 structural clues. The raw database used about 331 MB. Allow additional space for the smaller database, temporary files and previous generations. The reader recorded 6,891 partial decodes and two layout errors. Check `notes` before relying on a missing field. Coverage can vary with DLC and updates.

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

## Search compact summaries

Use the `$facts` returned above. Only Node.js is needed to query either database.

~~~powershell
node facts.mjs $facts --stats
node facts.mjs $facts 'Raise Funds' / button StartResearchButton
node facts.mjs $facts cornerstone --limit 6
node facts.mjs $facts tech --offset 5 --limit 5
node facts.mjs $facts DA_RequestFunds_GA --full
node facts.mjs $facts guide --limit 2
~~~

Use a category from the statistics as the optional first word. All remaining terms must occur in the searchable summary, labels, IDs or tags. A standalone slash starts another query. Each query prints counts and up to five matches. `--full` defaults to one match and adds the available source path, conditions, linked text, field owners, offsets and references between indexed categories. Use the original catalog below to inspect other dependencies.

Research topics with a cornerstone unlock reference appear under `cornerstone` instead of `tech`. Look up branches under `variant`, policies under `policy` and button names under `button`. In statistics, named counts titles different from the ID, summarized counts nonempty previews and multipleMainTexts counts entries with more than one main text. These figures measure indexing only. A preview may contain only a widget class, a related reference or a possible restriction. A matching label suggests a lookup and does not establish the button's behavior. Check current controls, costs and active effects in the game.

The `guide` category indexes sections of the bundled Chinese mechanics handbook when present. Use `--full` for the original Markdown, table headers and source line. The text is authored commentary. Preserve its distinctions between settings, observations and inferences. Check the corresponding assets or actual city before applying a finding. Searches scoped to this kind can match a number and a Chinese unit written together even when the text has a space between them.

For custom filenames or local annotations, use the lower-level steps in a writable directory outside the game and source tree. Both commands require **new** filenames. Omit the last argument for an unannotated facts index. If a manual build fails, remove its incomplete output before retrying.

~~~powershell
node catalog.mjs build $packs $newDb en
node facts.mjs build $newDb $newFacts $localJson
~~~

The optional JSON keys are `aliases` (category alias to array of kinds), `patches` (asset ID to an object with optional name, note and tags) and `cards` (array of objects with kind, id, name and brief). Include sources and uncertainty in notes. Keep annotations and results private. Automatic refresh does not apply local annotations.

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

The action and its gameplay effect are separate packages. Follow refs for outgoing links and incoming for the reverse direction. A name-only reference can be a soft link. An imported package is a dependency. Neither establishes which branch is active.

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
| files, assets | Archive entry, or selected game configuration, Blueprint, widget or input asset. Media and level content are outside the semantic scan. |
| names, objects | Package-local names and imports or exports. Negative object indices are imports. Positive indices are exports. Join owner to idx in the same asset. |
| declarations | Typed Blueprint fields, including resolvable Blueprint parents. Native members can be absent. |
| fields | An explicitly serialized field recovered using the class declarations. Values are JSON strings. Game times include ticks and weeks at 1,680 ticks per week. |
| labels, wording | Localization dictionary and linked base-history text. English and local texts with different source hashes are never paired. Automatic links cover empty-namespace hexadecimal keys in base text records and inline function literals. |
| options | Candidate slots in counted modal, dialog, dilemma and message arrays. Slots start at zero. Hidden choices, dynamic text and runtime ordering must be checked in the game. |
| refs | Package links between indexed assets, with import and name evidence distinguished. |
| clues | Recognized native layouts, requirement groups, resource maps, timing literals, tag expressions and function-local references. These use structural matches and can be incomplete or ambiguous. |
| effects | One row per target and effect pairing under a modifier. For a shared template, effect_idx identifies the local holder and at belongs to template_idx in template_path. Otherwise at belongs to effect_idx in path. A single effect can occur on several rows. |
| notes | Per-object layout failures and partial decodes. Unrecognized native or inherited fields terminate that stream. Earlier decoded fields remain available. |

In the base tables, asset_id joins assets.id. Offsets in fields, wording, options and clues are relative to the owning export. Add objects.pos to get an offset within the companion export data. File offsets in files refer to the archive.

Sparse fields omitted by an asset may inherit class defaults. Check both the asset and its class. A zeroMasked marker denotes a serialized zero value with no payload. Container changes may list removals and entries separately. An explicit initial value can still be replaced during startup.

A resource map may describe construction, repairs, production, maintenance or another action. A missing map is unknown. A requirement reference can be an exclusion. Check the enclosing group, player wording, mode and difficulty before treating it as a prerequisite. Scalar effects retain their stored units. Never blindly add or multiply all effects in one package. Conditions and mutually exclusive modes can share the same file.

Function-local clues identify references and literal times in selected widgets and quest, scenario, story, gameplay and faction scripts. They do not establish control flow, final rates, exact deadlines, eligibility or a future random outcome. Use the current player-facing panel to confirm what is available.

## Distribution and scope

This directory contains the reader and dependency metadata only. The Oodle decoder is the external npm package [ooz-wasm](https://www.npmjs.com/package/ooz-wasm), version 2.0.0, licensed GPL-3.0-or-later. No decoder binary is bundled. The public Pak format reference is [repak](https://github.com/trumank/repak). This is an independent, unofficial tool.

Keep all game files, databases, extracted text and query exports private and out of source control. The optional exporter preserves cooked bytes. It does not convert media or reconstruct source code. Layouts are specific to the tested build and may change in another version.

