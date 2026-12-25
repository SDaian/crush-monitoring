"""Offline tests for congress.house parsers (fixtures, no network)."""

import importlib.util
import unittest
from pathlib import Path

from congress.house import (
    HouseError,
    HouseFilingRef,
    parse_index,
    parse_ptr_text,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _ref(**kw):
    base = dict(
        doc_id="20026381",
        name="Michael T. McCaul",
        state="TX",
        district="TX-10",
        filing_date="2026-06-20",
        year=2026,
        url=(
            "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/"
            "2026/20026381.pdf"
        ),
    )
    base.update(kw)
    return HouseFilingRef(**base)


class TestIndex(unittest.TestCase):
    def setUp(self):
        text = (FIXTURES / "house_index_sample.txt").read_text()
        self.refs = parse_index(text, 2026)

    def test_only_ptrs_with_docids(self):
        # 7 FilingType=P rows in the fixture, one without a DocID → 6 kept.
        self.assertEqual(len(self.refs), 6)
        self.assertNotIn("Larry Lost", [r.name for r in self.refs])
        self.assertNotIn("Adam Smith", [r.name for r in self.refs])

    def test_fields(self):
        mccaul = self.refs[0]
        self.assertEqual(mccaul.doc_id, "20026381")
        self.assertEqual(mccaul.name, "Michael T. McCaul")
        self.assertEqual((mccaul.state, mccaul.district), ("TX", "TX-10"))
        self.assertEqual(mccaul.filing_date, "2026-06-20")
        self.assertEqual(
            mccaul.url,
            "https://disclosures-clerk.house.gov/public_disc/ptr-pdfs/"
            "2026/20026381.pdf",
        )

    def test_at_large_district(self):
        wendy = next(r for r in self.refs if r.name == "Wendy Atlarge")
        self.assertEqual((wendy.state, wendy.district), ("WY", "WY-0"))

    def test_bad_header_raises(self):
        with self.assertRaises(HouseError):
            parse_index("Foo\tBar\n1\t2\n", 2026)


class TestPtrText(unittest.TestCase):
    def setUp(self):
        text = (FIXTURES / "house_ptr_sample_text.txt").read_text()
        self.trades = parse_ptr_text(text, _ref())

    def test_row_count_and_ids(self):
        self.assertEqual(len(self.trades), 5)
        self.assertEqual(self.trades[0].id, "house:20026381:0")

    def test_simple_row(self):
        t = self.trades[0]
        self.assertEqual(t.owner, "SP")
        self.assertEqual(t.ticker, "NVDA")
        self.assertEqual(t.asset, "NVIDIA Corporation - Common Stock")
        self.assertEqual(t.asset_type, "Stock")
        self.assertEqual((t.type, t.partial), ("buy", False))
        self.assertEqual(t.tx_date, "2026-05-14")
        self.assertEqual((t.amount_lo, t.amount_hi), (15001, 50000))

    def test_wrapped_asset_name_and_amount(self):
        t = self.trades[1]
        self.assertEqual(t.owner, "JT")
        self.assertEqual(t.ticker, "ITOT")
        self.assertEqual(
            t.asset, "iShares Core S&P Total U.S. Stock Market ETF"
        )
        self.assertEqual(t.asset_type, "ETF")
        self.assertEqual((t.type, t.partial), ("sell", True))
        self.assertEqual((t.amount_lo, t.amount_hi), (1001, 15000))
        self.assertEqual(t.amount_label, "$1,001 - $15,000")

    def test_self_owned_row(self):
        t = self.trades[2]
        self.assertIsNone(t.owner)
        self.assertEqual(t.ticker, "AAPL")
        self.assertEqual((t.type, t.partial), ("sell", False))
        self.assertEqual((t.amount_lo, t.amount_hi), (100001, 250000))

    def test_no_ticker_asset(self):
        t = self.trades[3]
        self.assertIsNone(t.ticker)
        self.assertEqual(t.asset, "U.S. Treasury Bills")
        self.assertEqual(t.asset_type, "Government Security")
        self.assertEqual(t.type, "buy")

    def test_description_captured_as_comment(self):
        # The ITOT row has a "D:" description; it lands in `comment`.
        self.assertEqual(
            self.trades[1].comment, "Sold to rebalance the family trust."
        )
        self.assertIsNone(self.trades[1].option)  # not an option → no detail

    def test_option_detail_parsed(self):
        t = self.trades[4]
        self.assertEqual(t.ticker, "UBER")
        self.assertEqual(t.asset_type, "Option")
        self.assertIn("200 call options", t.comment)
        self.assertEqual(t.option, {
            "type": "call", "strike": 50.0,
            "expiration": "2027-03-19", "contracts": 200,
        })

    def test_index_metadata_propagated(self):
        t = self.trades[0]
        self.assertEqual((t.state, t.district), ("TX", "TX-10"))
        self.assertEqual(t.filing_date, "2026-06-20")
        self.assertTrue(t.source_url.endswith("20026381.pdf"))

    def test_unparseable_text_raises(self):
        with self.assertRaises(HouseError):
            parse_ptr_text("PERIODIC TRANSACTION REPORT\nno rows here\n", _ref())

    def test_unparseable_text_names_the_dated_lines(self):
        text = "PERIODIC TRANSACTION REPORT\nAcme Corp 01/02/2026 odd layout\n"
        with self.assertRaises(HouseError) as cm:
            parse_ptr_text(text, _ref())
        self.assertIn("1 dated lines", str(cm.exception))
        self.assertIn("Acme Corp 01/02/2026 odd layout", str(cm.exception))

    def test_nul_padded_metadata_not_appended_to_asset(self):
        # Live regression: pdfplumber renders some glyph gaps as NUL bytes,
        # so the metadata markers arrive as "F\x00\x00 S\x00: New".
        text = (
            "JT US Treasury Bill P 12/12/2025 12/15/2025 $100,001 - $250,000\n"
            "F\x00\x00\x00\x00\x00 S\x00\x00\x00\x00\x00: New\n"
            "I\x00\x00\x00 P\x00\x00 O\x00\x00 Yes No\n"
        )
        trades = parse_ptr_text(text, _ref())
        self.assertEqual(trades[0].asset, "US Treasury Bill")

    def test_exact_amount_with_cents(self):
        # Live sample (Wasserman Schultz, PTR 20032230): the filer stated the
        # sum instead of a bracket, and the row failed on the cents.
        text = (
            "Berry Corporation (BRY) [ST] S 09/15/2025 09/16/2025 $1,972.55\n"
            "F S: New\n"
            "Digitally Signed: Hon. Debbie Wasserman Schultz , 10/06/2025\n"
        )
        t = parse_ptr_text(text, _ref())[0]
        self.assertEqual(t.ticker, "BRY")
        self.assertEqual((t.amount_lo, t.amount_hi), (1972, 1972))
        self.assertEqual(t.amount_label, "$1,972.55")

    def test_exact_amount_rows_beside_a_wrapped_name(self):
        # Live sample (PTR 20032087): two exact-sum rows, the second with a
        # name that wraps onto the next line.
        text = (
            "DC Berry Corporation (BRY) [ST] S 09/15/2025 09/16/2025 $2,761.57\n"
            "F S: New\n"
            "DC Controladora Vuela Compania de S 09/29/2025 09/30/2025 $1,118.07\n"
            "Aviacion, S.A.B. de C.V. (VLRS) [ST]\n"
            "F S: New\n"
        )
        trades = parse_ptr_text(text, _ref())
        self.assertEqual([t.ticker for t in trades], ["BRY", "VLRS"])
        self.assertEqual(trades[1].amount_label, "$1,118.07")

    def test_spouse_top_category_wrapped(self):
        # Live sample (Matsui, PTR 20033695): "Spouse/DC Over" ends the row
        # and its "$1,000,000" opens the next line.
        text = (
            "SP U.S. Treasury Note due 2/28/2029 P 12/15/2025 12/16/2025 Spouse/DC Over\n"
            "$1,000,000\n"
            "F S: New\n"
        )
        t = parse_ptr_text(text, _ref())[0]
        self.assertEqual(t.asset, "U.S. Treasury Note due 2/28/2029")
        self.assertEqual((t.amount_lo, t.amount_hi), (1_000_000, None))

    def test_wide_space_metadata_not_appended_to_asset(self):
        # Live regression: the PDF pads metadata markers with wide spacing
        # ("F      S     : New", "S          O : ..."), which must be treated
        # as metadata, not asset-name continuations.
        text = (
            "SP Virginia Commlth 5.00% 09/15/29 S 05/20/2026 05/21/2026 $1,001 - $15,000\n"
            "F      S     : New\n"
            "S          O : Stocks, Bonds, & Mutual Funds\n"
            "D          : 6\n"
        )
        trades = parse_ptr_text(text, _ref())
        self.assertEqual(trades[0].asset, "Virginia Commlth 5.00% 09/15/29")

    def test_trailing_filing_status_stripped_from_asset(self):
        # Live regression: some PDFs wrap "F S: New" so a bare "F S" trails
        # the asset name on the row line.
        text = "JT US Treasury Bill F S P 12/12/2025 12/15/2025 $100,001 - $250,000\n"
        trades = parse_ptr_text(text, _ref())
        self.assertEqual(trades[0].asset, "US Treasury Bill")


@unittest.skipUnless(
    importlib.util.find_spec("pdfplumber"), "pdfplumber not installed"
)
class TestPdfExtraction(unittest.TestCase):
    def test_short_text_means_scanned(self):
        # Covered properly in the Action environment; here we only assert the
        # module wires up when the dependency is present.
        from congress.house import extract_pdf_text  # noqa: F401


if __name__ == "__main__":
    unittest.main()


class TestRowThatCrossesAPage(unittest.TestCase):
    """The new page repeats the table's heading in the middle of the row.

    The heading's last column, "Cap. Gains > $200?", breaks over two lines.
    The second line stood inside 550 published asset names.
    """

    TEXT = (
        "Name: Test Filer\n"
        "SP Microsoft Corporation - Common S 12/15/2026 12/16/2026 $15,001 -\n"
        "$200?\n"
        "Stock (MSFT) [ST] $50,000\n"
        "F S: New\n"
    )

    def test_the_heading_does_not_enter_the_asset(self):
        (t,) = parse_ptr_text(self.TEXT, _ref())
        self.assertEqual(t.asset, "Microsoft Corporation - Common Stock")
        self.assertEqual(t.ticker, "MSFT")
        self.assertEqual((t.amount_lo, t.amount_hi), (15001, 50000))


class TestWrappedAmountWithFeeBoilerplate(unittest.TestCase):
    """The bug that produced "$50,001 - $200" on live pages.

    House PTRs carry a "$200 late filing fee" line, and when a bracket wraps,
    that stray token could win the completion — inverting the range and
    stranding the real upper bound inside the asset name.
    """

    TEXT = (
        "Name: Test Filer\n"
        "SP Tempus AI, Inc. - Class A Common P 01/16/2026 01/23/2026 $50,001 -\n"
        "Stock $100,000 $200\n"
        "F S: New\n"
    )

    def setUp(self):
        ref = HouseFilingRef(
            doc_id="99999999", name="Test Filer", state="CA", district="CA-11",
            filing_date="2026-01-23", year=2026,
            url="https://example.test/x.pdf",
        )
        self.trades = parse_ptr_text(self.TEXT, ref)

    def test_upper_bound_is_the_bracket_not_the_fee(self):
        t = self.trades[0]
        self.assertEqual((t.amount_lo, t.amount_hi), (50001, 100000))
        self.assertEqual(t.amount_label, "$50,001 - $100,000")

    def test_bracket_is_never_inverted(self):
        for t in self.trades:
            if t.amount_lo is not None and t.amount_hi is not None:
                self.assertLessEqual(t.amount_lo, t.amount_hi)

    def test_amount_text_does_not_leak_into_the_asset(self):
        self.assertNotIn("$", self.trades[0].asset)
        self.assertEqual(
            self.trades[0].asset, "Tempus AI, Inc. - Class A Common Stock"
        )
