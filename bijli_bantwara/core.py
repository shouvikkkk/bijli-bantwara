"""Fair split of one electricity bill between rooms with sub-meters.

Assumptions (stated, not hidden):
- ``total_bill`` is the full amount printed on the DISCOM bill, fixed
  charge and duty included. The fair per-unit rate is therefore
  ``total_bill / main_units`` -- never the cheap first slab applied
  separately to every room, which is the classic split mistake.
- A room's own units come from its sub-meter. Occupancy (people x
  days present) only splits the *common* share (corridor, pump,
  shared fridge); it never re-prorates metered units, which already
  reflect who was home.
- Without main-meter units, the whole bill is split in proportion
  to sub-meter units and the report says so plainly.
- Shares are rounded to paise with the largest-remainder method so
  they always add up to the bill exactly -- no missing rupee.
"""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_DOWN

CENT = Decimal("0.01")


class InputError(ValueError):
    pass


def parse_money(text) -> Decimal:
    """Parse 'Rs 1,234.50', '₹1234', '1,00,000' (Indian grouping)."""
    if isinstance(text, (int, float, Decimal)):
        return Decimal(str(text))
    s = str(text).strip()
    s = re.sub(r"(?i)^(rs\.?|inr|₹)\s*", "", s).replace(",", "").strip()
    if not s:
        raise InputError("empty amount")
    try:
        return Decimal(s)
    except InvalidOperation:
        raise InputError(f"not a number: {text!r}")


def parse_number(text, what="value") -> Decimal:
    try:
        return parse_money(text)
    except InputError:
        raise InputError(f"{what} is not a number: {text!r}")


@dataclass
class Room:
    name: str
    previous: Decimal
    current: Decimal
    occupants: Decimal = Decimal(1)
    days_present: Decimal | None = None
    charged: Decimal | None = None
    units: Decimal = Decimal(0)
    rolled_over: bool = False
    share: Decimal = Decimal(0)
    own_cost: Decimal = Decimal(0)
    common_cost: Decimal = Decimal(0)


@dataclass
class Result:
    total_bill: Decimal
    main_units: Decimal | None
    sub_units: Decimal
    common_units: Decimal | None
    rate: Decimal | None
    rooms: list
    warnings: list = field(default_factory=list)
    flat_rate: Decimal | None = None
    flat_collection: Decimal | None = None
    period_days: int = 30


ALIASES = {
    "room": "name", "name": "name", "tenant": "name", "flat": "name",
    "previous": "previous", "prev": "previous", "previous_reading": "previous",
    "old_reading": "previous", "start": "previous",
    "current": "current", "curr": "current", "current_reading": "current",
    "new_reading": "current", "end": "current",
    "occupants": "occupants", "people": "occupants", "persons": "occupants",
    "days_present": "days_present", "days": "days_present",
    "charged": "charged", "landlord_charged": "charged", "asked": "charged",
}


def _room_from(row: dict, where: str) -> Room:
    clean = {}
    for key, value in row.items():
        canon = ALIASES.get(str(key).strip().lower().replace(" ", "_"))
        if canon and value is not None and str(value).strip() != "":
            clean[canon] = value
    for needed in ("name", "previous", "current"):
        if needed not in clean:
            raise InputError(f"{where}: missing '{needed}'")
    room = Room(
        name=str(clean["name"]).strip(),
        previous=parse_number(clean["previous"], f"{where} previous"),
        current=parse_number(clean["current"], f"{where} current"),
    )
    if "occupants" in clean:
        room.occupants = parse_number(clean["occupants"], f"{where} occupants")
    if "days_present" in clean:
        room.days_present = parse_number(clean["days_present"], f"{where} days")
    if "charged" in clean:
        room.charged = parse_money(clean["charged"])
    if room.previous < 0 or room.current < 0:
        raise InputError(f"{where}: readings cannot be negative")
    if room.occupants <= 0:
        raise InputError(f"{where}: occupants must be at least 1")
    if room.days_present is not None and not (0 < room.days_present <= 62):
        raise InputError(f"{where}: days_present must be 1-62")
    return room


def load_rooms(text: str) -> list[Room]:
    text = text.strip()
    if not text:
        raise InputError("file is empty")
    if text.startswith(("[", "{")):
        data = json.loads(text)
        rows = data["rooms"] if isinstance(data, dict) else data
        rooms = [_room_from(r, f"room {i+1}") for i, r in enumerate(rows)]
    else:
        sample = text.splitlines()[0]
        delim = max([",", ";", "\t"], key=sample.count)
        reader = csv.DictReader(io.StringIO(text), delimiter=delim)
        if not reader.fieldnames:
            raise InputError("no header row found")
        rooms = [_room_from(r, f"row {i+2}") for i, r in enumerate(reader)
                 if any((v or "").strip() for v in r.values())]
    if not rooms:
        raise InputError("no rooms found")
    names = [r.name.lower() for r in rooms]
    if len(set(names)) != len(names):
        raise InputError("duplicate room name -- give each room a unique name")
    return rooms


def meter_units(previous: Decimal, current: Decimal,
                meter_digits: int = 5) -> tuple[Decimal, bool]:
    """Units used, handling a meter that rolled past 99999 to 00000."""
    if current >= previous:
        return current - previous, False
    modulus = Decimal(10) ** meter_digits
    return (modulus - previous) + current, True


def _exact_paise(raw: list[Decimal], total: Decimal) -> list[Decimal]:
    """Round to paise so the parts sum to ``total`` exactly."""
    floors = [r.quantize(CENT, rounding=ROUND_DOWN) for r in raw]
    leftover = int(((total - sum(floors)) / CENT).to_integral_value())
    order = sorted(range(len(raw)),
                   key=lambda i: raw[i] - floors[i], reverse=True)
    out = list(floors)
    for i in range(abs(leftover)):
        idx = order[i % len(order)]
        out[idx] += CENT if leftover > 0 else -CENT
    return out


def split_bill(rooms: list[Room], total_bill: Decimal,
               main_units: Decimal | None = None,
               meter_digits: int = 5,
               flat_rate: Decimal | None = None,
               period_days: int = 30) -> Result:
    """Split one bill. ``period_days`` is the billing-cycle length:
    28 for February, 45 when the DISCOM reads late, and so on. A room
    with no ``days_present`` is treated as present the whole period,
    so the common-area split uses the real cycle length instead of
    assuming every month has 30 days."""
    if not isinstance(period_days, int) or not (1 <= period_days <= 62):
        raise InputError("period days must be a whole number from 1 to 62")
    for room in rooms:
        if room.days_present is not None and room.days_present > period_days:
            raise InputError(
                f"{room.name}: days_present ({room.days_present}) is more "
                f"than the billing period ({period_days} days) -- check "
                "the days, or pass --period-days for a longer cycle")
    if total_bill <= 0:
        raise InputError("total bill must be more than zero")
    if main_units is not None and main_units <= 0:
        raise InputError("main-meter units must be more than zero")
    warnings = []
    for room in rooms:
        room.units, room.rolled_over = meter_units(
            room.previous, room.current, meter_digits)
        if room.rolled_over:
            warnings.append(
                f"{room.name}: current reading is lower than previous -- "
                f"treated as meter rollover ({room.units} units). "
                "Check the reading if the meter did not roll over.")
        if room.units == 0:
            warnings.append(
                f"{room.name}: zero units used. Fine for a locked room; "
                "check the reading otherwise.")
    sub_units = sum(r.units for r in rooms)
    if sub_units == 0 and not main_units:
        raise InputError("all sub-meters show zero units and no main-meter "
                         "units were given -- nothing to split by")

    common_units = None
    if main_units is not None:
        common_units = main_units - sub_units
        rate = total_bill / main_units
        if common_units < 0:
            warnings.append(
                f"Sub-meters add up to {sub_units} units but the main meter "
                f"shows only {main_units}. A reading is probably wrong, or a "
                "sub-meter also feeds a common load. Shares below still add "
                "up to the bill, but fix the readings before collecting.")
            # Scale down proportionally: nobody pays for phantom units,
            # and the total collected never exceeds the bill.
            raw = [total_bill * r.units / sub_units for r in rooms]
            for room, share in zip(rooms, _exact_paise(raw, total_bill)):
                room.share = room.own_cost = share
                room.common_cost = Decimal(0)
            return _finish(rooms, total_bill, main_units, sub_units,
                           common_units, rate, warnings, flat_rate,
                           period_days)
        weights = [r.occupants * (r.days_present or Decimal(period_days))
                   for r in rooms]
        weight_sum = sum(weights)
        common_cost_total = common_units * rate
        raw_own = [r.units * rate for r in rooms]
        raw_common = [common_cost_total * w / weight_sum for w in weights]
        raw = [o + c for o, c in zip(raw_own, raw_common)]
    else:
        rate = total_bill / sub_units
        warnings.append(
            "No main-meter units given: the whole bill (fixed charge and "
            "common-area use included) is split in proportion to sub-meter "
            "units. Add --main-units for a fairer common-area split.")
        raw_own = [r.units * rate for r in rooms]
        raw_common = [Decimal(0)] * len(rooms)
        raw = raw_own

    shares = _exact_paise(raw, total_bill)
    for room, share, own, common in zip(rooms, shares, raw_own, raw_common):
        room.share = share
        room.own_cost = own.quantize(CENT)
        # Common shown as the balancing figure so own + common = share.
        room.common_cost = share - room.own_cost
    return _finish(rooms, total_bill, main_units, sub_units,
                   common_units, rate, warnings, flat_rate, period_days)


def _finish(rooms, total_bill, main_units, sub_units, common_units,
            rate, warnings, flat_rate, period_days=30) -> Result:
    result = Result(total_bill=total_bill, main_units=main_units,
                    sub_units=sub_units, common_units=common_units,
                    rate=rate, rooms=rooms, warnings=warnings,
                    flat_rate=flat_rate, period_days=period_days)
    if flat_rate is not None:
        result.flat_collection = (flat_rate * sub_units).quantize(CENT)
        if result.flat_collection > total_bill:
            warnings.append(
                f"At a flat Rs {flat_rate}/unit on sub-meter units, "
                f"Rs {result.flat_collection} would be collected against a "
                f"bill of Rs {total_bill} -- Rs "
                f"{result.flat_collection - total_bill} more than the bill.")
    for room in rooms:
        if room.charged is not None and room.charged > room.share:
            warnings.append(
                f"{room.name}: charged Rs {room.charged}, fair share is "
                f"Rs {room.share} (Rs {room.charged - room.share} extra).")
    return result


def _plain(value: Decimal) -> str:
    """Decimal without trailing zeros: 1350.00 -> '1350', 12.50 -> '12.5'."""
    return format(value.normalize(), "f")


def next_rooms_csv(rooms: list[Room]) -> str:
    """Next month's rooms file: this month's current reading becomes
    next month's previous, so nobody retypes readings (and mistypes
    one) every month. ``current``, ``days_present`` and ``charged``
    are left blank to fill in; occupants carry over."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["room", "previous", "current", "occupants",
                     "days_present", "charged"])
    for room in rooms:
        writer.writerow([room.name, _plain(room.current), "",
                         _plain(room.occupants), "", ""])
    return out.getvalue()
