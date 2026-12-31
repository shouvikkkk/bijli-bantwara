"""Plain-language reports: text for people, JSON for scripts."""
from __future__ import annotations

import json
from decimal import Decimal


def _rs(value: Decimal) -> str:
    return f"Rs {value:,.2f}"


def render_text(result) -> str:
    lines = ["Bijli bantwara -- fair split of one electricity bill", ""]
    lines.append(f"Total bill: {_rs(result.total_bill)}")
    if getattr(result, "period_days", 30) != 30:
        lines.append(f"Billing period: {result.period_days} days")
    if result.main_units is not None:
        lines.append(f"Main meter: {result.main_units} units | "
                     f"sub-meters together: {result.sub_units} units | "
                     f"common area: {result.common_units} units")
        lines.append(f"Fair rate: Rs {result.rate:.4f} per unit "
                     "(total bill / main-meter units -- fixed charge and "
                     "duty already included, so nobody gets the cheap "
                     "first slab twice)")
    else:
        lines.append(f"Sub-meters together: {result.sub_units} units | "
                     f"rate: Rs {result.rate:.4f} per unit")
    lines.append("")
    width = max(len(r.name) for r in result.rooms)
    for room in result.rooms:
        line = (f"{room.name:<{width}}  {room.units:>6} units  "
                f"own {_rs(room.own_cost):>11}")
        if result.common_units and result.common_units > 0:
            line += f"  + common {_rs(room.common_cost):>9}"
        line += f"  =  pay {_rs(room.share)}"
        if room.charged is not None:
            diff = room.charged - room.share
            line += f"   (charged {_rs(room.charged)}, diff {diff:+.2f})"
        lines.append(line)
    total = sum(r.share for r in result.rooms)
    lines.append("")
    lines.append(f"Shares add up to {_rs(total)} -- exactly the bill, "
                 "not a rupee more.")
    if result.flat_rate is not None:
        lines.append(f"Flat-rate check: Rs {result.flat_rate}/unit x "
                     f"{result.sub_units} sub-meter units = "
                     f"{_rs(result.flat_collection)} collected.")
    if result.warnings:
        lines.append("")
        lines.append("Check these:")
        lines.extend(f"- {w}" for w in result.warnings)
    return "\n".join(lines) + "\n"


def render_json(result) -> str:
    def num(v):
        return None if v is None else float(v)
    data = {
        "total_bill": num(result.total_bill),
        "main_units": num(result.main_units),
        "sub_units": num(result.sub_units),
        "common_units": num(result.common_units),
        "rate_per_unit": num(result.rate),
        "rooms": [{
            "name": r.name, "units": num(r.units),
            "own_cost": num(r.own_cost), "common_cost": num(r.common_cost),
            "share": num(r.share), "charged": num(r.charged),
            "rolled_over": r.rolled_over,
        } for r in result.rooms],
        "shares_total": num(sum(r.share for r in result.rooms)),
        "period_days": getattr(result, "period_days", 30),
        "flat_rate": num(result.flat_rate),
        "flat_collection": num(result.flat_collection),
        "warnings": result.warnings,
    }
    return json.dumps(data, indent=2) + "\n"
