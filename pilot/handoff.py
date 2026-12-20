"""Review one Pilot run offline. Reads local evidence only. Never pauses, resumes or sends a plan."""
import argparse
import json
from pathlib import Path
import re
import struct
import time
import zlib

from checkpoint import read_copy
from cli import inflight_status, service_status
from core import load
from state import _pick, brief
from views import compact


def observation(home):
    # A crash between writes can leave brief.json one update behind.
    snap = load(home / "snapshot.json")
    if snap:
        snap["state"] = brief(snap["data"])
        snap["active"] = list(snap.get("active", {}).values())
    else:
        snap = load(home / "brief.json")
    if snap:
        stamps = snap.get("observed", {})
        snap["ageSeconds"] = {key: round(time.time()-v, 2) for key, v in stamps.items()}
        return dict(compact(snap), observed=stamps)


def job_id(value):
    if not re.fullmatch(r"[0-9a-f]{12}", value):
        raise ValueError("Expected the 12-character Pilot job ID")
    return value


def journal(home, selected, issues):
    # Stream the journal. Keep the latest job with input even if a later read or
    # conversation pause succeeded. A receipt proves only the bridge reply.
    focus = {}
    path = home / "journal.jsonl"
    if not path.exists():
        issues.append("No journal. Input history unknown.")
        return focus
    current = None
    with path.open("rb") as stream:
        for line, raw in enumerate(stream, 1):
            try:
                row = json.loads(raw)
            except ValueError:
                issues.append(f"Unreadable journal line {line}. Input history incomplete.")
                continue
            event, ident = row.get("event"), row.get("job")
            if event == "late" and row["request"].get("write"):
                focus["lastLateWrite"] = dict(ts=row["ts"], request=_pick(row["request"], "id name args"),
                                              receipt=_pick(row.get("result") or {}, "id ok error"))
            if event == "interrupted":
                focus["interrupted"] = row["prior"]["job"]
            if event == "unstarted":
                focus["unstarted"] = row["prior"]
            if event == "finish":
                focus["lastFinished"] = row["id"]
            if not ident:
                if event == "action":
                    focus["lastServiceInput"] = _pick(row, "ts name args")
                continue
            if event == "begin" or not current or ident != current["job"]:
                current = dict(job=ident, observed=[], inputCount=0)
                focus["lastJob"] = current
                if ident == selected:
                    focus["selected"] = current
            if event == "begin":
                current["started"] = row["ts"]
                current["plan"] = row["plan"]
            elif event == "step":
                current["lastStepStarted"] = row["index"]
            elif event == "observed":
                current["observed"].append(row["index"])
            elif event == "action":
                item = _pick(row, "ts op name args")
                current["inputCount"] += 1
                current["lastInput"] = item
                if ident == selected:
                    current.setdefault("inputs", []).append(item)
                focus["lastInputJob"] = current
                if row.get("op") not in ("owner_pause", "pause", "resume", "play", "repair", "speed"):
                    focus["lastNonClockInputJob"] = current
                    current["lastNonClockInput"] = item
            elif event == "receipt":
                last = current.get("lastInput", {})
                if last.get("name") == row.get("name") and "receipt" not in last:
                    last["receipt"] = _pick(row["reply"], "id ok error")
            elif event == "stopped":
                current.update(_pick(row, "step error unresolved preflight"))
                focus["lastStoppedJob"] = current
                if current["inputCount"]:
                    focus["lastStoppedInputJob"] = current
    return focus


def job_report(home, record, detailed):
    ident = job_id(record["job"])
    result = load(home / (ident + ".result.json"))
    interrupted = load(home / ("interrupted-" + ident + ".json"))
    unstarted = load(home / ("unstarted-" + ident + ".json"))
    if interrupted:
        record["interrupted"] = interrupted
    if unstarted:
        record["unstarted"] = True
        record["plan"] = unstarted.get("plan")
    if not detailed and isinstance(record.get("plan"), list):
        record["plan"] = [step.get("op") if isinstance(step, dict) else None for step in record["plan"]]
    record["resultFound"] = result is not None
    if result:
        record.update(_pick(result, "ok step error seq preflight unresolved lateReceipt"))
        done = result.get("done", [])
        record["checked"] = [item["op"] for item in done]
        if isinstance(record.get("plan"), list) and result.get("ok") is False:
            # A failed step can have sent multiple inputs. An 'until' can stop
            # after its own check passed. Never call an uncertain step untried.
            index = result.get("step")
            if result.get("preflight") or result.get("error") == "Plan expired before start":
                record["unattempted"] = record["plan"]
            elif index is not None:
                if index == len(done):
                    record["checkEffectAt"] = index
                record["unattempted"] = record["plan"][index+1:]
                if result.get("checkTimedPause"):
                    record.update(unattempted=[], checkTimedPause=True)
    return record


def handoff(home, selected=None):
    if not home.is_dir():
        raise ValueError("Supply the Pilot run folder")
    issues, jobs = [], {}
    focus = journal(home, selected, issues)
    current, queued = load(home / "current.json"), load(home / "plan.json")
    if current:
        focus["current"] = current["job"]
    if queued:
        focus["queued"] = queued["id"]
    if selected:
        focus.setdefault("selected", selected)
    for key, value in focus.items():
        if isinstance(value, dict) and "job" in value:
            focus[key] = value["job"]
            jobs[value["job"]] = value
    for value in focus.values():
        if isinstance(value, str):
            jobs.setdefault(value, dict(job=value))
    for ident, record in jobs.items():
        job_report(home, record, ident == selected)
    latest = observation(home)
    if not latest:
        issues.append("No observation. Clock and city state unknown.")
    service = service_status(home)
    inflight = inflight_status(home)
    return dict(issues=issues, service=service, stopRequested=(home / "stop").exists(),
                closeRequested=(home / "close").exists(), pauseRecord=load(home / "break.json"),
                current=current, queued=queued and queued["id"],
                inflight=inflight and _pick(inflight, "id job name args mode write expiry status error result"),
                focus=focus, jobs=jobs, lastObserved=latest, saved=None)


def add_save(report, path):
    saved = read_copy(path)
    report["saved"] = _pick(saved, "version playthrough key week ticks startup type enabledDlc requiredDlcIds issues "
                            "cities activeQuestIds currentChallenges researchInProgress constructionInProgress "
                            "unfinishedDistricts unfinishedBuildings deathEventLog")
    # The local run has no reliable save identity. Do not infer continuity,
    # attribution, or progress lost from the clock difference.
    observed = report["lastObserved"] or {}
    ticks = observed.get("time", {}).get("gameTimeTicks")
    report["sameTimelineVerified"] = False
    if ticks is not None:
        report["observedMinusSavedTicks"] = ticks - saved["ticks"]
    cities = observed.get("cities", [])
    if len(cities) == len(saved["cities"]) == 1:
        a, b = saved["cities"][0], cities[0]
        if not a.get("CityType") or a["CityType"] != b.get("cityType"):
            return
        differences = {}

        def check(key, first, last):
            if first is not None and last is not None and first != last:
                differences[key] = [first, last]

        if "Unresolved population group" not in saved["issues"]:
            check("population", a.get("population"), b.get("population"))
        check("freeWorkers", a.get("freeWorkers"), b.get("free"))
        for name, stock in a.get("Stock", {}).items():
            check("Stock."+name, stock, b.get("resources", {}).get(name, {}).get("stock"))
        for name, need in b.get("needs", {}).items():
            for field, live in (("NeedsRequired", "required"), ("NeedsFulfilled", "fulfilled")):
                check(field+"."+name, a.get(field, {}).get(name), need.get(live))
        report["candidateDifferences"] = differences


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("home", type=Path, help="Pilot run folder")
    parser.add_argument("--job", type=job_id, help="include the plan and individual inputs for this job")
    parser.add_argument("--save", type=Path, help="read a specific save copy alongside the observations")
    args = parser.parse_args()
    try:
        report = handoff(args.home, args.job)
        if args.save:
            try:
                add_save(report, args.save)
            except (OSError, ValueError, IndexError, zlib.error, struct.error) as exc:
                report["issues"].append(f"Save unreadable. Saved state unknown. {exc}")
        print(json.dumps(report, allow_nan=False, indent=2))
        return int(bool(report["issues"]))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
