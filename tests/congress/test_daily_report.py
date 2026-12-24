"""Offline tests for congress.daily_report.build_report (pure composition)."""

import json
import os
import re
import unittest
from unittest import mock
from pathlib import Path
from tempfile import TemporaryDirectory

from congress import daily_report
from congress.daily_report import build_report

AI = {
    "NVDA": {"price": 100, "chg_1d": 0.7, "rsi14": 55, "sma20": 90,
             "sma50": 80, "sma200": 70, "chg_1m": 5, "chg_1w": 2},   # Strong Buy
    "MSFT": {"price": 50, "chg_1d": -1.9, "rsi14": 45, "sma20": 55,
             "sma50": 60, "sma200": 70, "chg_1m": -3, "chg_1w": -1},  # Strong Sell
}
NEW_SIGNALS = [{"ticker": "NVDA", "type": "golden_cross",
                "label": "Golden cross (50-day above 200-day)", "asof": "2026-07-07"}]
TRADES = [
    {"member": "Nancy Pelosi", "party": "D", "ticker": "NVDA", "type": "buy",
     "amount_label": "$1,000,001 - $5,000,000", "tx_date": "2026-07-05",
     "filing_date": "2026-07-07"},
    {"member": "Old Filer", "party": "R", "ticker": "AAPL", "type": "sell",
     "amount_label": "$1,001 - $15,000", "tx_date": "2026-05-01",
     "filing_date": "2026-05-02"},  # outside the window
]


class TestBuildReport(unittest.TestCase):
    def setUp(self):
        self.r = build_report(TRADES, AI, NEW_SIGNALS,
                              prev_ratings={"MSFT": "Hold"}, today_iso="2026-07-07")

    def test_sections_present(self):
        md = self.r["markdown"]
        self.assertIn("⭐ Featured stocks", md)
        self.assertIn("🔔 Signals overnight", md)
        self.assertIn("🏛 New disclosures", md)
        self.assertIn("Not investment advice", md)

    def test_html_body(self):
        html = self.r["html"]
        self.assertIn("<table", html)
        self.assertIn("<b>NVDA</b>", html)      # scorecard row
        self.assertIn("Strong Buy", html)        # colored read label
        self.assertIn("Nancy Pelosi", html)      # disclosure in window
        self.assertNotIn("<script", html)        # escaped, no raw injection

    def test_scorecard_ratings(self):
        self.assertEqual(self.r["ratings"]["NVDA"], "Strong Buy")
        self.assertEqual(self.r["ratings"]["MSFT"], "Strong Sell")
        self.assertIn("| NVDA |", self.r["markdown"])

    def test_vote_agreement_reaches_the_payload(self):
        # /report renders from this payload and the email from the same
        # build, so the two can never show a different count.
        row = next(r for r in self.r["payload"]["scorecard"]
                   if r["ticker"] == "NVDA")
        self.assertEqual(row["agree"] + 0, row["agree"])  # present
        self.assertGreater(row["votes"], 0)
        self.assertLessEqual(row["agree"], row["votes"])
        self.assertIn("unanimous", row)

    def test_markdown_carries_the_count_and_the_key(self):
        md = self.r["markdown"]
        self.assertRegex(md, r"\d+ of \d+ votes")
        self.assertIn("how many checks agreed with the read", md)

    def test_the_email_and_the_page_agree_on_every_row(self):
        html = self.r["html"]
        for row in self.r["payload"]["scorecard"]:
            self.assertIn(f"{row['agree']} of {row['votes']} votes", html)

    def test_new_signal_listed(self):
        self.assertIn("Golden cross", self.r["markdown"])

    def test_rating_flip_detected(self):
        # MSFT was "Hold" yesterday, now "Strong Sell" → flip reported.
        self.assertIn("MSFT** rating: Hold → Strong Sell", self.r["markdown"])

    def test_disclosure_window(self):
        md = self.r["markdown"]
        self.assertIn("Nancy Pelosi", md)      # filed 2026-07-07, in window
        self.assertNotIn("Old Filer", md)      # filed 2026-05-02, out of window
        self.assertEqual(self.r["counts"]["disclosures"], 1)

    def test_no_activity_messaging(self):
        r = build_report([], AI, [], prev_ratings=dict(self.r["ratings"]),
                         today_iso="2026-07-07")
        self.assertIn("No new signals or rating changes", r["markdown"])
        self.assertIn("No new stock/option disclosures", r["markdown"])
        self.assertNotIn("bond & muni", r["markdown"])  # no zero-count line

    def test_bond_filings_collapse_to_a_count(self):
        # Ticker-less debt rows drowned the email (one senator's muni
        # ladder is a dozen lines) — the email collapses them to a count
        # that links the /report page, which shows the WHOLE undivided
        # picture (payload carries every row, bonds included).
        bonds = [{"member": "Rick Scott", "party": "R", "ticker": None,
                  "asset": f"Muni Bond {i}", "asset_type": "Municipal Security",
                  "type": "sell", "amount_label": "$100,001 - $250,000",
                  "tx_date": "2026-07-03", "filing_date": "2026-07-06"}
                 for i in range(3)]
        r = build_report(TRADES + bonds, AI, [],
                         prev_ratings=dict(self.r["ratings"]),
                         today_iso="2026-07-07")
        md = r["markdown"]
        self.assertNotIn("Muni Bond", md)               # no bond rows in md
        self.assertIn("plus 3 bond & muni filings", md)  # the count line
        self.assertIn("see the full report", md)         # …linking /report
        self.assertIn("Nancy Pelosi", md)                # equities intact
        self.assertEqual(r["counts"]["disclosures"], 4)  # the whole window
        self.assertEqual(r["counts"]["bonds"], 3)
        self.assertEqual(r["payload"]["bondCount"], 3)
        # The page payload is the full picture; the email showed 1 row.
        self.assertEqual(len(r["payload"]["disclosures"]), 4)
        self.assertEqual(r["payload"]["emailShown"], 1)
        self.assertIn("plus 3 bond &amp; muni filings", r["html"])
        self.assertIn("see the full report", r["html"])
        self.assertNotIn("Muni Bond", r["html"])

    def test_a_row_of_an_amended_filing_says_so_on_every_surface(self):
        # Boozman, 14 June 2025: filed, then amended 25 days later. The rows
        # carry the first date, and the reader saw them once already.
        amended = {"id": "senate:a1:0", "member": "John Boozman", "party": "R",
                   "ticker": "ACN", "type": "sell",
                   "amount_label": "$1,001 - $15,000", "tx_date": "2026-06-20",
                   "filing_date": "2026-06-30", "amended": "2026-07-06"}
        r = build_report(TRADES + [amended], AI, NEW_SIGNALS, prev_ratings={},
                         today_iso="2026-07-07")
        line = next(l for l in r["markdown"].splitlines() if "**ACN**" in l)
        self.assertTrue(line.endswith("· amended 2026-07-06"), line)
        self.assertIn("amended 2026-07-06", r["html"])
        row = next(d for d in r["payload"]["disclosures"] if d["ticker"] == "ACN")
        self.assertEqual(row["amended"], "2026-07-06")
        self.assertEqual(row["filingDate"], "2026-06-30")
        # A filing never amended says nothing about it.
        plain = next(l for l in r["markdown"].splitlines() if "**NVDA**" in l)
        self.assertNotIn("amended", plain)
        nvda = next(d for d in r["payload"]["disclosures"] if d["ticker"] == "NVDA")
        self.assertNotIn("amended", nvda)

    def test_disclosures_lead_the_email(self):
        html = self.r["html"]
        self.assertLess(html.index("New disclosures"),
                        html.index("Technical read"))
        self.assertIn("New disclosures",
                      self.r["markdown"].split("Featured stocks")[0])

    def test_tickered_rows_never_counted_as_bonds(self):
        # is_bond must stay narrow: a tickered row is never a "bond" even
        # with a bond-ish asset type.
        odd = [{"member": "Somebody", "party": "D", "ticker": "BOND",
                "asset": "PIMCO Active Bond ETF", "asset_type": "Municipal Security",
                "type": "buy", "amount_label": "$1,001 - $15,000",
                "tx_date": "2026-07-03", "filing_date": "2026-07-06"}]
        r = build_report(TRADES + odd, AI, [],
                         prev_ratings=dict(self.r["ratings"]),
                         today_iso="2026-07-07")
        self.assertEqual(r["counts"]["bonds"], 0)
        self.assertIn("**BOND** buy", r["markdown"])

    def test_ticker_deep_links(self):
        # Tickers with a public page link back into the site, at the page's
        # own clean address.
        urls = daily_report.ticker_links(
            {"tickers": [{"ticker": "NVDA", "slug": "nvda"}]})
        self.assertEqual(urls["NVDA"], "https://capitolledger.io/tickers/nvda")
        r = build_report(TRADES, AI, NEW_SIGNALS, prev_ratings={},
                         today_iso="2026-07-07", ticker_urls=urls)
        self.assertIn('href="https://capitolledger.io/tickers/nvda"',
                      r["html"].replace("'", '"'))
        # A ticker with no page stays plain text (no link to a 404).
        self.assertNotIn("/tickers/msft", r["html"])

    def test_no_link_carries_a_tracking_tag(self):
        # Tagged addresses leaked onto public pages, Google indexed them as
        # separate pages, and a search visitor on one counted as an email
        # reader (Search Console, Nov 2026). Every surface built from the
        # report must link clean addresses only.
        urls = daily_report.ticker_links(
            {"tickers": [{"ticker": "NVDA", "slug": "nvda"}]})
        r = build_report(TRADES, AI, NEW_SIGNALS, prev_ratings={},
                         today_iso="2026-07-07", ticker_urls=urls)
        for name in ("html", "html_embed", "markdown"):
            self.assertNotIn("utm_", r[name], name)
        self.assertNotIn("utm_", json.dumps(r["payload"]))
        for url in (daily_report.report_url("2026-07-07"),
                    daily_report.REPORT_URL, daily_report.TRACKER_URL):
            self.assertNotIn("?", url)

    def test_embed_variant_for_newsletter_providers(self):
        # Providers wrap content in their own template: a full document would
        # nest two HTML documents and break the styling, and their footer has
        # the real unsubscribe link so ours must not duplicate it.
        full, embed = self.r["html"], self.r["html_embed"]
        self.assertTrue(full.lstrip().startswith("<!DOCTYPE"))
        self.assertNotIn("<!DOCTYPE", embed)
        self.assertNotIn("</html>", embed)
        self.assertIn("Unsubscribe</a>", full)
        self.assertNotIn("Unsubscribe</a>", embed)
        # Same content either way.
        self.assertIn("Nancy Pelosi", embed)
        self.assertIn("Strong Buy", embed)

    def test_digest_has_no_traffic(self):
        # Traffic is delivered in its own email now, not the digest.
        self.assertNotIn("Traffic", self.r["markdown"])
        self.assertNotIn("page views", self.r["html"])



class TestTickerLinkAliases(unittest.TestCase):
    def test_a_folded_ticker_links_to_its_company_page(self):
        links = daily_report.ticker_links({"tickers": [
            {"ticker": "GOOGL", "slug": "googl", "aliases": ["GOOG"]}]},
            site="https://example.test")
        self.assertEqual(links["GOOG"], links["GOOGL"])
        self.assertEqual(links["GOOG"], "https://example.test/tickers/googl")

class TestTrafficEmail(unittest.TestCase):
    TRAFFIC = {"kind": "daily", "total": 1284, "windowDays": 1,
               "pages": [("/", 640)], "memberPages": [("nancy-pelosi", 180)],
               "previous": {"total": 1000, "pages": [("/", 500)],
                            "memberPages": [("nancy-pelosi", 200)]}}

    def test_build_traffic_email(self):
        tr = daily_report.build_traffic_email(
            self.TRAFFIC, "2026-07-24",
            member_names={"nancy-pelosi": "Nancy Pelosi"})
        self.assertEqual(tr["subject"], "📈 Traffic report — 2026-07-24")
        self.assertIn("1,284 page views", tr["markdown"])
        self.assertIn("Nancy Pelosi", tr["markdown"])
        self.assertIn("1,284 page views", tr["html"])
        self.assertNotIn("<script", tr["html"])

    def test_the_two_reports_have_different_subjects(self):
        # Two of these can land on one Monday morning; an inbox showing the
        # same subject twice is one the reader stops opening.
        weekly = {**self.TRAFFIC, "kind": "weekly", "windowDays": 7}
        d = daily_report.build_traffic_email(self.TRAFFIC, "2026-07-24")
        w = daily_report.build_traffic_email(weekly, "2026-07-24")
        self.assertIn("Traffic report", d["subject"])
        self.assertIn("Weekly traffic", w["subject"])
        self.assertNotEqual(d["subject"], w["subject"])

    def test_the_change_is_shown_against_the_period_before(self):
        tr = daily_report.build_traffic_email(self.TRAFFIC, "2026-07-24")
        self.assertIn("+28.4%", tr["markdown"])
        self.assertIn("vs the day before", tr["markdown"])
        self.assertIn("+28.4%", tr["html"])

    def test_without_a_baseline_no_percentage_is_shown(self):
        tr = daily_report.build_traffic_email(
            {**self.TRAFFIC, "previous": None}, "2026-07-24")
        self.assertIn("1,284 page views", tr["markdown"])
        # Match the delta's own shape, not a bare "%": the HTML is full of
        # width="100%" table attributes.
        delta = re.compile(r"[+-]\d+\.\d%")
        self.assertIsNone(delta.search(tr["markdown"]))
        self.assertIsNone(delta.search(tr["html"]))
        self.assertNotIn("vs the day before", tr["markdown"])


class TestTrafficSchedule(unittest.TestCase):
    """Daily every morning, weekly on Monday as well."""

    def test_a_weekday_sends_only_the_daily(self):
        # 2026-07-24 is a Friday.
        self.assertEqual(daily_report.traffic_periods("2026-07-24"), ["daily"])

    def test_monday_sends_both(self):
        # 2026-07-27 is a Monday.
        self.assertEqual(daily_report.traffic_periods("2026-07-27"),
                         ["daily", "weekly"])

    def test_sunday_sends_only_the_daily(self):
        self.assertEqual(daily_report.traffic_periods("2026-07-26"), ["daily"])

    def test_a_period_with_no_data_sends_nothing(self):
        with mock.patch.object(daily_report.analytics, "period_summary",
                               return_value=None), \
             mock.patch.object(daily_report, "send_email") as send:
            failed = daily_report.send_traffic_emails("2026-07-27")
        self.assertEqual(failed, 0)
        send.assert_not_called()

    def test_monday_sends_two_emails_when_both_have_data(self):
        with mock.patch.object(daily_report.analytics, "period_summary",
                               side_effect=lambda k, d: {**self.SUMMARY,
                                                         "kind": k}), \
             mock.patch.object(daily_report, "send_email") as send:
            for outcome, failed in ((True, 0), (None, 0), (False, 2)):
                send.reset_mock()
                send.return_value = outcome
                self.assertEqual(
                    daily_report.send_traffic_emails("2026-07-27"), failed)
                self.assertEqual(send.call_count, 2)

    SUMMARY = {"windowDays": 7, "total": 10, "pages": [], "memberPages": [],
               "previous": None}


class TestMainDelivery(unittest.TestCase):
    """Exercise main() with the two email paths and the files stubbed."""

    def setUp(self):
        self._d = TemporaryDirectory()
        base = Path(self._d.name)
        (base / "trades.json").write_text(json.dumps({"trades": []}))
        (base / "ai.json").write_text(json.dumps(
            {"tickers": {}, "meta": {"new_signals": []}}))
        self.state = base / "state.json"
        self._orig = (daily_report.TRADES_JSON, daily_report.AI_JSON,
                      daily_report.STATE_JSON, daily_report.REPORT_JSON,
                      daily_report.REPORTS_DIR, daily_report.HOLDINGS_JSON,
                      daily_report.send_email, daily_report.buttondown.send)
        daily_report.TRADES_JSON = base / "trades.json"
        daily_report.AI_JSON = base / "ai.json"
        daily_report.STATE_JSON = self.state
        # main() publishes the web edition too — point it at the temp dir so a
        # test run never overwrites the repo's real landing/src/data/report.json.
        self.report_json = base / "report.json"
        daily_report.REPORT_JSON = self.report_json
        # ... and the dated archive dir, for the same reason.
        self.reports_dir = base / "reports"
        daily_report.REPORTS_DIR = self.reports_dir
        # Missing file → no coverage section; gap tests write their own.
        daily_report.HOLDINGS_JSON = base / "holdings.json"
        # The two deliveries: the owner's email and the subscriber broadcast.
        # Each test may make one of them fail.
        self.sent = []          # (subject, plain text, html)
        self.broadcasts = []    # (subject, html)
        self.email_ok = True
        self.broadcast_ok = True

        def fake_email(subject, text, html):
            self.sent.append((subject, text, html))
            return self.email_ok

        def fake_broadcast(subject, html):
            self.broadcasts.append((subject, html))
            return self.broadcast_ok
        daily_report.send_email = fake_email
        daily_report.buttondown.send = fake_broadcast
        # The report needs nothing from GitHub: no repository, no token.
        for k in ("REPO", "GH_TOKEN", "GITHUB_TOKEN", "GITHUB_REPOSITORY"):
            os.environ.pop(k, None)

    def tearDown(self):
        (daily_report.TRADES_JSON, daily_report.AI_JSON,
         daily_report.STATE_JSON, daily_report.REPORT_JSON,
         daily_report.REPORTS_DIR, daily_report.HOLDINGS_JSON,
         daily_report.send_email, daily_report.buttondown.send) = self._orig
        self._d.cleanup()

    @staticmethod
    def _today():
        from datetime import datetime, timezone
        return datetime.now(timezone.utc).date().isoformat()

    def test_delivers_to_the_owner_and_to_the_subscribers(self):
        self.assertEqual(daily_report.main(), 0)
        subject = f"📋 Morning report — {self._today()}"
        self.assertEqual([m[0] for m in self.sent], [subject])
        self.assertEqual([b[0] for b in self.broadcasts], [subject])
        saved = json.loads(self.state.read_text())
        self.assertEqual(saved["date"], self._today())

    def test_the_report_opens_no_github_issue(self):
        # Until 10 Nov 2026 each report also opened a dated issue. It was a
        # third copy, and the only reason the report called GitHub at all.
        from urllib import request

        def no_network(*a, **k):
            raise AssertionError("the report must not call the network")
        with mock.patch.object(request, "urlopen", no_network):
            self.assertEqual(daily_report.main(), 0)
        self.assertTrue(self.sent)                       # and still delivers
        self.assertFalse(hasattr(daily_report, "_gh"))
        self.assertNotIn("issue_number", json.loads(self.state.read_text()))

    def test_a_broadcast_alone_counts_as_delivered(self):
        # The owner's email is down and the subscribers got theirs. If that
        # day is not recorded, the next run sends it to every one of them
        # again. The exit code still says that one copy failed.
        self.email_ok = False
        self.assertEqual(daily_report.main(), 1)
        self.assertEqual(json.loads(self.state.read_text())["date"], self._today())
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual(len(self.broadcasts), 1)        # not sent twice

    def test_the_owner_copy_alone_counts_as_delivered(self):
        self.broadcast_ok = False
        self.assertEqual(daily_report.main(), 1)
        self.assertEqual(json.loads(self.state.read_text())["date"], self._today())
        self.assertTrue(self.report_json.exists())

    def test_a_copy_that_is_not_configured_is_not_a_failure(self):
        self.broadcast_ok = None                         # no Buttondown key
        self.assertEqual(daily_report.main(), 0)
        self.assertTrue(self.report_json.exists())
        self.state.unlink()
        self.email_ok = None                             # and no SMTP either
        self.assertEqual(daily_report.main(), 0)
        self.assertFalse(self.state.exists())

    def test_a_failed_traffic_email_reaches_the_exit_code(self):
        # Also on a quiet day, when the traffic email is the only one due.
        with mock.patch.object(daily_report, "send_traffic_emails", return_value=1):
            self.assertEqual(daily_report.main(), 1)
            self.state.write_text(json.dumps(
                {**json.loads(self.state.read_text()), "date": "2026-01-01"}))
            with mock.patch.object(daily_report, "whats_new", return_value=[]):
                self.assertEqual(daily_report.main(), 1)
        self.assertEqual(len(self.sent), 1)              # the digest, once

    def test_nothing_delivered_records_nothing_and_the_next_run_retries(self):
        self.email_ok = self.broadcast_ok = False
        self.assertEqual(daily_report.main(), 1)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.report_json.exists())      # /report: last SENT
        self.assertFalse((self.reports_dir / f"{self._today()}.json").exists())
        self.email_ok = self.broadcast_ok = True
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual(len(self.sent), 2)              # tried again
        self.assertEqual(json.loads(self.state.read_text())["date"], self._today())

    def test_writes_report_json_for_the_web_page(self):
        daily_report.main()
        payload = json.loads(self.report_json.read_text())
        for key in ("date", "scorecard", "signals", "flips", "disclosures"):
            self.assertIn(key, payload)

    def test_idempotent_same_day(self):
        # A report already recorded for today → main() must not send again.
        self.state.write_text(json.dumps({"date": self._today(), "ratings": {}}))
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual((self.sent, self.broadcasts), ([], []))

    def test_a_second_run_on_one_day_sends_nothing(self):
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual((len(self.sent), len(self.broadcasts)), (1, 1))

    def test_the_day_the_change_ships_does_not_send_twice(self):
        # The state file written by the last run before the issue was removed
        # still carries its number. Today's date alone must hold the guard.
        self.state.write_text(json.dumps(
            {"date": self._today(), "issue_number": 1155, "ratings": {}}))
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual((self.sent, self.broadcasts), ([], []))

    def test_force_overrides_idempotency(self):
        self.state.write_text(json.dumps({"date": self._today(), "ratings": {}}))
        os.environ["REPORT_FORCE"] = "true"
        try:
            daily_report.main()
        finally:
            os.environ.pop("REPORT_FORCE", None)
        self.assertTrue(self.sent)  # sent anyway


class TestEmail(unittest.TestCase):
    def setUp(self):
        self._smtp = daily_report.smtplib.SMTP
        self.sent = []

        class FakeSMTP:
            def __init__(s, host, port, timeout=None):
                s.host = host
            def __enter__(s):
                return s
            def __exit__(s, *a):
                return False
            def starttls(s, context=None):
                pass
            def login(s, u, p):
                s.creds = (u, p)
            def send_message(s, msg):
                self.sent.append(msg)
        daily_report.smtplib.SMTP = FakeSMTP
        for k in ("SMTP_USER", "SMTP_PASS", "SMTP_HOST", "SMTP_PORT",
                  "REPORT_EMAIL_TO", "REPORT_EMAIL_FROM"):
            os.environ.pop(k, None)

    def tearDown(self):
        daily_report.smtplib.SMTP = self._smtp
        for k in ("SMTP_USER", "SMTP_PASS", "SMTP_HOST", "SMTP_PORT",
                  "REPORT_EMAIL_TO", "REPORT_EMAIL_FROM"):
            os.environ.pop(k, None)

    def test_no_creds_skips(self):
        self.assertFalse(daily_report.send_email("s", "t", "<p>h</p>"))
        self.assertEqual(self.sent, [])

    def test_sends_with_creds(self):
        os.environ["SMTP_USER"] = "me@gmail.com"
        os.environ["SMTP_PASS"] = "app-pw"
        os.environ["REPORT_EMAIL_TO"] = "you@example.com"
        self.assertTrue(daily_report.send_email("Subj", "text", "<p>html</p>"))
        self.assertEqual(len(self.sent), 1)
        msg = self.sent[0]
        self.assertEqual(msg["To"], "you@example.com")
        self.assertEqual(msg["From"], "me@gmail.com")
        self.assertEqual(msg["Subject"], "Subj")
        # multipart: has an HTML alternative
        self.assertTrue(any(p.get_content_type() == "text/html"
                            for p in msg.walk()))

    def test_from_defaults_to_login_but_can_be_overridden(self):
        os.environ["SMTP_USER"] = "me@gmail.com"
        os.environ["SMTP_PASS"] = "pw"
        daily_report.send_email("s", "t", "<p>h</p>")
        self.assertEqual(self.sent[0]["From"], "me@gmail.com")
        os.environ["REPORT_EMAIL_FROM"] = "daily@capitolledger.io"
        try:
            daily_report.send_email("s", "t", "<p>h</p>")
            self.assertEqual(self.sent[1]["From"], "daily@capitolledger.io")
        finally:
            os.environ.pop("REPORT_EMAIL_FROM", None)

    def test_defaults_recipient_to_user(self):
        os.environ["SMTP_USER"] = "solo@gmail.com"
        os.environ["SMTP_PASS"] = "pw"
        daily_report.send_email("s", "t", "<p>h</p>")
        self.assertEqual(self.sent[0]["To"], "solo@gmail.com")


if __name__ == "__main__":
    unittest.main()


class TestButtondown(unittest.TestCase):
    """The subscriber broadcast: gated, pure payload, never fatal."""

    def setUp(self):
        from congress import buttondown
        self.bd = buttondown
        os.environ.pop(buttondown.ENV_KEY, None)

    def tearDown(self):
        os.environ.pop(self.bd.ENV_KEY, None)

    def test_skips_without_key(self):
        self.assertFalse(self.bd.configured())
        # None, not False: the exit code must tell "no key" from "refused".
        self.assertIsNone(self.bd.send("Subj", "<p>hi</p>"))

    def test_payload_shape(self):
        p = self.bd.build_payload("Morning report", "<p>hi</p>")
        self.assertEqual(p["subject"], "Morning report")
        self.assertEqual(p["body"], "<p>hi</p>")
        self.assertEqual(p["email_type"], "public")
        # Must ask to SEND — an implicit draft returns 201 and mails nobody.
        self.assertEqual(p["status"], "about_to_send")

    def test_sends_the_confirmation_header(self):
        # Without X-Buttondown-Live-Dangerously the API refuses to send:
        # 400 sending_requires_confirmation. Lock the header in.
        import urllib.request
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}

            class R:
                status = 201
                def read(self): return b'{"status": "about_to_send"}'
                def __enter__(self): return self
                def __exit__(self, *a): return False
            return R()

        orig = urllib.request.urlopen
        urllib.request.urlopen = fake_urlopen
        try:
            self.bd._post({"subject": "s"}, "key123")
        finally:
            urllib.request.urlopen = orig
        self.assertEqual(captured["headers"].get("X-buttondown-live-dangerously".lower()),
                         "true")
        # And the key is sent as a Token, never in the URL.
        self.assertEqual(captured["headers"].get("authorization"), "Token key123")

    def test_api_failure_is_not_fatal(self):
        os.environ[self.bd.ENV_KEY] = "k"
        orig = self.bd._post
        try:
            def boom(payload, key):
                raise OSError("network down")
            self.bd._post = boom
            self.assertFalse(self.bd.send("Subj", "<p>hi</p>"))  # no raise
        finally:
            self.bd._post = orig

    def test_success(self):
        os.environ[self.bd.ENV_KEY] = "k"
        orig = self.bd._post
        seen = {}
        try:
            def ok(payload, key):
                seen.update(payload=payload, key=key)
                return 201, '{"status": "about_to_send", "id": "abc12345"}'
            self.bd._post = ok
            self.assertTrue(self.bd.send("Subj", "<p>hi</p>"))
            self.assertEqual(seen["key"], "k")
            self.assertEqual(seen["payload"]["subject"], "Subj")
        finally:
            self.bd._post = orig


class TestReportArchive(TestMainDelivery):
    """The dated archive written alongside report.json."""

    def test_dated_copy_and_index_written(self):
        self.assertEqual(daily_report.main(), 0)
        import json as _json
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date().isoformat()
        dated = self.reports_dir / f"{today}.json"
        self.assertTrue(dated.exists())
        payload = _json.loads(dated.read_text())
        current = _json.loads(self.report_json.read_text())
        # Same payload as report.json — the permalink can't disagree with
        # what went out.
        self.assertEqual(payload["date"], current["date"])
        self.assertEqual(payload["disclosures"], current["disclosures"])
        index = _json.loads((self.reports_dir / "_index.json").read_text())
        self.assertEqual(index["reports"][0]["date"], today)

    def test_rerun_same_day_does_not_duplicate_index(self):
        import os as _os
        self.assertEqual(daily_report.main(), 0)
        _os.environ["REPORT_FORCE"] = "true"
        try:
            self.assertEqual(daily_report.main(), 0)
        finally:
            _os.environ.pop("REPORT_FORCE", None)
        import json as _json
        index = _json.loads((self.reports_dir / "_index.json").read_text())
        self.assertEqual(len(index["reports"]), 1)

    def test_email_links_the_dated_permalink(self):
        from datetime import datetime, timezone
        today = datetime.now(timezone.utc).date().isoformat()
        self.assertIn(f"/report/{today}", daily_report.report_url(today))


class TestHoldingsGaps(unittest.TestCase):
    def _holdings(self, reason, name="Alan Armstrong"):
        return {"holdings": {name: {"available": reason == "ok",
                                    "reason": reason}}}

    def test_needs_review_reasons_are_gaps(self):
        gaps = daily_report.holdings_gaps(self._holdings("scanned_no_text"))
        self.assertTrue(any(g.startswith("Alan Armstrong — ") for g in gaps))

    def test_ok_and_correct_data_reasons_are_not_gaps(self):
        for reason in ("ok", "no_individual_equities", "unsupported_chamber"):
            gaps = daily_report.holdings_gaps(self._holdings(reason))
            self.assertFalse(any("Alan Armstrong" in g for g in gaps), reason)

    def test_unfetched_featured_member_is_a_gap(self):
        gaps = daily_report.holdings_gaps({"holdings": {}})
        self.assertIn("Alan Armstrong — not fetched yet", gaps)

    def test_gaps_reach_email_and_markdown(self):
        r = daily_report.build_report(
            [], {}, [], {}, "2026-08-02",
            coverage_gaps=["Alan Armstrong — scanned report"])
        self.assertIn("Holdings coverage", r["markdown"])
        self.assertIn("Alan Armstrong", r["markdown"])
        self.assertIn("Holdings we could not parse", r["html"])

    def test_paused_source_leads_email_and_markdown(self):
        r = daily_report.build_report(
            [], {}, [], {}, "2026-10-28",
            paused=[{"label": "Senate", "since": "2026-10-27",
                     "newest": "2026-10-22"}])
        self.assertIn("Data paused", r["markdown"])
        self.assertLess(r["markdown"].index("Data paused"),
                        r["markdown"].index("## 🏛 New disclosures"))
        self.assertIn("newest Senate filing shown is 2026-10-22", r["html"])

    def test_no_pause_renders_no_section(self):
        r = daily_report.build_report([], {}, [], {}, "2026-10-28")
        self.assertNotIn("Data paused", r["markdown"])
        self.assertNotIn("Data paused", r["html"])

    def test_clean_day_renders_no_coverage_section(self):
        r = daily_report.build_report([], {}, [], {}, "2026-08-02",
                                      coverage_gaps=[])
        self.assertNotIn("Holdings coverage", r["markdown"])
        self.assertNotIn("Holdings we could not parse", r["html"])


class TestWhatsNew(unittest.TestCase):
    """The quiet-day rule: send only when the picture actually moved."""

    BASE = {"date": "2026-08-08", "market_date": "2026-08-07",
            "trades_total": 100, "last_filing_date": "2026-08-08"}
    SAME = {"market_date": "2026-08-07", "trades_total": 100,
            "last_filing_date": "2026-08-08"}

    def test_a_closed_market_and_no_filing_is_quiet(self):
        self.assertEqual(daily_report.whats_new(self.BASE, self.SAME), [])

    def test_a_new_close_sends(self):
        now = dict(self.SAME, market_date="2026-08-10")
        self.assertIn("new market close (2026-08-10)",
                      daily_report.whats_new(self.BASE, now))

    def test_new_filings_send(self):
        now = dict(self.SAME, trades_total=103,
                   last_filing_date="2026-08-09")
        self.assertIn("3 newly disclosed trades",
                      daily_report.whats_new(self.BASE, now))

    def test_a_reparse_that_keeps_the_count_still_sends(self):
        # --reparse-invalid can replace rows one for one. The count holds but
        # the record changed, so the report must go out.
        now = dict(self.SAME, last_filing_date="2026-08-09")
        self.assertEqual(daily_report.whats_new(self.BASE, now),
                         ["the disclosure record changed"])

    def test_a_missing_baseline_always_sends(self):
        self.assertEqual(daily_report.whats_new({}, self.SAME), ["first run"])
        self.assertEqual(
            daily_report.whats_new({"date": "2026-08-08"}, self.SAME),
            ["first run"])

    def test_an_empty_market_date_never_reads_as_news(self):
        # A price-source outage leaves no bar date. That is missing data, not
        # a new close — it must not trigger a send on its own.
        now = dict(self.SAME, market_date="")
        self.assertEqual(daily_report.whats_new(self.BASE, now), [])

    def test_market_date_is_the_latest_bar(self):
        self.assertEqual(daily_report.market_date(
            {"NVDA": {"asof_date": "2026-08-06"},
             "MSFT": {"asof_date": "2026-08-07"}}), "2026-08-07")
        self.assertEqual(daily_report.market_date({}), "")

    def test_fingerprint_reads_the_data(self):
        fp = daily_report.fingerprint(TRADES, {"NVDA": {"asof_date": "2026-08-07"}})
        self.assertEqual(fp, {"market_date": "2026-08-07", "trades_total": 2,
                              "last_filing_date": "2026-07-07"})


class TestQuietDayDelivery(TestMainDelivery):
    """main() on a weekend: no email, no broadcast, and nothing changes."""

    def _quiet(self):
        """Seed yesterday's state with today's exact fingerprint."""
        from datetime import date as _date, datetime, timedelta, timezone
        today = datetime.now(timezone.utc).date()
        trades = [{"member": "A", "ticker": "NVDA", "type": "buy",
                   "filing_date": today.isoformat(),
                   "amount_label": "$1,001 - $15,000"}]
        daily_report.TRADES_JSON.write_text(json.dumps({"trades": trades}))
        daily_report.AI_JSON.write_text(json.dumps(
            {"tickers": {"NVDA": dict(AI["NVDA"], asof_date="2026-08-07")},
             "meta": {"new_signals": []}}))
        self.state.write_text(json.dumps({
            "date": (today - timedelta(days=1)).isoformat(),
            "ratings": {"NVDA": "Strong Buy"},
            "market_date": "2026-08-07", "trades_total": 1,
            "last_filing_date": today.isoformat()}))
        return today

    def test_quiet_day_sends_nothing(self):
        self._quiet()
        self.assertEqual(daily_report.main(), 0)
        self.assertEqual((self.sent, self.broadcasts), ([], []))

    def test_quiet_day_leaves_the_page_alone(self):
        # /report is the last edition that WENT OUT. A quiet day used to
        # rewrite it under the new date with an emptied list (8 Nov 2026).
        self._quiet()
        self.report_json.write_text('{"date": "the last edition sent"}\n')
        daily_report.main()
        self.assertEqual(self.report_json.read_text(),
                         '{"date": "the last edition sent"}\n')

    def test_quiet_day_creates_no_page_file(self):
        self._quiet()
        daily_report.main()
        self.assertFalse(self.report_json.exists())

    def test_quiet_day_writes_no_permalink(self):
        today = self._quiet()
        daily_report.main()
        self.assertFalse((self.reports_dir / f"{today.isoformat()}.json").exists())

    def test_quiet_day_leaves_the_state_alone(self):
        today = self._quiet()
        before = self.state.read_text()
        daily_report.main()
        # The fingerprint must keep describing the last DELIVERED report, and
        # the date must stay yesterday's so the next run re-asks the question.
        self.assertEqual(self.state.read_text(), before)
        self.assertNotEqual(json.loads(before)["date"], today.isoformat())

    def test_force_sends_on_a_quiet_day(self):
        self._quiet()
        os.environ["REPORT_FORCE"] = "true"
        try:
            daily_report.main()
        finally:
            os.environ.pop("REPORT_FORCE", None)
        self.assertTrue(self.sent and self.broadcasts)

    def test_a_new_filing_sends(self):
        today = self._quiet()
        trades = json.loads(daily_report.TRADES_JSON.read_text())["trades"]
        trades.append({"member": "B", "ticker": "MSFT", "type": "sell",
                       "filing_date": today.isoformat(),
                       "amount_label": "$1,001 - $15,000"})
        daily_report.TRADES_JSON.write_text(json.dumps({"trades": trades}))
        daily_report.main()
        self.assertTrue(self.sent and self.broadcasts)

    STALE = [{"ticker": "NVDA", "type": "golden_cross",
              "label": "Golden cross (50-day above 200-day)",
              "asof": "2026-08-07"}]

    def _with_signals(self, asof):
        daily_report.AI_JSON.write_text(json.dumps(
            {"tickers": {"NVDA": dict(AI["NVDA"], asof_date=asof)},
             "meta": {"new_signals": self.STALE}}))

    def _add_a_filing(self, today):
        trades = json.loads(daily_report.TRADES_JSON.read_text())["trades"]
        trades.append({"member": "B", "ticker": "MSFT", "type": "sell",
                       "filing_date": today.isoformat(),
                       "amount_label": "$1,001 - $15,000"})
        daily_report.TRADES_JSON.write_text(json.dumps({"trades": trades}))

    def test_a_filing_only_send_repeats_no_signal(self):
        # The 9 Nov 2026 defect: a Monday report sent for new filings carried
        # Saturday's "overnight" signals again, because the indicators run
        # was skipped and its file still listed them.
        today = self._quiet()
        self._with_signals("2026-08-07")      # the close already reported
        self._add_a_filing(today)
        daily_report.main()
        payload = json.loads(self.report_json.read_text())
        self.assertEqual(payload["signals"], [])
        self.assertEqual(payload["counts"]["new_signals"], 0)
        subject, text, html = self.sent[0]
        self.assertNotIn("Golden cross", text)
        self.assertNotIn("Golden cross", html)
        self.assertNotIn("Golden cross", self.broadcasts[0][1])

    def test_a_new_close_carries_its_signals(self):
        self._quiet()
        self._with_signals("2026-08-10")      # a close the reader has not seen
        daily_report.main()
        payload = json.loads(self.report_json.read_text())
        self.assertEqual([s["ticker"] for s in payload["signals"]], ["NVDA"])
        self.assertEqual(payload["counts"]["new_signals"], 1)

    def test_a_delivered_report_records_the_fingerprint(self):
        self._quiet()
        daily_report.AI_JSON.write_text(json.dumps(
            {"tickers": {"NVDA": dict(AI["NVDA"], asof_date="2026-08-10")},
             "meta": {"new_signals": []}}))
        daily_report.main()
        saved = json.loads(self.state.read_text())
        self.assertEqual(saved["market_date"], "2026-08-10")
        self.assertEqual(saved["trades_total"], 1)


MARKET = {"label": "S&P 500 volatility", "level": 18.5, "chg_1d": 2.5,
          "band": "normal", "bandLabel": "Normal", "asofDate": "2026-07-07",
          "note": "Annualised 20-day realized volatility of the S&P 500, "
                  "computed from daily closes. Our own reading, not the VIX.",
          "bandNote": "Bands are our own convention, not an official "
                      "classification."}


class TestMarketContext(unittest.TestCase):
    """The market reading is context on every surface — and never a vote."""

    def setUp(self):
        self.r = build_report(TRADES, AI, NEW_SIGNALS, prev_ratings={},
                              today_iso="2026-07-07", market_reading=MARKET)

    def test_markdown_carries_the_reading_and_its_label(self):
        md = self.r["markdown"]
        self.assertIn("S&P 500 volatility 18.5 (+2.5 pts) — normal", md)
        self.assertIn("Our own reading, not the VIX.", md)

    def test_email_carries_the_strip(self):
        html = self.r["html"]
        self.assertIn("S&amp;P 500 volatility 18.5", html)
        self.assertIn("Normal", html)
        self.assertIn("Bands are our own convention", html)

    def test_the_web_payload_carries_it_so_report_matches_the_email(self):
        self.assertEqual(self.r["payload"]["market"], MARKET)

    def test_no_reading_renders_no_line(self):
        plain = build_report(TRADES, AI, NEW_SIGNALS, prev_ratings={},
                             today_iso="2026-07-07")
        self.assertNotIn("volatility", plain["markdown"].lower())
        self.assertNotIn("S&amp;P 500 volatility", plain["html"])
        self.assertIsNone(plain["payload"]["market"])

    def test_it_does_not_change_a_single_rating(self):
        # ai_score is a per-stock tally. A market-wide input would flip every
        # ticker at once and the rating-flip diff would stop meaning anything.
        plain = build_report(TRADES, AI, NEW_SIGNALS, prev_ratings={},
                             today_iso="2026-07-07")
        self.assertEqual(self.r["ratings"], plain["ratings"])


class TestMarketFromTheIndicatorsFile(TestMainDelivery):
    def test_main_reads_the_reading_written_by_the_indicators_run(self):
        daily_report.AI_JSON.write_text(json.dumps(
            {"tickers": {}, "meta": {"new_signals": []}, "market": MARKET}))
        daily_report.main()
        self.assertEqual(
            json.loads(self.report_json.read_text())["market"], MARKET)


class TestReportedMemory(unittest.TestCase):
    """"New disclosure" means "not told to you yet", not "filed recently".

    A three-day filing-date window dropped anything ingested late. Pelosi's
    21 August filing (BE + INTC, $3M-$12M of brackets) reached the data on
    the 25th: too new to be ingested on the 23rd, too old to clear the
    cutoff on the 25th. It would never have been reported.
    """

    def trade(self, tid, filed, member="Nancy Pelosi", ticker="BE"):
        return {"id": tid, "member": member, "party": "D", "ticker": ticker,
                "type": "buy", "amount_label": "$1,001 - $15,000",
                "tx_date": filed, "filing_date": filed}

    def report(self, trades, reported=None, today="2026-08-25"):
        return build_report(trades, AI, [], {}, today,
                            reported_ids=reported)

    def members(self, r):
        return [d["member"] for d in r["payload"]["disclosures"]]

    def test_a_late_ingested_filing_is_still_reported(self):
        # Filed 4 days ago — the old 3-day window would have missed it.
        r = self.report([self.trade("t1", "2026-08-21")], reported=[])
        self.assertEqual(self.members(r), ["Nancy Pelosi"])

    def test_an_already_reported_filing_is_not_resent(self):
        r = self.report([self.trade("t1", "2026-08-21")], reported=["t1"])
        self.assertEqual(self.members(r), [])

    def test_the_memory_carries_forward(self):
        trades = [self.trade("t1", "2026-08-21"), self.trade("t2", "2026-08-24")]
        first = self.report(trades, reported=[])
        self.assertEqual(len(first["payload"]["disclosures"]), 2)
        second = self.report(trades, reported=first["reported_ids"])
        self.assertEqual(second["payload"]["disclosures"], [])

    def test_ids_outside_the_lookback_are_forgotten(self):
        # Keeps report_state.json from growing without bound.
        trades = [self.trade("t1", "2026-08-24")]
        r = self.report(trades, reported=["t1", "ancient-id"])
        self.assertEqual(r["reported_ids"], ["t1"])

    def test_a_filing_older_than_the_lookback_is_never_new(self):
        r = self.report([self.trade("t1", "2026-01-01")], reported=[])
        self.assertEqual(self.members(r), [])


class TestUnreportedSignals(unittest.TestCase):
    SIG = [{"ticker": "ROK", "label": "RSI crossed below 30 (oversold)",
            "asof": "2026-11-06"}]

    def test_the_close_already_reported_has_no_news(self):
        self.assertEqual(daily_report.unreported_signals(
            self.SIG, {"market_date": "2026-11-06"},
            {"market_date": "2026-11-06"}), [])

    def test_a_newer_close_reports_them(self):
        self.assertEqual(daily_report.unreported_signals(
            self.SIG, {"market_date": "2026-11-05"},
            {"market_date": "2026-11-06"}), self.SIG)

    def test_no_baseline_reports_them(self):
        # A first run, or a state written before the fingerprint existed.
        self.assertEqual(daily_report.unreported_signals(
            self.SIG, {}, {"market_date": "2026-11-06"}), self.SIG)

    def test_no_market_date_is_never_a_match(self):
        # Two empty dates are an absent reading, not the same close.
        self.assertEqual(daily_report.unreported_signals(
            self.SIG, {"market_date": ""}, {"market_date": ""}), self.SIG)

    def test_the_input_is_not_handed_back(self):
        out = daily_report.unreported_signals(
            self.SIG, {}, {"market_date": "2026-11-06"})
        self.assertIsNot(out, self.SIG)


class TestSeedReportedIds(unittest.TestCase):
    """Cold start must not drip-feed old disclosures as if they were news."""

    def trades(self):
        return [
            {"id": "old", "filing_date": "2026-06-01"},
            {"id": "recent", "filing_date": "2026-08-21"},
            {"id": "today", "filing_date": "2026-08-25"},
        ]

    def test_older_filings_are_marked_seen(self):
        seed = daily_report.seed_reported_ids(self.trades(), "2026-08-25")
        self.assertIn("old", seed)

    def test_a_short_recent_tail_stays_reportable(self):
        seed = daily_report.seed_reported_ids(self.trades(), "2026-08-25")
        self.assertNotIn("recent", seed)   # 4 days back — recovered
        self.assertNotIn("today", seed)

    def test_rows_without_an_id_are_skipped(self):
        seed = daily_report.seed_reported_ids(
            [{"filing_date": "2026-01-01"}], "2026-08-25")
        self.assertEqual(seed, [])
