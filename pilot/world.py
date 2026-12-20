"""Player economy, read only.

Use read(name="world") for a single game-thread sample, read(name="cities")
for the city selector and basic ledgers, or budget(cost={"workforce": 150,
"heatstamps": 24}) for a proposed expense in the selected city. Pass city=id
or city=ref to inspect an accessible colony. Recheck costs and eligibility in
the actual preview. A balance after a proposed purchase is arithmetic only.

Quantities use native game units. Stock delta is per stockpile update.
Supply and demand are economy channels; they need not include satisfaction
of household needs. A drawdown can meet all needs. An empty stockpile can
have zero change during a shortage. Resources without stockpiles can sustain
production. Do not sum nation-wide counters across cities or infer deposit
exhaustion, trade capacity, multipliers or worker releases from these values.
Use read(name="resource_sheet") on an open resource tooltip for the game's
breakdown and units. Cross-city trade settings do not prove local delivery.

Use read(name="mortality") for the right-side HUD. Only state "number" and
displayedUnnaturalDeaths represent a rendered count. "stable" is an observed
label. Hidden, obscured and unavailable are distinct from a visible zero.
meterCount is an independent reading of the same global period aggregate.
targetUnnaturalDeaths can lead the animated display. Neither replaces it.
Compare readings within one game and counterStartTicks epoch. An overlay
check uses known panels and widget visibility, not pixel-level occlusion.

read(name="casualties") adds map trackers, notifications, special causes and
current absence counts. Reports can overlap, disappear between polls, or
omit the city or reason. Never add them to the counter. Overall deaths from
every cause remain unknown. Neither a population change nor absence proves
death. Homeless people and unfulfilled shelter units have different scales.

The main city and mortality HUD were observed on 1.7. Check colony
attribution, stock intervals, chart estimates and special quest layouts
against the active city and panel. Quest text is
limited to displayed entries and expanded objectives. A missing section,
duration, temperature, or death counter is unknown. Unattributed work outside
the city (including trails) needs its own map/tracker readback.
"""
from math import isfinite

from core import require
from state import _num, brief


def _housing(city, values):
    """Keep need units separate from district capacity and actual occupancy."""
    need = city.get("needs", {}).get("Shelter", {})
    population, homeless = city.get("population"), city.get("homeless")
    result = dict(shelterUnits=dict(supply=need.get("fulfilled"), demand=need.get("required"),
                                   balance=need.get("balance")),
                  population=population, homelessPeople=homeless)
    energy = values.get("energy", {})
    heat = energy.get("heat", {})
    if not city.get("selected"):
        return dict(result, capacityIssue="Select this city to read district capacity.")
    if (energy.get("city") != city["ref"] or energy.get("errors", {}).get("districts")
            or heat.get("levelsIncomplete")
            or "residential" not in heat or not values.get("districts")):
        return dict(result, capacityIssue="Incomplete district or residential readings.")
    districts = {d["ref"]: d for d in values["districts"] if d["city"] == city["ref"]}
    total, active = 0, {}
    for unit in heat["residential"]:
        district = districts.get(unit.get("districtRef"))
        if not district or "deactivationReasons" not in district:
            return dict(result, capacityIssue="Unknown district activity.")
        if district["underConstruction"] or district["deactivationReasons"] or district.get("broken"):
            continue
        capacity = unit.get("livingSpace")
        if not _num(capacity) or capacity < 0:
            return dict(result, capacityIssue=f"Missing capacity for {district['label']}.")
        total += capacity
        # The city center contributes capacity but is not a district shutdown candidate.
        if district["id"] != 0 and capacity > 0:
            active[district["label"]] = capacity
    result["activeCapacityPeople"] = total
    largest = max(active.values(), default=0)
    result["largestActiveDistricts"] = [label for label, n in active.items() if n == largest]
    if largest:
        remaining = total - largest
        result["ifOneStops"] = dict(capacityLostPeople=largest, sharePct=round(100 * largest / total, 2),
                                    remainingCapacityPeople=remaining)
        if _num(population) and homeless == max(0, population - total):
            result["ifOneStops"]["shortfallPeople"] = max(0, population - remaining)
        else:
            result["capacityIssue"] = "Cannot reconcile active capacity with current housing allocation."
    return result


def budget(p, city=None, cost=None):
    """Show current production, reserves, needs and the impact of a one-time cost."""
    sample = p.monitor.observe(["world", "districts", "energy"])
    values = sample["values"]
    world = require(values.get("world"), sample["issues"].get("world", "Missing city readings"))
    shell = world["cities"]
    if city is None:
        city = require(shell.get("selected"), "No selected city")
    matches = [r for r in shell["cities"] if city in (r.get("id"), r["ref"])]
    require(len(matches) == 1, "Use an accessible city id or ref")
    row = matches[0]
    require(row.get("player") and row.get("accessible"), "Not an accessible player city")
    data = next(c for c in brief({"world": world})["cities"] if c["ref"] == row["ref"])
    data.update(time=world["time"], view=shell.get("view"), issues=world.get("issues", []))
    data["housing"] = _housing(data, values)
    data["communities"] = row.get("communities")
    for health in world.get("casualties", {}).get("cities", []):
        if health["ref"] == row["ref"]:
            data["absences"] = health.get("absences")
            break
    data["stockKeys"] = {k: v["resourceId"] for k, v in row.get("stock", {}).items() if "resourceId" in v}
    if cost is None:
        return data
    require(isinstance(cost, dict) and cost, "Supply cost as {resource: quantity}")
    remaining = {}
    for key, n in cost.items():
        require(type(n) in (int, float) and isfinite(n) and n >= 0, f"Invalid cost for {key}")
        resource = data["stockKeys"].get(key, key)
        require(resource not in remaining, f"Duplicate cost for {resource}")
        if key == "workforce":
            amount = row.get("workforce", {}).get("available")
        elif key in row.get("stock", {}):
            amount = row["stock"][key].get("stock")
        else:
            amount = data.get("resources", {}).get(key, {}).get("stock")
        require(type(amount) in (int, float), f"No measured reserve for {key}")
        remaining[resource] = dict(before=amount, cost=n, after=amount-n)
    data["hypothetical"] = remaining
    return data


OPS = {"budget": budget}
