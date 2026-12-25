"""Offline tests for congress.prices (fixtures, no network)."""

import os
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from congress import prices
from congress.prices import (
    PriceSeries,
    buy_return,
    compute_returns,
    distinct_buy_tickers,
    parse_history,
    select_tickers,
    td_symbol,
)

FIXTURES = Path(__file__).parent / "fixtures"
AAPL = (FIXTURES / "td_aapl.json").read_text()


class TestSymbol(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(td_symbol("AAPL"), "AAPL")

    def test_whitespace_and_case(self):
        self.assertEqual(td_symbol(" msft "), "MSFT")


class TestParse(unittest.TestCase):
    def setUp(self):
        self.hist = parse_history(AAPL)

    def test_dates_and_closes(self):
        self.assertEqual(self.hist["2026-05-29"], 192.5)
        self.assertEqual(self.hist["2026-06-02"], 197.4)
        self.assertEqual(len(self.hist), 5)

    def test_error_body_returns_empty(self):
        # Twelve Data's not-found / rate-limit bodies all yield no series.
        self.assertEqual(parse_history('{"code":404,"message":"symbol not found","status":"error"}'), {})
        self.assertEqual(parse_history('{"code":429,"message":"out of credits","status":"error"}'), {})
        self.assertEqual(parse_history("<html>gateway</html>"), {})
        self.assertEqual(parse_history(""), {})


class TestSeries(unittest.TestCase):
    def setUp(self):
        self.s = PriceSeries(parse_history(AAPL))

    def test_exact_day(self):
        self.assertEqual(self.s.close_on_or_before("2026-05-29"), ("2026-05-29", 192.5))

    def test_weekend_resolves_to_prior_session(self):
        # 2026-05-30/31 is a weekend; a buy dated then uses Friday 05-29.
        self.assertEqual(self.s.close_on_or_before("2026-05-31"), ("2026-05-29", 192.5))

    def test_before_series_start_is_none(self):
        self.assertIsNone(self.s.close_on_or_before("2025-01-01"))

    def test_latest(self):
        self.assertEqual(self.s.latest(), ("2026-06-02", 197.4))

    def test_empty_series_is_falsy(self):
        self.assertFalse(PriceSeries({}))


class TestBuyReturn(unittest.TestCase):
    def setUp(self):
        self.s = PriceSeries(parse_history(AAPL))

    def test_pct_from_entry_to_latest(self):
        rec = buy_return(self.s, "2026-05-29")
        self.assertEqual(rec["entry_date"], "2026-05-29")
        self.assertEqual(rec["entry_close"], 192.5)
        self.assertEqual(rec["latest_close"], 197.4)
        self.assertEqual(rec["pct"], round((197.4 - 192.5) / 192.5 * 100, 1))

    def test_unpriced_when_no_series(self):
        self.assertIsNone(buy_return(PriceSeries({}), "2026-05-29"))

    def test_unpriced_when_buy_predates_series(self):
        self.assertIsNone(buy_return(self.s, "2024-01-01"))


class TestComputeReturns(unittest.TestCase):
    def _trade(self, tid, ticker, ttype, tx):
        return {"id": tid, "ticker": ticker, "type": ttype, "tx_date": tx}

    def test_only_priceable_buys_get_returns(self):
        series = {"AAPL": PriceSeries(
            parse_history(AAPL))}
        trades = [
            self._trade("a", "AAPL", "buy", "2026-05-29"),   # priced
            self._trade("b", "AAPL", "sell", "2026-05-29"),  # sells ignored
            self._trade("c", "NVDA", "buy", "2026-05-29"),   # no series → unpriced
            self._trade("d", None, "buy", "2026-05-29"),     # no ticker
        ]
        returns, prices, stats = compute_returns(trades, series)
        self.assertEqual(set(returns), {"a"})
        self.assertEqual(prices["AAPL"]["asof_close"], 197.4)
        # total_buys = buys that carry a ticker (the priceable universe): a, c.
        self.assertEqual(stats["total_buys"], 2)
        self.assertEqual(stats["priced_buys"], 1)
        self.assertEqual(stats["tickers"], 1)

    def test_distinct_buy_tickers(self):
        trades = [
            self._trade("a", "AAPL", "buy", "x"),
            self._trade("b", "AAPL", "buy", "y"),
            self._trade("c", "MU", "sell", "z"),  # sell excluded
            self._trade("d", "NVDA", "buy", "w"),
        ]
        self.assertEqual(distinct_buy_tickers(trades), ["AAPL", "NVDA"])

    def test_options_and_crypto_excluded(self):
        opt = {"id": "o", "ticker": "NVDA", "type": "buy", "tx_date": "x",
               "asset_type": "Option"}
        self.assertEqual(distinct_buy_tickers([opt]), [])

    def test_large_real_gains_are_kept(self):
        # A genuine multi-fold winner (e.g. a chip stock in an AI run) is not
        # second-guessed — we trust the source's price.
        big = PriceSeries({"2025-01-02": 71.0, "2026-06-02": 976.0})  # +1274%
        trades = [self._trade("mu", "MU", "buy", "2025-01-02")]
        returns, prices, stats = compute_returns(trades, {"MU": big})
        self.assertEqual(set(returns), {"mu"})
        self.assertGreater(returns["mu"]["pct"], 1000)

    def test_select_tickers_featured_plus_top(self):
        # 3 GME buys, 1 XYZ buy; top_n=1 keeps GME, and featured is unioned in.
        trades = [
            self._trade("a", "GME", "buy", "x"),
            self._trade("b", "GME", "buy", "y"),
            self._trade("c", "GME", "buy", "z"),
            self._trade("d", "XYZ", "buy", "w"),
        ]
        got = select_tickers(trades, ["AAPL"], top_n=1)
        self.assertIn("GME", got)      # most-traded
        self.assertIn("AAPL", got)     # featured, even with no trades
        self.assertNotIn("XYZ", got)   # long tail dropped


class TestKeptHistories(unittest.TestCase):
    """One symbol, one call: `ai` and `prices` share what either fetched."""

    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.calls = []
        self.body = AAPL
        for p in (mock.patch.dict(os.environ, {prices.ENV_CACHE: f"{d.name}/kept"}),
                  mock.patch.object(prices, "_pace", lambda: None),
                  mock.patch.object(prices, "datetime", self._clock())):
            p.start()
            self.addCleanup(p.stop)
        self.at("2026-12-23T08:01")          # a Wednesday, before the close

    def _clock(self):
        test = self

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return test.moment
        return Clock

    def at(self, iso):
        self.moment = datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)

    def get(self, url, params, timeout):
        self.calls.append(params["symbol"])
        return types.SimpleNamespace(text=self.body, raise_for_status=lambda: None)

    def fetch(self, ticker="AAPL"):
        return prices.fetch_raw(self, ticker, "SECRETKEY")

    def test_the_second_ask_costs_no_call(self):
        self.assertEqual((self.fetch(), self.fetch(" aapl ")), (AAPL, AAPL))
        self.assertEqual(self.calls, ["AAPL"])
        self.assertEqual(prices.count_cached(["AAPL", "BRK/B"]), 1)
        self.fetch("BRK/B")                  # a slash is not a folder
        self.fetch("BRK/B")
        self.assertEqual(self.calls, ["AAPL", "BRK/B"])

    def test_a_closed_session_ends_it(self):
        self.fetch()
        self.at("2026-12-23T21:59")          # the bar has not settled yet
        self.fetch()
        self.assertEqual(len(self.calls), 1)
        self.at("2026-12-23T22:00")          # now it has
        self.fetch()
        self.assertEqual(len(self.calls), 2)
        self.at("2026-12-24T08:00")          # no session closed overnight
        self.fetch()
        self.assertEqual(len(self.calls), 2)

    def test_a_weekend_keeps_fridays_history(self):
        self.at("2026-12-18T23:30")          # Friday night
        self.fetch()
        self.at("2026-12-21T08:00")          # Monday, before the close
        self.fetch()
        self.assertEqual(len(self.calls), 1)

    def test_an_error_is_asked_again(self):
        # A rate limit answers 200 with an error body. Kept, it would drop the
        # stock from both outputs.
        self.body = '{"code": 429, "status": "error"}'
        self.fetch()
        self.body = AAPL
        self.assertEqual(self.fetch(), AAPL)
        self.assertEqual(len(self.calls), 2)

    def test_the_key_is_never_written(self):
        self.fetch()
        folder = Path(os.environ[prices.ENV_CACHE])
        kept = "".join(f.name + f.read_text() for f in folder.iterdir())
        self.assertIn("AAPL", kept)
        self.assertNotIn("SECRETKEY", kept)

    def test_without_the_folder_every_ask_is_a_call(self):
        with mock.patch.dict(os.environ, {prices.ENV_CACHE: ""}):
            self.fetch()
            self.fetch()
        self.assertEqual(len(self.calls), 2)

    def test_a_damaged_file_is_fetched_again(self):
        self.fetch()
        next(Path(os.environ[prices.ENV_CACHE]).iterdir()).write_text("half a fi")
        self.assertEqual(self.fetch(), AAPL)
        self.assertEqual(len(self.calls), 2)


if __name__ == "__main__":
    unittest.main()
