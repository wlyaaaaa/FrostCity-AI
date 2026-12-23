"""Compact, strictly factual read-only digests for live or offline Pilot inspection.

No strategy advice, no scoring, no automatic decisions. Summarizes observed city
readings, spatial cell/deposit layout, and live research/law/frostland catalogs
so any AI can inspect the board without dumping hundreds of kilobytes of raw JSON.
"""
from __future__ import annotations
import argparse
from collections import Counter, deque
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

from cli import inflight_status, service_status, submit
from core import dump, load, require
from pace import recent, summarize
from state import _map, _num, _rows, brief


def _short_id(value):
    s = str(value or "")
    s = s.removeprefix("DA_").removeprefix("S3_").removeprefix("DLC1_")
    return s


def _fmt_num(x, digits=1):
    if not _num(x):
        return "?"
    if abs(x - round(x)) < 1e-6:
        return f"{int(round(x)):,}"
    return f"{x:,.{digits}f}"


class FactsIndex:
    """Optional read-only lookup against the player's local catalog facts SQLite."""

    def __init__(self, path: Path | None):
        self._by_id: dict[str, dict] = {}
        if not path:
            return
        require(path.is_file(), f"Facts database not found: {path}")
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            for kind, ident, name, brief_text in con.execute(
                "SELECT kind, id, name, brief FROM cards"
            ):
                if not ident or "#" in ident:
                    continue
                row = {"kind": kind, "id": ident, "name": name, "brief": brief_text or ""}
                self._by_id.setdefault(ident, row)
                if ident.startswith("DA_"):
                    self._by_id.setdefault(ident[3:], row)
        finally:
            con.close()

    def label(self, ident: str) -> str:
        if not ident:
            return ""
        hit = self._by_id.get(ident) or self._by_id.get("DA_" + ident)
        if hit and hit.get("name") and hit["name"] != ident:
            return f"{hit['name']} ({ident})"
        return ident

    def tech_meta(self, ident: str) -> str:
        hit = self._by_id.get(ident) or self._by_id.get("DA_" + ident)
        if not hit:
            return ""
        m = re.search(r"research-layout\s+(\{[^|]+\})", hit.get("brief", ""))
        if not m:
            return ""
        try:
            meta = json.loads(m.group(1))
        except ValueError:
            return ""
        parts = []
        if meta.get("weeks") is not None:
            parts.append(f"{meta['weeks']}w")
        res = meta.get("resources") or {}
        if isinstance(res, dict) and res:
            parts.append(
                ", ".join(f"{k.removeprefix('DA_Core_').removeprefix('DA_')}:{v}" for k, v in res.items())
            )
        return " ".join(parts)


def _live_call(home: Path, plan: list[dict], wait: float = 30.0):
    res = submit(home, plan, wait)
    require(res.get("ok"), res.get("error") or f"Pilot job {res.get('job')} failed")
    return [step["result"] for step in res.get("done", [])]


def _load_snapshot(home: Path, live: bool):
    if live:
        _live_call(home, [{"op": "status"}], wait=25.0)
    snap = load(home / "snapshot.json")
    require(snap, f"No snapshot.json in {home}")
    return snap


def city_digest(home: Path, *, live: bool = False, since: int | None = None,
                facts: Path | None = None) -> dict:
    snap = _load_snapshot(home, live)
    fx = FactsIndex(facts)
    data = _map(snap.get("data"))
    state = brief(data)
    world = _map(data.get("world"))
    clock = _map(state.get("time"))
    ticks = clock.get("gameTimeTicks")
    week = round(ticks / 1680, 2) if _num(ticks) else clock.get("week")

    # Selected or first city
    cities = _rows(state.get("cities"))
    city = next((c for c in cities if c.get("selected")), cities[0] if cities else {})
    city_ref = city.get("ref")

    # Absences for selected city
    absences = {}
    for row in _rows(_map(world.get("casualties")).get("cities")):
        if row.get("ref") == city_ref:
            absences = {
                k: v.get("population")
                for k, v in _map(row.get("absences")).items()
                if _num(_map(v).get("population")) and v["population"] > 0
            }
            break

    # Resources summary
    resources = {}
    for name, r in _map(city.get("resources")).items():
        if not any(k in r for k in ("stock", "change", "supply", "demand", "unmetNow")):
            continue
        item = {}
        for k in ("stock", "limits", "change", "periodDays", "supply", "demand",
                  "unmetNow", "reserveDaysAtLastChange", "gapWeekRange"):
            if r.get(k) is not None:
                item[k] = r[k]
        if _num(r.get("reserveDaysAtLastChange")):
            item["estWeeksAtCurrentDraw"] = round(r["reserveDaysAtLastChange"] / 7, 1)
        resources[name] = item

    # Heat & Grid
    energy_raw = _map(data.get("energy"))
    gen = _map(energy_raw.get("generator"))
    heat = _map(energy_raw.get("heat"))
    grid = _map(energy_raw.get("grid"))
    cold_residential = [
        {
            "id": r.get("id"),
            "kind": r.get("kind"),
            "levelIndex": r.get("levelIndex"),
            "level": r.get("level"),
            "alloc": f"{r.get('allocation')}/{r.get('maxLevel')}",
            "needed": r.get("needed"),
            "livingSpace": r.get("livingSpace"),
            "residents": r.get("residents"),
        }
        for r in _rows(heat.get("residential"))
        if _num(r.get("levelIndex")) and 0 < r["levelIndex"] < 5
    ]
    cold_workplaces = [
        {
            "id": r.get("id"),
            "kind": r.get("kind"),
            "levelIndex": r.get("levelIndex"),
            "level": r.get("level"),
            "alloc": f"{r.get('allocation')}/{r.get('maxLevel')}",
            "needed": r.get("needed"),
            "workforce": r.get("workforce"),
        }
        for r in _rows(heat.get("allocations"))
        if not r.get("housing") and _num(r.get("levelIndex")) and 0 < r["levelIndex"] < 5
    ]
    _power_kinds = ("PowerPlant", "Mast", "Battery", "Wind", "Dome", "Generator")
    grid_nodes = [
        {
            "district": n.get("district"),
            "kind": n.get("kind"),
            "network": n.get("network"),
            "chargeBalance": round(n["chargeBalance"], 1) if _num(n.get("chargeBalance")) else n.get("chargeBalance"),
            "load": round(n["load"], 1) if _num(n.get("load")) else n.get("load"),
            "capacity": round(n["capacity"], 1) if _num(n.get("capacity")) else n.get("capacity"),
            "overcharged": n.get("overcharged"),
        }
        for n in _rows(grid.get("nodes"))
        if n.get("capacity") is not None
        or n.get("overcharged")
        or (_num(n.get("chargeBalance")) and abs(n["chargeBalance"]) > 1e-6)
        or any(tok in str(n.get("kind") or "") for tok in _power_kinds)
    ]
    forecast = [
        {
            "kind": f.get("kind"),
            "week": f.get("week"),
            "weeksLeft": f.get("weeksLeft"),
            "changeC": f.get("changeC"),
        }
        for f in _rows(_map(world.get("weather")).get("forecast"))[:4]
    ]

    # Problems
    problems = {}
    cur_stats, tgt_stats = _map(city.get("current")), _map(city.get("target"))
    for stat in ("Cold", "Hunger", "Crime", "Squalor", "Sickliness", "Tension"):
        if _num(cur_stats.get(stat)) or _num(tgt_stats.get(stat)):
            problems[stat] = {
                "current": round(cur_stats[stat], 1) if _num(cur_stats.get(stat)) else None,
                "target": tgt_stats.get(stat),
            }

    # Politics
    pol = _map(data.get("politics"))
    research = _map(pol.get("research"))
    council = _map(pol.get("council"))
    communities = []
    for c in _rows(pol.get("communities")):
        ready = [a["id"] for a in _rows(c.get("actions")) if a.get("possible")]
        row = {
            "community": c.get("community"),
            "label": fx.label(c.get("community", "")),
            "size": c.get("size"),
            "sharePct": round(c["share"] * 100, 1) if _num(c.get("share")) else None,
            "seats": c.get("seats"),
            "standing": round(c["standing"], 3) if _num(c.get("standing")) else None,
            "fervor": c.get("fervor"),
            "readyActions": ready,
        }
        if ut := _map(c.get("utopia")):
            row["utopia"] = {
                k: ut[k] for k in ("availablePoints", "pointsEarned", "pointsUsed", "progressPercent") if k in ut
            }
        communities.append(row)

    promises = [
        {
            "community": p.get("community"),
            "class": p.get("class"),
            "weeksLeft": round(p["weeksLeft"], 1) if _num(p.get("weeksLeft")) else None,
            "objectives": [o.get("name") for o in _rows(p.get("objectives")) if o.get("name")],
        }
        for p in _rows(pol.get("promises"))
    ]

    # Districts & Construction (joined with per-district heat allocation and active product/ability toggles)
    heat_by_id = {r.get("id"): r for r in _rows(heat.get("allocations")) if r.get("id") is not None}
    ab_active = _map(_map(data.get("abilities")).get("active"))
    active_by_id: dict[int, list[str]] = {}
    for label, names in ab_active.items():
        if "#" in str(label):
            try:
                did = int(str(label).rsplit("#", 1)[1])
                active_by_id[did] = [_short_id(x).removeprefix("Toggle_").removeprefix("Industrial") for x in _rows(names)]
            except ValueError:
                pass
    districts = []
    type_counts: Counter[str] = Counter()
    for d in _rows(data.get("districts")):
        if city_ref and d.get("city") and d["city"] != city_ref:
            continue
        did = d.get("id")
        dtype = d.get("type") or "unknown"
        type_counts[dtype] += 1
        reasons = [r.removeprefix("DeactivationReason_") for r in _rows(d.get("deactivationReasons"))]
        flags = []
        if d.get("underConstruction"):
            flags.append("building")
        if d.get("broken"):
            flags.append("BROKEN")
        if d.get("doomsayers"):
            flags.append("doomsayers")
        if d.get("contaminated"):
            flags.append("contaminated")
        if _num(d.get("wearProgress")) and d["wearProgress"] >= 0.2:
            flags.append(f"wear:{d['wearProgress']:.0%}")
        if reasons:
            flags.append("stop:" + ",".join(reasons))
        hr = heat_by_id.get(did) or {}
        heat_tag = (
            f"L{hr['levelIndex']}({hr.get('allocation')}/{hr.get('maxLevel')})"
            if _num(hr.get("levelIndex"))
            else None
        )
        districts.append({
            "id": did,
            "type": dtype,
            "effPct": round(d["efficiencyPct"] * 100) if _num(d.get("efficiencyPct")) else None,
            "workforce": d.get("workforce"),
            "buildings": [_short_id(b) for b in (d.get("buildings") or [])],
            "limit": d.get("limit"),
            "heat": heat_tag,
            "active": active_by_id.get(did) or [],
            "flags": flags,
        })

    construction = [
        {
            "target": j.get("target"),
            "weeksLeft": round(j["weeksLeft"], 2) if _num(j.get("weeksLeft")) else None,
            "state": j.get("state"),
            "paused": j.get("paused"),
        }
        for j in _rows(world.get("construction"))
        if not city_ref or not j.get("city") or j["city"] == city_ref
    ]

    # Frostland summary
    wilds = _map(data.get("wilds"))
    expeditions = [
        {"name": t.get("name"), "progress": t.get("progress"), "difficulty": t.get("difficulty")}
        for t in _rows(wilds.get("territories"))
        if t.get("inProgress")
    ]
    outposts = [
        {
            "name": s.get("name") or s.get("type"),
            "resource": s.get("mainResource"),
            "connected": s.get("connected"),
            "weeksLeft": round(s["extractionWeeksLeft"], 1) if _num(s.get("extractionWeeksLeft")) else None,
            "reasons": [r.removeprefix("DeactivationReason_") for r in _rows(s.get("deactivationReasons"))],
        }
        for s in _rows(wilds.get("sites"))
        if s.get("built")
    ]

    # Alerts & incremental changes / deathReports / notices
    alerts = [
        {
            "id": a.get("id"),
            "summary": a.get("summary"),
            "blocking": a.get("blocking"),
            "front": a.get("front"),
            "choicesPending": a.get("choicesPending"),
            "closeOnlyVisible": a.get("closeOnlyVisible"),
            "text": a.get("text", [])[:4],
            "choices": [
                {k: c[k] for k in ("id", "label", "enabled", "coveredBy", "hold") if k in c}
                for c in _rows(a.get("choices"))
            ],
        }
        for a in _rows(data.get("alerts"))
    ]

    seq = snap.get("seq", 0)
    changes_out = {"changes": [], "alerts": alerts}
    if since is not None and seq > since:
        summarize(changes_out, recent(home, since, seq))

    meter = _map(snap.get("meter"))
    death_hud = {
        k: meter[k]
        for k in ("counterState", "displayedUnnaturalDeaths", "meterCount", "week")
        if k in meter
    }

    quests = [
        {
            "name": q.get("name"),
            "weeksLeft": round(q["weeksLeft"], 1) if _num(q.get("weeksLeft")) else None,
            "timerText": q.get("timerText"),
            "objectives": [
                f"{o.get('name')} ({o.get('progress')}/{o.get('max', o.get('target'))})"
                if o.get("max", o.get("target")) is not None
                else o.get("name")
                for o in _rows(q.get("objectives"))
                if o.get("name")
            ],
        }
        for q in _rows(world.get("quests"))
    ]

    stamps = _map(snap.get("observed"))
    now = time.time()
    max_age = round(max((now - v for v in stamps.values()), default=0), 1) if stamps else None

    return {
        "seq": seq,
        "clock": {
            "week": week,
            "ticks": ticks,
            "paused": clock.get("paused"),
            "reasons": clock.get("pauseReasons"),
            "speed": clock.get("speed"),
        },
        "service": service_status(home),
        "interrupted": (home / "stop").exists(),
        "currentJob": load(home / "current.json"),
        "inflight": inflight_status(home),
        "maxObservationAgeSec": max_age,
        "errors": snap.get("errors") or {},
        "city": {
            "name": city.get("name"),
            "temperatureC": city.get("temperatureC"),
            "population": city.get("population"),
            "homeless": city.get("homeless"),
            "shelter": _map(city.get("needs")).get("Shelter"),
            "goods": _map(city.get("needs")).get("Possession"),
            "foodNeed": _map(city.get("needs")).get("Nourishment"),
            "maintenance": _map(city.get("needs")).get("Maintenance"),
            "workforce": city.get("workforce"),
            "absences": absences,
            "growth": city.get("growth"),
        },
        "resources": resources,
        "heat": {
            "allocated": heat.get("totalPowerAllocated"),
            "needed": heat.get("totalPowerNeeded"),
            "potential": gen.get("potentialPower"),
            "limit": gen.get("powerLimit"),
            "overdrive": gen.get("overdriveActive"),
            "wearPct": round(gen["wear"], 1) if _num(gen.get("wear")) else None,
            "autoAllocate": heat.get("autoAllocate"),
            "chargeHudBalance": heat.get("chargeHudBalance"),
            "coldResidential": cold_residential,
            "coldWorkplaces": cold_workplaces,
        },
        "gridNodes": grid_nodes,
        "forecast": forecast,
        "problems": problems,
        "quests": quests,
        "plague": _map(world.get("casualties")).get("plague"),
        "politics": {
            "trust": round(pol["trust"], 3) if _num(pol.get("trust")) else None,
            "research": {
                k: research[k]
                for k in ("active", "anyInProgress", "topic", "outcome", "weeksLeft", "speed")
                if k in research
            },
            "council": {
                k: council[k]
                for k in ("active", "phaseName", "agenda", "forced", "hasVoted",
                          "minTicksToNextSession", "ticksToForcedVote", "session")
                if k in council
            },
            "promises": promises,
            "communities": communities,
        },
        "construction": construction,
        "districtCounts": dict(type_counts),
        "districts": districts,
        "wilds": {
            "teams": wilds.get("teams"),
            "constructingTrails": wilds.get("constructing"),
            "expeditions": expeditions,
            "outposts": outposts,
        },
        "deathHud": death_hud,
        "alerts": alerts,
        "deathReports": changes_out.get("deathReports", []),
        "notices": changes_out.get("notices", []),
        "recentChanges": changes_out.get("changes", [])[-12:],
    }


def format_city(d: dict) -> str:
    lines = []
    clk = d["clock"]
    srv = d.get("service") or {}
    lines.append(
        f"== {d['city'].get('name') or 'City'} | W{clk.get('week')} (tick {clk.get('ticks')}) | "
        f"{'PAUSED ' + str(clk.get('reasons')) if clk.get('paused') else 'RUNNING'} | "
        f"speed={clk.get('speed')} | seq={d['seq']} | svc={srv.get('state', 'none')} =="
    )
    if d.get("interrupted") or d.get("currentJob") or d.get("inflight") or d.get("errors"):
        lines.append(
            f"! STATUS: interrupted={d.get('interrupted')} current={d.get('currentJob')} "
            f"inflight={bool(d.get('inflight'))} errors={d.get('errors')}"
        )

    c = d["city"]
    wf = _map(c.get("workforce"))
    sh = _map(c.get("shelter"))
    gd = _map(c.get("goods"))
    fd = _map(c.get("foodNeed"))
    mt = _map(c.get("maintenance"))
    gr = _map(c.get("growth"))
    lines.append(
        f"POP {_fmt_num(c.get('population'), 0)} | homeless={_fmt_num(c.get('homeless'), 0)} | "
        f"shelter={sh.get('fulfilled')}/{sh.get('required')} (bal {sh.get('balance')}) | "
        f"freeW={wf.get('available')}/{wf.get('total')} | temp={c.get('temperatureC')}C | "
        f"growth=L{gr.get('level')} ({round(gr['progress']*100,1) if _num(gr.get('progress')) else '?'}%)"
    )
    if c.get("absences"):
        lines.append("  absences: " + ", ".join(f"{_short_id(k)}={v}" for k, v in c["absences"].items()))
    lines.append(
        f"NEEDS: food={fd.get('fulfilled')}/{fd.get('required')} ({fd.get('coveragePct')}%) | "
        f"goods={gd.get('fulfilled')}/{gd.get('required')} ({gd.get('coveragePct')}%) | "
        f"maint={mt.get('fulfilled')}/{mt.get('required')} ({mt.get('coveragePct')}%)"
    )

    # Key resources compact
    res_order = (
        "Core_Heatnotes", "Core_PrefabsResource", "Core_FoodResource",
        "Core_MaterialsResource", "CoalResource", "OilResource",
        "S3_CopperResource", "CoresResource", "MilitiaResource", "Core_GoodsResource",
    )
    res_parts = []
    for k in res_order:
        r = d["resources"].get(k)
        if not r:
            continue
        short = k.removeprefix("Core_").removeprefix("S3_").removesuffix("Resource")
        stock = _fmt_num(r.get("stock"), 0) if "stock" in r else "-"
        chg = r.get("change")
        per = "d" if r.get("periodDays") == 1 else "w" if r.get("periodDays") == 7 else ""
        chg_s = f"{chg:+g}/{per}" if _num(chg) else ""
        extra = ""
        if r.get("unmetNow"):
            extra = f" UNMET:{r['unmetNow']:g}"
        elif r.get("estWeeksAtCurrentDraw") is not None:
            extra = f" ~{r['estWeeksAtCurrentDraw']}w"
        elif "stock" not in r and _num(r.get("supply")):
            stock = f"sup:{r['supply']:g}"
        res_parts.append(f"{short}={stock}{(' ' + chg_s) if chg_s else ''}{extra}")
    if res_parts:
        lines.append("STOCK: " + " | ".join(res_parts))

    h = d["heat"]
    fc = ", ".join(f"W{f['week']}({f['changeC']:+g}C)" if _num(f.get("changeC")) else f"{f.get('kind')}@W{f.get('week')}" for f in d["forecast"])
    lines.append(
        f"HEAT: alloc={h.get('allocated')}/need={h.get('needed')} pot={h.get('potential')}/lim={h.get('limit')} | "
        f"overdrive={'ON' if h.get('overdrive') else 'off'} wear={h.get('wearPct')}% | "
        f"chargeHUD={h.get('chargeHudBalance')} | forecast=[{fc}]"
    )
    if h["coldResidential"]:
        cold_s = ", ".join(
            f"#{r['id']}({r['level'].replace('HeatLevel_', '')} alloc={r['alloc']} need={r['needed']} cap={r['livingSpace']})"
            for r in h["coldResidential"]
        )
        lines.append("  COLD_RES: " + cold_s)
    if h.get("coldWorkplaces"):
        cw_s = ", ".join(
            f"#{r['id']}({_short_id(r['kind'])} {r['level'].replace('HeatLevel_', '')} alloc={r['alloc']} need={r['needed']})"
            for r in h["coldWorkplaces"]
        )
        lines.append("  COLD_WORK: " + cw_s)
    if d["gridNodes"]:
        gn = ", ".join(
            f"#{n['district']}({_short_id(n['kind'])} net={n.get('network')} bal={n.get('chargeBalance')} load={n.get('load')}/{n.get('capacity')}{' OVER' if n.get('overcharged') else ''})"
            for n in d["gridNodes"]
        )
        lines.append("  GRID: " + gn)

    probs = " | ".join(f"{k}={v['current']}->{v['target']}" for k, v in d["problems"].items())
    lines.append(f"PROBLEMS: {probs} | deathHUD={d['deathHud']}")

    pol = d["politics"]
    res = pol["research"]
    res_s = (
        f"{res.get('topic')}/{res.get('outcome')} ({round(res['weeksLeft'],1)}w @ spd {round(res.get('speed',0),2)})"
        if res.get("anyInProgress")
        else f"IDLE (spd {round(res.get('speed', 0), 2)}; idle alone does not confirm completion)"
    )
    cn = pol["council"]
    next_s = round(cn["minTicksToNextSession"] / 1680, 1) if _num(cn.get("minTicksToNextSession")) else None
    forced_s = (
        f" FORCED({round(cn['ticksToForcedVote'] / 1680, 1)}w)"
        if cn.get("forced") and _num(cn.get("ticksToForcedVote"))
        else (" FORCED" if cn.get("forced") else "")
    )
    cn_s = f"{cn.get('phaseName') or ('active' if cn.get('active') else 'inactive')}{forced_s} agenda={cn.get('agenda')} voted={cn.get('hasVoted')} next={next_s}w"
    lines.append(f"POLITICS: trust={pol.get('trust')} | research={res_s} | council={cn_s}")
    for cm in pol["communities"]:
        ut = cm.get("utopia")
        ut_s = f" utPts={ut.get('availablePoints')}/{ut.get('pointsEarned')}" if ut else ""
        act_s = f" ready={cm['readyActions']}" if cm["readyActions"] else ""
        lines.append(
            f"  group {cm['label']}: n={cm['size']} ({cm['sharePct']}%) seats={cm.get('seats')} "
            f"stand={cm.get('standing')} ferv={cm.get('fervor')}{ut_s}{act_s}"
        )
    if pol["promises"]:
        lines.append("  PROMISES: " + "; ".join(f"{p['community']}:{p['objectives']} ({p['weeksLeft']}w)" for p in pol["promises"]))
    if d["quests"]:
        lines.append("QUESTS: " + "; ".join(f"{q['name']}({q['weeksLeft']}w) {q['objectives']}" for q in d["quests"]))
    if d.get("plague"):
        lines.append("PLAGUE: " + json.dumps(d["plague"], ensure_ascii=False))

    if d["construction"]:
        lines.append("BUILD_QUEUE: " + ", ".join(f"{j['target']}({j['weeksLeft']}w{' PAUSED' if j.get('paused') else ''})" for j in d["construction"]))
    lines.append(f"DISTRICTS ({len(d['districts'])}): {d['districtCounts']}")
    for x in sorted(d["districts"], key=lambda r: (r["id"] is None, r["id"])):
        parts = [f"#{x['id']} {_short_id(x['type'])}"]
        if x.get("effPct") is not None:
            parts.append(f"eff={x['effPct']}%")
        if x.get("limit") is not None or x.get("buildings"):
            parts.append(f"bld={x['buildings']}/{x.get('limit')}")
        if x.get("heat"):
            parts.append(f"heat={x['heat']}")
        if x.get("active"):
            parts.append(f"on={x['active']}")
        if x.get("flags"):
            parts.append(" ".join(x["flags"]))
        lines.append("  " + " ".join(parts))

    w = d["wilds"]
    lines.append(
        f"WILDS: teams={_map(w.get('teams')).get('free')}/{_map(w.get('teams')).get('total')} "
        f"trailsBuilding={w.get('constructingTrails')} exp={len(w['expeditions'])} outposts={len(w['outposts'])}"
    )
    if w["expeditions"]:
        lines.append(
            "  EXPEDITIONS: "
            + "; ".join(
                f"{e['name']}({str(e.get('difficulty') or '').removeprefix('TerritoryDifficulty_')} prog={round(e['progress']*100,1) if _num(e.get('progress')) else e.get('progress')}%)"
                for e in w["expeditions"]
            )
        )
    if w["outposts"]:
        lines.append(
            "  OUTPOSTS: "
            + "; ".join(
                f"{o['name']}({o['resource']} conn={o['connected']} left={o['weeksLeft']}w{' ' + ','.join(o['reasons']) if o['reasons'] else ''})"
                for o in w["outposts"]
            )
        )

    if d["deathReports"]:
        lines.append("DEATH_REPORTS:")
        for dr in d["deathReports"]:
            lines.append(f"  [seq {dr['seq']} W{dr.get('week')}] count={dr.get('count')} dist={dr.get('districtId')} cause={dr.get('cause') or 'unknown'} text={dr.get('text')}")
    if d["notices"]:
        lines.append("NEW_NOTICES:")
        seen_notice = set()
        for nt in d["notices"]:
            body = re.sub(r"\s+", " ", " | ".join(nt.get("text", []))).strip()[:200]
            key = (nt.get("id"), body[:80])
            if key in seen_notice:
                continue
            seen_notice.add(key)
            lines.append(f"  [seq {nt['seq']} W{nt.get('week')}] {body}")
    if d["alerts"]:
        lines.append("ACTIVE_ALERTS:")
        for a in d["alerts"]:
            ch = ", ".join(
                f"{c['label']}({c['id']}{' DISABLED' if not c.get('enabled') else ''}{' HOLD' if c.get('hold') else ''})"
                for c in a["choices"]
            )
            lines.append(
                f"  [{a['id']}] front={a.get('front')} block={a.get('blocking')} "
                f"pending={a.get('choicesPending')} | {a.get('summary')} | choices=[{ch}]"
            )
    return "\n".join(lines)


def _connected_components(cell_ids: set[int], graph: dict[int, list[int]]) -> list[list[int]]:
    seen = set()
    comps = []
    for cid in sorted(cell_ids):
        if cid in seen:
            continue
        comp = []
        q = deque([cid])
        seen.add(cid)
        while q:
            cur = q.popleft()
            comp.append(cur)
            for nb in graph.get(cur, ()):
                if nb in cell_ids and nb not in seen:
                    seen.add(nb)
                    q.append(nb)
        comps.append(sorted(comp))
    return comps


def _frozen_distances(by_id: dict[int, dict], graph: dict[int, list[int]]) -> tuple[dict[int, int], dict[int, int | None]]:
    """Multi-source BFS distance and parent map in frozen-tile hops from the unfrozen frontier."""
    dist: dict[int, int] = {}
    parent: dict[int, int | None] = {}
    q = deque()
    for cid, c in by_id.items():
        if not c.get("frozen") and not c.get("blocked"):
            dist[cid] = 0
            parent[cid] = None
            q.append(cid)
    while q:
        cur = q.popleft()
        nxt_d = dist[cur] + 1
        for nb in graph.get(cur, ()):
            if nb in dist or nb not in by_id or by_id[nb].get("blocked"):
                continue
            dist[nb] = nxt_d
            parent[nb] = cur
            q.append(nb)
    return dist, parent


def map_digest(home: Path, *, cells_file: Path | None = None, deposit: str | None = None,
               cluster: int | None = None, frozen: bool | None = None,
               around: int | None = None, no_deposit: bool = False,
               path_to: int | None = None, limit: int = 8) -> dict:
    if cells_file:
        payload = json.loads(cells_file.read_text("utf8"))
        cells = payload["cells"]
        districts = payload.get("districts", [])
    else:
        grid, districts = _live_call(home, [{"op": "read", "name": "cells"}, {"op": "read", "name": "districts"}], wait=30.0)
        cells = grid["cells"]

    by_id = {c["i"]: c for c in cells}
    graph = {c["i"]: c.get("nb", []) for c in cells}
    dist_by_ref = {d["ref"]: d for d in districts}
    dist_cells: dict[int, list[int]] = {}
    for c in cells:
        if ref := c.get("district"):
            d = dist_by_ref.get(ref)
            if d:
                dist_cells.setdefault(d["id"], []).append(c["i"])

    district_rows = []
    for d in sorted(districts, key=lambda x: x["id"]):
        own = sorted(dist_cells.get(d["id"], []))
        adj = sorted({
            dist_by_ref[by_id[nb]["district"]]["id"]
            for i in own
            for nb in graph.get(i, ())
            if nb in by_id and by_id[nb].get("district") in dist_by_ref and dist_by_ref[by_id[nb]["district"]]["id"] != d["id"]
        })
        district_rows.append({
            "id": d["id"],
            "type": d.get("type"),
            "cells": own,
            "buildings": d.get("buildings") or [],
            "limit": d.get("limit"),
            "adjacent": adj,
        })

    # Group deposits by type and connected tile cluster
    by_dep: dict[str, set[int]] = {}
    for c in cells:
        for dep in _rows(c.get("deposits")):
            dtype = dep.get("type") or "unknown"
            if deposit and deposit.casefold() not in dtype.casefold():
                continue
            by_dep.setdefault(dtype, set()).add(c["i"])

    frozen_dist, frozen_parent = _frozen_distances(by_id, graph)
    frozen_path = None
    if path_to is not None:
        require(path_to in by_id, f"Unknown cell ID: {path_to}")
        if path_to in frozen_dist:
            chain = []
            cur = path_to
            while cur is not None and frozen_dist.get(cur, 0) > 0:
                chain.append(cur)
                cur = frozen_parent.get(cur)
            chain.reverse()
            frozen_path = {"target": path_to, "anchor": cur, "frozenCells": chain,
                           "batches8": [chain[k:k + 8] for k in range(0, len(chain), 8)]}
        else:
            frozen_path = {"target": path_to, "reachable": False, "frozenCells": []}
    deposit_clusters = []
    for dtype, ids in sorted(by_dep.items()):
        for comp in _connected_components(ids, graph):
            amt = sum(
                dep.get("amount", 0)
                for i in comp
                for dep in _rows(by_id[i].get("deposits"))
                if dep.get("type") == dtype and _num(dep.get("amount"))
            )
            unfrozen_ids = [i for i in comp if not by_id[i].get("frozen")]
            claimed = sorted({
                dist_by_ref[by_id[i]["district"]]["id"]
                for i in comp
                if by_id[i].get("district") in dist_by_ref
            })
            dists = [frozen_dist[i] for i in comp if i in frozen_dist]
            min_fdist = min(dists) if dists else None
            deposit_clusters.append({
                "type": dtype,
                "amount": amt,
                "count": len(comp),
                "unfrozen": len(unfrozen_ids),
                "frozen": len(comp) - len(unfrozen_ids),
                "frozenDist": min_fdist,
                "claimedBy": claimed,
                "cells": comp,
            })

    # Optional candidate clusters of unoccupied, non-blocked, non-outside cells
    clusters = []
    if cluster is not None:
        require(cluster >= 1, "cluster size must be >= 1")
        seed_set = None
        if around is not None:
            around_cells = set(dist_cells.get(around, [around] if around in by_id else []))
            seed_set = {nb for i in around_cells for nb in graph.get(i, ())} - around_cells

        def eligible(c):
            if c.get("district") or c.get("construction") or c.get("blocked") or c.get("outside"):
                return False
            if no_deposit and _rows(c.get("deposits")):
                return False
            if frozen is True and not c.get("frozen"):
                return False
            if frozen is False and c.get("frozen"):
                return False
            return True

        pool = {c["i"] for c in cells if eligible(c)}
        dep_cells = set().union(*by_dep.values()) if (deposit and by_dep) else set()
        # Pick starts ordered by proximity to deposit or seed_set
        starts = sorted(
            pool,
            key=lambda i: (
                0 if (seed_set and i in seed_set) else 1,
                0 if (dep_cells and i in dep_cells) else 1,
                0 if not by_id[i].get("frozen") else 1,
                i,
            ),
        )
        used_starts = set()
        for s in starts:
            if len(clusters) >= limit:
                break
            if s in used_starts:
                continue
            if seed_set is not None and s not in seed_set:
                continue
            if deposit and dep_cells and s not in dep_cells:
                continue
            picked = [s]
            seen = {s}
            q = deque([s])
            while q and len(picked) < cluster:
                cur = q.popleft()
                nbs = sorted(
                    (nb for nb in graph.get(cur, ()) if nb in pool and nb not in seen),
                    key=lambda nb: (
                        0 if (dep_cells and nb in dep_cells) else 1,
                        0 if not by_id[nb].get("frozen") else 1,
                        nb,
                    ),
                )
                for nb in nbs:
                    seen.add(nb)
                    picked.append(nb)
                    q.append(nb)
                    if len(picked) == cluster:
                        break
            if len(picked) == cluster:
                picked_sorted = sorted(picked)
                used_starts.update(picked_sorted)
                clusters.append({
                    "cells": picked_sorted,
                    "frozenCount": sum(1 for i in picked_sorted if by_id[i].get("frozen")),
                    "depositCells": [i for i in picked_sorted if i in dep_cells] if dep_cells else [],
                })

    unfrozen_empty = sum(
        1 for c in cells
        if not c.get("frozen") and not c.get("district") and not c.get("construction")
        and not c.get("blocked") and not c.get("outside")
    )
    return {
        "totalCells": len(cells),
        "unfrozenEmpty": unfrozen_empty,
        "districts": district_rows,
        "deposits": deposit_clusters,
        "clusters": clusters,
        **({"frozenPath": frozen_path} if frozen_path is not None else {}),
    }


def format_map(m: dict) -> str:
    lines = [f"== MAP | totalCells={m['totalCells']} | unfrozenEmpty={m['unfrozenEmpty']} | districts={len(m['districts'])} =="]
    lines.append("DISTRICTS:")
    for d in m["districts"]:
        b = f" bld={d['buildings']}/{d['limit']}" if d.get("limit") is not None or d["buildings"] else ""
        lines.append(f"  #{d['id']} {_short_id(d['type'])} ({len(d['cells'])}c) adj={d['adjacent']}{b} cells={d['cells'][:8]}{'...' if len(d['cells'])>8 else ''}")
    lines.append("DEPOSITS:")
    for dep in m["deposits"]:
        cl = f" claimed={dep['claimedBy']}" if dep["claimedBy"] else ""
        fd = f" dist={dep['frozenDist']}c" if dep.get("frozenDist") else ""
        lines.append(f"  {_short_id(dep['type'])}: amt={_fmt_num(dep['amount'], 0)} ({dep['unfrozen']} free / {dep['frozen']} frozen){fd}{cl} cells={dep['cells'][:10]}{'...' if len(dep['cells'])>10 else ''}")
    if m["clusters"]:
        lines.append("CANDIDATE_CLUSTERS:")
        for cl in m["clusters"]:
            lines.append(f"  cells={cl['cells']} frozen={cl['frozenCount']} depCells={cl['depositCells']}")
    if fp := m.get("frozenPath"):
        lines.append(
            f"FROZEN_PATH to {fp['target']} (from unfrozen {fp.get('anchor')}): "
            f"{len(fp['frozenCells'])} cells -> batches(<=8)={fp.get('batches8', [])}"
        )
    return "\n".join(lines)


def _short_community(ident: str) -> str:
    s = str(ident or "")
    s = s.removeprefix("DA_").removeprefix("Sandbox_").removeprefix("Faction_")
    return s.removesuffix("_CommunityType")


def _matches_filter(text_blob: str, pattern: str | None) -> bool:
    if not pattern:
        return True
    return pattern.casefold() in text_blob.casefold()


def catalog_digest(home: Path, *, kind: str, facts: Path | None = None,
                   show_all: bool = False, match: str | None = None,
                   category: str | None = None) -> dict:
    fx = FactsIndex(facts)
    if kind == "ideas":
        data, = _live_call(home, [{"op": "politics", "ideas": True, "ui": False}], wait=25.0)
        rows = []
        sponsors: dict[str, str] = {}
        for idea in _rows(data.get("ideas")):
            if not show_all and not (idea.get("available") and idea.get("unlocked")):
                continue
            cat = idea.get("category") or ""
            if category and category.casefold() not in cat.casefold():
                continue
            choices = [
                {
                    "community": v.get("community"),
                    "outcome": v.get("outcome"),
                    "outcomeLabel": fx.label(v.get("outcome", "")),
                    "researched": v.get("researched"),
                    "blocked": v.get("blocked"),
                }
                for v in _rows(idea.get("choices"))
                if show_all or (v.get("researched") is False and v.get("blocked") is False)
            ]
            if not (choices or show_all):
                continue
            label = fx.label(idea.get("topic", ""))
            blob = " ".join([label, cat, *(c["outcomeLabel"] + " " + str(c["community"]) for c in choices)])
            if not _matches_filter(blob, match):
                continue
            for c in choices:
                if cm := c.get("community"):
                    sponsors[_short_community(cm)] = cm
            rows.append({
                "topic": idea.get("topic"),
                "label": label,
                "meta": fx.tech_meta(idea.get("topic", "")),
                "category": cat,
                "unlocked": idea.get("unlocked"),
                "available": idea.get("available"),
                "radical": idea.get("radical"),
                "choices": choices,
            })
        return {"kind": "ideas", "research": data.get("research"), "sponsors": sponsors,
                "count": len(rows), "rows": rows}
    if kind == "laws":
        data, = _live_call(home, [{"op": "politics", "laws": True, "ui": False}], wait=25.0)
        rows = []
        for law in _rows(data.get("laws")):
            if not show_all and not law.get("unlocked"):
                continue
            cat = law.get("category") or ""
            if category and category.casefold() not in cat.casefold():
                continue
            active_pol = law.get("active")
            opts = []
            for o in _rows(law.get("options")):
                if isinstance(o, str):
                    pol_id = o
                    opts.append({
                        "policy": pol_id,
                        "label": fx.label(pol_id),
                        "active": pol_id == active_pol,
                    })
                elif isinstance(o, dict):
                    pol_id = o.get("policy") or ""
                    if show_all or o.get("unlocked") or o.get("active") or pol_id == active_pol:
                        opts.append({
                            "policy": pol_id,
                            "label": fx.label(pol_id),
                            "unlocked": o.get("unlocked"),
                            "active": bool(o.get("active") or pol_id == active_pol),
                        })
            if not (opts or show_all):
                continue
            label = fx.label(law.get("law", ""))
            blob = " ".join([label, cat, str(active_pol or ""), *(o["label"] for o in opts)])
            if not _matches_filter(blob, match):
                continue
            rows.append({
                "law": law.get("law"),
                "label": label,
                "category": cat,
                "group": law.get("group"),
                "unlocked": law.get("unlocked"),
                "extremeLaw": law.get("extremeLaw"),
                "active": active_pol,
                "options": opts,
            })
        return {"kind": "laws", "council": data.get("council"), "count": len(rows), "rows": rows}
    if kind == "wilds":
        data, = _live_call(home, [{"op": "wilds"}], wait=25.0)
        territories = []
        for t in _rows(data.get("territories")):
            if t.get("state") in ("Hidden", "None") or (not show_all and t.get("explored")):
                continue
            blob = " ".join([str(t.get("name") or ""), str(t.get("difficulty") or ""),
                             " ".join(_rows(t.get("possibleResources")))])
            if not _matches_filter(blob, match):
                continue
            territories.append({
                "ref": t.get("ref"),
                "name": t.get("name"),
                "difficulty": t.get("difficulty"),
                "explorationWeeks": round(t["explorationWeeks"], 1) if _num(t.get("explorationWeeks")) else None,
                "explored": t.get("explored"),
                "inProgress": t.get("inProgress"),
                "progress": t.get("progress"),
                "objective": t.get("objective"),
                "weather": t.get("weather"),
                "possibleResources": t.get("possibleResources"),
            })
        sites = []
        for s in _rows(data.get("sites")):
            if s.get("state") in ("Hidden", "None"):
                continue
            blob = " ".join([str(s.get("name") or ""), str(s.get("type") or ""),
                             str(s.get("outpostType") or ""), str(s.get("mainResource") or "")])
            if not _matches_filter(blob, match):
                continue
            sites.append({
                "ref": s.get("ref"),
                "name": s.get("name") or s.get("type"),
                "type": s.get("type"),
                "outpostType": s.get("outpostType"),
                "state": s.get("state"),
                "kind": s.get("kind"),
                "built": s.get("built"),
                "connected": s.get("connected"),
                "requiresTrail": s.get("requiresTrail"),
                "mainResource": s.get("mainResource"),
                "extractionWeeksLeft": round(s["extractionWeeksLeft"], 1) if _num(s.get("extractionWeeksLeft")) else None,
                "weather": s.get("weather"),
                "deactivationReasons": s.get("deactivationReasons"),
            })
        return {"kind": "wilds", "teams": data.get("teams"), "territories": territories, "sites": sites}
    raise ValueError("kind must be ideas, laws or wilds")


def format_catalog(c: dict) -> str:
    kind = c["kind"]
    lines = [f"== CATALOG:{kind} (count={c.get('count', len(c.get('territories', [])) + len(c.get('sites', [])))}) =="]
    if kind == "ideas":
        lines.append(f"current research: {c.get('research')}")
        if c.get("sponsors"):
            lines.append("sponsors: " + ", ".join(f"{k}={v}" for k, v in sorted(c["sponsors"].items())))
        for r in c["rows"]:
            chs = ", ".join(f"{v['outcomeLabel']}[{_short_community(v['community'])}]" for v in r["choices"])
            meta = f" [{r['meta']}]" if r.get("meta") else ""
            rad = " RADICAL" if r.get("radical") else ""
            cat = str(r.get("category") or "").removesuffix("ResearchSubCategory")
            lines.append(f"  {r['label']}{meta}{rad} ({cat}): {chs}")
    elif kind == "laws":
        lines.append(f"council: {c.get('council')}")
        for r in c["rows"]:
            opts = ", ".join(f"{o['label']}{'*ACTIVE' if o.get('active') else ''}" for o in r["options"])
            cat = str(r.get("category") or "").removesuffix("LawCategory")
            ext = " EXTREME" if r.get("extremeLaw") else ""
            lines.append(f"  {r['label']}{ext} ({cat}): {opts}")
    elif kind == "wilds":
        lines.append(f"teams: {c.get('teams')}")
        lines.append("TERRITORIES:")
        for t in c["territories"]:
            diff = str(t.get("difficulty") or "").removeprefix("TerritoryDifficulty_")
            ew = f" {t['explorationWeeks']}w" if t.get("explorationWeeks") is not None else ""
            lines.append(
                f"  {t['name']} | {diff}{ew} | prog={t['progress']} "
                f"obj={t['objective']} wx={t['weather']} res={t['possibleResources']} | ref={t['ref']}"
            )
        lines.append("SITES:")
        for s in c["sites"]:
            otype = f" [{s['outpostType']}]" if s.get("outpostType") else ""
            extra = f" res={s['mainResource']}" if s.get("mainResource") else ""
            left = f" left={s['extractionWeeksLeft']}w" if s.get("extractionWeeksLeft") is not None else ""
            req = " reqTrail" if s.get("requiresTrail") else ""
            lines.append(
                f"  {s['name']}{otype} | {s['kind']}/{s['state']} built={s['built']} conn={s['connected']}{req}{extra}{left} | ref={s['ref']}"
            )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", default=os.environ.get("PILOT_HOME"), type=Path)
    parser.add_argument("--json", action="store_true", help="Emit structured JSON instead of compact text")
    sub = parser.add_subparsers(dest="command", required=True)

    c_city = sub.add_parser("city", help="Compact one-screen factual city digest")
    c_city.add_argument("--live", action="store_true", help="Refresh live snapshot via Pilot service first")
    c_city.add_argument("--since", type=int, help="Replay deaths, notices and changes after this seq")
    c_city.add_argument("--facts", type=Path, help="Optional local catalog facts SQLite for labels")

    c_map = sub.add_parser("map", help="Compact spatial summary of districts, deposits and empty clusters")
    c_map.add_argument("--cells-file", type=Path, help="Offline JSON {cells, districts} file")
    c_map.add_argument("--deposit", help="Filter deposits and cluster seeds by resource substring")
    c_map.add_argument("--cluster", type=int, help="Find connected unoccupied clusters of this cell count")
    grp = c_map.add_mutually_exclusive_group()
    grp.add_argument("--unfrozen", action="store_true", help="Only unfrozen cells in candidate clusters")
    grp.add_argument("--frozen", action="store_true", help="Only frozen cells in candidate clusters")
    c_map.add_argument("--around", type=int, help="Prefer clusters touching this district ID or cell ID")
    c_map.add_argument("--no-deposit", action="store_true", help="Exclude cells containing deposits from candidate clusters")
    c_map.add_argument("--path-to", type=int, help="Shortest frozen-cell path from the unfrozen frontier to this cell ID")
    c_map.add_argument("--limit", type=int, default=8, help="Max candidate clusters to print")

    c_cat = sub.add_parser("catalog", help="Compact live ideas, laws or frostland catalog")
    c_cat.add_argument("kind", choices=("ideas", "laws", "wilds"))
    c_cat.add_argument("--facts", type=Path, help="Optional local catalog facts SQLite for labels and base costs")
    c_cat.add_argument("--all", action="store_true", help="Include locked, researched or already explored entries")
    c_cat.add_argument("--match", help="Case-insensitive substring filter")
    c_cat.add_argument("--category", help="Case-insensitive category substring filter (ideas/laws)")

    args = parser.parse_args()
    if args.command != "map" or not args.cells_file:
        if args.home is None:
            parser.error("Supply --home or set PILOT_HOME")
    home = args.home.resolve() if args.home else Path(".")

    if args.command == "city":
        out = city_digest(home, live=args.live, since=args.since, facts=args.facts)
        print(dump(out) if args.json else format_city(out))
    elif args.command == "map":
        frz = True if args.frozen else False if args.unfrozen else None
        out = map_digest(home, cells_file=args.cells_file, deposit=args.deposit,
                         cluster=args.cluster, frozen=frz, around=args.around,
                         no_deposit=args.no_deposit, path_to=args.path_to, limit=args.limit)
        print(dump(out) if args.json else format_map(out))
    elif args.command == "catalog":
        out = catalog_digest(home, kind=args.kind, facts=args.facts, show_all=args.all,
                             match=args.match, category=args.category)
        print(dump(out) if args.json else format_catalog(out))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except Exception as exc:
        print(dump({"ok": False, "error": str(exc)}))
        sys.exit(1)
