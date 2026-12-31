# bijli-bantwara

**Split one electricity bill fairly between rooms using their
sub-meter readings — so the shares add up to the bill, not more.**

## The problem

One DISCOM bill arrives for the whole house, but three rooms, a PG
floor, or a few tenants share it, each with a small sub-meter.
Splitting it by hand goes wrong in predictable ways:

- Someone applies the cheap **first slab separately to every room**,
  so the collected money no longer matches the bill.
- The **common-area load** (corridor light, water pump, shared
  fridge) is forgotten — or dumped on whoever complains least.
- A landlord charges a **flat Rs 12/unit** on sub-meters and quietly
  collects more than the actual bill.
- A roommate who left mid-month, or a meter that rolled over from
  99980 to 00015, breaks everyone's notebook maths.

As one tenant guide puts it, electricity is *"one of the most common
reasons for arguments at move-out"*. This tool does the arithmetic
once, in the open, offline — no account, no upload, no API key.

## What it does

You give it one row per room (previous and current sub-meter
reading) plus the bill total. It tells you, in plain words:

- Each room's units and its **own cost** at the fair rate
  (total bill ÷ main-meter units — fixed charge and duty already
  included, so nobody gets the cheap first slab twice).
- The **common-area share**, split by people × days present, so a
  room empty half the month does not pay full common charges.
  (Metered units are never re-prorated — they already reflect who
  was home.)
- A **flat-rate check**: if a flat Rs/unit is being charged, how
  much would be collected against the real bill.
- Warnings when readings look wrong: sub-meters adding up to more
  than the main meter, a rollover, a zero-unit room, or a room
  charged more than its fair share.
- Shares rounded to paise so they **always add up to the bill
  exactly** — no missing rupee, no extra rupee.

## Try it

You need Python 3.10 or newer. Nothing to install.

```bash
python -m bijli_bantwara template > rooms.csv   # blank file to fill
# edit rooms.csv with this month's readings, then:
python -m bijli_bantwara split rooms.csv --total-bill 3240 --main-units 360
```

Your file looks like this (`occupants`, `days_present` and `charged`
are optional; semicolon/tab CSV and JSON also work, and amounts like
`Rs3,240` or `1,00,000` are understood):

```csv
room,previous,current,occupants,days_present,charged
Room 1 (Asha),1200,1350,2,30,1500
Room 2 (Ravi),800,910,1,30,
Room 3 (Meena),450,520,3,15,
```

Running the sample in this repo, also checking a landlord's flat
Rs 12/unit:

```bash
python -m bijli_bantwara split examples/rooms.csv --total-bill 3240 --main-units 360 --flat-rate 12
```

```text
Bijli bantwara -- fair split of one electricity bill

Total bill: Rs 3,240.00
Main meter: 360 units | sub-meters together: 330 units | common area: 30 units
Fair rate: Rs 9.0000 per unit (total bill / main-meter units -- fixed charge and duty already included, so nobody gets the cheap first slab twice)

Room 1 (Asha)      150 units  own Rs 1,350.00  + common Rs 120.00  =  pay Rs 1,470.00   (charged Rs 1,500.00, diff +30.00)
Room 2 (Ravi)      110 units  own   Rs 990.00  + common  Rs 60.00  =  pay Rs 1,050.00
Room 3 (Meena)      70 units  own   Rs 630.00  + common  Rs 90.00  =  pay Rs 720.00

Shares add up to Rs 3,240.00 -- exactly the bill, not a rupee more.
Flat-rate check: Rs 12/unit x 330 sub-meter units = Rs 3,960.00 collected.

Check these:
- At a flat Rs 12/unit on sub-meter units, Rs 3960.00 would be collected against a bill of Rs 3240 -- Rs 720.00 more than the bill.
- Room 1 (Asha): charged Rs 1500, fair share is Rs 1470.00 (Rs 30.00 extra).
```

Meena's room has 3 people but was occupied only 15 days, so its
common share sits between Ravi's and Asha's — that is the
people × days rule doing its job.

## Options

- `--main-units N` — units on the main meter. Without it, the whole
  bill is split in proportion to sub-meter units and the report
  says so plainly.
- `--flat-rate R` — check a landlord's flat Rs/unit against the bill.
- `--meter-digits N` — digits on your sub-meters (default 5), used
  when a meter rolls over past 99999.
- `--period-days N` — days in this billing cycle (default 30). Use
  28 for February, or 45 when the meter was read late: a room with
  no `days_present` counts as present the whole cycle, and
  `days_present` longer than the cycle is rejected instead of
  quietly skewing the common-area split.
- `--next-file FILE` — also write next month's rooms file, with this
  month's current readings already filled in as `previous`. Next
  month you only type the new current readings.
- `--format json` — machine-readable output.
- `--out FILE` — also save the report to a file (handy to paste into
  the house WhatsApp group).

Exit codes: `0` clean split, `1` split done but check the warnings,
`2` the input could not be read.

## How this differs

Slab calculators estimate *a* bill from units; PG-management apps
want accounts and hold your house's data on their server. This is a
single offline file-in, answer-out tool whose one job is a split
everyone in the house can verify: fair rate shown, common load
shown, flat-rate over-collection named, total exact to the paise.

## Honest limitations

- It splits the bill you give it; it does not verify the DISCOM's
  own slab maths. If the bill itself looks wrong, dispute that with
  the DISCOM first.
- Sub-meter accuracy is taken on trust — a faulty sub-meter makes a
  faulty split, though the "sub-meters exceed main meter" warning
  catches the worst cases.
- Common-area splitting by people × days is a fair convention, not
  a law. If your house splits common charges equally per room, set
  every room to 1 occupant and 30 days.

## Tests

```bash
python -m unittest discover -s tests
```

27 tests: Indian money formats, CSV aliases, rollover, exact-paise
sums, common split by person-days, sub-exceeds-main, flat-rate
over-collection, billing-period lengths (February, late readings),
next month's file round-trip, and the CLI end to end.

MIT licensed. Made for houses that would rather split a bill than
argue about one.
