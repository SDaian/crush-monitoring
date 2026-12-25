# congress/ — the Capitol Ledger pipeline

Fetches trade disclosures from the three official sources, normalizes them
into one schema, and writes every data file the site and the morning email
read. Run as `python3 -m congress <command>`; `--help` lists them all.

The rules behind each choice below, with the incident that set each one,
are in [`CLAUDE.md`](../CLAUDE.md). This file says what each part does and
how to run it.

## Sources (official only)

| Chamber | Listing | Filing documents |
|---|---|---|
| Senate | `efdsearch.senate.gov`: a disclaimer POST (CSRF), then the JSON search (`/search/report/data/`, report type 11 = PTR) | Electronic PTRs are HTML tables; paper filings (`/search/view/paper/…`) are scans |
| House | `disclosures-clerk.house.gov`: the yearly index ZIP `public_disc/financial-pdfs/<YEAR>FD.zip` (TSV; FilingType `P` = PTR) | `public_disc/ptr-pdfs/<YEAR>/<DocID>.pdf`; e-filed PTRs are text PDFs, paper ones are scans |
| Executive (President) | `extapps2.oge.gov/201/Presiden.nsf`, OGE Form 278-T. The President is in no browsable OGE view, so his filings are listed by document UNID in `oge_filings.json` | `.../PAS+Index/<UNID>/$FILE/<name>.pdf`, scanned PDFs with an OCR text layer |

A source that fails to list is skipped for the run and keeps its published
filings; the others carry on. `pipeline.track_sources` records the first day
of a failure in `state.json`, and a source failing on two different days is
named on the site and at the top of the morning email.

Scanned filings, and text layers made only of unmapped glyph codes
(`(cid:N)`), are recorded as paper in `skipped_filings` with a link and never
retried. A filing with readable text that yields no rows is a parse error: it
is listed as skipped and **retried on every run**, so a parser fix heals it.
A fix does not reach rows already published; `fetch --reparse-invalid`
re-downloads the filings whose rows break an invariant.

### Amended reports (`pipeline.apply_amendments`)

An amendment is a full restatement of a report with corrections. The Senate
listing names it in the title: "Periodic Transaction Report for 05/15/2025
(Amendment 1)", where the date is the day the report was first filed
(`senate.report_version`). An amended report counts once:

- The rows of the earlier version are removed. The earlier version is a
  filing by the same member for the same report date (the listing can be one
  day off), with a lower version number, that shares at least half of its
  rows with the amendment. The title alone is not enough: a member can file
  two reports on one day. When no earlier filing shares the rows, nothing is
  removed and a `::warning::` names the filing, once, on the run that first
  reads the amendment.
- The amendment's rows keep `filing_date` = the day the report was first
  filed (from the version we held, else from the title) and gain `amended` =
  the day the amendment arrived. The row links the amended document.
- A report first filed before the window leaves with its year, whenever its
  amendment arrived.

The pass runs on every successful Senate listing, over the published rows,
so it needs no re-download and a second run changes nothing.

Known limit: the House index does not name amendments, and a House filing
that repeats a trade of an earlier filing marks the row "New". Those rows
(13 on 10 Nov 2026) are not provably duplicates and stay as filed.

## Executive 278-T (`oge.py` → chamber `executive`)

The 278-T is a scanned form with a noisy OCR layer (`5`→`S`, `0`→`O`,
`1`→`l`). `oge.parse_transactions` anchors on the regular
`<type> <date> No <amount>` tail of each row and snaps the amount to the
STOCK Act brackets, which corrects most OCR damage.

The early filings held only bonds; since June 2026 they also list stocks and
ETFs. The form has no ticker column, so `tickermatch.py` resolves each equity
name **exactly or not at all**: from the curated `OVERRIDES` map, then from
the name–ticker pairs in the House and Senate rows. A miss prints a
`::warning::`; add the name to `OVERRIDES` and the next run's retick pass
fills the ticker in, with no re-download.

To track a newly posted 278-T, append its `unid` and `filename` to
`oge_filings.json`.

## Holdings (`holdings.py` → `docs/data/holdings.json`)

A PTR discloses trades; positions live in the **annual** report. `congress
holdings` parses the individual stocks and options from each featured
member's latest annual report:

- **House**: the Schedule A text PDF (`[ST]` stock, `[OP]` option).
- **Senate**: the eFD annual report's Assets table (HTML).
- **Executive**: the OGE 278 is a scanned image, so it is link-only.

Each member carries a `reason` (`holdings.classify`): parsed, scanned, no
assets parsed, funds only, no filing, or error. "Funds only" is correct data,
not a gap. A fetch that fails keeps the member's published holdings, and
reports the error in the run log only. The file has no timestamp, so it
changes, and commits, only when a report changes.

The member pages roll the snapshot forward with every later trade
(`landing_data.rolled_holdings`): buys add, sells subtract, options expire.
Values are bracket midpoints, never share counts.

## Prices and returns (`prices.py` → `returns.json`, `performance.json`)

For every disclosed **buy** of a listed US equity, `congress prices` records
the stock's change since the trade date, beside the S&P 500's change over the
same window (`bench_pct`). `performance.py` turns that into each featured
member's "$1 in every buy vs $1 in the S&P" series. This is the stock's
move, **not** the member's profit: holding period, sells and position size
are unknown, and the entry is the trade date's close, not the fill price.

Data comes from Twelve Data (`CONGRESS_PRICES_KEY`, 800 calls/day, 8/min).
Only `prices.fetch_raw` touches the network. A total miss keeps the previous
files. Each history is fetched once and kept in `PRICE_CACHE_DIR` for the
technical readings, which need the same symbols; `congress warm-prices` fills
that folder the night before (`.github/workflows/warm-prices.yml`).

## Technical readings (`indicators.py`, `market.py` → `ai-indicators.json`)

`congress ai` computes a reading for every symbol that has a ticker page:
RSI(14), the 8/21 EMA pair, the 20/50/200-day averages, period returns,
relative volume, the 52-week range and 1-year volatility. Records flagged
`featured` feed the morning scorecard and the tracker's "Featured stocks"
tab.

- **Seven votes.** `indicators.votes` decides one buy/hold/sell vote per
  check; `ai_score` counts them into a label; every surface shows the
  breakdown and "not investment advice". Volatility and the market reading
  never vote. Changing the vote set bumps `SCORE_VERSION`.
- **The score is stored.** Each record carries `score` (`score_record`: the
  label, the tally and every vote). The tracker's Featured tab words that
  record and decides nothing itself. A run that skips the fetch still
  re-scores the file, and writes it only when a score changed.
- **Named signals** (golden/death cross, RSI crossing 30/70, new 52-week
  high/low) on featured symbols go to `meta.new_signals`, which the morning
  report shows once, as its "Signals overnight" section.
- **Market context** (`market.py`): our own 20-day realized volatility of
  SPY, labelled "S&P 500 volatility" and never "VIX".
- `--skip-if-closed` skips the paced fetch when no new session has closed.

## Site data (`landing_data.py` → `landing/src/data/`)

`congress landing` writes everything the Astro site builds from: the feed
and stats, `/late`, `/what-congress-is-buying`, one JSON per member page and
ticker page (with their FAQ answers, holdings, committee seats and technical
read), `market.json`, and the indexes. A page file the run did not write is
deleted. `sectors.py` + `sectors.json` badge each stock with an industry and
list a member's trades in industries their committees oversee
(`committees.py`).

## Morning report (`daily_report.py`, `email_template.py`)

`python3 -m congress.daily_report` builds one payload and delivers it as:

- an email to the owner over SMTP (`SMTP_USER`, `SMTP_PASS`),
- the same email to subscribers through Buttondown (`buttondown.py`),
- `landing/src/data/report.json` and a dated copy, for `/report`.

The run records the day only when an email went out; either copy counts. It
opens no GitHub issue (it did until 10 Nov 2026).

Disclosures lead, then the featured scorecard, then overnight signals and
rating flips. "New" means not yet reported: a disclosure inside a 45-day
lookback that no report has sent, and a signal from a close newer than the
last report's. The report sends once a day, and skips quiet days (no new
close and no new filing). A quiet day changes nothing, so `/report` is always
the last edition that went out. Two separate traffic emails, daily and on
Mondays weekly, come from Vercel Web Analytics (`analytics.py`).

## The cron fallback (`fallback.py`)

A Raspberry Pi dispatches the daily workflow; the workflow's own cron is the
fallback for the day the Pi is off. `python3 -m congress.fallback` is the
cron run's first job: it asks the Actions API whether the Pi's dispatch (the
run named "Daily refresh") already succeeded in the last 20 hours, and when
it did, the refresh job is skipped. Any error answers "run".

## When an optional step fails (`scripts/optional.sh`)

The run carries on and pushes its data, and its last step turns it red. Open
the run in the Actions tab: the errors at the top name each failed command,
the time and the reason, and the summary below shows the end of its output.
The afternoon fallback then tries again: what worked in the morning is skipped.

## Social drafts (`social.py`, `typefully.py`)

`congress social` turns notable new filings (a featured member, a bracket
floor of $1M or more, or more than 90 days late) into a card image and post
copy, and creates **unpublished** Typefully drafts for the owner to approve.
Live needs both `TYPEFULLY_API_KEY` and the variable `SOCIAL_LIVE=true`;
otherwise the run renders the cards as the `social-cards` artifact and writes
nothing. The card is attached automatically; if the upload fails the draft
carries an `[attach card: …]` note instead.

- Design: `social/card_template.html`; wording: `social/copy_template.txt`.
- State: `social_state.json` maps `chamber:filing_id` to its draft. Delete an
  entry to re-draft that filing.

## Search push (`indexnow.py`)

`congress indexnow` sends the day's changed, indexable pages to IndexNow
(Bing, Yandex and the engines they feed). The key in `landing/public/` is
public by design.

## Files in this folder

| File | Kind |
|---|---|
| `members.json` | Roster with filer-name aliases. `congress roster` rebuilds it and keeps the aliases. Add a spelling here when `congress fetch` warns about a filer. |
| `featured.json` | The featured members. Hand-maintained. |
| `oge_filings.json` | The President's 278-T documents. Hand-maintained. |
| `sectors.json` | Committee → industries and ticker → industry. Hand-maintained. |
| `state.json` | Processed filing ids and failing sources. Generated. |
| `report_state.json` | The last report: date, ratings, reported ids. Generated. |
| `social_state.json` | Drafted filings. Generated. |

Only `http.py` imports `requests`, and only the two `extract_pdf_text`
functions import `pdfplumber`. Every parser is stdlib-only, so the tests run
offline.

## Usage

```bash
# offline tests: no network, no third-party packages
python3 -m unittest discover -s tests/congress -p 'test_*.py'
# the published pages against their rules; the Action runs it after a refresh
python3 -m unittest discover -s tests/congress -p 'check_*.py'

# live commands (pip install -r congress/requirements.txt first)
python3 -m congress fetch --dry-run          # list what would be fetched
python3 -m congress fetch --limit 25         # a capped run
python3 -m congress senate --debug-dump d    # one source, save raw payloads
python3 -m congress parse-ptr file.html      # parse a local filing, no network
python3 -m congress landing                  # rebuild the site's data files
```

The development sandbox cannot reach the government sites, so parsers are
written against `tests/congress/fixtures/`. When a live run surprises us,
dispatch the workflow with a `limit`: that saves the extracted text of each
fetched filing to the run's `congress-fetch-debug` artifact. Fix the parser,
add the text as a fixture, and push.

## Data limits (by law, not by us)

- A filing may arrive 30 to 45 days after the trade.
- Amounts are brackets ($1,001–$15,000 … $50,000,001+), never exact.
- A trade may belong to a spouse (SP), a joint account (JT) or a dependent
  child (DC).
