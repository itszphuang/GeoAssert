"""Reconcile the conservative budget against metered cache hits after selection.

Preserve the original ledger. This calculation can never initiate a request
or increase a spending limit. Amounts exclude account-specific credits.
"""

import json
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from meter import FLASH, SCALE
from geoassert.contracts import require


def reconcile_call(item):
    cost = item["charged"]
    if cost is None or item["model"] != FLASH or item["state"] != "settled":
        return cost
    usage = json.loads(item["usage"])
    when = datetime.fromtimestamp(item["ended"], timezone(timedelta(hours=8)))
    # This release was captured during off-peak hours. Stop on other tariffs.
    if 9 <= when.hour < 12 or 14 <= when.hour < 18:
        raise ValueError("review the busy-hour tariff before applying")
    require(cost == 1000 * usage["input"] + 4000 * usage["output"], "tariff mismatch")
    # Beijing, deepseek-v4.1-flash-1214. Implicit hits cost 2% of ordinary input.
    return cost - 980 * usage["cached"]


def costing(meter):
    summary = defaultdict(
        lambda: dict(
            requests=0,
            input=0,
            output=0,
            cached=0,
            cache_write=0,
            reasoning=0,
            estimate_nano=0,
            budget_charge_nano=0,
            unknown_nano=0,
            latency_ms=0,
        )
    )
    with meter.locked() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS reconciliations (
                   id TEXT PRIMARY KEY, original_nano INTEGER, estimate_nano INTEGER, policy TEXT)""")
        for item in db.execute("SELECT * FROM calls ORDER BY started").fetchall():
            amount = reconcile_call(item)
            db.execute(
                "INSERT OR IGNORE INTO reconciliations VALUES(?,?,?,?)",
                (item["id"], item["charged"], amount, "standard-cache-v1"),
            )
            recorded = db.execute(
                "SELECT estimate_nano FROM reconciliations WHERE id=?", (item["id"],)
            ).fetchone()
            require(recorded[0] == amount, "previous reconciliation differs")
            row = summary[f"{item['phase']} / {item['model']}"]
            row["currency"] = item["currency"]
            row["requests"] += 1
            row["estimate_nano"] += amount or 0
            row["budget_charge_nano"] += item["charged"] or 0
            row["unknown_nano"] += item["reserve"] if item["charged"] is None else 0
            row["latency_ms"] += item["elapsed_ms"] or 0
            if item["state"] == "settled":
                for k, v in json.loads(item["usage"]).items():
                    row[k] += v
    return dict(unit="nanocurrency", scale=SCALE, stages=dict(summary))
