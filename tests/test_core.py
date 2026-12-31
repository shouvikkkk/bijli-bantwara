import unittest
from decimal import Decimal

from bijli_bantwara.core import (InputError, Room, load_rooms, meter_units,
                                 next_rooms_csv, parse_money, split_bill)

D = Decimal


def rooms(*specs):
    return [Room(name=n, previous=D(p), current=D(c), occupants=D(o),
                 days_present=D(d) if d else None)
            for n, p, c, o, d in specs]


class TestParse(unittest.TestCase):
    def test_indian_money(self):
        self.assertEqual(parse_money("Rs 1,00,000"), D("100000"))
        self.assertEqual(parse_money("₹3,240.50"), D("3240.50"))

    def test_bad_money(self):
        with self.assertRaises(InputError):
            parse_money("abc")

    def test_csv_aliases_and_semicolons(self):
        loaded = load_rooms("tenant;old_reading;new_reading\nA;10;25\n")
        self.assertEqual(loaded[0].name, "A")
        self.assertEqual(loaded[0].current, D(25))

    def test_json_input(self):
        loaded = load_rooms('[{"room":"A","previous":1,"current":9}]')
        self.assertEqual(loaded[0].current, D(9))

    def test_duplicate_room_rejected(self):
        with self.assertRaises(InputError):
            load_rooms("room,previous,current\nA,1,2\nA,3,4\n")

    def test_missing_reading_rejected(self):
        with self.assertRaises(InputError):
            load_rooms("room,previous\nA,1\n")


class TestUnits(unittest.TestCase):
    def test_normal(self):
        self.assertEqual(meter_units(D(100), D(160)), (D(60), False))

    def test_rollover(self):
        self.assertEqual(meter_units(D(99980), D(15)), (D(35), True))


class TestSplit(unittest.TestCase):
    def test_common_split_by_person_days(self):
        r = split_bill(rooms(("A", 1200, 1350, 2, 30),
                             ("B", 800, 910, 1, 30),
                             ("C", 450, 520, 3, 15)),
                       D(3240), main_units=D(360))
        self.assertEqual([x.share for x in r.rooms],
                         [D("1470.00"), D("1050.00"), D("720.00")])
        self.assertEqual(r.common_units, D(30))

    def test_shares_sum_exactly_with_awkward_paise(self):
        r = split_bill(rooms(("A", 0, 1, 1, 30), ("B", 0, 1, 1, 30),
                             ("C", 0, 1, 1, 30)),
                       D(100), main_units=D(3))
        self.assertEqual(sum(x.share for x in r.rooms), D(100))
        self.assertEqual(sorted(x.share for x in r.rooms),
                         [D("33.33"), D("33.33"), D("33.34")])

    def test_no_main_units_proportional_with_warning(self):
        r = split_bill(rooms(("A", 0, 300, 1, None), ("B", 0, 100, 1, None)),
                       D(2000))
        self.assertEqual([x.share for x in r.rooms],
                         [D("1500.00"), D("500.00")])
        self.assertTrue(any("No main-meter" in w for w in r.warnings))

    def test_sub_exceeds_main_warns_and_never_overcollects(self):
        r = split_bill(rooms(("A", 0, 300, 1, 30), ("B", 0, 100, 1, 30)),
                       D(1800), main_units=D(360))
        self.assertEqual(sum(x.share for x in r.rooms), D(1800))
        self.assertTrue(any("reading is probably wrong" in w
                            for w in r.warnings))

    def test_flat_rate_overcollection_flagged(self):
        r = split_bill(rooms(("A", 0, 330, 1, 30)), D(3240),
                       main_units=D(360), flat_rate=D(12))
        self.assertEqual(r.flat_collection, D("3960.00"))
        self.assertTrue(any("more than the bill" in w for w in r.warnings))

    def test_rollover_room(self):
        r = split_bill(rooms(("A", 99980, 15, 1, 30)), D(315),
                       main_units=D(35))
        self.assertEqual(r.rooms[0].units, D(35))
        self.assertTrue(any("rollover" in w for w in r.warnings))

    def test_zero_bill_rejected(self):
        with self.assertRaises(InputError):
            split_bill(rooms(("A", 0, 10, 1, 30)), D(0))

    def test_charged_extra_flagged(self):
        rs = rooms(("A", 0, 100, 1, 30))
        rs[0].charged = D(1200)
        r = split_bill(rs, D(900), main_units=D(100))
        self.assertTrue(any("extra" in w for w in r.warnings))


class TestPeriodDays(unittest.TestCase):
    def test_long_cycle_days_accepted(self):
        # DISCOM read the meter late: 45-day cycle, both rooms present
        # all 45 days. Used to be rejected ("days_present must be 1-31").
        rs = load_rooms("room,previous,current,occupants,days_present\n"
                        "A,0,100,1,45\nB,0,100,1,45\n")
        r = split_bill(rs, D(2200), main_units=D(220), period_days=45)
        self.assertEqual(r.period_days, 45)
        self.assertEqual(sum(x.share for x in r.rooms), D(2200))

    def test_february_default_is_28_not_30(self):
        # A present all month (blank), B present 14 days, common 20
        # units at Rs 10 = Rs 200. February weights 28:14, so A pays
        # 133.33 of common, not the 136.36 a 30-day assumption gave.
        rs = rooms(("A", 0, 100, 1, None), ("B", 0, 100, 1, 14))
        r = split_bill(rs, D(2200), main_units=D(220), period_days=28)
        self.assertEqual(r.rooms[0].common_cost, D("133.33"))
        self.assertEqual(r.rooms[1].common_cost, D("66.67"))

    def test_days_more_than_period_rejected(self):
        rs = rooms(("A", 0, 100, 1, 30))
        with self.assertRaises(InputError):
            split_bill(rs, D(1000), main_units=D(100), period_days=28)

    def test_bad_period_rejected(self):
        for bad in (0, 63, "30"):
            with self.assertRaises(InputError):
                split_bill(rooms(("A", 0, 10, 1, 30)), D(100),
                           period_days=bad)

    def test_next_rooms_csv_carries_readings(self):
        rs = load_rooms("room,previous,current,occupants,days_present,charged\n"
                        "Room 1 (Asha),1200,1350,2,30,1500\n"
                        "Room 2,800,910.50,1,30,\n")
        text = next_rooms_csv(rs)
        self.assertIn("Room 1 (Asha),1350,,2,,", text)
        self.assertIn("Room 2,910.5,,1,,", text)
        # Next month: fill current in, the file loads and splits.
        filled = text.replace("1350,,", "1350,1500,").replace(
            "910.5,,", "910.5,1000,")
        r = split_bill(load_rooms(filled), D(2395), main_units=D(239.5))
        self.assertEqual([x.units for x in r.rooms],
                         [D(150), D("89.5")])


if __name__ == "__main__":
    unittest.main()
