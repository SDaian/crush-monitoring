"""Offline test for the `congress ai` subcommand (network stubbed).

Verifies the command writes a well-formed ai-indicators.json, that the
universe is every ticker page (not the hand-written watchlist), that only
featured symbols reach meta.new_signals, and that the dedup memory suppresses
re-notification of an already-emitted signal on a second run.
"""

import contextlib
import io
import json
import os
import types
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from congress import cli, indicators, prices


def _ascending_body(base):
    # 260 monotonically rising sessions → a guaranteed "new_52w_high" signal.
    closes = [base + i * 0.4 for i in range(260)]
    values = [{
        "datetime": f"2025-{1 + i // 28:02d}-{1 + i % 28:02d}",
        "close": f"{closes[i]:.4f}", "volume": str(1_000_000 + i),
    } for i in range(259, -1, -1)]
    return json.dumps({"status": "ok", "values": values})


class TestAiCommand(unittest.TestCase):
    def setUp(self):
        self._real_fetch = prices.fetch_raw
        self._real_session = prices.make_session
        self._real_key = os.environ.get(prices.ENV_KEY)
        prices.make_session = lambda: None
        prices.fetch_raw = lambda session, tk, key: _ascending_body(hash(tk) % 30)
        os.environ[prices.ENV_KEY] = "TESTKEY"

    def tearDown(self):
        prices.fetch_raw = self._real_fetch
        prices.make_session = self._real_session
        if self._real_key is None:
            os.environ.pop(prices.ENV_KEY, None)
        else:
            os.environ[prices.ENV_KEY] = self._real_key

    @staticmethod
    def _index(dirpath, tickers):
        """A generated ticker index, as the `landing` step writes it."""
        path = Path(dirpath) / "_index.json"
        path.write_text(json.dumps({"tickers": [
            {"ticker": tk, "company": f"{tk} Inc.", "slug": tk.lower()}
            for tk in tickers]}), encoding="utf-8")
        return path

    def test_writes_and_dedupes(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            # AAPL has a page but is NOT on the featured watchlist — the case
            # that used to leave the third most-traded stock without a read.
            index = self._index(d, ["AAPL", "NVDA", "UNH"])
            args = types.SimpleNamespace(output=str(out), index=str(index))

            self.assertEqual(cli._cmd_ai(args), 0)
            data = json.loads(out.read_text())
            self.assertEqual(len(data["tickers"]),
                             len(indicators.AI_TICKERS) + 2)  # + AAPL, UNH
            nvda = data["tickers"]["NVDA"]
            for k in ("price", "rsi14", "sma200", "signals", "name"):
                self.assertIn(k, nvda)
            self.assertTrue(nvda["featured"])
            # Every page symbol gets the same reading; only the flag differs.
            aapl = data["tickers"]["AAPL"]
            self.assertFalse(aapl["featured"])
            self.assertEqual(aapl["name"], "AAPL Inc.")
            self.assertIsNotNone(aapl["rsi14"])
            # Every ticker made a new 52-week high, but only the featured ones
            # may notify — an email per page symbol would be noise.
            self.assertEqual(len(data["meta"]["new_signals"]),
                             len(indicators.AI_TICKERS))
            self.assertNotIn("AAPL", [s["ticker"]
                                      for s in data["meta"]["new_signals"]])
            self.assertTrue(aapl["signals"])  # still shown on its own page
            self.assertTrue(data["meta"]["emitted_signal_keys"])

            # Second run over identical data: nothing new to notify.
            self.assertEqual(cli._cmd_ai(args), 0)
            data2 = json.loads(out.read_text())
            self.assertEqual(data2["meta"]["new_signals"], [])

    def test_every_record_carries_the_score_its_readings_produce(self):
        # The tracker renders this stored score; it computes nothing itself.
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(
                output=str(out), index=str(self._index(d, ["AAPL", "NVDA"])))
            self.assertEqual(cli._cmd_ai(args), 0)
            tickers = json.loads(out.read_text())["tickers"]
        self.assertGreater(len(tickers), len(indicators.AI_TICKERS))
        for tk, rec in tickers.items():
            readings = {k: v for k, v in rec.items() if k != "score"}
            self.assertEqual(rec["score"], indicators.score_record(readings), tk)
            self.assertTrue(rec["score"]["votes"], tk)

    def _published_without_scores(self, d):
        """A file as it was before the score was stored, generated today."""
        out = Path(d) / "ai-indicators.json"
        args = types.SimpleNamespace(output=str(out),
                                     index=str(Path(d) / "absent.json"))
        self.assertEqual(cli._cmd_ai(args), 0)
        payload = json.loads(out.read_text())
        for rec in payload["tickers"].values():
            del rec["score"]
        cli._write_ai(out, payload)
        return out, payload

    def _skipped_run(self, out):
        fetched = []
        prices.fetch_raw = lambda session, tk, key: fetched.append(tk)
        args = types.SimpleNamespace(output=str(out), index="absent.json",
                                     skip_if_fresh=True, skip_if_closed=True)
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            self.assertEqual(cli._cmd_ai(args), 0)
        self.assertEqual(fetched, [])       # the skip still fetches nothing
        return log.getvalue()

    def test_a_skipped_run_gives_an_old_file_its_scores(self):
        with TemporaryDirectory() as d:
            out, before = self._published_without_scores(d)
            log = self._skipped_run(out)
            after = json.loads(out.read_text())
        self.assertIn("re-scored", log)
        self.assertEqual(after["meta"], before["meta"])    # no new timestamp
        for tk, rec in after["tickers"].items():
            self.assertEqual({k: v for k, v in rec.items() if k != "score"},
                             before["tickers"][tk], tk)    # readings untouched
            self.assertEqual(rec["score"],
                             indicators.score_record(before["tickers"][tk]))

    def test_a_skipped_run_with_current_scores_writes_nothing(self):
        # A generated file whose only change is the clock must not commit.
        with TemporaryDirectory() as d:
            out, _ = self._published_without_scores(d)
            self._skipped_run(out)
            first = out.read_bytes()
            stamp = out.stat().st_mtime_ns
            log = self._skipped_run(out)
            self.assertNotIn("re-scored", log)
            self.assertEqual(out.read_bytes(), first)
            self.assertEqual(out.stat().st_mtime_ns, stamp)

    def test_a_changed_rule_reaches_the_file_on_a_skipped_run(self):
        # A rule merged on a Saturday must not wait for Tuesday's close.
        with TemporaryDirectory() as d:
            out, _ = self._published_without_scores(d)
            self._skipped_run(out)
            real = indicators.label_for
            indicators.label_for = lambda ratio: "Hold"
            try:
                log = self._skipped_run(out)
            finally:
                indicators.label_for = real
            labels = {rec["score"]["label"]
                      for rec in json.loads(out.read_text())["tickers"].values()}
        self.assertIn("re-scored", log)
        self.assertEqual(labels, {"Hold"})

    def test_a_skipped_run_survives_an_unreadable_file(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            out.write_text("{not json", encoding="utf-8")
            cli._rescore_file(out)                      # must not raise
            self.assertEqual(out.read_text(), "{not json")

    def test_the_market_reading_comes_from_one_spy_fetch(self):
        # One source: our own realized volatility of the S&P 500. No index
        # symbol is asked for (the plan answered 404 to "VIX" on every run).
        asked = []

        def fetch(session, tk, key):
            asked.append(tk)
            return _ascending_body(hash(tk) % 30)

        prices.fetch_raw = fetch
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(output=str(out),
                                         index=str(Path(d) / "absent.json"))
            self.assertEqual(cli._cmd_ai(args), 0)
            data = json.loads(out.read_text())
        self.assertEqual(asked.count("SPY"), 1)
        self.assertNotIn("VIX", asked)
        self.assertEqual(asked[-1], "SPY")   # after the universe, never before
        reading = data["market"]
        self.assertEqual(reading["label"], "S&P 500 volatility")
        self.assertNotIn("source", reading)
        self.assertIn("vol1y", reading)      # 260 bars: a full year
        self.assertNotIn("SPY", data["tickers"])   # context, not a reading

    def test_a_failed_spy_fetch_costs_the_line_and_nothing_else(self):
        def fetch(session, tk, key):
            if tk == "SPY":
                raise OSError("HTTP Error 500 for url ...apikey=TESTKEY")
            return _ascending_body(hash(tk) % 30)

        prices.fetch_raw = fetch
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(output=str(out),
                                         index=str(Path(d) / "absent.json"))
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                self.assertEqual(cli._cmd_ai(args), 0)
            data = json.loads(out.read_text())
        self.assertNotIn("market", data)
        self.assertEqual(len(data["tickers"]), len(indicators.AI_TICKERS))
        self.assertIn("no volatility reading", log.getvalue())
        self.assertNotIn("TESTKEY", log.getvalue())   # the key never logs

    def test_a_missing_index_falls_back_to_the_watchlist(self):
        # A stale or failed `landing` step costs a few readings, never the run.
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(output=str(out),
                                         index=str(Path(d) / "absent.json"))
            self.assertEqual(cli._cmd_ai(args), 0)
            data = json.loads(out.read_text())
            self.assertEqual(len(data["tickers"]), len(indicators.AI_TICKERS))

    def test_missing_key_keeps_existing(self):
        os.environ.pop(prices.ENV_KEY, None)
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(output=str(out),
                                         index=str(Path(d) / "absent.json"))
            self.assertEqual(cli._cmd_ai(args), 0)
            self.assertFalse(out.exists())  # no key → wrote nothing

    def test_an_outage_is_a_failure_and_keeps_the_file(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "ai-indicators.json"
            args = types.SimpleNamespace(output=str(out),
                                         index=str(Path(d) / "absent.json"))
            self.assertEqual(cli._cmd_ai(args), 0)
            first = out.read_bytes()
            prices.fetch_raw = lambda session, tk, key: '{"status": "error"}'
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli._cmd_ai(args), 1)
            self.assertEqual(out.read_bytes(), first)


class TestPricesCommand(unittest.TestCase):
    """`congress prices`: the exit code says whether prices arrived."""

    setUp, tearDown = TestAiCommand.setUp, TestAiCommand.tearDown

    def _prices(self, d, down=()):
        trades = Path(d) / "trades.json"
        trades.write_text(json.dumps({"trades": [{
            "id": "t1", "member": "Nancy Pelosi", "ticker": "NVDA",
            "type": "buy", "asset_type": "Stock", "tx_date": "2025-03-03",
            "filing_date": "2025-03-20", "chamber": "house",
            "amount_lo": 1001, "amount_hi": 15000}]}), encoding="utf-8")
        prices.fetch_raw = lambda session, tk, key: (
            '{"status": "error"}' if tk in down or "*" in down
            else _ascending_body(20))
        with contextlib.redirect_stdout(io.StringIO()) as log:
            code = cli._cmd_prices(types.SimpleNamespace(
                trades=str(trades), output=str(Path(d) / "returns.json"),
                perf_output=str(Path(d) / "performance.json"), top=0, limit=0))
        return code, log.getvalue()

    def test_exit_codes(self):
        with TemporaryDirectory() as d:
            out = Path(d) / "returns.json"
            code, log = self._prices(d)
            self.assertEqual(code, 0, log)
            first = out.read_bytes()
            # The source is down: nothing is written over the good file.
            code, log = self._prices(d, down={"*"})
            self.assertEqual((code, out.read_bytes()), (1, first))
            self.assertIn("::warning::priced 0/1 buys", log)
            # Only the benchmark is missing: the returns are written, and the
            # run still says that every member page loses its comparison.
            code, log = self._prices(d, down={"SPY"})
            self.assertEqual(code, 1)
            self.assertIn("::warning::benchmark fetch failed", log)
            self.assertNotIn("bench_pct", json.loads(out.read_text())["returns"]["t1"])


class TestWarmPrices(unittest.TestCase):
    """The night run fetches; the morning run must find it all there."""

    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.calls, self.down = [], False
        trades = [{"id": f"t{i}", "member": "Nancy Pelosi", "ticker": tk,
                   "type": "buy", "asset_type": "Stock", "tx_date": "2025-03-03",
                   "filing_date": "2025-03-20", "chamber": "house",
                   "amount_lo": 1001, "amount_hi": 15000}
                  for i, tk in enumerate(["NVDA", "CHRW", "CRWD"])]
        self.trades = self.dir / "trades.json"
        self.trades.write_text(json.dumps({"trades": trades}), encoding="utf-8")
        self.index = TestAiCommand._index(self.dir, ["AAPL", "NVDA", "UNH"])
        for p in (mock.patch.dict(os.environ, {
                      prices.ENV_KEY: "TESTKEY",
                      prices.ENV_CACHE: str(self.dir / "kept")}),
                  mock.patch.object(prices, "make_session", lambda: self),
                  mock.patch.object(prices, "_pace", lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def get(self, url, params, timeout):
        self.calls.append(params["symbol"])
        if self.down:
            raise OSError("no route, key TESTKEY")
        return types.SimpleNamespace(text=_ascending_body(20),
                                     raise_for_status=lambda: None)

    def run_cmd(self, *argv):
        args = cli.build_parser().parse_args(argv)
        with contextlib.redirect_stdout(io.StringIO()) as log:
            code = args.func(args)
        return code, log.getvalue()

    def warm(self):
        return self.run_cmd(
            "warm-prices", "--trades", str(self.trades), "--index", str(self.index),
            "--output", str(self.dir / "returns.json"),
            "--ai-output", str(self.dir / "ai.json"))

    def morning(self):
        ai = self.run_cmd("ai", "--output", str(self.dir / "ai.json"),
                          "--index", str(self.index), "--skip-if-closed")
        pr = self.run_cmd("prices", "--trades", str(self.trades),
                          "--output", str(self.dir / "returns.json"),
                          "--perf-output", str(self.dir / "perf.json"),
                          "--skip-if-closed")
        return ai[0], pr[0]

    def test_a_warm_night_leaves_the_morning_no_call(self):
        code, log = self.warm()
        self.assertEqual(code, 0, log)
        self.assertEqual(len(self.calls), len(set(self.calls)))   # each once
        self.assertEqual({p.name for p in self.dir.iterdir()},
                         {"trades.json", "_index.json", "kept"})  # no output
        self.calls.clear()
        self.assertEqual(self.morning(), (0, 0))
        self.assertEqual(self.calls, [])

    def test_warm_or_cold_the_outputs_are_the_same(self):
        def outputs():
            self.assertEqual(self.morning(), (0, 0))
            out = {}
            for name in ("ai.json", "returns.json", "perf.json"):
                doc = json.loads((self.dir / name).read_text())
                doc["meta"].pop("generated_at")
                out[name] = doc
                (self.dir / name).unlink()
            return out
        self.warm()
        warm = outputs()
        for f in (self.dir / "kept").iterdir():
            f.unlink()
        self.calls.clear()
        self.assertEqual(outputs(), warm)
        self.assertTrue(self.calls)                               # it did fetch

    def test_an_outage_keeps_nothing_fails_and_hides_the_key(self):
        self.down = True
        code, log = self.warm()
        self.assertEqual(code, 1)
        self.assertIn("no history arrived", log)
        self.assertNotIn("TESTKEY", log)
        self.assertFalse((self.dir / "kept").exists())

    def test_a_night_with_nothing_new_makes_no_call(self):
        with mock.patch.object(cli, "market_shut", lambda *p: True):
            code, log = self.warm()
        self.assertEqual((code, self.calls), (0, []))


if __name__ == "__main__":
    unittest.main()


class TestSkipWhenClosed(unittest.TestCase):
    """The guard reads what the output already holds, not the calendar."""

    def write(self, tmp, section, asof):
        path = Path(tmp) / "out.json"
        path.write_text(json.dumps(
            {"meta": {}, section: {"NVDA": {"asof_date": asof}}}), encoding="utf-8")
        return path

    def test_newest_close_reads_either_output_shape(self):
        with TemporaryDirectory() as tmp:
            # returns.json keys its rows under "prices", indicators under
            # "tickers"; one helper serves both steps.
            self.assertEqual(
                cli.newest_close(self.write(tmp, "prices", "2026-08-14")),
                "2026-08-14")
            self.assertEqual(
                cli.newest_close(self.write(tmp, "tickers", "2026-08-17")),
                "2026-08-17")

    def test_newest_close_takes_the_maximum(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.json"
            path.write_text(json.dumps({"tickers": {
                "A": {"asof_date": "2026-08-11"},
                "B": {"asof_date": "2026-08-14"},
            }}), encoding="utf-8")
            self.assertEqual(cli.newest_close(path), "2026-08-14")

    def test_a_missing_file_never_skips(self):
        with TemporaryDirectory() as tmp:
            self.assertIsNone(cli.newest_close(Path(tmp) / "absent.json"))
            self.assertFalse(cli.market_shut(Path(tmp) / "absent.json"))

    def test_unreadable_file_never_skips(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.json"
            path.write_text("{ not json", encoding="utf-8")
            self.assertIsNone(cli.newest_close(path))


class TestRetickExecutive(unittest.TestCase):
    """The self-heal pass: OVERRIDES additions land without a re-download."""

    def write(self, tmp, trades):
        path = Path(tmp) / "trades.json"
        path.write_text(json.dumps({"trades": trades}), encoding="utf-8")
        return path

    def test_fills_tickers_and_strips_row_numbers(self):
        trades = [
            {"chamber": "executive", "asset_type": "Stock", "ticker": None,
             "asset": "1082 HOME DEPOT INC"},
            {"chamber": "executive", "asset_type": "Stock", "ticker": None,
             "asset": "QUALM INC"},
            {"chamber": "house", "asset_type": "Stock", "ticker": "HD",
             "asset": "Home Depot, Inc. (The) Common Stock"},
        ]
        with TemporaryDirectory() as tmp:
            path = self.write(tmp, trades)
            fixed, refused = cli.retick_executive(path)
            doc = json.loads(path.read_text())
        by = {t["asset"]: t for t in doc["trades"]}
        self.assertIn("HOME DEPOT INC", by)          # number stripped
        self.assertEqual(by["HOME DEPOT INC"]["ticker"], "HD")
        self.assertEqual(by["QUALM INC"]["ticker"], "QCOM")
        self.assertEqual(refused, [])

    def test_refusals_are_reported_and_rows_untouched(self):
        trades = [{"chamber": "executive", "asset_type": "Stock",
                   "ticker": None, "asset": "TOTAL OCR MUSH XYZQ"}]
        with TemporaryDirectory() as tmp:
            path = self.write(tmp, trades)
            fixed, refused = cli.retick_executive(path)
            doc = json.loads(path.read_text())
        self.assertEqual(refused, ["TOTAL OCR MUSH XYZQ"])
        self.assertIsNone(doc["trades"][0]["ticker"])

    def test_bond_rows_and_other_chambers_stay_alone(self):
        trades = [
            {"chamber": "executive", "asset_type": "bond", "ticker": None,
             "asset": "SOME MUNI 4.5% DUE 2031"},
            {"chamber": "house", "asset_type": "Stock", "ticker": None,
             "asset": "QUALM INC"},
        ]
        with TemporaryDirectory() as tmp:
            path = self.write(tmp, trades)
            fixed, refused = cli.retick_executive(path)
            doc = json.loads(path.read_text())
        self.assertEqual((fixed, refused), (0, []))
        self.assertTrue(all(t["ticker"] is None for t in doc["trades"]))

    def test_missing_file_is_quiet(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(
                cli.retick_executive(Path(tmp) / "gone.json"), (0, []))


class TestUnmatchedFilers(unittest.TestCase):
    """A filer without a roster entry shows no party, so the run names them."""

    def test_each_filer_is_named_once_with_the_seat(self):
        rows = [
            {"member": "Lucia Kay Ms McBath", "party": None,
             "chamber": "house", "state": "GA", "district": "GA-7"},
            {"member": "Lucia Kay Ms McBath", "party": None,
             "chamber": "house", "state": "GA", "district": "GA-7"},
            {"member": "Rafael E Cruz", "party": None,
             "chamber": "senate", "state": None, "district": None},
            {"member": "Nancy Pelosi", "party": "D",
             "chamber": "house", "state": "CA", "district": "CA-11"},
        ]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "trades.json"
            path.write_text(json.dumps({"trades": rows}), encoding="utf-8")
            self.assertEqual(cli.unmatched_filers(path), [
                ("Lucia Kay Ms McBath", "GA-7"), ("Rafael E Cruz", "senate")])

    def test_missing_file_is_quiet(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(cli.unmatched_filers(Path(tmp) / "gone.json"), [])


class TestRosterRefresh(unittest.TestCase):
    """The daily refresh rebuilds members.json from the sitting members.

    A spelling added by hand must survive it, and so must a member who left,
    or their trades would lose the party again the next morning.
    """

    def test_hand_added_spellings_and_former_members_survive(self):
        before = {"_comment": "c", "members": [
            {"name": "Lucy McBath", "chamber": "house", "party": "D",
             "state": "GA", "aliases": ["Lucia Kay Ms McBath"]},
            {"name": "Mark Green", "chamber": "house", "party": "R",
             "state": "TN", "aliases": ["Mark Dr Green"], "sitting": False},
        ]}
        download = [{
            "name": {"first": "Lucy", "last": "McBath",
                     "official_full": "Lucy McBath"},
            "id": {"bioguide": "M001208"},
            "terms": [{"type": "rep", "state": "GA", "district": 6,
                       "party": "Democrat"}],
        }]
        response = types.SimpleNamespace(json=lambda: download)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "members.json"
            path.write_text(json.dumps(before), encoding="utf-8")
            with mock.patch.object(cli, "MEMBERS_PATH", path), \
                 mock.patch("congress.http.make_session"), \
                 mock.patch("congress.http.polite_get", return_value=response), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli._cmd_roster(None), 0)
            after = {m["name"]: m
                     for m in json.loads(path.read_text())["members"]}
        self.assertIn("Lucia Kay Ms McBath", after["Lucy McBath"]["aliases"])
        self.assertEqual(after["Mark Green"]["aliases"], ["Mark Dr Green"])
        self.assertIs(after["Mark Green"]["sitting"], False)


class TestExecutiveZeroRows(unittest.TestCase):
    """A 278-T with text but no parseable rows must raise, not succeed.

    Returning [] would mark the run a success while publishing nothing —
    the filing would neither error, nor land in skipped_filings, nor be
    recorded as processed (run #222, the 12-Aug 278-T).
    """

    def _fetch(self, text):
        from unittest import mock

        ref = types.SimpleNamespace(
            unid="UNID1", filename="f.pdf", filing_date="2026-08-12",
            url="https://extapps2.oge.gov/doc.pdf", member="Donald J. Trump",
        )
        with mock.patch.object(cli.tickermatch, "load_index",
                               return_value={}), \
             mock.patch.object(cli.oge, "polite_get",
                               return_value=types.SimpleNamespace(
                                   content=b"%PDF")), \
             mock.patch.object(cli.oge, "extract_pdf_text",
                               return_value=text):
            source = cli.make_executive_source(None, None)
            return source.fetch_trades(ref)

    def test_unparseable_text_raises_with_a_sample(self):
        text = "OGE Form 278-T\nPART I\n$ see attached schedule\nfooter"
        with self.assertRaises(ValueError) as ctx:
            self._fetch(text)
        msg = str(ctx.exception)
        self.assertIn("no transaction rows parsed", msg)
        self.assertIn("$ see attached schedule", msg)

    def test_blank_text_is_still_a_paper_filing(self):
        from congress import pipeline

        with self.assertRaises(pipeline.PaperFiling):
            self._fetch("   \n \n")

    def test_a_parseable_row_still_parses(self):
        text = ("1 APPLE INC Purchase 06/18/2026 No "
                "$1,001 - $15,000")
        rows = self._fetch(text)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].asset, "APPLE INC")
        self.assertEqual(rows[0].type, "buy")
