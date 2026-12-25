"""Offline tests for congress.normalize (pure stdlib, no network)."""

import unittest
from datetime import date

from congress.normalize import (
    AMOUNT_BRACKETS,
    Roster,
    Trade,
    canonical_name,
    enrich,
    load_featured,
    parse_amount,
    parse_date,
    parse_option_detail,
    parse_tx_type,
    prune_cutoff,
    strip_form_text,
    trade_sort_key,
)


class TestOptionDetail(unittest.TestCase):
    def test_full_call(self):
        d = parse_option_detail(
            "Purchased 200 call options with a strike price of $50 "
            "and an expiration date of 3/19/27.")
        self.assertEqual(d, {"type": "call", "strike": 50.0,
                             "expiration": "2027-03-19", "contracts": 200})

    def test_put_with_four_digit_year(self):
        d = parse_option_detail(
            "Sold 5 put options, strike $1,200.50, expires 06/20/2025")
        self.assertEqual(d["type"], "put")
        self.assertEqual(d["strike"], 1200.5)
        self.assertEqual(d["expiration"], "2025-06-20")
        self.assertEqual(d["contracts"], 5)

    def test_partial_disclosure(self):
        # Strike only — still return what the filer gave, nothing invented.
        self.assertEqual(parse_option_detail("call, strike price of $80"),
                         {"type": "call", "strike": 80.0})

    def test_no_detail_is_none(self):
        self.assertIsNone(parse_option_detail("Sold to rebalance the trust."))
        self.assertIsNone(parse_option_detail(None))


class TestAmounts(unittest.TestCase):
    def test_all_legal_brackets_round_trip(self):
        for label, (lo, hi) in AMOUNT_BRACKETS.items():
            got_lo, got_hi, got_label = parse_amount(label)
            self.assertEqual((got_lo, got_hi), (lo, hi), label)
            self.assertEqual(got_label, label)

    def test_dash_and_whitespace_variants(self):
        self.assertEqual(parse_amount("$15,001 – $50,000"),
                         (15001, 50000, "$15,001 - $50,000"))
        self.assertEqual(parse_amount("  $1,001-$15,000 "),
                         (1001, 15000, "$1,001 - $15,000"))

    def test_open_top_bracket_variants(self):
        self.assertEqual(parse_amount("Over $50,000,000"),
                         (50000000, None, "$50,000,000 +"))
        self.assertEqual(parse_amount("$50,000,001 +"),
                         (50000001, None, "$50,000,001 +"))

    def test_or_less_bracket(self):
        self.assertEqual(parse_amount("$15,000 or less"),
                         (0, 15000, "$15,000 or less"))

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parse_amount("see attachment")


class TestTxTypes(unittest.TestCase):
    def test_house_codes(self):
        self.assertEqual(parse_tx_type("P"), ("buy", False))
        self.assertEqual(parse_tx_type("S"), ("sell", False))
        self.assertEqual(parse_tx_type("S (partial)"), ("sell", True))
        self.assertEqual(parse_tx_type("E"), ("exchange", False))

    def test_senate_labels(self):
        self.assertEqual(parse_tx_type("Purchase"), ("buy", False))
        self.assertEqual(parse_tx_type("Sale (Full)"), ("sell", False))
        self.assertEqual(parse_tx_type("Sale (Partial)"), ("sell", True))
        self.assertEqual(parse_tx_type("Exchange"), ("exchange", False))

    def test_unknown_raises(self):
        with self.assertRaises(ValueError):
            parse_tx_type("Gift")


class TestDates(unittest.TestCase):
    def test_us_format(self):
        self.assertEqual(parse_date("05/14/2026"), "2026-05-14")

    def test_iso_passthrough(self):
        self.assertEqual(parse_date("2026-05-14"), "2026-05-14")

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            parse_date("14 May 2026")


class TestNames(unittest.TestCase):
    def test_last_first_reorder(self):
        self.assertEqual(canonical_name("McCaul, Michael T."),
                         "michael t. mccaul")

    def test_honorific_and_suffix_stripped(self):
        self.assertEqual(canonical_name("Hon. Cleo Fields Jr."), "cleo fields")
        self.assertEqual(canonical_name("Senator Tommy Tuberville"),
                         "tommy tuberville")

    def test_whitespace_collapse(self):
        self.assertEqual(canonical_name("  Nancy   Pelosi "), "nancy pelosi")

    def test_comma_suffix_does_not_hijack_reorder(self):
        # Live eFD regression: ", Jr." must not be read as the first name.
        self.assertEqual(canonical_name("A. Mitchell McConnell, Jr."),
                         "a. mitchell mcconnell")
        self.assertEqual(canonical_name("Fields, Cleo, Jr."), "cleo fields")


class TestRoster(unittest.TestCase):
    def setUp(self):
        self.roster = Roster.load()

    def test_alias_hit(self):
        entry = self.roster.find("McCaul, Michael T.")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["name"], "Michael T. McCaul")
        self.assertEqual(entry["party"], "R")

    def test_middle_token_fallback(self):
        entry = self.roster.find("David Howard McCormick")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["state"], "PA")

    def test_chamber_mismatch_is_a_miss(self):
        self.assertIsNone(self.roster.find("Nancy Pelosi", chamber="senate"))

    # A member who moves from the House to the Senate still files House
    # reports for a while (Kevin Hern, OK-1, did in December 2026).
    MOVED = Roster([{"name": "John Smith", "chamber": "senate",
                     "party": "R", "state": "OK"}])

    def test_a_member_who_changed_chamber_is_found_by_name_and_state(self):
        entry = self.MOVED.find("John Smith", chamber="house", state="OK")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["party"], "R")

    def test_another_chamber_needs_the_state(self):
        self.assertIsNone(self.MOVED.find("John Smith", chamber="house"))
        self.assertIsNone(
            self.MOVED.find("John Smith", chamber="house", state="TX"))

    def test_another_chamber_needs_the_full_name(self):
        # The loose match drops middle names. That is too weak to say that a
        # House filer and a senator are one person.
        self.assertIsNotNone(
            self.MOVED.find("John Quincy Smith", chamber="senate"))
        self.assertIsNone(
            self.MOVED.find("John Quincy Smith", chamber="house", state="OK"))

    def test_a_members_own_name_beats_another_members_alias(self):
        # Mark Tedford took Kevin Hern's seat, and the roster listed his name
        # as a spelling of Hern's for three weeks. Same state, same full name:
        # his House trades would have stood on the site as Hern's.
        roster = Roster([
            {"name": "Kevin Hern", "chamber": "senate", "party": "R",
             "state": "OK", "aliases": ["Mark Tedford", "Tedford, Mark"]},
            {"name": "Mark Tedford", "chamber": "house", "party": "R",
             "state": "OK", "aliases": ["Tedford, Mark"]},
        ])
        for raw in ("Mark Tedford", "Tedford, Mark"):
            entry = roster.find(raw, chamber="house", state="OK")
            self.assertEqual(entry["name"], "Mark Tedford")

    def test_unknown_member_is_none(self):
        self.assertIsNone(self.roster.find("Jane Q. Nobody"))

    def test_leading_initial_dropped_on_retry(self):
        # Live eFD regression: "A. Mitchell McConnell, Jr." must reach the
        # "Mitchell McConnell" alias once the leading initial is dropped.
        entry = self.roster.find("A. Mitchell McConnell, Jr.", chamber="senate")
        self.assertIsNotNone(entry)
        self.assertEqual(entry["name"], "Mitch McConnell")

    def test_featured_all_resolve(self):
        for name in load_featured():
            self.assertIsNotNone(self.roster.find(name), name)


def _trade(**kw):
    base = dict(
        id="house:1:0", chamber="house", member="McCaul, Michael T.",
        ticker="NVDA", asset="NVIDIA Corporation", type="buy",
        tx_date="2026-05-14", filing_date="2026-06-20",
        amount_lo=15001, amount_hi=50000,
        amount_label="$15,001 - $50,000", filing_id="1",
        source_url="https://example.gov/1.pdf",
    )
    base.update(kw)
    return Trade(**base)


class TestEnrich(unittest.TestCase):
    def test_roster_fills_and_renames(self):
        t = enrich(_trade(), Roster.load())
        self.assertEqual(t.member, "Michael T. McCaul")
        self.assertEqual((t.party, t.state, t.district), ("R", "TX", "TX-10"))

    def test_miss_keeps_scraped_fields(self):
        t = enrich(_trade(member="Jane Q. Nobody", state="WY", district="WY-0"),
                   Roster.load())
        self.assertEqual(t.member, "Jane Q. Nobody")
        self.assertIsNone(t.party)
        self.assertEqual(t.state, "WY")


class TestStripFormText(unittest.TestCase):
    def test_the_column_heading_leaves_the_name(self):
        for raw, clean in (
            ("Microsoft Corporation - Common $200? Stock",
             "Microsoft Corporation - Common Stock"),
            ("$200? Apple Inc.", "Apple Inc."),
            ("Chubb Limited $200?", "Chubb Limited"),
        ):
            with self.subTest(raw):
                self.assertEqual(strip_form_text(raw), clean)

    def test_any_other_name_is_untouched(self):
        # Two spaces, a trailing dash and a real "$200" all stay as filed.
        for raw in ("ALPHA  BETA FUND -", "Note, $200 par", ""):
            self.assertEqual(strip_form_text(raw), raw)


class TestOrderingAndPruning(unittest.TestCase):
    def test_sort_is_filing_date_desc_then_member(self):
        rows = [
            _trade(id="a", filing_date="2026-06-01", member="Zed").to_dict(),
            _trade(id="b", filing_date="2026-06-20", member="Zed").to_dict(),
            _trade(id="c", filing_date="2026-06-20", member="Abe").to_dict(),
        ]
        rows.sort(key=trade_sort_key)
        self.assertEqual([r["id"] for r in rows], ["c", "b", "a"])

    def test_prune_cutoff_is_jan1_of_previous_year(self):
        self.assertEqual(prune_cutoff(date(2026, 7, 2)), "2025-01-01")


if __name__ == "__main__":
    unittest.main()
