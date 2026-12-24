"""Checks on the generated site data, run AFTER the daily refresh.

NOT part of the pre-fetch gate, and the file name says so: the gate runs
``test_*.py``, this is ``check_*.py``. These checks read what the last run
committed, so in the gate one bad file locks the pipeline. The gate stops the
run, and only a run can rewrite the file. That happened on 24 December 2026:
an FAQ answer grew to 61 words overnight, the limit is 60, and the refresh and
its fallback both stopped before they fetched anything.

A rule about OUR CODE belongs in the gate, with data the test builds itself
(``TestBuying.test_the_longest_answers_stay_within_the_length``). A rule about
the PUBLISHED DATA belongs here, where the refreshed data is already pushed: a
failure turns the run red and stops nothing.

    python3 -m unittest discover -s tests/congress -p 'check_*.py'
"""

import json
import unittest
from pathlib import Path

from congress import indexnow, sectors

DATA = Path(__file__).resolve().parents[2] / "landing" / "src" / "data"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def pages(kind: str) -> list[Path]:
    """The page files of one folder, without its _index.json."""
    return [f for f in sorted((DATA / kind).glob("*.json"))
            if not f.name.startswith("_")]


class TestAnswers(unittest.TestCase):
    def test_answers_stay_within_the_length(self):
        files = pages("members") + pages("tickers") + [DATA / "buying.json"]
        long = [(f.name, x["q"], n) for f in files for x in load(f).get("faq", [])
                if (n := len(x["a"].split())) > 60]
        self.assertEqual(long, [])


class TestTickerPages(unittest.TestCase):
    def test_every_link_points_at_a_page(self):
        slugs = {f.stem for f in pages("tickers")}
        rows = list(load(DATA / "late.json")["worst"])
        for f in pages("members"):
            m = load(f)
            rows += m["trades"] + ((m.get("holdings") or {}).get("ranked") or [])
        dead = {r["tickerSlug"] for r in rows if r.get("tickerSlug")} - slugs
        self.assertEqual(dead, set())

    def test_every_page_carries_an_industry(self):
        # The badge and the /tickers filter both assume full coverage. The
        # page universe is re-picked every run, so a stock can arrive before
        # anyone has classified it: add it to congress/sectors.json.
        maps = sectors.load()
        missing = [t["ticker"] for t in load(DATA / "tickers" / "_index.json")["tickers"]
                   if not sectors.ticker_sector(t["ticker"], maps)]
        self.assertEqual(missing, [])


class TestIndexNow(unittest.TestCase):
    def test_the_generated_pages_are_submitted(self):
        urls = indexnow.daily_urls()
        self.assertGreater(len(urls), 20)
        self.assertIn("https://capitolledger.io/members/nancy-pelosi", urls)

    def test_hidden_pages_are_not(self):
        hidden = {f"{indexnow.SITE}/tickers/{t['slug']}"
                  for t in load(DATA / "tickers" / "_index.json")["tickers"]
                  if t.get("indexable") is False}
        self.assertFalse(hidden & set(indexnow.daily_urls()))


if __name__ == "__main__":
    unittest.main()
