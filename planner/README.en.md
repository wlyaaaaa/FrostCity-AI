# Offline planning · Can the city afford both starts?

[中文](README.md)

You or your local AI decide what to calculate. Planner can project stock changes alone. Given finish dates and durations, it also works back to the start of each job, combines simultaneous costs and tracks population and shelter. The tool only reads JSON. It needs no game, mod, save or network access.

## Use your own city

Use PowerShell at the repository root with Python 3.11+. Pass the path to your UTF-8 JSON file to `py -3 -B .\planner\plan.py`, or use `-` to read from standard input. This example projects just the stock of A after one week. The result is 8.

~~~powershell
'{"now":0,"until":1,"resources":{"A":{"stock":10,"change":-2,"periodDays":7}}}' | py -3 -B .\planner\plan.py -
~~~

Use readings from the same city and time. All dates use game weeks, including fractions. Enter the current week as `now` and the inclusive end as `until`. For relative times, set `now` to zero. To compare alternatives, run them separately from the same starting state. This can include leaving conditions unchanged.

| Field | What to supply |
| --- | --- |
| `resources` | Use consistent names. Each resource needs its current `stock`, net `change` per update and `periodDays` between updates (1 for daily, 7 for weekly). Optional `limit` caps inventory. Optional `nextWeek` gives the next update date. Defaults are no cap and one full period until the next update. |
| `housing` | Optional. Supply `population`, usable shelter `capacity` and assumed demand `per1000`. Required shelter is population × demand per thousand ÷ 1000, rounded up. A gap counts shelter units. It does not directly measure homelessness. |
| `jobs[]` | Provide `name`, target `finish`, `duration` and per-unit starting `cost`. Optional `count` is the number built in parallel (default 1). Per-unit `shelter` and `rateDelta` take effect on completion. Count multiplies both costs and effects. Use zero duration for an immediate expense. |
| `events[]` | Provide `name` and `week`. Optional `people`, `shelter` and `rateDelta` are signed increments. Adding −3 to a food rate of −2 per day gives −5 per day. Changing population alone leaves the food rate unchanged. |

Omit unused resources, job or event lists. For work already paid for, enter the expected effects as an event. If a completed facility still needs staff, power or a connection, date those effects to its actual opening. Count each effect once.

**Where to get the numbers**　Use the game UI or [Pilot](../pilot/README.md). Pick resource rows under `stock` in a raw city reading. The field names match, and `resourceId` can stay. In the summarized `resources` view, select only the listed fields and rename `limits` to `limit`. Divide `gameTimeTicks` by 1,680 for weeks. Check the update interval for each resource in this city.

Check actual needs against supply. At zero stock, zero change can still hide hunger. If a period or rate is missing, observe full updates and account for one-off spending before estimating. Use [Catalog](../catalog/README.md) for clues to shelter demand, prices and duration. Verify them against current needs and construction previews. Fulfilled demand alone may omit spare capacity.

## Interpret the output

`schedule` lists planned dates and batch costs. `timeline` includes the start and end of the projection, job starts, completions and events. At each date, stock updates through that instant settle first. All starts then draw one combined payment. Completions and events apply last. New rates apply at the next update. The game may order simultaneous changes differently. For a tight deadline, vary the timing and compare.

- `missedStart` means at least one job needed to start before `now`. Only the schedule is available.
- `insufficientStock` stops at the first unaffordable bill. The final `stock` is before payment, `short` is the gap, and completions and events at that instant are still pending.
- `costsCovered` covers listed start costs only. Normal `stock` readings follow payment. Check `housing.short` and `updates` separately.

`updates` summarizes the interval since the previous milestone, before this bill. `emptyAt` and `fullAt` record when stock reached a boundary. `firstUnmetAt` is the first unmet draw in that interval. `unmet` and `overflow` give total shortfall and discarded surplus in that interval. Unmet draws do not become debt. Planner does not simulate terrain, staffing, disease, heat, eligibility or random events. It never moves a deadline or picks which project to fund.

## Optional example · Compare two rates

The first run uses a [fictional example](example.json). The second changes weekly prefab production from a net gain of 20 to 15 in memory. For real calculations, supply your own projects, prices and durations.

~~~powershell
py -3 -B .\planner\plan.py .\planner\example.json

$scenario = Get-Content -Raw -Encoding utf8 .\planner\example.json | ConvertFrom-Json
$scenario.resources.prefabs.change = 15
$scenario | ConvertTo-Json -Depth 10 | py -3 -B .\planner\plan.py -
~~~

| Milestone | +20 prefabs per week | +15 prefabs per week |
| --- | --- | --- |
| Week 32, two housing projects and a clinic start together | 60 + 20 × 2 = 100 prefabs, exactly enough. Paying 80 heatstamps leaves 5 | Only 90 prefabs. Housing needs 80 and the clinic needs 20. The projection stops 10 short before payment |
| Week 35, housing opens and 2,000 people arrive | The 6,200 residents need 100 shelter units. Capacity is 98, leaving a gap of 2. Food stock is 30 | No projection beyond the unpaid bill |
| Week 36 | At −5 per day, food runs out on day six. Day seven goes short by 5 | Same as above |

For optional commentary and other worked examples, see the [mechanics guide in Chinese](../docs/mechanics/README.md).
