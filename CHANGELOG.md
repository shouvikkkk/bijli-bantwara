# Changelog

## 0.2.0 — 2026-12-31

- `--period-days N`: the real billing-cycle length (28 for February,
  45 when the DISCOM reads the meter late). Before this, every cycle
  was assumed to be 30 days, so February's common-area split was
  slightly wrong, and a room present for a whole 45-day cycle was
  rejected outright (`days_present must be 1-31`). A room with no
  `days_present` now counts as present the whole period, and
  `days_present` longer than the period is a clear error.
- `--next-file FILE`: writes next month's rooms file with this
  month's current readings as `previous`, so readings are never
  retyped (and mistyped) month to month.
- Report shows the billing period when it is not 30 days; JSON
  output gains `period_days`.

## 0.1.0 — 2026-12-15

- First release: fair split by sub-meter units, common-area share by
  people x days, flat-rate over-collection check, rollover handling,
  shares exact to the paise.
