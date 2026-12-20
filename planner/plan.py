# SPDX-License-Identifier: GPL-3.0-or-later
"""Price a proposed construction timeline against discrete stock updates."""

import argparse
import json
import sys
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import ceil
from pathlib import Path


def number(value, field, minimum=None):
    if type(value) not in (int, Fraction) or (minimum is not None and value < minimum):
        raise ValueError(f"Invalid {field}: {value!r}")
    return value


def fields(row, allowed):
    if not isinstance(row, dict):
        raise ValueError("Expected a JSON object")
    extra = row.keys() - set(allowed.split())
    if extra:
        raise ValueError(f"Unknown fields: {sorted(extra)}")


@dataclass
class Stock:
    amount: Fraction
    change: Fraction
    period: Fraction
    next_week: Fraction
    limit: Fraction | None

    @classmethod
    def read(cls, row, now):
        fields(row, "stock change periodDays nextWeek limit resourceId")
        period = Fraction(number(row["periodDays"], "periodDays", 0), 7)
        start = number(row.get("nextWeek", now + period), "nextWeek")
        if not now < start <= now + period:
            raise ValueError("Use a positive periodDays and the first nextWeek after now")
        amount = number(row["stock"], "stock", 0)
        limit = number(row["limit"], "limit", amount) if "limit" in row else None
        return cls(amount, number(row["change"], "change"), period, start, limit)

    def advance(self, week):
        """Settle all updates through this week before any changes at the milestone."""
        if week < self.next_week:
            return {}
        updates = 1 + (week - self.next_week) // self.period
        end = self.amount + updates * self.change
        report = {}
        if self.change < 0 and end <= 0:
            last = self.amount // -self.change
            if self.amount > 0:
                report["emptyAt"] = self.next_week + (ceil(Fraction(self.amount, -self.change)) - 1) * self.period
            if end < 0:
                report.update(firstUnmetAt=self.next_week + last * self.period, unmet=-end)
            end = 0
        if self.limit is not None and self.change > 0 and end >= self.limit:
            if self.amount < self.limit:
                count = ceil(Fraction(self.limit - self.amount, self.change))
                report["fullAt"] = self.next_week + (count - 1) * self.period
            if end > self.limit:
                report["overflow"] = end - self.limit
            end = self.limit
        self.amount = end
        self.next_week += updates * self.period
        return report


def project(plan):
    fields(plan, "now until resources housing jobs events")
    now = number(plan["now"], "now", 0)
    until = number(plan["until"], "until", now)
    pools = {k: Stock.read(v, now) for k, v in plan.get("resources", {}).items()}
    if "housing" in plan:
        h = plan["housing"]
        fields(h, "population capacity per1000")
        population = number(h["population"], "population", 0)
        capacity = number(h["capacity"], "capacity", 0)
        demand = number(h["per1000"], "per1000", 0)

    def amounts(values, key):
        for resource, n in values.items():
            if resource not in pools:
                raise ValueError(f"Missing resource: {resource}")
            yield resource, number(n, key, 0 if key == "cost" else None)

    def milestone(row, key):
        week = number(row[key], key, now)
        if week > until:
            raise ValueError(f"{key} after until: {row['name']}")
        if ("people" in row or "shelter" in row) and "housing" not in plan:
            raise ValueError("Supply housing to model changes in people or shelter")
        return week

    starts, finishes, events = defaultdict(list), defaultdict(list), defaultdict(list)
    schedule = []
    for job in plan.get("jobs", []):
        fields(job, "name finish duration count cost shelter rateDelta")
        finish = milestone(job, "finish")
        start = finish - number(job["duration"], "duration", 0)
        count = job.get("count", 1)
        if type(count) is not int or count < 1:
            raise ValueError("count must be a positive integer")
        cost = {key: n * count for key, n in amounts(job["cost"], "cost")}
        slot = dict(name=job["name"], count=count, start=start, finish=finish, cost=cost)
        schedule.append(slot)
        starts[start].append(slot)
        finishes[finish].append(job)
    for event in plan.get("events", []):
        fields(event, "name week people shelter rateDelta")
        events[milestone(event, "week")].append(event)

    timeline = []
    result = dict(schedule=schedule, timeline=timeline)
    if any(week < now for week in starts):
        return dict(result, status="missedStart")

    for week in sorted({now, until, *starts, *finishes, *events}):
        row = dict(week=week)
        timeline.append(row)
        bounds = {k: log for k, pool in pools.items() if (log := pool.advance(week))}
        if bounds:
            row["updates"] = bounds
        bill = defaultdict(int)
        for slot in starts[week]:
            for key, n in slot["cost"].items():
                bill[key] += n
        if starts[week]:
            row.update(starts=[s["name"] for s in starts[week]], cost=dict(bill))
        gap = {k: n - pools[k].amount for k, n in bill.items() if n > pools[k].amount}
        if gap:
            row.update(short=gap, stock={k: v.amount for k, v in pools.items()})
            return dict(result, status="insufficientStock")
        for key, n in bill.items():
            pools[key].amount -= n
        row["stock"] = {k: v.amount for k, v in pools.items()}
        if finishes[week]:
            row["finished"] = [j["name"] for j in finishes[week]]
        if events[week]:
            row["events"] = [e["name"] for e in events[week]]
        for item in finishes[week] + events[week]:
            count = item.get("count", 1)
            for key, n in amounts(item.get("rateDelta", {}), "rateDelta"):
                pools[key].change += n * count
            if "housing" in plan:
                population += number(item.get("people", 0), "people")
                capacity += number(item.get("shelter", 0), "shelter") * count
        if "housing" in plan:
            if min(population, capacity) < 0:
                raise ValueError(f"Negative population or housing capacity at week {week}")
            required = ceil(Fraction(population * demand, 1000))
            row["housing"] = dict(population=population, capacity=capacity,
                                  required=required, short=max(0, required - capacity))
    return dict(result, status="costsCovered")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", help="UTF-8 JSON file, or - to read standard input")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.plan == "-" else Path(args.plan).read_bytes()
        output = project(json.loads(raw.decode("utf-8-sig"), parse_float=Fraction))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        parser.error(f"Cannot read plan: {error}")
    print(json.dumps(output, indent=2, default=lambda n: int(n) if n.denominator == 1 else float(n)))


if __name__ == "__main__":
    main()
