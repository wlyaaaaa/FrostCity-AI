# FrostCity Pilot

[简体中文](README.zh-CN.md) · [Install and restore](SETUP.md) · [Resume and review](REVIEW.md)

Pilot lets a local AI observe Frostpunk 2 and submit specific player actions. You choose the objective and who makes decisions. Pilot has no strategy script. Pilot began on 1.7.0. The latest Windows PC checks used Utopia Builder on `1.7.1 - 700526`.

**Independent play.** Pick operations that fit the current assignment. Example values illustrate syntax. Pilot's `info`, `act` and `urgent` levels affect waits and interruptions. They do not rank city policies. For a prompt, `hint:true` requests the game's own preview. Decide for yourself whether to act and which option to take.

| I want to… | Start here |
|---|---|
| Find an operation before launching anything | `py -3 -B cli.py ops`, then `py -3 -B cli.py ops research` or `py -3 -B cli.py ops read` |
| Create a city or take over a copy | [Connect](#prepare-one-run), then [open](#new-city) or [load](#play-a-copy) |
| Play the week 151 relay through week 201 | [Advance, save and hand over](#week-151-to-week-201) |
| Read the board, handle an event, issue a short plan | [Orders and alerts](#orders-and-alerts-in-one-call) · [City readings](#reading-the-city) · [While paused](#a-short-batch-while-paused) |
| Interrupt the AI or resolve a timeout | [Stop and reconcile](#interruptions-records-and-shutdown) |

Use PowerShell in the `pilot` folder. Examples use PowerShell 7.3+ with default argument passing. Inline JSON is a template where it contains placeholders, numbers specific to a scene or localized labels. Run each action only after checking the current screen. In older shells pass a UTF-8 file to `cli.py run`, or pipe UTF-8 to `cli.py run -`.

## Prepare one run

1. Follow [SETUP](SETUP.md) with the game closed. Use a fresh run folder. Choose an empty city session or supply a save **copy** with `--load`. Keep the same `$env:PILOT_HOME` in every process. Do not change campaigns within a run.
2. Start the game as described there. Keep its window unminimized, with a fixed size and UI scale. Wait for `Pilot ready` in the run's `bridge.log`. Start one long-lived service in a separate process. Skip this step if it is already running. Add `--slow-on-alert` only if you want an attempt to reduce a running clock to speed 1 on urgent alerts.

```powershell
py -3 -B cli.py serve
```

3. From another shell, connect to the same run. The service can be ready while the game is loading. The first menu probe can wait up to 105 seconds. Substitute the returned `job` for `ID` and check the same job while `pending:true`.

```powershell
py -3 -B cli.py status --short
py -3 -B cli.py run '{"op":"ui","labels":true}' --wait 0
py -3 -B cli.py result ID
```

Once you see “Press any key to continue” or the main menu, confirm the player is hands off and enable the virtual pointer. A plain `vmouse` sent first also probes the menu. If that probe takes 8 seconds or longer, activation is canceled. On `Bridge timeout`, check [job results and late receipts](#interruptions-records-and-shutdown).

```powershell
py -3 -B cli.py run '{"op":"read","name":"vmouse"}'
```

Inspect `done[0].result`. The legacy `vmouse` read activates the virtual pointer inside the game. It reports `state:"on"`, viewport pixels and `window` (`foreground` or `background`). Supplying `x,y` moves that pointer. After switching away, check `window:"background"` and confirm ordinary desktop movement remains free before continuing. No foreground activation, desktop pointer movement or global keys are required. If the window is minimized, controls stall or the physical cursor moves, stop input and inspect the setup. Avoid simultaneous human input in the game.

On a ready loading screen use `{"op":"continue_load"}` once. Inspect `closed` and the next screen. The gameplay prompt receives Space at the game window only. A retry after three seconds requires the same ready prompt and appears in `receipt.retry`. Space during play can pause or unpause. Never send it yourself as a fallback.

### DLC welcome pages

The 1.7.1 (700526) menu can show several welcome pages in succession. Read the current page before each click. Only acknowledge a visible `WBP_MenuWelcomeModal_C` with one available `ConfirmButton` whose text means “Got it”. Use that page's `guard`.

```powershell
py -3 -B cli.py run '{"op":"ui","where":{}}'
py -3 -B cli.py run '{"op":"click","where":{"name":"ConfirmButton","guard":"<current guard>"},"gone":{"name":"ConfirmButton"}}'
```

Read `ui` with `where:{}` again. Three pages were observed with the same button path and different guards. Never queue three clicks. On timeout inspect the new page before any further input. Stop at choices, purchase or overwrite prompts.

### New city

From the main menu, check for `UtopiaBuilderButton`. To review each page, substitute the three chosen community names and difficulty below. Set stories and mode switches for this run. **Check the result after each command.** Omitted settings use Pilot's defaults, which may differ from your intended setup.

```powershell
py -3 -B cli.py run '{"op":"opening","communities":["<first>","<second>","<third>"],"difficulty":"<difficulty>"}'
```

- Choose three distinct available community button names from `Symbiosis`, `Dominion`, `Solidarity`, `Competition`, `Change`, `Tradition`. An optional `faction` needs `row` (1–4), `side` (`Left` or `Right`) and exact localized `name`.
- Choose `Easy`, `Normal`, `Hard` or `Extreme`. Pilot defaults to Extreme, all five story slots, Tesla (`tesla`) and volcanic weather (`volcanic`) enabled, Survivor (`survivor`) and Serenity (`serenity`) disabled. Use `true` or `false` for each switch. Check DLC and availability. Set `stories` to an array of zero-based slots for a subset. The creator currently expects five visible slots even when selecting a subset.

If a modal covers the communities, map or challenge page, the same service retains the draft. Inspect `{"op":"ui","where":{},"labels":true}`. For the first-run “New content” notice with “Got it” as its only option, click that button once using its current path and guard. Review permission, purchase, overwrite and multiple-choice prompts separately.

```powershell
py -3 -B cli.py run '{"op":"click","where":{"path":"<acknowledgement path>","guard":"<current guard>"},"gone":{"class":"WBP_ConfirmationModal_C"}}'
```

Read `ui` again. Check that the same page is clear. On the communities page, check for 0/3 communities and 0/1 starting factions. Use `{"op":"opening_next"}` to continue the draft without replaying `opening`. Supply the map and ambition separately on their pages.

Read `maps`, `selected`, `available`, `locked` and `paywalled`. To inspect another part of the carousel, use `scroll` on an off-center card's `where.path`, then `{"op":"opening_next"}`. A centered card may be unselected. Without a summary, Pilot checks for a visible `CheckImage` on the card's `MapSelectCheckButton`. Select the exact title from this game.

```powershell
py -3 -B cli.py run '{"op":"opening_next","map_name":"<map title>"}'
```

Inspect the returned `ambition`. To browse, use `{"op":"opening_next","next_ambition":true}` once per page. Submit the chosen title.

```powershell
py -3 -B cli.py run '{"op":"opening_next","ambition":"<ambition title>"}'
```

Check `settings`. With `review:"summary"`, compare against the visible summary. With `review:"per-page"`, the layout has no summary. Stories, communities, starting faction and map were verified on their own pages. The challenge page shows the highlighted difficulty, four mode switches and the ambition selector's `EntryNameText`. Discard stale results if anyone has manually revised an earlier page. To confirm, use the same service.

```powershell
py -3 -B cli.py run '{"op":"start_city","load_timeout":300}' --wait 0
```

`--wait 0` only makes the CLI return immediately. While the job is `pending`, check `py -3 -B cli.py result ID` without starting again. Pilot waits up to `load_timeout` seconds (default 300) and continues as soon as the loading screen is ready. Pass it to `start_city` for a staged start or to `opening` when using `start:true`.

If the job times out in `loading`, read `{"op":"ui","where":{}}`. On the loading screen, keep reading until `KBM_PressText` has text and `ContinueBackgroundButton` is enabled, then send `{"op":"continue_load"}` once. If the introduction is already visible, go straight to checking its text and the single `SmallOpenTextButton_widget`. Use `click` with a fresh `guard` and `"gone":{"name":"ChoristerMessageContentText"}`. Wait for the week and city HUD before `attach`.

In a live run on 1.7.1 (700526), we advanced through three DLC welcome pages and dismissed the first-run content notice on a small screen. `opening_next` resumed the same draft. After we checked the communities, map, ambition and challenge settings, `start_city` pressed Start once. Loading took over 100 seconds. The player followed the receipt to continue into the city. We checked the new 300-second default only by replaying captured UI data, without another live start.

The draft and reviewed setup belong to this service. If you already know both localized titles, supply `map_name` and `ambition` to `opening` directly. `start:true` also commits immediately. Optional `story_names` checks the introduction. Without a specified `guidance` choice, inspect pending questions yourself. If interrupted, read `ui`, the job result and service mode. Do not start the sequence again. If the city is already attached, proceed to [orders](#orders-and-alerts-in-one-call).

After a manual start, `ChoristerMessageContentText` may appear while the service is in `menu`. If no player has control and no manual pause or unresolved input remains, send `{"op":"resume","kind":"owner","resolution":"Verified introduction after manual start","play":true}` alone. This branch only switches to `loading`. Verify `resumed:false`, the introduction and the single `SmallOpenTextButton_widget`. Click it with its fresh guard and `"gone":{"name":"ChoristerMessageContentText"}`. Wait for the week and city HUD before `attach`. If the service is off and the city has loaded, restart with `py -3 -B cli.py serve --city` and inspect `alerts`.

### Play a copy

Run [checkpoint](REVIEW.md) on the intended copy before installation and record its version and week. Read `ui` with `where:{}` at the main menu. Check the game build in `GameInfoVersionText` and the offered save in `SaveDataText`. Verify version compatibility, week and that this is the only intended copy before using **Continue**. If the summary is insufficient, inspect the load list. Do not proceed on a mismatch or unresolved identity.

To inspect the list, use `click` on the current `LoadGameButton` with `gone:{"name":"UtopiaBuilderButton"}`. Inspect the slots. Select the verified `WBP_SaveLoadSlot_New_C_…` by current path and guard using `click`, `full:true` and `expect:{"name":"LoadButton","enabled":true}` if the button was disabled. Read the selection again. For the final Continue or Load button pass its current `path` and `guard` together.

```powershell
py -3 -B cli.py run '{"op":"load_copy","path":"<button path>","guard":"<current guard>"}' --wait 0
```

`load_copy` checks the run marker, the sole staged save and its hash. It presses one verified button whose name includes Continue or Load, or the exact spelling `ContiuneButton` used by 1.7.1 (700526). It stops at a loading screen, a dialog or the city HUD. Use `result ID`, inspect `ui` and acknowledge a ready load only once. If the button is unidentified or a conflict appears, stop and inspect the game's own load screen. Settings, controls and DLC can vary. The file check alone cannot establish which city the game actually opened.

### Already in a city

Check `service.mode` with `py -3 -B cli.py status --short`. In `city` mode, read the city directly. In `loading` or `menu`, wait for the load job to finish, the introduction and fades to clear and the week to appear on the stable city HUD. Then run `py -3 -B cli.py run '{"op":"attach"}'` once.

If reconnecting without a running service, `py -3 -B cli.py serve --city` starts directly in city mode. This requires the matching deployment already in this game process. Check the current city, week, population, tasks and clock against the expected copy. If they differ, stop. Before handing over for a manual save, level change or exit, [release the pointer while the service is running](#manual-save-takeover-or-exit). If the world disappears at an ending, `city-detached` returns the service to menu mode. The snapshot then describes the past.

## Week 151 to week 201

1. [Isolate the saves](SETUP.md), [connect](#prepare-one-run), [load the copy](#play-a-copy) and [attach](#already-in-a-city). Inspect the [clock and prompts](#orders-and-alerts-in-one-call) and [city resources](#reading-the-city). Resolve the front prompt, make your own decisions and verify their effects.
2. This exercise uses the displayed week. Aim for week 161 first. [Save to a new slot](#saving-under-ai-control) at weeks 161, 171, 181 and 191. Request a pause as soon as week 201 begins and save the final state. If you lose office early, report the actual week, the reason shown and your last save.
3. Set `at` to the next **absolute week**, including any fraction. To play 50 full weeks from a particular instant, add 84,000 to the starting `clock.ticks` and divide by 1,680 for `at`. Starting at 151.5 gives 201.5.

In `pace.py`, `goal` and `hours` only calculate time budgets. The defaults of week 500 and 5 hours set no deadlines. For timed relays, supply the assigned target week, hours and actual `start` time in Unix seconds. Keep the same start across run folders. This budget does not stop the clock.

Use this example when you have control, `UserPaused` is the only pause reason, orders are allowed and the HUD is clear. If already running, omit `"plan":[{"op":"play"}],`. Choose a future target.

```powershell
'{"plan":[{"op":"play"}],"at":161,"seconds":60,"severity":"act","hold":true}' | py -3 -B .\pace.py $env:PILOT_HOME
```

- Alerts, prompts or a timeout can end a wait early. Inspect the clock and pause reasons after each wait. Address the current situation and keep the same target if still short. Report the actual stopped and saved weeks and ticks, including any overshoot. After each intermediate save, leave the menu and recheck the clock before continuing.
- To [hand over](REVIEW.md), leave the service running and include the next target and verified saves. At the end, [quit](#quit-in-the-background) and [restore](SETUP.md).

Closing an event can restart the clock immediately. End `plan` with a single-click modal `choose` and set `at` and `hold:true`. The game starts watching the target in the click frame, even while Pilot checks the transition. Look for `receipt.weekStart` in the choice result. A long press, expected follow-up text or an intervening condition still requires separate steps. If you see `checkTimedPause:true`, check the clock and prompts before any new input. Both clicks may already have taken effect. Slow down well before the target as a pause can still land late.

## One command, multiple steps

Pass an inline JSON object, array, UTF-8 file, or `-` for standard input. Each signature in `ops` includes the service argument `p`. Omit it in JSON. A filtered lookup such as `ops politics` omits it automatically. Each step has an `op` and named arguments. The launcher waits 40 seconds by default. `--wait 0` returns a job id immediately. A client timeout only ends the wait. The plan may still be running. Use `result ID` and `status`, never a blind resend.

The following plan waits up to 45 seconds for available workers and heatstamps, checks again, and calculates a budget. A new urgent event, a pause, a missing value or a blocking decision prevents the next step. When working across cities, pass the exact observed city component ref as `watch.city`.

```powershell
py -3 -B cli.py run '[{"op":"watch","seconds":45,"when":[{"path":"cities.cities.selected=True.workforce.available","is":">=","value":150},{"path":"cities.cities.selected=True.stock.heatstamps.stock","is":">=","value":24}]},{"op":"budget","cost":{"workforce":150,"heatstamps":24}}]' --wait 0
py -3 -B cli.py status --since 0
```

A plan may include the normal `frost` action after the wait. Supply current cell indices, `submit:true` and an optional exact expected `cost`. The tool verifies the live selections, quote, player confirmation and actual construction. Terrain bonuses and penalties stay in the preview and final comparison. A frostbreaking quote still needs the selected cell count, heatstamps and workforce. With `submit:false` it stops at the preview. A confirmed site still needs a later completion check.

- `_if` and `_expect` are lists of conditions before and after each operation. Each condition names an optional `read` (default `world`), optional `args`, a `path`, comparison `is` and `value`. A path uses dot-separated fields, zero-based list indices, or a unique `field=value` filter. Boolean filters use `True` and `False`. Supported comparisons are `== != > >= < <= contains`. In postconditions `$result` selects the step result. `$brief` provides a derived city view. `_byTicks` is the last allowed game tick for each input in the step. A step may have changed the game before a later check fails.
- `watch` waits for every condition in `when` for at most `seconds`. `until` observes for a bounded time and returns early at the given `week`, on pause or on a new signal. Both accept a minimum notification severity of `info`, `act` or `urgent`. Use `watch` before a conditional action. The end of an `until` timeout proves nothing about availability.
- `{"op":"supply","resource":"<resource ID>","job":"<construction ref>"}` compares an expected replenishment with the first possible gap. Set your own `margin` in ticks (default 0, 240 per day). Use the resource ID from `world.resources[].stock` and either `job` or `arrive` (absolute game ticks). To target another city pass its component ref as `city`. The link replaces the previous estimate for that city and resource. Negative spare ticks mean the supply may arrive too late. Check actual production or delivery, then send the same resource and city with `clear:true`. This records an estimate only.
- A plan returns `done`, `changes`, a sequence number and, on a stop, the remaining steps and most recent attempted input. `ok` confirms the programmed checks only. Inspect the observed results. A vanished panel does not prove a policy passed. An expired action with an uncertain receipt must be checked against the world.

The default notification window for both waits starts at the beginning of the plan. This includes events observed by earlier steps. An explicit `until.after` starts after that sequence number. A new alarm during a gesture can interrupt the rest of the plan.

Use `{"op":"speed","level":3}` on a running clock. Levels 1–3 select the HUD buttons. Pilot checks the selected button and advancing ticks. To restart from a [planned pause](#a-short-batch-while-paused), use `play` first. Check the clock again after a long operation.

With `--slow-on-alert`, an idle check, including one during a wait, can request level 1 for a new urgent event or a still-active urgent condition. A manual pause alone does not trigger this. A successful `play` or `speed` acknowledges older alerts for slowdown purposes. New alerts during the plan still count. The journal distinguishes confirmed running at level 1 (`automatic-slowdown`), a paused clock on recheck (`slowdown-paused`) and an unconfirmed result (`slowdown-not-confirmed`). A blocking decision can prevent the change. A stopped wait can leave time running.

## Orders and alerts in one call

Ask for `"menu":true` alongside a plan or by itself to get a concise view of the visible panels, clock and current prompts in the same request. Inspect `menu.research`, `menu.community`, `menu.council`, `menu.build` or `menu.economy` when present. Each section groups visible panel names, text and control rows. Rows can include a caption, selected state, price, slider limits, hold requirement and model identifiers. An absent control may be behind a panel or still animating. A candidate is a lead, not proof of eligibility. Take the active sponsor from the start button. Never assign names to blank portraits by position.

When composing a plan, use `select` with `"ensure":true` for a tab that may already be active. A matching two-state control returns `unchanged` without another click. With `workforce`, `"level":"max"` requests the actual upper stop of the visible slider. This can mean a different staffing level from the regular shift. An integer still requests that exact tick. A maximum already reached returns `unchanged`.

After attaching to a city, pass [pace.py](pace.py) a JSON request as an argument or on standard input. Use `{}` for a fresh read, a single step or array for orders, or a request with `plan` and options. One call can submit several jobs to the service. The final clock and alerts are observations taken after the plan.

```powershell
'{}' | py -3 -B .\pace.py $env:PILOT_HOME
'{"plan":[{"op":"read","name":"politics"}],"show":["0.council","0.promises"],"ui":["ForNumberFixedText","UndecidedNumberFixedText"]}' | py -3 -B .\pace.py $env:PILOT_HOME
```

- Read `clock.ticks`, `clock.paused` and `clock.reasons` before the next input. Check `alerts` for current text and choices, `notices` for prompt text that disappeared or changed, and `changes` for event summaries. By default these events come from this call's jobs and include prompts and changes at `act` or `urgent` severity. Pass the last `seq` from the same run as `since` to include intervening events at every severity. Use `cli.py status --since N` for the original records. `deathReports` keeps each distinct death observation with sequence, week when available, original text, district and reported cause. A null cause means no separate cause field was shown. Read the text, and leave the cause unknown if it only gives a number. Never add notifications, injuries and cumulative counters together. Notices include their widget and observation time when available. Keep story warnings, including close-only messages, separate from actual community formation. A warning supplies no formation date.
- `done` lists completed operations. On a plan failure, check `stoppedOp` for the step with uncertain effects and `unattempted` for the operations that never ran. If a choice lookup fails before dispatch, the whole plan remains unattempted. With `since`, review `changes` through the returned `seq` even on failure. If replay itself fails, Pilot keeps your original cursor. A client timeout leaves the result pending. Look up `pendingJob` with `cli.py result ID`. `show` selects paths from completed results, starting at step zero. `ui` lists widget names to inspect with the final clock. Set `fields` to request specific row fields. A missing result path can give `planOK:true`, `ok:false` and `missing` even when the order succeeded.
- For a prompt already open, `choose` accepts its current `id` and `choice`. In a pace request you can instead give the exact `summary` or `id` plus the exact choice `label`. Pilot resolves these before the plan starts and requires one enabled match to act. Add `hint:true` to inspect a choice, even a disabled one, without selecting it. Read newly opened prompts in the next call. Native CLI steps are `{"op":"alerts"}`, `{"op":"ui","where":{"name":"PauseButton"}}` and `{"op":"choose","id":"current prompt ID","choice":"current choice ID"}`. Only pace resolves labels. Neither `decisions` nor `ui` is a `read` name. A choice can cancel a project or impose a penalty even if no estimate is shown. Inspect its preview and all displayed terms.
- For stacked decisions, look for `front:true` and `choices[].coveredBy`. Handle only the intended front choice, then read `alerts` again to get current IDs for the underlying choice. `hold` and `duration` come from the control. A disabled choice gets no input.
- Check `jobs` on any error, timeout or `issue`. Use `py -3 -B cli.py result ID` for each relevant job, including the original plan. A later read can fail after an order takes effect. The default client timeout is 120 seconds per job plus requested waits.

To watch a running city until a fractional week and then request a pause, substitute a future week in this example.

```powershell
'{"at":120.25,"seconds":55,"severity":"act","hold":true}' | py -3 -B .\pace.py $env:PILOT_HOME
```

With `at` and `hold:true` the game checks the clock and tries to press Pause once if still running at the target, on a qualifying signal or after `seconds`. Keep the service and client running. From a manual pause, end `plan` with a plain `{"op":"play"}` as in the [relay example](#week-151-to-week-201). Pilot combines it with the timed pause. That step appears as `pause` in `done`.

- `stopReason:"target"` sets `watchPassed:true`. Other reasons are `signal`, `timeout` and `paused` (the clock was already stopped). Even on `ok:false`, the clock may have stopped or passed the target. When `hold:true` exits early (for example during a transient `SavingGame` autosave) while the clock is still running with no blocking modal, `pace.py` waits briefly for `SavingGame` to clear and sends a safety pause (`pause:"safety-paused"`, while keeping `ok:false`). If the final clock is missing, [reconcile receipts](#interruptions-records-and-shutdown) first.
- `heartbeat` means the game lost the service heartbeat and canceled the timed order. A service still online will try one ordinary pause if time is running. Even if that succeeds, pace reports `ok:false`. If the service exited, time may keep running. Check the clock first.
- `reachedNow` checks the target on readback. `stoppedTicks` records the first confirmed pause. Compare it with `targetTicks` for the actual difference. `inTargetWeek` checks only the week. Timed success requires a pause press in this order, reaching the target within its week and a final clock still paused at the same tick with `UserPaused` in `clock.reasons`.
- Without `hold`, `at` appends a `watch` only. For a conditional action, put a native `watch` before it. Timed pauses default to `urgent` severity.

Alternatively use `py -3 -B cli.py run '{"op":"pause","targetTicks":270480,"seconds":60,"severity":"act","play":true}' --wait 0` and check `result ID`. This is the same week 161 order from manual pause. Use only one entry point. A timed pause must end the plan. Omit `play` when already running. Check the last step’s `result.reason` and `result.clock`. A completed job can still indicate a signal or timeout.

For a timed session, `leftSec` and `secPerWeek` describe the remaining [budget](#week-151-to-week-201). Pilot looks for the opening plan before the first recorded city arrival or clock reading, including after long menu setup. Use `excluded` for the cumulative seconds to subtract. Adding `limitHours` uses the Start press followed by loading in the same job unless you supply `start`. Pass the returned `crossing` back on successive reads to bound when the clock reached the goal.

## Reading the city

The short status and handoff snapshots include `limits` and `coverageBasis` in resource rows. Account for storage limits when projecting how much you can save before construction. If the settlement period is missing, identify any estimate based on a sample.

After a route, district, power, council or research order, `pace.py` requests the affected groups with its final clock. This includes a stopped step that might already have sent input. For example, after an interrupted vote, inspect the new council phase and the actual policy before sending another vote. Check the latest local timestamps in `refresh.observed` and errors in `refresh.errors`. Delayed effects such as construction or a law taking effect still need a later check.

`status` reads the last local snapshot even while a command is busy. Check per-section age, errors, partial results and the active step. `status --full` includes underlying readings. `status --since N` replays persisted changes after sequence N. `run '{"op":"status"}'` requests a fresh full sample in city mode. More specialized reads use `{"op":"read","name":"world","path":"time"}`. Menu and loading mode suspend automatic world sampling.

Use the local short view during a long operation. It prioritizes urgent changes and gives the number of omitted events. Read the full changes with the same `--since` value before advancing the cursor when anything is omitted. Add one or more state sections to expand the short view.

This view includes current alert labels, visible text excerpts, available choices and the council clock. Use `alerts` for the current controls and `status --since N` to read the full text and choices of recorded notices even if they have disappeared. Never act on an old choice ID without checking the current prompt. A new visible notification or event marker requests an early UI scan during world sampling. An icon can have no text until opened. The service cannot see hidden story stages.

Pilot reuses candidate lists for widgets and for the clock, temperature, construction and absence classes when their native paths resolve. New objects invalidate matching lists, including empty lists. Each use checks the candidates again and reads live values. For viewport roots Pilot asks UMG for top-level widgets and falls back to checking every instance if the native query fails or returns no roots. Only the fallback reports `instances`.

Automatic prompt checks follow the visible widget tree, including active pages and detached trackers. They read details for prompt branches and the death counter, and send those branches with their original IDs and the current blockers. The compact result is for observation only. Explicit UI reads and choices still inspect the full scene. Dispatch calculates the comparison key for the selected control against a fresh tree.

```powershell
py -3 -B cli.py status --short --limit 5 --since 0
py -3 -B cli.py status --short --sections hud energy quests
py -3 -B cli.py run '{"op":"options","kind":"cells","around":[34],"rings":1}'
py -3 -B cli.py run '{"op":"options","kind":"cells","text":"Deposit_Logistics"}'
py -3 -B cli.py run '{"op":"options","kind":"ideas","match":{"radical":false}}'
py -3 -B cli.py run '{"op":"options","kind":"territories","match":{"possibleResources":"CoresResource"}}'
py -3 -B cli.py run '{"op":"options","kind":"sites","match":{"built":true},"detail":true}'
```

Each `options` query reads live data. Set `offset` and `limit` for paging, `text` for substring search, and `match` for exact field or list membership. `detail:true` returns original rows, including the full community choices nested under each research topic. The short ideas view lists individual available topic, community and outcome IDs. Use the same three IDs with `research_start`. Check research timing, panel and costs separately.

Cell numbers are city-specific. The sample cell is illustrative. Edge cells with `outside:true` can contain Old Waystations (`Deposit_Logistics`) and other resources. Read `nb` for immediate neighbour indices and `adjacent` for adjacent district labels. `around` and `rings` measure graph distance. Use zero rings to inspect only the supplied cells. Selectability depends on the currently active tool. Recheck the marked set and full quote. A missing route reading is unknown. An assigned outpost city (`connectedCity`), physical trail to `networkCity` (`connected`), and real output are separate. Verify transfer directions and amounts manually on the draft. The automatic precheck identifies the city pair. The directional quantity is checked after submission.

| Task | Commands and detailed usage |
|---|---|
| City and population | [world](world.py), `budget`, `read` with `world`, `cities`, `time`, `construction` or `casualties` |
| Compare replenishment timing | [orders](orders.py), `supply` |
| Current widgets | [surface](surface.py), `ui`, `click`, `hold`, `select`, `slide`, `scroll`, `tooltip` |
| Mappings and camera | [controls](controls.py), `bindings`, `navigate`, `camera`, `frame`, `mark_landmark`, `recall_landmark` |
| Districts and building | [districts](districts.py), `district`, `close_district`, `workforce`, `fuel`, `production`, `district_enabled`, `district_power`, `ability`, `build_menu`, `build_choice`, `district_expand`, `paint`, `build_confirm`, `place_building`, `frost`, `build_cancel`, `build_status` |
| Generator and networks | [energy](energy.py), `energy`, `power_path`, `heatmap`, `auto_heat`, `overdrive`, `grid_open`, `grid_line`, `grid_confirm`, `grid_undo`, `grid_exit`, `mast_preview`, `mast_finish`, `upgrade_grid` |
| Communities and council | [politics](politics.py), `politics`, `community_action`, `research_start`, `political_open`, `political_step`, `council_card`, `council_vote` |
| Frostland and shipping | [wilds](wilds.py), `frostland`, `wilds`, `focus_wild`, `close_wild`, `expedition`, `outpost`, `trail_plan`, `trail_start`, `trail_preview`, `trail_quote`, `trail_confirm`, `trail_discard`, `trail_cancel`, `transfer_view`, `transfer_open`, `transfer_edit`, `transfer`, `trade_action` |
| Story choices | [decisions](decisions.py), `alerts`, `choose` with the current alert and choice IDs |

## District orders

Use the following independent steps with current district indices. When manually paused, put `pause` first in the same plan as an input.

| Intent | Step |
|---|---|
| Close the selected district panel | `{"op":"close_district","i":14}` |
| Stop the district | `{"op":"district_enabled","i":14,"enabled":false}` |
| Enable district electrification | `{"op":"district_power","i":14,"enabled":true}` |
| Use the selected ability | `{"op":"ability","i":11,"ability":"<ability ID>","active":true}` |

Both district toggles stop without pressing if the requested state already matches or the current state is unknown. Check the switch, deactivation reasons and output. For a mast or pillar upgrade, use `{"op":"upgrade_grid","i":9,"ability":"<visible ability ID>"}`. A result of `started:true` confirms a construction start. Recheck the completed upgrade and capacity in `energy`.

Check `district` and the button tooltip for effects and costs, including possible changes to output, trust or casualties. Set `active:false` only for abilities that can be switched off. For a standard district ability button, Pilot presses, releases and clicks once. It then checks `active` on the same ability in the same district. If the button is checked but the ability is still idle, do not click again. Inspect `unresolved.ability`, any prompts and the district's output.

With that panel open, run `{"op":"read","name":"abilities","buttons":true}`. Compare `buttonChecked` with `active` and `phaseName`. For an inactive ability, `unlockFailures` and `costFailures` can show the game's requirements and costs that were not met. Missing fields mean unknown. Empty lists do not prove activation.

For staffing check slider value, range, step and deactivation reasons. A matching staffing level or active product returns `unchanged:true`. After a timeout verify the actual slider or product in the same district.

## Construction and routes

Read `oneClick` in the district result from `build_choice` or `player_build_state` before using `paint`. The active menu's exit binding distinguishes hubs from ordinary districts. If the mode is missing, inspect `live_keys` before continuing.

- For `oneClick:true`, pass a single anchor in `cells`. The default only hovers. Check the price and the highlighted footprint. A power plant occupies three cells (`need:3`, `single:false`) and the game chooses the other two. Add `submit:true` to authorize payment and place it. An optional `cost` must match the parsed quote. Empty `observedCost` means no price was read. After submission, `anchor` identifies the click and `cells` lists the actual footprint. Check construction progress separately.
- For `oneClick:false`, paint the full set and use `build_confirm` on that same set. For `frost`, passing `cells` without `submit:true` opens and marks a preview; calling `frost` again with the exact same `cells` and `submit:true` confirms that active preview (use `build_cancel` first to change cells or discard). In `build_choice`, pass optional `category` (visible tab caption) when the building or hub card lives on another category tab. Use `build_cancel` to leave a preview (when `Escape` is blocked during district expansion, it falls back cleanly to `IA_ExitDistrictPaint`; it also exits district rebuild mode `PXDistrictRebuildingInputTool` and closes an open construction menu). If a press has an uncertain result, inspect the site before any further input.
- `digest.py` reports facts only. These examples use the current run's `PILOT_HOME`. Put `--json` before the subcommand for structured output, as in `py -3 -B digest.py --json city`. Use `--facts <sqlite>` with `city`, `catalog ideas` or `catalog laws` for local labels. Research entries can also show base costs.
  - `py -3 -B digest.py city --since 42` reads the snapshot, including district slots, efficiency, heat and wear, the forced council countdown, expeditions, outposts and changes since the given sequence number. Only `city` accepts `--live` to refresh the snapshot first.
  - `py -3 -B digest.py map --cluster 6 --unfrozen --no-deposit` reads live deposits, districts and candidate sites. Use `--deposit <name>` to filter resources or `--frozen` in place of `--unfrozen` for frozen cells. Add `--path-to <cell>` for the shortest distance from the unfrozen frontier and frostbreak batches of up to eight cells. Use `--cells-file <file>` for an offline map.
  - `py -3 -B digest.py catalog ideas` reads live research choices. Replace `ideas` with `laws` or `wilds` for laws or the Frostland. All three support `--match <text>`. Only ideas and laws use `--category <text>`.

Check `player_build_state` before changing tools. An idle `build_cancel` returns `unchanged:true`. Check the occupied footprint, nearby unoccupied cells and current tool selectability separately. For a building, preview `place_building` without submission and inspect `freeSlots`, `jobs` and `preview`. After an uncertain press, inspect `districts`, `construction`, visible prompts and balances before acting again. A stock change alone cannot identify a purchase.

**An empty building preview does not mean free construction.** `preview:[]` means no text was captured on the mouse tracker. If no cost could be parsed, `place_building` returns `observedCost:null` and `priceWarning`. Pace lists these in `priceWarnings` by step. A partial quote shows only recognized items. Before `submit:true`, check the current building card or tooltip and the budget. Submission can spend resources even with no captured price. Check `accountBefore`, `account` and the job or building after submission.

The original control checks used Simplified Chinese. Use the running game's language for captions, including `grid_line.prompt` for connect and disconnect on other locales. Localized resource names and new translations may require parser updates.

A candidate button alone cannot establish eligibility. Use live names and refs only within their current scene. Match the exact research topic, community and outcome even when two projects have the same caption. On 1.7, use `radical` for the topic flag. The separate `radicalIdea` reading is unavailable. Filtering for `radicalIdea:false` can hide all results, and requiring `radical_idea:false` at dispatch can stop the order.

### Camera and placement

City placement usually needs no separate camera step. `paint` and `frost` keep targets clear of the left task list (first 27% of the view), the edges and bottom HUD. Selecting a district tries clear cells first, then can pan and check the hover again. `district` opens the tracker and can close the previous one. For a read without changing selection, use `{"op":"read","name":"districts"}`.

For an obstructed projection or a stalled pan Pilot can zoom out, or recenter a city through the focus binding, then project again. When a group cannot fit together, Pilot frames cells in the requested order and checks the marks before panning to the next group. The full selection still needs its original confirmation. A missed hover or camera timeout can follow real movement. Inspect the pointer and current selection before continuing. The journal records `placement pan` and `district pan` with the projected positions.

For deliberate framing, use `{"op":"frame","cells":[12,91],"x":56,"y":50}` in a city. For a Frostland pin near an edge, first use `{"op":"frame","points":[{"X":10000,"Y":20000,"Z":30000}]}` with the pin's live world coordinates. The default target is 56% from the left and 50% from the top. Pilot pans only when the center of the projected bounds is outside `tolerance` (default 5 percentage points per axis). It can use the city focus key (normally F). Framing does not click a site or open its panel.

Check `center` in percentages, signed `offset` in percentage points, `before` and `after` in pixels, and `allInside` for the entire set. An oversized group may extend offscreen even when centered. A projection does not establish that the HUD is clear. If framing still fails, split the targets and check the current view. If Pilot's watchdog already released a camera axis during a delay, Pilot checks the release receipt and reads back the movement without replaying the hold. Other hold triggers still require their own confirmation.

### Frostland and digging expeditions

Use `{"op":"frostland","enter":true}` to open the map and `enter:false` to return. The result reports the view and whether the toggle changed. Read `wilds` for fresh references. Match the location as well as the caption. Two pins can share a name.

On the unobstructed map, run `focus_wild` with a current territory or site `ref`. It opens the target only (automatically framing off-margin coordinates and closing an already-open ordinary territory/outpost selection panel via `close_wild`, without ever dismissing story/dilemma modals). Use `close_wild` directly to close an ordinary Frostland selection panel. A visible pin with a matching `wildRef` can sit above its projected point. Without a matched pin, a site still requires an exact hover. A territory allows an empty hover after checking the cursor, projection, selection tool and visible controls. A mismatch stops the operation. Inspect `wild_selection` before retrying.

Check `panels` for named labels, economic entries and button candidates. Use the displayed exploration time and team cost for the order. `state.explorationWeeks` is a base duration. An absent label or icon means the value is unknown. Independent panels are scanned when visible and named in the active pause reasons. Use `alerts` for choices or `expedition` with the same territory ref to dispatch separately. If selection fails, inspect the visible pin, panel title and current selection. A site's internal name can differ from its story assignment.

Check `state.wilds.localWeather` in `brief.json` for the storm front and `wilds` for each actor. A remote site can be blocked weeks before the city whiteout. On a built outpost row, `weather` and `deactivationReasons` describe the post. Check `siteWeather` and `siteDeactivationReasons` for its pin, then `choiceWeather` and `choiceDeactivationReasons` for the story or digging action. A weather tag alone cannot establish a block or confirm eligibility.

With `explored:false`, `inProgress:false` and positive `progress`, exploration is unfinished and stopped. If you decide to resume, check the current dispatch button. Outposts may restart automatically. Verify production and connectivity separately.

For digging reports, use `alerts` and `choose` at each step. Expand the expedition group, focus the marked expedition with its arrow, then inspect the pin if the report did not open directly. Read the site title and choices again after advancing a page. Check `choices[].enabled`, `tooltip`, `preview` and any `checkOnScreen` gaps. A hint can return the existing preview or try a hover. If no action is visible, inspect the current panel again. Compare the digger count before dispatch, after dispatch and on return. A preview describes the offer. Only the result and subsequent balances establish the outcome.

### Routes and power lines

- **Trails.** Resolve any discovery prompt. Run `wilds` and match the exact site. Pass its component `ref` to `trail_plan`. Choose an enabled exit from `exits` using its `ref` for `start`. A waystation cell number is only a map clue. Check `frontOnly` for an approach restriction. The estimated chunk count excludes terrain and snapping.
- **Preview.** In the Frostland with no active drawing tool, use `{"op":"trail_preview","ref":"site ref","start":"exit ref","fromSite":true}` when the site offers Connect Trails. This starts at the selected site. For the reverse direction use `fromSite:false` (on 1.7.1 Pilot opens `trail_start` before verifying the city exit and calls `trail_discard` if that exit is disabled). Pilot checks the last site hover. If the map is obstructed, inspect `cities.view`, `wild_selection`, `alerts` and `trail_tool` before another step. A missing outpost action can reflect the current selection, a pending route or a site already built.
- **Partial routes.** Use world coordinates and fresh projections. From the city use `trail_start`, then `trail_preview` with `points` beginning at the enabled exit, and the site as `target` on the final leg. From the site use its trail action and the plan's `fromSite` array ending at the chosen exit. Send only unfinished points. If a route snaps early inspect the preview before any more input. If a waypoint missed, check `trail_tool` for accepted chunks. To change the approach, discard the unpaid preview, open the tool again and use `frame(points=[waypoint])` to bring the missed point near the middle of the view before drawing.
- **Payment.** Keep the same service running from preview through `trail_quote` and `trail_confirm`. Inspect `order.ends` for the site and chosen exit, `order.trail.marker` for the actual confirmation marker, and the displayed cost, time and free teams. The ordinary quote requires a finished drawing with verified ends. A marker may stop short of an exit even when `canBuild:true`. If that happens, continue drawing or use `trail_discard` after inspecting the tool. Pass the unchanged `order` to `trail_confirm` only to authorize payment. Check the new construction and balances. After completion read the site's `connected`, `networkCity`, production and actual resource delivery separately.
- **One leg to a junction.** When the intended destination really is an intermediate junction, draw from an enabled exit or a selected site with `trail_preview` and explicit `points`. Check the marker against the intended junction. Pass its exact world coordinates as `junction` to `trail_quote`, e.g. `{"op":"trail_quote","junction":{"X":12000,"Y":34000}}`. This authorizes quoting only that leg. Do not copy the current marker blindly. Review `order.ends`, then confirm separately. To meet it from the other side, use the same intended junction coordinates and a fresh quote. Check the actual `construction.startNode`, `endNode`, `joinedAtEnd` and `wilds.trails[].nodes`. Compare existing lines for overlap, especially after a service restart which loses the in-memory order history. Matching markers alone cannot prove a connection.
- **Power lines.** Use district indices for `source` and `target` in `grid_line`. Set `connected:true` to connect or `false` to disconnect. A preview already changes the reported connection. Check `previewLoads`, then repeat the endpoints and desired state in `grid_confirm`, or undo the pending preview with `grid_undo` and both endpoints. After an interruption read `electric_tool` and `energy` before acting.
- **New masts.** Use `grid_open` with a source district index and the destination index as `toward`. Check `mastSiteCount` and up to eight vacant `mastSites`, ranked by the longer estimated span. Raw `mast_cells` can include occupied cells. Review `inView` and check reach in the preview. The source radius and `estimatedFurtherMasts` estimate the remaining span. Pass `source`, `cell` and optionally `toward` to `mast_preview`. It frames that cell separately. Check `targetCellsInNextRange` if available, inspect price and loads, then copy the returned `ticket` fields into `mast_finish` with `confirm:true` to build or `false` to cancel. A new mast connects to its source. After interruption check `energy.grid.pending` for a mast ticket or wire endpoints. Never guess the new number. Read `grid.nodes` after confirmation or undo. Use the actual new district index to preview the other wire with `grid_line` to verify reach. Recheck each network's balance and actual mast loads under demand.

### Did electricity actually arrive?

Use `{"op":"power_path","source":9,"target":0}` with the live district numbers, in the city view. `preview:true` means an edit is still pending. After confirmation, inspect `observedPath` and each node's `underConstruction`, `deactivationReasons`, `broken` and `connections[].load`. An empty path means no route was observed. Check `incomplete` and errors before concluding it is disconnected.

Compare `sameNetwork`, the actual subgrid's `TotalChargeSupply`, `GeneratorDemand`, `ChargeBalance`, storage and its change rate where available. Recheck after ticks advance under demand. Read generator output, the destination's operating panel and actual heat levels separately. The graph may have multiple paths. A route or a positive city balance alone cannot establish delivery to the intended consumer. Zero load can occur without demand.

## Council, factions and long presses

**Who supports this policy?** When the negotiation list is open, record each group's name, seats, stance and willingness to negotiate from `panel.council.vote.negotiations`. Save the `for`, `undecided`, `against` and `required` counts before and after bargaining. Willingness to talk does not guarantee a vote. To check actual votes by group, keep a save before the vote and another as soon as possible afterwards, before delegates change. [Compare the copies](REVIEW.md) and pass the promises and deadlines on to the next player.

Read `politics` for the council phase, agenda, community positions and outstanding promises. Match each promise's `community`, `weeksLeft` and `objectives[].name` before agreeing to terms on the same law. The name comes from the promise widget's objective description. Check the HUD if absent. A community's seats and its support for a proposal are separate readings.

The `politics` operation normally includes `laws` even if only the council HUD button is showing. Use `laws:true` with ideas, or `laws:false` for a smaller read. Compare `active`, `options`, unlock status and current agenda. For a free agenda, use `{"op":"council_card","policy":"current policy ID","category":"visible category caption"}` (or `"category":"auto"` to scan visible council tabs, supporting both standard laws and Rule Charter Law modals `WBP_CharterLawSelectionModal_C`, which return `charter:true`) to open that law and inspect an alternative. Omit `category` if its card is already shown. Review `proposal.candidate`, labels, panel text and vote forecast before proposing separately. Check `panel.council.page` and current terms before negotiations. An unavailable control or existing agenda needs inspection.

With one visible prediction bar, read `panel.council.vote` or `menu.council.vote` in pace. Compare `for`, `undecided` and `against` with `required`, inferred from the majority marker on a 100-seat bar. Special votes need a recognized English or Simplified Chinese heading. If the threshold is unknown, both `required` and `shortIfAllUndecided` are omitted. The latter counts votes still needed if every undecided delegate backs the proposal. Hover a voting segment for the displayed `breakdown`. On the negotiation list, check each group's `willing` and `reason` even if its button is enabled. A null flag leaves the wording to you. These seats overlap the forecast. Never add them to the tally.

Read `council.phaseName`, `active`, `hasVoted` and `forced` before interpreting the timers. Use `minTicksToNextSession` during recess (`Maintenance`) and `ticksToForcedVote` during forced negotiations before voting. Divide ticks by 1,680 for weeks. An active `Agenda` screen showed both timers at the full `intervalTicks` of 16,800 while a vote was still available. Check the displayed deadline. `sessionRequested` refers to the next session during recess and the current one during agenda selection or negotiations. It does not identify who controls the agenda. The recess agenda can still show the previous policy. Confirm the proposer and selectable alternatives in the chamber.

**Check both research and council after completing a topic.** A policy can go directly to negotiations or wait through recess. The game can hold a forced vote while you are elsewhere. Check the deadline before starting another long action. Pilot reports idle research once research is active.

- For `research_start`, pass the exact `community` and `outcome`. Supply `topic` unless that pair identifies a single topic. Set `tabs` to the visible tab caption, a map from category IDs to localized captions, or `"auto"` to browse visible subcategory tabs until the topic appears (note that in 1.7 `TechnologyResearchSubCategory` maps to Resources and `EconomyResearchSubCategory` maps to City). Omit `tabs` when the correct topic is already open. Inspect `selected` and `started`. Only identical records collapse together. If the topic is missing or locked inspect `{"op":"options","kind":"ideas","detail":true}` in this scenario. For a separate price check open the node via `political_step`, then inspect the visible start button in `politics.panel.research.controls`, its context, economy and current balance. For tab labels request `ui` with `labels:true`. A generic `select` uses raw fields such as `name`, `within` and `caption`. Only political selectors understand `section`. Research going idle can also mean cancellation. Verify the exact outcome's `researched` flag, and distinguish research from building the promised structure.
- `political_open` supports `community`, `council`, `research` and `utopia` (to close the Utopia panel, use `IA_ExitUtopiaFactionPanel`, default `U`; after unlocking a node, `UnlockButon` stays visible but disabled while `utopia.availablePoints` decreases). `political_open` and `political_step` accept `ensure:true` when the requested destination is already visible. For a step with `expect` alone this avoids a second press. Use `ready` in seconds to wait for the control to become available and `proposing:true` to check that the chamber is accepting a fresh proposal. For a one-step `community_action`, `browse:true` opens the selected community and looks for the named action across its pages.
- `council_vote` takes a policy ID as `agenda` and the parent law as `law`. Omit `law` only when the agenda maps to one law. By default the results panel remains open and a winning vote can still report `newlyInForce:false`. Set `finish:true` to capture the results, press the visible continue button (as a continuation step so mid-animation monitor alerts do not leave the results panel stuck open while still being returned) and read the active policy after the panel closes. Compare `texts`, `currentPolicy`, promises and the clock. If a wait expires, inspect the panel and law before any further input. Space in the city can change the clock.
- Once the results appear, the vote has taken place. Do not vote again, even if `hasVoted:false` or a pause interrupted `finish:true`. Read the vote count and outcome. If the panel is still open, press its enabled continue button once, then check the policy in force.

For community actions, compare `communities[].actions[].possible` with any `cooldownEndTicks` and `cooldownWeeks` on the same action. The brief lists initial options. Alerts flag newly possible actions on subsequent readings. Other restrictions can still apply when the cooldown expires.

Read each faction's `communities[].utopia` separately. The HUD badge belongs to the dominant faction. Alerts track changes in dominance, points and `scoreReached`. Compare `availablePoints`, `pointsEarned`, `pointsUsed`, `pointAvailable` and `progressPercent`. Check the selected `community` and `item` on the reused `UnlockButon` before spending a point. Verify the title and that faction's balance afterwards. Neither a positive balance nor `scoreReached` proves a specific node is available.

Inspect the live `ui` row's `path`, `guard`, `candidate`, `requiresHold` and `duration`. The following reads apply to different open panels.

```powershell
py -3 -B cli.py run '{"op":"ui","where":{"name":"GoldenOpenTextButton"},"labels":true}'
py -3 -B cli.py run '{"op":"ui","where":{"within":".EnactUtopiaButton.","name":"SmallButton"},"labels":true}'
```

- **Cornerstone.** Open the central node in the relevant research tab. Match the `researchTopic` on the enabled `GoldenOpenTextButton`. For `requiresHold:true`, use `hold` with the current `where.path` and `where.guard` and exactly one of `expect` or `gone`. Pilot waits through the control's threshold. The City tab's Merit node required five seconds. The recorded hold used 5,080 ms. Check `receipt.release`, `proof`, the acceptance prompt and the subsequent faction balance.
- **Enact Utopia.** Match the faction's `community` on the enabled `SmallButton` inside `EnactUtopiaButton`. The observed ending used a **single click** via `political_step` with the faction panel as `gone`. Its five-second transition check expired even though the game accepted the click. Wait through the scene and read `alerts` for the achievement and the separate continue or retire choices. Check the clock because the ending can resume time. Do not click again on a timeout.

`political_step` accepts `hold:true` for controls that require it. `choose` uses the current choice's gesture automatically. The outer `hold` option in a pace request controls the clock.

## Interpreting city readings

Use `status --short --sections hud cities` for the last city HUD and per-city resources. In `status --full`, the HUD is under `data.world.hud`. Its `absent`, `housingBalance`, `heatBalance`, `powerBalance` and `authority` come from visible labels. Check `ageSeconds.hud` independently of `ageSeconds.world`. The HUD can be empty on the Frostland map or behind a blocking panel. A raw `read` of `world` alone does not refresh those labels.

Use `budget` for a housing check in the selected city. It samples city needs, district activity and residential capacity at the same game tick. To show just this part of the budget with the usual clock and alerts, run

```powershell
'{"plan":[{"op":"budget"}],"show":["0.housing"]}' | py -3 -B .\pace.py $env:PILOT_HOME
```

`housing.shelterUnits` gives the city's fulfilled supply, required demand and signed balance in shelter units. A negative balance is a shortage. `homelessPeople` counts people. `activeCapacityPeople` sums the places available in operating districts, including the center and mixed uses. `largestActiveDistricts` lists all districts tied for the most places outside the center.

`ifOneStops` removes just one of those districts. `sharePct` is its share of active capacity. `shortfallPeople` is the total number of people who would lack a place at the current population if all other capacity stayed available. Pilot omits this projection when current capacity and the reported housing allocation disagree. Check `capacityIssue` for missing or inconsistent readings. District capacity does not establish output in shelter units.

For Tesla cities, check `energy` with `allCities:true` to include other accessible cities. Inspect each entry in `grid.networks` for `ChargeBalance`, `ChargeStockpile` and `ChargeStockpileCapacity`. Check district heat and connections separately. A city stock figure of zero can coexist with charge stored on a network.

A week is 1,680 game ticks and a day 240. Compare `stock`, `change`, `periodDays`, `supply`, `demand` and `stockpileDemand` with the affected need's `required`, `fulfilled` and `balance`. For example, food stock and change can both be zero. A supply of 305 against a nourishment requirement of 382 leaves a shortage of 77 even with a positive `targetBalance`. Use `sampleDelta` over `sampleTicks` for observed stock movement. Estimated coverage assumes the net draw persists. When the update duration is missing, coverage stays in stock updates except for a labeled daily food estimate from the 1.7 trace.

For falling food reserves, check `resources.Core_FoodResource` in `budget` or the city in `status --short`. `gapWeekRange` brackets the first stock update the reserve may fail to cover, allowing for unknown settlement timing. `nextBuild` uses the earliest positive time left among active jobs in that city. Negative values in `gapMinusBuildDays` place the gap before the expected finish. A range spanning zero overlaps it. Any type of construction can be the next milestone. No future food output is assumed. When nourishment is already short, read `unmetNow` instead.

The monitor sends an `act` reminder when food coverage enters a tighter band at 8, 4, 2 or 1 weeks, or a gap starts to threaten the next finish within a band. These are planning intervals. A food district in a recorded run took about four weeks. This reminder can end a wait configured for `act` but does not request automatic slowdown. Pass the previous `seq` as `since` to include reminders between calls.

For ability timing, open the relevant district and use `{"op":"read","name":"abilities","buttons":true}`. Match the owner, ability ID and `phaseName`. `phaseElapsedWeeks` uses `activatedTicks` during activity and `finishedTicks` during cooldown. A finish time can belong to the previous use. Two advancing readings of the same phase with a moving bar can produce `estimatedWeeksLeft`. Verify the control before reusing it. Automatic samples cover the selected city. Read other cities separately.

Read `world.weather.forecast` for HUD changes and whiteouts (`week` and `weeksLeft` from chart positions carry `estimated:true`, signed `changeC` is a lower bound in magnitude when `atLeast:true`, and missing values are unknown).

The 1.7 city risk view uses raw current values at 10, 30, 50 and 80. `towardTarget` compares current and target. It does not measure elapsed change. Empty reserves and unfulfilled needs request attention. Hunger and crime enter a possible direct mortality band at 30. Other urgent conditions such as severe squalor warrant a review even without an immediate death check. The short view includes food coverage, hunger, sickness and shelter figures per city.

In the Tesla sandbox main city, a negative overall heat balance gets an `act` alert when district allocations and levels are available. With incomplete readings it can still be urgent. Check actual warmth, residents and shelter tags including the center and mixed-use districts. Cold housing with residents or an unknown occupant count still raises an urgent alert. Housing heat levels 3, 2 and 1 have potential exposure cycles of 12, 8 and 4 weeks. Industrial and extraction areas without housing have work-injury checks instead. Level 4 (chilly) alone produces an `info` reminder regardless of the Adaptation cornerstone. Check `heat.adaptationStatus` and actual conditions separately. Pilot skips the allocation warning at level 0 when the only stop reason is player choice. Monitor outdoor temperature and homelessness separately. The first observation of a problem gives only a lower bound on its duration if the condition persisted. Gaps can hide a recovery.

For a verified Utopia opening with Tesla enabled and main city type `S3_City_SandboxTesla_Startup`, the outdoor exposure reminder flags a review at game week 25 at −30 °C or colder and week 30 at −20 °C. Treat these as provisional review points. Disease and cold housing can matter earlier. A matching city name alone cannot establish the rules in effect.

The death HUD is logged on change to `death-hud.jsonl`. Its label, visible number, view, selected city and game clock are separate from population deltas, notification text and counter animation targets. `firstPositiveDisplay` retains the first visible value of one or more across service restarts. The counter script's aggregate, including observations while the widget is hidden, is kept separately in `meterCount` and `firstPositiveSource`. Check `counterState`, the counting period and any `issues` before interpreting them. Never add repeated readings or infer zero from a missing or hidden widget. The selected city documents the viewpoint. It does not identify a victim's hometown.

`choicesPending:true` means no choice was detected on a blocking prompt. `closeOnlyVisible:true` means only Close controls were detected. Neither predicts whether more options will appear. Read `alerts` again and check the text, front panel, enabled state and current IDs. A warning may offer only Close throughout. If the intention is to dismiss it, select the enabled, uncovered `role:"close"` choice. With `UserPaused`, send `[{"op":"pause"},{"op":"choose","id":"<prompt ID>","choice":"<close ID>"}]`. With an automatic pause alone, send only `choose`. Read the next prompt and clock. Dismissing a warning does not resolve the underlying situation.

During closing, a change that disables all choices normally gets `act` severity unless the prompt is near expiry. A remaining blocking prompt still prevents ordinary orders. If several resources appear, `economy` keeps amounts and icon references with the UI entries that own them. An icon can be `unknown` and a display amount can be `null`. Check the visible icon or tooltip before assigning a resource. For offers in the council, verify the selected side, the checked terms and the actual commitment after acceptance.

## A short batch while paused

Read `time`, `alerts`, `ui` or `player_build_state` directly for inspection. During automatic pause alone, check `pauseReasons`, use `choose` for a decision or inspect the active tool before finishing or leaving it. Prefixing every plan with `pause` can block these reads and choices.

Use `pause` to stop a running clock or issue several orders at the same game tick. A new urgent signal can interrupt ordinary orders while still allowing this explicit pause. A blocking dialog can prevent it. An existing manual pause works too. Pilot makes no assumption about who pressed the button. This example starts in the city with a visible Frostland toggle.

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"frostland","enter":true},{"op":"frostland","enter":false},{"op":"play"}]'
```

The two view changes visit the Frostland and return. A tool can add its own pause while `UserPaused` stays active. Pilot checks the screen when pause reasons change. Each input must still match the observed reasons and the original paused tick when the game receives it. Close the tool before `play`, which requires only `UserPaused`, selects the previous speed on the HUD and verifies that time advances at that speed. It never clears a stop, a conversation or a repair.

Omit `play` to stay paused. The planned pause stays informational at that tick, but permission to issue paused orders ends with the plan. After an interruption inspect the clock, screen and last action. Start another batch with `pause` even from an open preview, or send `{"op":"play"}` on its own once ready. A timeout can follow a successful press. Never repeat an uncertain action without checking.

## Bridge timing

Large cities can stall briefly during menu changes and cell painting. If controls stall, stop input and inspect the service, current view and outstanding receipts. If the game crashes, use [recovery](SETUP.md).

A city `sample` reports `ticks` by section alongside `values` and `issues`. A change of clock, pause state, nation or selected city restarts the batch. After two changes Pilot stops yielding between sections. Cold searches yield between classes after about 12 ms and ordinary batches between readers after about 6 ms.

City UI walks, cell reads and community lists can also split within a section after about 17 ms of callback time. Individual engine calls can take longer. A UI walk restarts on a changed viewport, selection, pause reasons or detected changes to an open branch or covering panel. Values such as animations and cell previews can span ticks. Community rows are reused only for the same city and tick. A moving clock can force the community list into one pass.

Before a press, Pilot uses the last scan to locate the control and potential obstructions. It can spend several frames finding them if needed. It reads the target, its comparison scope, covering panels and changed branches again in the dispatch frame. Placement checks include the live quote or power confirmation. Stop, pause and expiry checks still precede input.

The game-thread loop handles due releases before the next request or slice, even while the background loop encodes a previous reply. A failed request gets its own error receipt. Temporary file errors retry publication of that receipt without repeating input.

To use updated scripts, follow [manual exit and removal](#manual-save-takeover-or-exit), then repeat [Prepare one run](#prepare-one-run) with a new empty run folder. Restarting only the Python service keeps the old Lua scripts.

For recovery within the same deployment, stop orders and check that no request, receipt or gesture is outstanding. Close the service and wait for it to exit. With the game still running, ask the rescue mod to restart the deployed Lua scripts.

```powershell
New-Item -ItemType File -Path (Join-Path $env:PILOT_HOME 'reload')
Get-Content -LiteralPath (Join-Path $env:PILOT_HOME 'bridge.log') -Tail 10
```

Wait for the marker to disappear and a **new** `Pilot ready` entry. Reconnect with the same run folder, inspect the screen and review the stop before resuming. This cannot replace the DLL, install edited source or reconcile a pending input.

Use the request ID in `bridge.log` to match timing records.

- `game` records each bridge callback, operation, elapsed `ms`, running maximum `maxMs`, sample retries and measured parts in milliseconds. Use the largest `ms` per request for its longest callback. `native` and `all` identify viewport discovery methods. `tree` measures traversal work in a callback. The UI result's `scanMs` sums work on the returned walk across callbacks. Nested parts overlap.
- `release` records the originating operation, cost and `lateMs` relative to its deadline. A stop may end a hold early. A zero-delay tap releases on the next game-thread pass.
- `reply` shows background processing and file output in `asyncMs`. `elapsedMs` runs from bridge pickup through publication. It excludes client polling and decoding. The comparison key for a read is calculated from captured rows in the background. Dispatch regenerates the key for its target on the game thread.

These times describe Pilot callbacks. Measure frame intervals separately during live play to assess visible stalls.

## Interruptions, records and shutdown

If a plan stops, inspect `step`, `done`, `changes`, `unresolved` and `pending` in its job result. With `preflight:true`, `step` is the zero-based index of the invalid step and no orders ran. Otherwise `pending` can start with an action that already took effect. A new urgent change, an unexpected pause or a failed postcondition can leave earlier actions in effect. An automatic pause alone cannot start a manual batch. Inspect the active prompt and respond to it directly. After rechecking the world, submit only the remaining intended actions. A failed step alone does not require `resume`. Check `interrupted` in `status` for an actual stop. After a service restart, `result ID` can also show `state:"unstarted"` or `state:"interrupted"`. An interrupted step can already have taken effect.

- `stop` interrupts the current plan without changing speed or closing the game. Pending holds request release on the next available game-thread pass. The threshold may have elapsed or the control may have retired. Check `bridge.log` and inspect the current panel, selection, cost, construction and clock before handing control back.
- Check `service.state` in `status --short` or a pending `result ID`. `active` means a heartbeat within 8 seconds. `delayed` means a stale heartbeat with the service lock held, `stopped` a released lock and `unknown` an inconclusive check. If `service` is absent, check the run folder and service process. An active service can still be waiting on the game.
- `inflight.status` can show `awaiting-receipt`, `not-dispatched` (confirmed unsent), `dispatched` (successful receipt) or `check` (inspect the outcome). See `lateReceipt` on `result ID` for a late response. This covers one request. A failed job stays stopped. Verify the screen and the effect before acting.
- If `pace.py` gives no fresh clock, check `cli.py status --short` and `cli.py result ID` first. Once the service is online, `current` and `inflight` are empty and outstanding actions are reconciled, use `py -3 -B cli.py run '[{"op":"read","name":"time"},{"op":"alerts"}]'`. If you still need to stop a running clock and orders are allowed with a clear HUD, send `{"op":"pause"}` alone and recheck the clock.
- `owner_pause` requests a conversation pause and stops orders. `repair` requires a reason and impact. For a repair report, see UTC epoch timestamps and game clocks on the `pause` and `resume` entries in `journal.jsonl`.
- Restarting the service leaves a stop in effect. After review and an explicit handoff, use `{"op":"resume","kind":"owner","resolution":"Control returned","play":false}` as a separate job to clear the stop **without operating the clock**. Use the kind from `status.handoff.kind` or `break.json` for `repair` or `initial`. An ordinary manual stop accepts `owner`. Inspect `blockers`, `ui` and the clock before further input.
- Omitting `play` on `resume` means `play:true`. This can restart a manually paused clock. In a menu the default can return `canStart` or `next`. With a panel still open it can return `panelPending` and `closePaths` instead. Inspect the current choice, exit an inspected close icon with `leave_panel` and its exact `path`, or discard a preview (`build_cancel`, `trail_discard`, `grid_undo`, `grid_exit`, or `mast_finish` with `confirm:false`). The observed pause reasons and tick must still match. Recheck and resume the clock separately once the panel is gone. Neither mode replays input.
- On restart, inspect `current.json`, interrupted job files, `inflight.json`, `journal.jsonl` and the game before issuing another plan. An old request is never replayed by the service. A matching late receipt goes into the journal. An outstanding dispatch with no receipt prevents a new request until reconciled. Keep run folders separate across games.

### Saving under AI control

**Create a new slot and export one copy.** Keep the service in `city` mode with the virtual pointer on. Return to the city HUD, resolve blocking prompts, finish previews and close menus. The only pause reason must be `UserPaused`. If running, send `{"op":"pause"}` alone and check the clock. Wait for outstanding jobs to finish. A `manual` pause works directly. For a stop or an `initial`, `owner` or `repair` record, [reconcile the handoff](#interruptions-records-and-shutdown) first and return control with `play:false`.

Set `$saveCopy` to a **new `.sav` path in an existing external folder**. Use a different filename each time. Keep it outside the game, saves, source tree, run and vault folders. Keep `$env:PILOT_HOME` or specify this run with `--home`.

```powershell
py -3 -B .\save.py "$saveCopy"
```

The tool uses the game's Escape binding and attempts a new save with the default name field unchanged (waiting briefly if the new-save modal renders with `choicesPending` before populating its choices). Unopened event icons can stay on screen. The Save button in the game menu determines whether you can proceed. Deal with any blocking dialog first. The tool recognizes Simplified Chinese and English new-save dialogs only. It copies and reads back the new file for you.

- `verified:true` confirms matching files, manual save type, week, ticks, city types and populations. Check `copy`, `saved` and `saved.issues`. `ok:true` also confirms a return to the manually paused city at the same tick. Continue after an intermediate save or [quit separately](#quit-in-the-background) at the end.
- On `ok:false` check `stage`, `error`, `newFiles` and `copy`. Use `py -3 -B cli.py result ID` if a `job` is available. Saving or copying can succeed before a later check fails. Inspect the current screen and files before acting. Continue only the outstanding steps.

### Save step by step or inspect progress

Keep the virtual pointer **on** for background play. Do not rely on an autosave having occurred. From a clear city screen, inspect `{"op":"bindings","action":"IA_PausePanel"}` and the clock. If the menu is already open, read it directly. If the binding is available, this example requests a manual pause and opens the game menu through the active mapping.

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"navigate","action":"IA_PausePanel","key":"Escape","expect":{"name":"WBP_PauseMenuPanel"}}]'
py -3 -B cli.py run '{"op":"ui","labels":true}'
```

Use the actual binding. Even on timeout or a missing release, check the panel and clock before further input. `WBP_PauseMenuPanel_C` and `UserPaused` can coexist. While `UserPaused` remains, start each input plan with `pause`. For a menu-only pause, omit that step. Do not send desktop keys.

Before selecting a new slot, note the existing `*.sav` files in the `saves` folder listed in `$env:PILOT_HOME\deployment.json` so you can identify the new one.

Inspect the enabled `SaveGameButton`. Click it once with its current path and guard, expecting `{"name":"NewSaveButton"}` if absent before. Recheck the page and use the verified new-slot control. Inspect any confirmation with `alerts` before `choose`. Avoid overwriting existing slots. The menu can also offer `ResumeButton`, `MainMenuButton` and `ExitGameButton`. Verify each label and any warning before acting. Pilot has no quicksave or filename entry command.

For `NewSaveButton`, use `"expect":{"class":"WBP_KBM_SaveGameInputModal_C"}`. The button can remain visible underneath. Check the new-save title, displayed name and Save or Cancel options before choosing.

**Live checks of the individual steps.** For the first takeover, Escape on a separate background desktop opened the menu and Pilot created the new save. In a second run with a new city, Pilot opened the menu in the background via `IA_PausePanel` without switching windows. Confirming a blank name created a new manual save. The 1.7.1 save retained the construction in progress and its costs. Both checks predate `save.py`.

Only new slots were tested. Never target an existing save. A blank name can appear as `NONE`. Wait for writing to finish, copy the new file outside the game and run folders, then verify the city, save type, week and ticks with `py -3 -B checkpoint.py "$saveCopy"`. When going back, distinguish duplicate `BackButton` controls by their current guards. If a required control is missing or typing is required, hand over to the player. If only an autosave is available, report its actual saved point and any later gap. A closed panel, a lost connection or a service shutdown cannot prove a save or game exit.

### Quit in the background

**Live check.** On the new city run, Pilot opened the pause menu via `IA_PausePanel`, chose Quit and confirmed while the game stayed in the background. Verify the save first. If you returned to the main menu, read `ui` after `city-detached` and look for `WBP_KBM_MainMenuScreen_C`. The game is still running there.

In the pause menu, inspect the enabled `ExitGameButton`. This example assumes `UserPaused`. Omit the first `pause` step for a menu-only pause. Substitute the current path and guard. Only send the first command if the confirmation dialog is absent.

```powershell
py -3 -B cli.py run '[{"op":"pause"},{"op":"click","where":{"path":"<exit button path>","guard":"<current guard>"},"expect":{"class":"WBP_ConfirmationDialog_C"}}]'
py -3 -B cli.py run '{"op":"alerts"}'
```

Verify the front prompt asks whether to quit the game (if the dialog just appeared with `choicesPending:true` and empty `choices`, read `alerts` once more after a brief pause). Use `choose` with the current prompt and affirmative choice IDs. Begin that plan with `pause` too if `UserPaused` is still present. The game may exit before the receipt arrives. **Do not resend.** Confirm process exit with `Get-Process -Name 'Frostpunk2*' -ErrorAction SilentlyContinue`. Return to the repository root and follow [Setup](SETUP.md) to close the service and restore the installation and saves.

### Manual save, takeover or exit

**Release the virtual pointer before closing the service.** The pointer runs inside the game and can keep intercepting cursor positions after the Python service stops. If the service was already closed, restart `py -3 -B cli.py serve` in the same run with the same game still open, then follow these steps.

1. Stop sending plans. Run the following commands and wait until `current` and `inflight` are empty and any active hold or gesture has been released. Check its receipt or the release record in `bridge.log`. Time may still be running.

```powershell
py -3 -B cli.py stop
py -3 -B cli.py status
```

2. While the service is still running, send the release as a separate request.

```powershell
py -3 -B cli.py run '{"op":"read","name":"vmouse","off":true}'
```

3. Require `ok:true` and `done[0].result.state` equal to `"off"` before the player takes over. For a pending result use `py -3 -B cli.py result ID`. Do not check with a plain `vmouse` read. It reactivates the pointer. Leave the stop in place and send no further game input.
4. The player can now save and verify completion or take over. Before changing levels or exiting, run `py -3 -B cli.py close` and wait for the service to exit. The player then exits the game. Follow [SETUP](SETUP.md) for removal and restoration. Keep reports and copies private.

## Review a saved session

For a pair of saves, `changes.deathEventLog` groups retained new death records in `byWeek`. Each row gives the number of records (`entries`) and people (`count`). When records exist, the outer `sumCounts` sums the people recorded across the interval. Missing records cannot establish zero deaths.

Run `py -3 -B handoff.py $env:PILOT_HOME` for an offline summary. Add `--save "$saveCopy"` to compare a local copy. Keep the final run folder until you have compared the last recorded changes with the chosen save. Run `py -3 -B checkpoint.py "$saveCopy"` offline for a PC 1.5.0, 1.5.1, 1.7.0 or 1.7.1 save. Give [the reader](checkpoint.py) two copies in play order to compare district and building counts, policies, research and other changes within a campaign. For the same campaign, compare saves from the same version or from 1.7.0 to 1.7.1 in that order. The upgrade returns `versionWarning`. Reverse or other cross-version comparisons are unsupported. The [review guide](REVIEW.md) explains the comparison limits, unresolved actions and how to distinguish the last observation from the state you can load.

## Checks before a long session

Confirm the deployment, window status after switching away, cursor position, HUD, language, mappings, prices, paused tick and response time. Keep the player’s other applications usable. Brief events may be missed between samples. Some abilities, late events, locales, cross-city shipments, disconnections and DLC-specific controls need separate live verification. An unavailable, ambiguous or covered control is a reason to inspect the visible screen. Avoid guessing a hidden choice or replacing a failed action with desktop input.

For a 2864 × 2160 game viewport at 100% UI scale, optionally save the single ASCII line `1 25 39 188 -123 1.58 1.34 12 17` as `layout.txt` in the run directory. On the next city-mode sample, [topfit.lua](Scripts/topfit.lua) arranges city resources in two rows at normal type size. The Frostland uses one row. Both views move the teams display inward to leave room for its tooltip. This changes display positions only. To restore the original layout while running, set the first number to 0 and wait for another sample before removing the file. Other viewport sizes use the original layout.
