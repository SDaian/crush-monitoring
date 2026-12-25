"""Offline tests for congress.pipeline (stub sources, tempdirs, no network)."""

import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from congress import pipeline

from congress.normalize import Trade
from congress.pipeline import (
    ChamberSource,
    PaperFiling,
    dump_output,
    load_output,
    load_state,
    run,
)

TODAY = date(2026, 7, 2)  # cutoff = 2025-01-01


class StubRef:
    def __init__(self, fid, member="Stub Member", filed="2026-06-20"):
        self.fid = fid
        self.member = member
        self.filed = filed


def _trade(fid, row=0, filed="2026-06-20", member="Stub Member"):
    return Trade(
        id=f"senate:{fid}:{row}", chamber="senate", member=member,
        ticker="NVDA", asset="NVIDIA Corporation", type="buy",
        tx_date="2026-05-14", filing_date=filed,
        amount_lo=1001, amount_hi=15000, amount_label="$1,001 - $15,000",
        filing_id=fid, source_url=f"https://example.gov/{fid}/",
    )


def _source(refs, fetch, chamber="senate"):
    return ChamberSource(
        chamber=chamber,
        list_filings=lambda: refs,
        fetch_trades=fetch,
        ref_id=lambda r: r.fid,
        ref_member=lambda r: r.member,
        ref_filing_date=lambda r: r.filed,
        ref_url=lambda r: f"https://example.gov/{r.fid}/",
    )


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        base = Path(self.dir.name)
        self.output = base / "congress-trades.json"
        self.state = base / "state.json"

    def tearDown(self):
        self.dir.cleanup()

    def _run(self, refs, fetch, **kw):
        kw.setdefault("log", lambda msg: None)
        return run(
            [_source(refs, fetch)],
            today=TODAY,
            output_path=self.output,
            state_path=self.state,
            generated_at="2026-07-02T00:00:00Z",
            **kw,
        )

    def test_first_run_writes_sorted_output_and_state(self):
        refs = [StubRef("f1"), StubRef("f2", filed="2026-06-25")]
        result = self._run(refs, lambda r: [_trade(r.fid, filed=r.filed)])
        self.assertTrue(result.changed)
        self.assertEqual(result.new_trades, 2)
        data = json.loads(self.output.read_text())
        # filing_date desc: f2 (06-25) before f1 (06-20)
        self.assertEqual([t["filing_id"] for t in data["trades"]], ["f2", "f1"])
        self.assertEqual(data["meta"]["counts"]["trades"], 2)
        self.assertEqual(data["meta"]["data_version"], "2026-07-02.1")
        state = json.loads(self.state.read_text())
        self.assertEqual(set(state["processed"]["senate"]), {"f1", "f2"})

    def test_second_run_is_incremental_and_unchanged(self):
        refs = [StubRef("f1")]
        calls = []

        def fetch(r):
            calls.append(r.fid)
            return [_trade(r.fid)]

        self._run(refs, fetch)
        result = self._run(refs, fetch)
        self.assertEqual(calls, ["f1"])  # not refetched
        self.assertFalse(result.changed)

    def test_published_rows_get_the_asset_cleaning(self):
        # A filing is read once, so a row published before the parser learned
        # to drop the form's heading is cleaned here, with no new download.
        refs = [StubRef("f1")]
        self._run(refs, lambda r: [_trade(r.fid)])
        doc = json.loads(self.output.read_text())
        doc["trades"][0]["asset"] = "NVIDIA $200? Corporation"
        self.output.write_text(json.dumps(doc))

        def fetch(r):
            raise AssertionError("the filing must not be fetched again")

        result = self._run(refs, fetch)
        self.assertTrue(result.changed)
        doc = json.loads(self.output.read_text())
        self.assertEqual(doc["trades"][0]["asset"], "NVIDIA Corporation")

    def test_zero_row_filing_is_recorded_and_not_refetched(self):
        # A filing that fetches fine but adds nothing to the output (its
        # rows duplicate published ones, or it yields none) must still be
        # recorded as processed — otherwise it is re-fetched on every run
        # forever, with each run logging "no changes".
        self._run([StubRef("f1")], lambda r: [_trade(r.fid)])
        calls = []

        def fetch(r):
            calls.append(r.fid)
            return []

        refs = [StubRef("f1"), StubRef("f2")]
        result = self._run(refs, fetch)
        self.assertFalse(result.changed)
        state = json.loads(self.state.read_text())
        self.assertIn("f2", state["processed"]["senate"])
        self._run(refs, fetch)
        self.assertEqual(calls, ["f2"])  # fetched once, never again

    def test_dry_run_zero_row_filing_saves_no_state(self):
        self._run([StubRef("f1")], lambda r: [_trade(r.fid)])
        refs = [StubRef("f1"), StubRef("f2")]
        self._run(refs, lambda r: [], dry_run=True)
        state = json.loads(self.state.read_text())
        self.assertNotIn("f2", state["processed"]["senate"])

    def test_data_version_serial_increments_same_day(self):
        self._run([StubRef("f1")], lambda r: [_trade(r.fid)])
        self._run([StubRef("f2")], lambda r: [_trade(r.fid)])
        data = json.loads(self.output.read_text())
        self.assertEqual(data["meta"]["data_version"], "2026-07-02.2")

    def test_paper_filing_skipped_and_never_retried(self):
        def fetch(r):
            raise PaperFiling("scan")

        self._run([StubRef("p1")], fetch)
        data = json.loads(self.output.read_text())
        self.assertEqual(data["skipped_filings"][0]["reason"], "paper")
        state = json.loads(self.state.read_text())
        self.assertIn("p1", state["processed"]["senate"])

    def test_skipped_filing_member_name_normalized(self):
        def fetch(r):
            raise PaperFiling("scan")

        self._run([StubRef("p1", member="Tuberville, Thomas H.")], fetch)
        skip = json.loads(self.output.read_text())["skipped_filings"][0]
        self.assertEqual(skip["member"], "Tommy Tuberville")

    def test_parse_error_skipped_then_recovered_on_retry(self):
        def broken(r):
            raise ValueError("bad row")

        result = self._run([StubRef("e1")], broken)
        self.assertEqual(result.parse_errors, 1)
        data = json.loads(self.output.read_text())
        self.assertEqual(data["skipped_filings"][0]["reason"], "parse_error")
        state = json.loads(self.state.read_text())
        self.assertNotIn("e1", state["processed"]["senate"])  # will retry

        result = self._run([StubRef("e1")], lambda r: [_trade(r.fid)])
        self.assertEqual(result.recovered_errors, 1)
        data = json.loads(self.output.read_text())
        self.assertEqual(data["skipped_filings"], [])
        self.assertEqual(len(data["trades"]), 1)

    def test_old_filings_pruned_and_filtered(self):
        # A 2024 filing is outside the window: never fetched at all.
        fetched = []

        def fetch(r):
            fetched.append(r.fid)
            return [_trade(r.fid, filed=r.filed)]

        self._run([StubRef("old", filed="2024-12-31"), StubRef("new")], fetch)
        self.assertEqual(fetched, ["new"])
        # A stored trade that has aged out gets pruned on the next run.
        stored = json.loads(self.output.read_text())
        stored["trades"].append(
            _trade("aged", filed="2024-06-01").to_dict()
        )
        self.output.write_text(dump_output(stored))
        result = self._run([], lambda r: [])
        self.assertEqual(result.pruned_trades, 1)
        data = json.loads(self.output.read_text())
        self.assertEqual([t["filing_id"] for t in data["trades"]], ["new"])

    def test_limit_caps_fetches(self):
        refs = [StubRef(f"f{i}") for i in range(5)]
        result = self._run(refs, lambda r: [_trade(r.fid)], limit=2)
        self.assertEqual(result.fetched, 2)

    def test_dry_run_writes_nothing(self):
        self._run([StubRef("f1")], lambda r: [_trade(r.fid)], dry_run=True)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.state.exists())

    def test_dedupe_by_trade_id(self):
        self._run([StubRef("f1")], lambda r: [_trade(r.fid), _trade(r.fid)])
        data = json.loads(self.output.read_text())
        self.assertEqual(len(data["trades"]), 1)

    def test_roster_enrichment_applied(self):
        refs = [StubRef("f1", member="Tuberville, Thomas H.")]
        self._run(refs, lambda r: [_trade(r.fid, member=r.member)])
        trade = json.loads(self.output.read_text())["trades"][0]
        self.assertEqual(trade["member"], "Tommy Tuberville")
        self.assertEqual(trade["party"], "R")

    def test_stored_trades_re_enriched_on_later_runs(self):
        # A trade stored before its member was in the roster gets party/state
        # filled retroactively on the next run.
        stored = _trade("f0", member="Tuberville, Thomas H.").to_dict()
        self.assertIsNone(stored["party"])
        self.output.write_text(dump_output({
            "meta": {}, "trades": [stored], "skipped_filings": [],
        }))
        self._run([], lambda r: [])
        trade = json.loads(self.output.read_text())["trades"][0]
        self.assertEqual(trade["member"], "Tommy Tuberville")
        self.assertEqual(trade["party"], "R")

    def test_dump_output_is_valid_json_one_trade_per_line(self):
        self._run([StubRef("f1"), StubRef("f2")],
                  lambda r: [_trade(r.fid)])
        text = self.output.read_text()
        json.loads(text)  # valid
        trade_lines = [l for l in text.splitlines() if '"id":' in l]
        self.assertEqual(len(trade_lines), 2)

    def test_sample_output_is_discarded(self):
        self.output.write_text(json.dumps({
            "meta": {"_sample": True},
            "trades": [_trade("fake").to_dict()],
            "skipped_filings": [],
        }))
        loaded = load_output(self.output)
        self.assertEqual(loaded["trades"], [])

    def test_load_state_defaults(self):
        state = load_state(self.state)
        self.assertEqual(state["processed"], {"senate": {}, "house": {}})


if __name__ == "__main__":
    unittest.main()


class TestInvalidTradeRepair(unittest.TestCase):
    """Detecting and forgetting rows a parser fix needs to redo."""

    ROWS = [
        {"id": "a", "filing_id": "F1", "amount_lo": 1001, "amount_hi": 15000},
        {"id": "b", "filing_id": "F2", "amount_lo": 50001, "amount_hi": 200},
        {"id": "c", "filing_id": "F2", "amount_lo": 1001, "amount_hi": 15000},
        {"id": "d", "filing_id": "F3", "amount_lo": None, "amount_hi": None},
    ]

    def test_finds_only_inverted_brackets(self):
        bad = pipeline.invalid_trades(self.ROWS)
        self.assertEqual([t["id"] for t in bad], ["b"])

    def test_missing_amounts_are_not_invalid(self):
        # A row with no bracket at all (executive bond filings) is not broken.
        self.assertEqual(pipeline.invalid_trades([self.ROWS[3]]), [])

    def test_forgetting_drops_the_whole_filing(self):
        # Re-parsing is per document, so the good sibling row in F2 must go
        # too — otherwise the re-fetch would duplicate it.
        state = {"processed": {"house": {"F1": "2026-01-01", "F2": "2026-01-02"}}}
        output = {"trades": [dict(r) for r in self.ROWS]}
        dropped = pipeline.forget_filings(state, output, {"F2"})
        self.assertEqual(dropped, 2)
        self.assertEqual([t["id"] for t in output["trades"]], ["a", "d"])
        self.assertEqual(list(state["processed"]["house"]), ["F1"])

    def test_forgetting_is_a_noop_for_unknown_ids(self):
        state = {"processed": {"house": {"F1": "2026-01-01"}}}
        output = {"trades": [dict(r) for r in self.ROWS]}
        self.assertEqual(pipeline.forget_filings(state, output, {"NOPE"}), 0)
        self.assertEqual(list(state["processed"]["house"]), ["F1"])


class TestFutureDateInvariant(unittest.TestCase):
    def test_executive_future_trade_date_is_invalid(self):
        rows = [{"chamber": "executive", "tx_date": "2028-03-23",
                 "filing_date": "2026-05-08"}]
        self.assertEqual(pipeline.invalid_trades(rows), rows)

    def test_house_future_trade_date_is_the_filers_statement(self):
        # The e-filed form itself says the date; re-parsing reproduces it,
        # so flagging it would re-download the filing forever.
        rows = [{"chamber": "house", "tx_date": "2026-12-26",
                 "filing_date": "2026-08-01"}]
        self.assertEqual(pipeline.invalid_trades(rows), [])


class TestFailedSource(unittest.TestCase):
    """A source whose listing fails is skipped for the run; the others still
    update and its published filings stay untouched."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        base = Path(self.dir.name)
        self.output = base / "congress-trades.json"
        self.state = base / "state.json"

    def tearDown(self):
        self.dir.cleanup()

    def _run(self, sources):
        logs = []
        result = run(sources, today=TODAY, output_path=self.output,
                     state_path=self.state, generated_at="2026-07-02T00:00:00Z",
                     log=logs.append)
        return result, logs

    def test_one_failing_source_does_not_stop_the_others(self):
        def refused():
            raise RuntimeError("HTTP 403 Forbidden")
        senate = _source([], lambda r: [], chamber="senate")
        senate.list_filings = refused
        house = _source([StubRef("h1")], lambda r: [_trade(r.fid)], chamber="house")
        result, logs = self._run([senate, house])
        self.assertEqual(result.failed_sources, ["senate"])
        self.assertEqual(result.new_trades, 1)
        self.assertTrue(any(m.startswith("::warning::senate: listing failed")
                            for m in logs))

    def test_failed_source_keeps_its_published_filings(self):
        senate = _source([StubRef("s1")], lambda r: [_trade(r.fid)], chamber="senate")
        self._run([senate])
        before = json.loads(self.output.read_text())["trades"]
        def refused():
            raise RuntimeError("HTTP 403 Forbidden")
        senate.list_filings = refused
        result, _ = self._run([senate])
        self.assertEqual(result.failed_sources, ["senate"])
        self.assertEqual(json.loads(self.output.read_text())["trades"], before)
        self.assertIn("s1", load_state(self.state)["processed"]["senate"])

    def test_failure_is_recorded_and_cleared(self):
        def refused():
            raise RuntimeError("HTTP 403 Forbidden")
        senate = _source([], lambda r: [], chamber="senate")
        senate.list_filings = refused
        self._run([senate])
        self.assertEqual(load_state(self.state)["sources"],
                         {"senate": {"failing_since": TODAY.isoformat()}})
        senate.list_filings = lambda: []
        self._run([senate])
        self.assertNotIn("sources", load_state(self.state))


class TestPausedSources(unittest.TestCase):
    TRADES = [{"chamber": "senate", "filing_date": "2026-10-21"},
              {"chamber": "senate", "filing_date": "2026-10-22"},
              {"chamber": "house", "filing_date": "2026-10-26"}]

    def _state(self, since):
        return {"sources": {"senate": {"failing_since": since}}}

    def test_first_failure_day_tracks_the_failing_since_date(self):
        state = {}
        pipeline.track_sources(state, ["senate", "house"], ["senate"],
                               date(2026, 10, 27))
        pipeline.track_sources(state, ["senate", "house"], ["senate"],
                               date(2026, 10, 28))
        self.assertEqual(state, self._state("2026-10-27"))

    def test_one_bad_morning_is_not_a_pause(self):
        self.assertEqual(pipeline.paused_sources(
            self._state("2026-10-27"), self.TRADES, date(2026, 10, 27)), [])

    def test_second_day_is_a_pause_with_the_newest_filing(self):
        self.assertEqual(
            pipeline.paused_sources(self._state("2026-10-27"), self.TRADES,
                                    date(2026, 10, 28)),
            [{"chamber": "senate", "label": "Senate", "since": "2026-10-27",
              "newest": "2026-10-22"}])

    def test_pause_line_states_both_facts(self):
        line = pipeline.pause_line({"label": "Senate", "since": "2026-10-27",
                                    "newest": "2026-10-22"})
        self.assertIn("failed since 2026-10-27", line)
        self.assertIn("newest Senate filing shown is 2026-10-22", line)

    def test_healthy_state_pauses_nothing(self):
        self.assertEqual(pipeline.paused_sources({}, self.TRADES,
                                                 date(2026, 10, 28)), [])



class TestUnreadable(unittest.TestCase):
    def test_glyph_codes_are_a_scan(self):
        # The 12-Aug-2026 278-T: a signature, then unmapped glyph codes.
        text = ("KEITH SONDERLING Digitally signed by KEITH SONDERLING\n"
                "8/20/26\nDate: 2026.08.20 16:24:34 -04'00'\n"
                + "(cid:50)(cid:42)(cid:40)(cid:3)(cid:53)" * 5)
        self.assertTrue(pipeline.unreadable(text))

    def test_stray_code_in_a_real_report_is_readable(self):
        text = "Apple Inc (AAPL) [ST] P 01/02/2026 01/09/2026 $1,001 - $15,000 (cid:149)\n" * 3
        self.assertFalse(pipeline.unreadable(text))

    def test_plain_text_is_readable(self):
        self.assertFalse(pipeline.unreadable("no codes here at all"))
