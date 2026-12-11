import json
import logging
import math
import os
import time
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4


def now():
    return datetime.now(UTC).isoformat()


def elapsed(start):
    return round((time.monotonic() - start) * 1000)


class Store:
    def __init__(self):
        self.items = deque(maxlen=1000)
        self.path = os.getenv("TRACE_STORE_FILE")
        if self.path:
            try:
                with open(self.path) as stream:
                    for line in deque(stream, maxlen=1000):
                        try:
                            self.items.appendleft(json.loads(line))
                        except ValueError:
                            continue
            except FileNotFoundError:
                pass
            except OSError:
                logging.getLogger(__name__).warning("Unable to read traces")

    def save(self, item):
        self.items.appendleft(item)
        if self.path:
            try:
                path = Path(self.path)
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("a") as stream:
                    print(json.dumps(item), file=stream)
            except OSError:
                logging.getLogger(__name__).warning("Unable to persist trace")


class Trace:
    def __init__(self, cost):
        self.start = time.monotonic()
        self.data = {
            "traceId": str(uuid4()),
            "timestamp": now(),
            "cost": cost,
            "stages": [],
            "errors": [],
            "validation": {
                "totalChecks": 0,
                "passed": 0,
                "failed": 0,
                "repairAttempts": 0,
            },
            "scores": {"ats": 0, "impactScore": 0},
        }

    @contextmanager
    def stage(self, name):
        start = time.monotonic()
        before = self.data["cost"].copy()
        errors = len(self.data["errors"])
        try:
            yield
        except Exception:
            self.error(name)
            raise
        finally:
            counts = {
                k: self.data["cost"][k] - before[k]
                for k in ("llmCalls", "inputTokens", "outputTokens")
            }
            self.data["stages"].append(
                dict(
                    name=name,
                    durationMs=elapsed(start),
                    status="failed" if len(self.data["errors"]) > errors else "success",
                    **counts,
                )
            )

    def error(self, name):
        self.data["errors"].append({"stage": name, "message": "Stage failed"})

    def finish(self, store, failed=False):
        partial = self.data["errors"] or any(
            r["severity"] == "critical" for r in self.data.get("failedRules", [])
        )
        self.data.update(
            status="failed" if failed else "partial" if partial else "success",
            durationMs=elapsed(self.start),
        )
        store.save(self.data)
        return self.data


def distribution(items):
    values = sorted(items) or [0]

    def percentile(p):
        return values[math.ceil(len(values) * p) - 1]

    return {
        "min": values[0],
        "max": values[-1],
        "avg": round(sum(values) / len(values), 2),
        "p50": percentile(0.5),
        "p95": percentile(0.95),
    }


def report(items):
    n = len(items)
    outcomes = Counter(t["status"] for t in items)
    durations = distribution(t["durationMs"] for t in items)
    tokens = sum(t["cost"]["totalTokens"] for t in items)
    repairs = sum(t["validation"]["repairAttempts"] for t in items)
    rules = Counter()
    dims = defaultdict(list)
    for t in items:
        for rule in t.get("failedRules", []):
            rules[rule["rule"]] += rule["count"]
        for name, d in t["scores"].get("componentBreakdown", {}).items():
            dims[name].append(d)
    dimensions = []
    for name, entries in dims.items():
        stats = distribution(d["weighted"] for d in entries)
        dimensions.append(
            {
                "dimension": name,
                "label": entries[0]["label"],
                "avgWeighted": stats["avg"],
                "maxPossible": max(d["max"] for d in entries),
                "avgRatio": sum(d["raw"] for d in entries) / len(entries),
                "min": stats["min"],
                "max": stats["max"],
            }
        )
    avg = round(tokens / (n or 1))
    return {
        "period": {
            "from": items[-1]["timestamp"] if n else "",
            "to": items[0]["timestamp"] if n else "",
        },
        "totalGenerations": n,
        "outcomes": {
            "success": outcomes["success"],
            "partial": outcomes["partial"],
            "failed": outcomes["failed"],
            "successRate": 100 * outcomes["success"] / (n or 1),
        },
        "topFailingRules": [
            {"rule": k, "count": v, "percentage": v * 100 / n}
            for k, v in rules.most_common(10)
        ],
        "repairEffectiveness": {
            "totalRepairs": repairs,
            "avgRepairAttempts": repairs / (n or 1),
        },
        "scoreDistributions": {
            "ats": distribution(t["scores"]["ats"] for t in items),
            "impact": distribution(t["scores"]["impactScore"] for t in items),
        },
        "dimensionBreakdown": dimensions,
        "cost": {
            "totalLLMCalls": sum(t["cost"]["llmCalls"] for t in items),
            "totalTokens": tokens,
            "avgTokensPerGen": avg,
            "avgTokensPerGeneration": avg,
            "avgDurationMs": durations["avg"],
            "p50DurationMs": durations["p50"],
            "p95DurationMs": durations["p95"],
            "providers": sorted(
                {t["cost"]["provider"] for t in items if t["cost"].get("provider")}
            ),
            "modelsUsed": sorted(
                {m for t in items for m in t["cost"].get("modelsUsed", [])}
            ),
        },
    }
