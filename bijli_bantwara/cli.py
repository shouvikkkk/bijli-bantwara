"""Command line: `python -m bijli_bantwara split rooms.csv --total-bill 3240`"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import (InputError, load_rooms, next_rooms_csv,
                   parse_money, parse_number, split_bill)
from .report import render_json, render_text

TEMPLATE = """room,previous,current,occupants,days_present,charged
Room 1,1200,1350,2,30,
Room 2,800,910,1,30,
Room 3,450,520,3,15,
"""


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="bijli-bantwara",
        description="Split one electricity bill fairly between rooms "
                    "using their sub-meter readings.")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("split", help="split a bill from a rooms CSV/JSON file")
    p.add_argument("file", help="CSV or JSON with room,previous,current")
    p.add_argument("--total-bill", required=True,
                   help="full amount printed on the bill, e.g. 3240 or Rs3,240")
    p.add_argument("--main-units",
                   help="units on the main meter (enables common-area split)")
    p.add_argument("--meter-digits", type=int, default=5,
                   help="digits on sub-meters, for rollover (default 5)")
    p.add_argument("--flat-rate",
                   help="landlord's flat Rs/unit, to check over-collection")
    p.add_argument("--format", choices=["text", "json"], default="text")
    p.add_argument("--out", help="write the report to this file too")
    p.add_argument("--period-days", type=int, default=30,
                   help="days in this billing cycle (28 for February, "
                        "45 if the meter was read late; default 30)")
    p.add_argument("--next-file",
                   help="also write next month's rooms file here, with "
                        "this month's current readings as previous")

    sub.add_parser("template", help="print a blank rooms file to fill in")

    args = parser.parse_args(argv)
    if args.command == "template":
        sys.stdout.write(TEMPLATE)
        return 0
    try:
        rooms = load_rooms(Path(args.file).read_text(encoding="utf-8-sig"))
        result = split_bill(
            rooms,
            total_bill=parse_money(args.total_bill),
            main_units=(parse_number(args.main_units, "main units")
                        if args.main_units else None),
            meter_digits=args.meter_digits,
            flat_rate=(parse_money(args.flat_rate)
                       if args.flat_rate else None),
            period_days=args.period_days,
        )
    except (InputError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    text = render_json(result) if args.format == "json" else render_text(result)
    sys.stdout.write(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if args.next_file:
        try:
            Path(args.next_file).write_text(next_rooms_csv(rooms),
                                            encoding="utf-8")
        except OSError as exc:
            print(f"error: could not write next file: {exc}",
                  file=sys.stderr)
            return 2
        print(f"Next month's file written to {args.next_file} -- "
              "fill in the current readings when the bill comes.",
              file=sys.stderr)
    return 1 if result.warnings else 0


if __name__ == "__main__":
    raise SystemExit(main())
