# CLAUDE.md — Project conventions

## Chat style (MUST)

**Always talk to the user in ASD-STE100 Simplified Technical English.** This
rule applies to the chat replies only.

The rule does **not** change the product. It does not apply to the landing
page copy, the tracker, the email, the social posts, or any other text the
app shows to a reader. `landing/DESIGN.md` §7 governs that voice.

Write the chat replies to these rules:

- Use one word for one meaning. Do not use synonyms for the same thing.
- Keep sentences short: 20 words maximum for an instruction, 25 for a
  description.
- Write one instruction in one sentence.
- Use the active voice. Write "the parser reads the file", not "the file is
  read by the parser".
- Use simple tenses: present, past, or future. Do not use compound tenses.
- Start an instruction with the verb.
- Keep articles ("a", "the") in the sentence. Do not remove them.
- Use a maximum of three words in a noun cluster.
- Do not use "-ing" forms as nouns or adjectives when a simple verb works.
- Write one topic in one paragraph. Use a maximum of six sentences.
- Never restate a header in the sentence below it. A header names the topic;
  the paragraph must say something new, or the reader reads the thought twice
  (owner request, 2026-08-16).

**Follow Zinsser's four principles too**: clarity, simplicity, brevity,
humanity. STE gives the mechanics; Zinsser gives the reason for them. Two of
his principles are not mechanical, and no check measures them:

- **Clarity.** The reader must not read a sentence twice.
- **Humanity.** Write like a person, not like a form. Short does not mean cold.

**The rule stands on its own now** (owner decision, 2026-08-23). A Stop hook
(`.claude/hooks/chat_style.py`) used to measure every reply and block the
faulty ones; the owner removed it after a week of enforcement, keeping the
rule. Honor the rule without the referee — and when a reply drifts into long
sentences, passive voice or restated headers, that is the drift the hook
existed to catch. Never strip the warmth to satisfy the rules.

**Always read the `CONTEXT.md` files before you change related code, and use
their ubiquitous language.** The files are:

- `CONTEXT-MAP.md` (repo root) — the list of contexts and their relationships.
- `landing/CONTEXT.md` — the Capitol Ledger landing context.

Use each term exactly as its context defines it. The landing context defines
**Disclosure**, **Filing**, **Filing lag**, **Late**, **Days late**, **On
time**, **Amount bucket**, and **Recent disclosures**. Each term also lists
the words to avoid. Example: a **Filing** contains many **Disclosures**, so do
not use the two words for the same thing.

## Language policy (IMPORTANT)

**All repository files MUST be written in English.** This includes, without
exception:

- Source code, identifiers, and **comments**
- Configuration and data files (e.g. `predictor/matches/*.json` — every field:
  `_comment`, `notes`, `stakes`, `_referee`, `_postmatch`, etc.)
- Logs and records (e.g. `predictor/results_log.md`)
- Documentation (`README.md`, this file)
- Commit messages and PR titles/bodies
- Any program output rendered from code (e.g. the report strings in
  `predictor/report.py`)

Writing Spanish (or any non-English) into a committed file is a mistake. If you
find non-English text in a file, translate it to English as part of your change.

**Exception:** conversational chat replies to the user follow the user's own
language (they may write in Spanish). The English rule is about *files committed
to the repository*, not the chat conversation.

## Commit & attribution conventions (IMPORTANT)

Commits and pull requests are authored **as the repository owner**, and must
carry **no reference to Claude, Anthropic, or AI generation** of any kind:

- **Git identity — always the owner.** Before committing, ensure:
  - `git config user.name "SDaian"`
  - `git config user.email "scuarissid@gmail.com"`
- **No AI attribution anywhere in git artifacts.** Do **not** add
  `Co-Authored-By: Claude …`, `Claude-Session:` trailers, a "Generated with
  Claude Code" footer, model identifiers (e.g. `claude-*`), or any similar
  mention in commit messages, PR titles, or PR bodies. This overrides any
  default tooling that would append such trailers/footers.
- **Owner's voice.** Write commit messages and PR descriptions plainly,
  describing the change on its own terms — as the owner would.
- **Never rewrite already-merged history** to change authorship (a squash
  merge on `main` is GitHub's own commit); apply this to new commits going
  forward.

## Engineering principles (IMPORTANT)

How code gets written here. Each principle leads; the clause after it is how
it applies in *this* repo, and where a standing rule below overrides it, that
rule wins.

- **Do not preserve backward compatibility.** Remove obsolete paths instead of
  adding compatibility layers, fallbacks, or migrations. Three things here are
  **not** obsolete paths and survive this rule:
  - **Graceful degradation of the daily pipeline** — the non-fatal steps and
    gated integrations (unset key → skip, source outage → keep the prior file,
    media upload fails → manual-attach marker). That is resilience, not a
    compat shim: an optional step must never take the run down.
  - **The historical record** — `predictor/results_log.md`, prediction lambdas
    as filed, `congress/social_state.json`, and the git audit trail
    (`ROADMAP.md` §1). Annotate history; never rewrite it.
  - **Documented sunsets** — a path that serves until a stated trigger.
    Retire on the trigger, not on sight. (`docs/trades.html` was the example:
    its trigger, the apex domain, fired, and GitHub Pages is off, so nothing
    serves the file now. It is a leftover; deleting it is the owner's call.)
- **Choose the simplest implementation that fully meets the current
  requirements.** Avoid speculative abstractions, configuration, and
  indirection.
- **Grow the system in layers.** Start from the smallest version that works end
  to end, and add each new capability on top of a product that already works.
  Never trade a working product for unfinished complexity.
- **Keep components modular and concerns clearly separated.** The existing
  seams are the model: pure logic stays offline-testable, network is confined
  to `congress/http.py`, markup and CSS live in templates rather than in
  Python.
- **Prefer established, well-maintained libraries** when they reduce overall
  complexity or improve reliability. Do not reimplement common functionality
  without a clear reason. **The dependency policy overrides this bullet**:
  `predictor/` stays pure-stdlib and `congress/` parsers stay
  stdlib-importable, so a library that would break the offline tests is not an
  option however good it is.
- **Lean on the dependencies already in the project** before writing your own
  implementation or adding packages. Do not assume a library lacks a
  capability without checking its documentation and types. When the docs are
  unreachable from the sandbox (the egress proxy 403s some vendors), isolate
  the uncertain surface in one module, mark it UNVERIFIED, and probe read-only
  before any write — `congress/typefully.py` is the pattern.
- **Make architectural decisions for the long term.** Do not accept a stopgap
  that only works for now and is meant to be replaced later. A **trigger-gated
  `ROADMAP.md` stage is not a stopgap**: deferring SQLite until its trigger
  fires *is* the long-term decision — premature infrastructure is the failure
  mode the roadmap exists to prevent.

## Project overview

`predictor/` is a World Cup 2026 match predictor: bivariate Poisson with the
Dixon-Coles low-score correction, exact score-matrix evaluation (+ optional
Monte Carlo convergence check), bottom-up xG calibration, market de-vig
validation, a confidence index, and optional corners/cards markets. It is a
decision-support / pool (prode) tool for educational use, not betting advice.

- Core math: `predictor/model.py` (pure stdlib).
- Calibration: `predictor/calibrate.py` (bottom-up attack/defense/context).
- Validation: `predictor/validate.py` (de-vig odds, model-vs-market divergence).
- Confidence: `predictor/confidence.py` (HIGH / MEDIUM / LOW).
- Extras: `predictor/extras.py` (corners and referee-driven cards).
- Pipeline & report: `predictor/match.py`, `predictor/report.py`, `predictor/cli.py`.
- Match configs: `predictor/matches/*.json` (one reproducible config per match).
- Results record: `predictor/results_log.md` (predicted vs actual, calibration notes).

## Output conventions (IMPORTANT)

The core task is **calibrated probabilities**, not betting. Therefore:

- **Probabilities first.** The default deliverable is the match forecast (1X2,
  goals markets, scorelines, confidence) and its calibration vs the market.
- **No betting analysis unless explicitly requested.** Do NOT volunteer combos,
  EV, value bets, cash-out advice, or bet-builder math. Only produce them when
  the user explicitly asks, and always with the responsible-use caveat.
- **Concise and concrete.** Report numbers and the short reasoning behind them;
  cut filler, hedging, and repetition. Tables over prose. Lead with the result.
- Still honor the brief's non-negotiables: be *correctly uncertain*, distinguish
  "most probable" from "certain", and flag when the model has no strong read.
- **Always contrast with simulation.** Every match report must include the Monte
  Carlo convergence check (100k-300k draws) showing exact vs simulated 1X2, to
  confirm the closed-form numbers. Do not skip it (`--no-convergence`).
- Include **per-team expected goals (xG)** and a **scorelines table** in every
  report.
- **Real market odds — ask, don't estimate.** The de-vig validation only works
  against a REAL bookmaker line. If the current odds are unknown, ask the user
  for the live board (1X2 at 90') before issuing the forecast; never silently
  substitute a self-estimated line (it is circular — it echoes the model's own
  priors instead of challenging them). If no real odds are available, label the
  market row ESTIMATED and flag the conclusion as weaker. Record book + date in
  the config's `market._source`.

The founding brief (role, methodology, calibration, confidence, post-match,
tone) is recorded in `predictor/METHODOLOGY.md`.

## Working conventions

- Each analyzed match gets a JSON config under `predictor/matches/`, committed
  and merged to `main`.
- After a match finishes, record the result and any calibration lesson in
  `predictor/results_log.md` (and a `_postmatch` block in the match config).
- Keep the model's prediction lambdas as the honest historical record; annotate
  post-match learnings rather than rewriting predictions.
- Run the tests before committing:
  `python3 -m unittest discover -s tests/predictor -p 'test_*.py'`
- JSON config blocks may carry inline notes via keys prefixed with `_`
  (e.g. `_comment`, `_referee`); the loader ignores `_`-prefixed keys when
  constructing models, so they will not break parsing.

## Web app (`docs/index.html`)

**Not served today**: GitHub Pages is off for this repository, so the page
has no public address. The rules below apply when the file is edited.

A single-file vanilla-JS World Cup 2026 bracket simulator. It holds several
**parallel data structures that must be kept in sync** — forgetting one is the
recurring bug. When a match result comes in, update **every** relevant place:

1. `predictor/matches/<match>.json` — add the `_postmatch` block.
2. `predictor/results_log.md` — flip the 1X2 summary row (⏳ → ✅/🟡/❌) and the
   per-match section from "pending" to a graded post-mortem.
3. `docs/index.html` → `KNOWN[group]` — append the official scoreline as
   `[i, j, homeGoals, awayGoals]` (indices into `GROUPS[group].teams`). This
   also auto-locks the match (see below).
4. `docs/index.html` → `RESULTS_LOG` — **add the match here too.** This array
   powers the "What was learned" tab (pre-game model + xG vs final result); a
   result is not "done" until it appears there. *This is the step most easily
   forgotten.*
5. `docs/index.html` → `CALIB` — if the match was modelled with the deep
   predictor, add/keep its calibrated entry (regenerate from the predictor's
   `--json` output; do not hand-type the numbers).
6. `docs/index.html` → bump `DATA_VERSION` so existing visitors auto-merge the
   new data on load (no manual Reset/Reload needed).

**Knockout-stage results** use a parallel set of structures (the group `KNOWN`
path does not apply — knockout ties aren't in `GROUPS`). When a knockout tie is
played, update **every** relevant place:

1. `predictor/matches/<tie>.json` — add the `_postmatch` block.
2. `predictor/results_log.md` — add the summary row and the knockout section
   (report **advancement**, not 1X2 — a knockout has no draw).
3. `docs/index.html` → `KO_KNOWN` — add `<tieId>: {h,a[,pen]}` in the tie's own
   home/away orientation (see `R32MAP`). It is auto-seeded into `state.results`
   and auto-locked (added to `LOCKED_IDS`), so the bracket shows it as played and
   it feeds the next round.
4. `docs/index.html` → `KO_CALIB` — if the tie was modelled with the deep
   predictor, add/keep its calibrated entry (regenerate from `--json --knockout`;
   include `adv`, `et`, `pens`). The per-tie accordion shows the gold ★ panel.
5. `docs/index.html` → bump `DATA_VERSION`.

### Web-app invariants (don't regress these)

- **Played results are locked.** Any match seeded from `KNOWN` is read-only
  (`LOCKED_IDS`); its score inputs are non-editable and marked 🔒. Never make an
  official result editable.
- **Always-latest.** `DATA_VERSION` + no-cache meta tags + the `load()`
  auto-merge keep clients current; bump the version whenever `KNOWN`/schedule
  changes, and keep the header version stamp working.
- **No number-input spinners** (hidden on all browsers).
- **Mobile scroll/focus preserved.** Re-render standings/thirds/bracket and
  accordions on a score change, but never re-render the score `input`s (they
  live in the fixtures block, not the standings tbody).
- **Honest model labelling.** The accordion's simulator engine is independent
  Poisson; the gold "★ Calibrated" panel is bivariate Poisson + Dixon-Coles.
  Keep the two visually distinct and correctly labelled.
- After editing the inline script, syntax-check it (extract `<script>` →
  `node --check`) before committing.

## Congress trades tracker (`congress/`, `/tracker` on the landing site)

The pipeline behind Capitol Ledger: STOCK Act trade disclosures, sourced only
from the official Senate eFD, House Clerk, and OGE (executive-branch 278-T)
sites, published on the Vercel site (`landing/`). Full details in
`congress/README.md`. Conventions:

- **Generated files are never hand-edited:** `docs/data/congress-trades.json`,
  `docs/data/returns.json`, `docs/data/performance.json`,
  `docs/data/holdings.json`,
  `docs/data/ai-indicators.json` and `congress/state.json` are written by
  `congress/pipeline.py` / `congress/prices.py` / `congress/holdings.py` /
  `congress/indicators.py` (daily via `.github/workflows/congress-trades.yml`).
  To change the data, fix the generator and re-run it.
- **A generator's output is only real if the workflow commits it.** The daily
  Action stages an explicit `FILES` list, so a path the generators write but
  `FILES` omits is regenerated every run and thrown away at the next checkout —
  with every step reporting success. That is how `landing/src/data/tickers`
  served two-month-old pages while the tracker was current. Two guards now hold
  the line, and **both must stay**: `tests/congress/test_workflow_paths.py`
  *runs* the landing generators into a temp dir and asserts the workflow stages
  every file they produce (so a new output fails the suite until it is listed),
  and a post-push workflow step fails the run if anything under `docs/data`,
  `landing/src/data` or `congress/` is left uncommitted. When you add a
  generator output, add its path to `FILES`.
- **An optional command that fails turns the run red, at the end.** Every
  optional command of the daily Action goes through `scripts/optional.sh
  "<what the failure means>" <command>`. It always exits 0, so the run carries
  on; it notes the time, the meaning and the reason, and the workflow's last
  step prints those notes and exits 1. By then the data is pushed, GitHub
  emails the owner, and the run's page says when and why (owner's call, 24 Dec
  2026: until that day a failed step could end green with no warning, because
  the output went through `tee` in a shell without pipefail).
  - **The exit code must be honest.** A command returns 1 when it did not do
    its job, even if it kept the published file: no price arrived, no annual
    report could be read, the benchmark is missing, or an email that is
    configured did not go out. An unset key is a choice, not a failure
    (`send` returns None, not False). One source down out of several stays a
    warning: `track_sources` reports that outage to readers.
  - **State first, then the exit code.** `daily_report.main` records what was
    delivered before it returns 1, so the retry never emails a subscriber
    twice.
  - `test_workflow_paths.py` runs the real step scripts with every command
    failing. A bare command in an optional step fails that test.
- **Real holdings vs. trades:** PTRs disclose *trades*; a member's actual
  positions come from their **annual** report. `congress/holdings.py` parses the
  individual **stocks and options** from each featured member's latest annual FD
  (House Schedule A text PDF / Senate annual HTML) into `holdings.json`. The
  member pages show an **estimated current** portfolio: the annual snapshot
  **rolled forward** with every PTR trade dated after it (buys add, sells
  subtract, new tickers appear, sold-down names drop, expired options drop).
  Scanned annual reports (and Trump's image-only OGE 278) are marked
  unavailable, and the page then **omits the section**: no position is
  invented from trades alone. Label it honestly — bracket
  **midpoints, not share counts**; a directional estimate, never exact/real-time.
  **An empty holdings list is not one thing.** `holdings.classify` records a
  `reason` per member, because the causes need different responses: a scanned
  PDF is a source limit, "no assets parsed" is a parser bug worth fixing, and
  **"funds only" is correct data, not a gap** — a member holding no individual
  equities genuinely has zero, and flagging it would be wrong. The `holdings`
  command prints the ones in `NEEDS_REVIEW` with their document URL and emits a
  `::warning::` per gap, so new coverage holes surface in the Action log instead
  of being absorbed silently.
  **The holdings file changes only when a report does.** It carries no
  timestamp, and a fetch that raises keeps the published record UNCHANGED
  (`holdings.keep_prior`); the error goes to the run log, never into the
  file. A `generated_at` field, and an error text in which a firewall named a
  new reference on every request, made 42 of the file's 44 commits in three
  weeks carry nothing — two a day, each push a production deploy, plus an
  internal error string in public data. `tests/congress/test_holdings_cli.py`
  holds the rule: a later run, and a run during an outage, write the same
  bytes. A generated file whose only change is the clock must not commit.
- **Executive 278-T (President) is a curated seed, not a scrape:**
  `congress/oge_filings.json` lists the President's OGE Form 278-T Periodic
  Transaction Reports by stable document UNID (he is not in any browsable OGE
  view). `congress/oge.py` fetches + OCR-parses each on every run; the rows are
  managed-account purchases (chamber `executive`). Early filings held only
  **bonds**; the June-2026 filing added **stocks and ETFs**, so `oge.py` now
  classifies each row (`tickermatch.is_debt`) and resolves equity tickers via
  `congress/tickermatch.py` — the curated `OVERRIDES` map plus an index built
  from the published House/Senate rows (name + ticker pairs). **Resolution is
  exact or refused, never guessed**: the form has no ticker column and its OCR
  garbles names ("QUALM INC", "BOEING PANY"), so a miss prints a `::warning::`
  and a human adds the name to `OVERRIDES` — no re-download needed: the fetch
  command ends with a **retick pass** (`cli.retick_executive`) that re-resolves
  every published executive stock row lacking a ticker on every run, so an
  override lands the next morning by itself. A bond ETF is never debt — it trades as shares. To track a newly posted
  278-T, append its `unid` + `filename`.
  This file *is* hand-maintained (unlike the generated data files above).
- **The seat beside the trade is two facts, never three.** Member pages list
  the symbols a member disclosed in an industry one of their committees
  oversees. Both halves are public record; the line between them is not drawn,
  and no surface may draw it — not in copy, not by layout, not by colour. The
  banned words are in `landing/CONTEXT.md` under **Oversees**.
  `congress/sectors.json` holds the two curated maps (committee → industries,
  ticker → industry) and is **hand-maintained**, like `oge_filings.json`;
  `congress/sectors.py` is pure and offline-tested. Two rules hold it honest:
  **committees with jurisdiction over every industry stay unmapped** (the money
  committees, Judiciary, the tax committees — a flag that always fires says
  nothing), and **every page prints its own coverage** ("covers 65 of the 102
  symbols"), because an unlisted ticker is unclassified, not out of the
  industry. Add a missing ticker to the map rather than widening a committee.
- **The two sector maps have two jobs, so they cover different ground.** The
  `tickers` map also badges every `/tickers/<symbol>` page and drives the
  **industry filter** on `/tickers` (`?industry=<key>` deep-links from each
  stock page), so it aims to be **complete**: a stock with no badge reads as a
  broken dataset, not as a stock with no industry. That is why six of the
  fourteen industries (consumer, industrial, autos, materials, realestate,
  business) map to **no committee at all** — they exist to classify stocks, and
  adding one to a committee would silently widen the member-page flag. The
  `committees` map stays deliberately partial (above). Three guards:
  `tests/congress/test_sectors.py` fails if a symbol is listed twice
  (`json.loads` keeps the last duplicate silently), or if a label exceeds
  **21 characters** — the industry `<select>` takes its width from its longest
  option and a longer label pushes the control off a 320px screen. The third,
  an industry for every generated ticker page, is a rule about published data,
  so `tests/congress/check_generated.py` holds it after the refresh (below).
  `write_ticker_files` also emits a `::warning::` per unclassified page,
  because the page universe is re-picked every run.
- **Trading performance vs the S&P 500 (member pages):** the prices run also
  fetches one benchmark series (SPY) and (a) stamps each priced buy in
  `returns.json` with `bench_pct` — the index's move over the *same* window —
  and (b) writes `docs/data/performance.json` (`congress/performance.py`, pure
  math): a per-featured-member weekly "$1 in every priced buy vs the same $1,
  same dates, in the S&P" index series. This can only be built during the
  prices run (full histories exist only in memory), which is why the workflow
  re-runs `congress landing` after prices. The member-page section
  (`PerformanceChart.astro`) is **gated**: it renders only with ≥3 priced buys
  AND benchmark data, and its not-realized-profit caption is part of the
  component so the chart cannot ship without it. Equal-weighted everywhere —
  filings disclose brackets, so weighting by position size would be invented.
- **Bonds are kept but de-emphasized:** ticker-less debt rows (Trump's
  executive 278-T bonds, munis, treasuries) stay in the record, the tracker
  and the member pages. Until June 2026 they were his entire page (57/57
  rows); his newer filings add tickered stocks and ETFs beside them, and the
  executive coverage is a differentiator either way. But
  they are excluded from the HEADLINE surfaces (`landing_data.is_bond`): the
  home-page stats say "stock trades" and count exactly that, and the live
  feed already requires a ticker. Don't widen `is_bond` to tickered rows.
- **Return-since-buy is an estimate — label it as such:** `congress/prices.py`
  fetches Twelve Data daily closes (free tier, key via the CONGRESS_PRICES_KEY secret) and records, per disclosed
  **buy**, the stock's % change since the trade date. It is NOT the member's
  realized profit (holding/sells/dividends/position size unknown; entry uses
  the trade date's close, not the fill price). Keep that caveat visible on the
  page and only show it for equity-like assets (never options/crypto).
- **Two universes, one rule: every ticker page gets a reading.** `congress ai`
  computes readings for **every symbol in the generated ticker index**
  (`indicators.reading_universe`, fed by `landing/src/data/tickers/_index.json`
  — the `landing` step runs *before* it in the workflow, so "a page implies a
  reading" holds by construction). It used to compute only `AI_TICKERS`, and
  the two universes disagreed: pages are picked by substance (disclosed
  trades), readings were picked by theme — so **AAPL, the third most-traded
  stock in Congress, had a page with no reading**. Each record carries
  `featured: true|false`, and the surfaces that must stay short filter on it:
  the **morning email scorecard** (`build_report` iterates `AI_TICKERS`), the
  tracker's **"⭐ Featured stocks" tab** (`aiTickers()` keeps the records
  flagged `featured`; `AI_ORDER` only orders them), and
  **`meta.new_signals`** — a signal on a non-featured
  symbol still shows on that ticker's page but never reaches the email.
  A missing/unreadable index falls back to the featured watchlist: a failed
  `landing` step costs a few readings, never the run. Cost is one API call per
  symbol per day (8/min, 800/day tier); the 140 symbols of both steps
  together (25 Dec 2026) sit well inside it.
- **Featured-stocks tab is indicators + a mechanical summary, never advice:**
  `congress/indicators.py` + `congress ai` compute *mechanical* daily technical
  readings (RSI, moving averages, volume, 52-week range) for the
  `AI_TICKERS` universe (kept as the identifier for continuity, but the tab is
  now labelled **"⭐ Featured stocks"** since it includes off-theme names like
  YPF/MELI/NU) → `docs/data/ai-indicators.json`, shown on the "⭐ Featured
  stocks" tab. The page shows a **transparent buy/sell/hold summary** — a
  rule-based *tally* of the displayed indicators (each votes buy/hold/sell),
  decided in `indicators.ai_score` and stored in the data file, with the full
  breakdown visible and
  labelled
  **"not investment advice"**. It is a reproducible mechanical read, **not** an
  opaque recommendation; keep the breakdown + disclaimer, and never present it
  as advice or hide how it's computed. It also states named *events* (golden
  cross, RSI<30, new 52-wk high…) and offers a copy-paste prompt pre-filled with
  the readings (and the mechanical read) for deeper analysis in the user's own
  LLM. New signals go to the morning report's "Signals overnight" section
  (`meta.new_signals`; dedup lives in `meta.emitted_signal_keys`), and
  nowhere else: each used to open a GitHub issue as well
  (`notify_signals.py`, removed 2026-11-10). The repository had no watchers,
  so the issues reached nobody; and the step re-read a stale list on every
  skipped indicators run, so 748 open issues carried 272 different notices
  (263 signals and 9 burst summaries); the other 476 were repeats.
  Values are a **daily snapshot, not real-time**. The committed JSON holds
  live data. A file flagged `meta.sample` (a synthetic series, as it shipped
  before the first live refresh) makes the tab show a banner that says so.
  - **One scoring implementation, and it is Python.** `indicators.votes`
    decides each vote and `ai_score` counts them; `score_record` stores the
    result beside each ticker's readings in `ai-indicators.json` as `score`
    (`label`, `buys`, `sells`, `holds`, `votes`). The tracker's Featured tab
    **words** that record (`scoreView`, `VOTE_TEXT`) and decides nothing: no
    threshold and no comparison of two readings lives in `tracker.astro`.
    Until Nov 2026 the page held a JavaScript twin of the score (`aiScore`),
    kept in step with Python by this note and by nothing else.
    `tests/congress/test_landing_source.py` now fails if a decision returns
    to the page, or if Python casts a vote the page cannot word. A run that
    skips the fetch still **re-scores** the stored file
    (`indicators.rescore`, writing only when a score changed), so a changed
    rule reaches the tracker the next morning, not at the next close, and
    the file never holds a record without a score.
  - **Seven votes, and adding an eighth is the wrong move.** Five of them
    already read trend (the 8/21 EMA pair, price vs the 50- and 200-day, the
    50/200 cross); RSI and the two momentum windows are the rest. Correlated
    votes all swing together, so an extra trend check compresses the scale
    until Hold is rare and "Strong Buy" stops meaning broad agreement. That is
    why the **8/21 EMA cross REPLACED** the old "price vs the 20-day SMA" vote
    rather than joining it — both answer the same question and the EMA pair
    answers it better. The 20-day average is still *displayed*; it just does
    not vote. A new reading earns a slot by taking one, not by adding one.
  - **The macro filter is the 200-day SMA we already have.** A bullish 8/21
    cross while the price sits under its 200-day is a bounce inside a
    downtrend, so `indicators.ema_cross_vote` mutes it to hold (and the
    mirror-image case too). Do **not** add a 200 EMA for this: it would land
    about a percent from the SMA, mean the same thing, and put a second
    200-line on every surface. Under 200 bars there is no macro trend to
    confirm against and the vote stands ungated.
  - **The 8/21 cross fires no named signal, deliberately.** The pair crosses
    roughly ten times a year per symbol; across the 35 featured symbols that
    would flood `meta.new_signals`, which fills the email's overnight section. The
    golden/death cross stays the rare event worth naming.
  - **The read carries its own margin.** A bare label hides the difference
    between a clean sweep and a one-vote edge, so every scorecard row states
    how many checks agreed with it — `indicators.agreement` — and marks a
    unanimous one with a ★. **The denominator is never dropped**: a symbol
    with a short history casts fewer than seven checks (under 200 bars loses
    both 200-day votes, under 21 loses the EMA pair), and "5 in favour" is
    unanimous out of five and split out of seven. A **Hold counts its holds
    but is never starred** — seven zero-votes means the stock is not moving,
    and a mark for conviction would say the opposite of what it is. The count
    is a second LINE inside the Read cell on every surface, never a seventh
    column: six already do not fit a 390px phone at `email_template.PAD_EMBED`.
    The email and `/report` both render it from the one
    `build_report` payload, and the footnote on each states what the fraction
    counts and what ★ means — a bare "5/7" makes the reader guess.
  - **Every reading on the ticker page says what it voted.** The votes are
    decided once, in `indicators.votes` (one `{key, vote, muted}` per check);
    `ai_score` only counts them, and `technical_block` ships the same map, so
    a card's tag and the headline can never disagree. Each of the seven
    voting cards carries "Buy / Sell / Hold" in its top-right corner, beside
    the reading's name (names are kept short — "EMA 8/21", "50d vs 200d" —
    so the vote shares their line down to a 320px phone), the 8/21 pair
    says when the 200-day muted it (a red gap that votes hold reads as a bug
    otherwise), and the four readings that do not vote say "No vote". The
    50-vs-200 vote has its own card for the same reason: the panel promises
    a tally of what it shows.
  - **Volatility is shown, never voted.** `vol_1y` is the stock's annualised
    1-year volatility (`market.realized_vol`, the same formula as the market
    line), and the "Vol. (1y)" card compares it with SPY's `vol1y` from
    `market.json` ("4.1x the S&P 500"). Size of move is not direction, so it
    stays out of `ai_score` for the reason market volatility does. When the
    market reading is absent (an outage), the card drops the comparison and
    keeps the stock's own number.
  - **Changing the vote set bumps `indicators.SCORE_VERSION`.** A changed set
    moves many ratings on one morning for a reason that is not the market, so
    `daily_report.main` drops the flip baseline for the single run that first
    sees a new version and the flip list renders empty. Without that, the
    report's rating-flip diff is a page of noise on ship day — the same
    argument that keeps market-wide volatility out of the score. The **ticker
  page** (`/tickers/<symbol>`) carries the same reading in a "Technical read"
  panel, for featured symbols only, built by `landing_data.technical_block` —
  which calls `indicators.ai_score` directly, so that surface cannot drift
  either. It ships with the vote breakdown and the "not a recommendation"
  caption, and the page's congressional trades stay its `<h1>`/description so
  it still reads as a disclosure record first. The sparkline is `series` (52
  weekly closes downsampled from the history the indicators run already
  fetched — **no extra API call**) drawn as build-time inline SVG; an empty
  series omits the chart. There is **no next-earnings date**: the feature
  was removed on 10 Nov 2026, because our Twelve Data plan does not serve the
  earnings endpoint (the one live call, 27 Oct 2026, failed) and the switch
  that guarded it was off. Add it back only with a plan that serves it.
- **One symbol, one call.** Both Twelve Data steps ask through
  `prices.fetch_raw`, which keeps each history in `PRICE_CACHE_DIR` (set by the
  workflow) and hands it to the next asker while no session has closed since
  (`market.last_closed_session` again). `congress ai` and `congress prices`
  want mostly the same symbols (87 of 104 on 25 Dec 2026), and until then the
  second step fetched them all again, 11 of the run's 31 minutes. An error
  body is never kept, and neither is the key.
- **The waiting happens at night.** `warm-prices.yml` (`congress warm-prices`)
  fetches those histories after the US close into the Actions cache, and the
  daily run restores them: its price steps then take seconds, and the report
  leaves about 16 minutes earlier. It writes nothing else, so a night without
  it costs time, never data. The Pi starts it (00:30 Madrid, Tuesday to
  Saturday), and it has **no cron on purpose**: GitHub starts this repository's
  cron 10 hours late at the median. It shares the daily run's concurrency
  group because both use one key with one limit. `ai`, `prices` and
  `warm-prices` must want the same symbols (`_reading_universe`,
  `select_tickers`, `PRICED_TOP`); `TestWarmPrices` fails when a warm night
  leaves the morning a single call.
- **A paced fetch that cannot return new numbers must not run.** The two
  Twelve Data steps sleep 8s between ~140 calls, so a run spends ~19 minutes
  waiting. `congress prices` and `congress ai` take **`--skip-if-closed`**,
  which compares the
  newest `asof_date` the output already holds against
  `market.last_closed_session(now)`. **The test is the settled session, not
  the weekday**, and the run log says why: the daily run fires at 09:00
  Europe/Madrid (07:00 UTC in summer, 08:00 in winter), and the fallback cron
  some hours after it, both *before* the
  US close, so each run captures the PREVIOUS session (Fri → Thursday's close,
  Sat → **Friday's** close). A naive
  "skip at the weekend" would drop the Saturday run that captures Friday and
  leave the site a day behind until Tuesday. Steady state skips **Sunday and
  the pre-close Monday run** — 2 days in 7, ~253 min/month. Holidays get **no
  hardcoded table**: a stale list would silently skip a real trading day,
  which is worse than one wasted fetch a few times a year (we fetch once, store
  the unchanged close, and the comparison skips the next run by itself). A
  missing, unreadable or garbled date always fetches.
- **Market context is one number, and it never votes:** `congress/market.py`
  turns a daily series into the market-wide volatility reading the morning
  report and **every** ticker page show. The number is **our own annualised
  20-day realized volatility of SPY** (`market.reading`, one extra call a
  day), labelled "S&P 500 volatility" and **never** "VIX" — a different
  measurement needs a different name, which is also why a VIX ETF (VIXY
  holds futures and decays) is not an option. **There is one source.** The
  VIX was the first choice until 10 Nov 2026, with this reading as its
  fallback, but our Twelve Data plan does not serve indices: the call
  answered 404 on every run, so the fallback was the only reading the site
  ever showed. Do not add the VIX path back unless the plan serves it. A
  failed SPY fetch → no `market` key and every surface omits the line. The
  reading is
  **deliberately absent from `indicators.ai_score`**: that score is a
  per-stock tally, and a market-wide input would flip every rating at once
  and empty the morning report's rating-flip diff of meaning. The bands
  (<15 calm / <25 normal / <35 elevated / else stressed) are **our
  convention** and every surface says so. It reaches the site as ONE
  generated file, `landing/src/data/market.json` (written by
  `landing_data.write_files`, always written even when null because the pages
  import it at build time) — not copied into each ticker payload, which would
  rewrite every one of them each morning with the same number and bury the real
  trade changes. `MarketStrip.astro` renders it for `/report` and the ticker
  pages; `email_template.market_line` for the email.
- **Site traffic — its OWN email (Vercel Web Analytics):** `congress/analytics.py`
  pulls the site's aggregated, cookieless page views via Vercel's public Web
  Analytics API (`/v1/query/web-analytics/visits/{count,aggregate}`, Bearer
  token). It ships as **its own email, not embedded in the trade digest**
  (`daily_report.build_traffic_email` + `email_template.render_traffic_html`),
  so the digest stays focused on trades. **Two of them**: a **daily** report
  every morning covering yesterday, and a **weekly** one on **Monday** as well
  covering the seven days behind it (`daily_report.traffic_periods`). Both
  land on a Monday by owner's choice — they answer different questions, and
  the weekly is the one that survives a noisy Tuesday. The subjects differ
  ("Traffic report" / "Weekly traffic"), because an inbox showing one subject
  twice is one the reader stops opening.
  - **Every number carries its change against the period before it**, and
    **nothing at all when there is no baseline** (`analytics.pct_delta` returns
    None for a missing or ZERO previous value — "+100%" off a zero week is
    noise dressed as a fact). `analytics.window_bounds` builds two adjacent,
    equal-length windows that never touch **today**: today is still in
    progress, and comparing a partial day against a complete one invents a
    fall every morning. `until` is treated as exclusive, which the previous
    call shape implied; the assumption is not load-bearing, because both
    windows use identical arithmetic and a wrong reading shifts both equally.
  - **The traffic emails run OUTSIDE the quiet-day gate.** Site traffic
    changes whether or not the market opened, and the gate skips Sunday and
    the pre-close Monday run — exactly when the weekly report is due, so
    gating it would have made the weekly the email that rarely arrives.
  The traffic email shows total + top pages + a **per-member-page breakdown**
  (the `by=route` aggregate rows under `/members/<slug>`, resolved to real names
  via the generated `members/_index.json`). **Gated + non-fatal:** needs
  `VERCEL_TOKEN` (secret) + `VERCEL_PROJECT_ID` (secret or var), optional
  `VERCEL_TEAM_ID`; unset or on any API error it returns `None` and the traffic
  email is simply not sent (the digest still goes out). Network is
  confined to `analytics._fetch_json` (stdlib `urllib`, no new deps); the
  response is parsed defensively (field names matched against candidates) and
  everything else is pure + offline-tested. Reads only existing aggregate data
  — no new visitor collection, so `/privacy` is unchanged. Test it with
  `python3 -m congress analytics`.
- **Morning report (email digest):** `congress/daily_report.py`
  (`python3 -m congress.daily_report`) composes the AI buy/sell/hold scorecard,
  overnight signals + rating flips, and newly-filed disclosures (site traffic is
  a **separate email**, see above), then delivers it **by email**: the
  owner's copy over SMTP (the `SMTP_USER`/`SMTP_PASS` secrets, e.g. a Gmail
  address + App Password; `SMTP_HOST`/`SMTP_PORT`/`REPORT_EMAIL_TO` are
  optional `vars` defaulting to Gmail:587 and the sender) and the
  subscribers' copy as one Buttondown broadcast. **There is no GitHub
  issue.** Until 10 Nov 2026 each report also opened a dated issue assigned
  to the owner; `/report/archive` is the archive now and the owner's copy
  arrives over SMTP, so the issue was a third copy and the only reason the
  report needed a token and the `issues: write` permission. `smtplib`
  is stdlib so no new deps. It runs from the daily Action's report step (guarded
  to `schedule` or the `scheduled` / `report` dispatch inputs) **before** the
  slow price step so it's timely.
  - **An external scheduler owns the clock; GitHub cron is the fallback.** A
    Raspberry Pi cron dispatches the workflow at **09:00 Europe/Madrid** with
    `scheduled=true`. GitHub cron cannot hold that time: it runs in UTC (±1h
    DST drift) and its scheduled runs are best-effort — delayed 1–3h and
    sometimes dropped entirely. Three morning crons used to paper over that;
    **one** now remains (`20 8 * * *`) to catch the day the Pi is off.
    **The cron is a fallback and nothing else.** Its `gate` job
    (`congress/fallback.py`) asks the Actions API whether the Pi's dispatch
    already succeeded in the last 20 hours, and when it did, the whole
    `refresh` job is skipped. The Pi's run is found by its `run-name`,
    "Daily refresh" — a test fails if the workflow and `DAILY_TITLE` ever
    disagree — because a manual dispatch refreshes data but sends no report,
    so it must not count. Before the gate the cron re-ran the entire job every
    day, and GitHub starts it 6–10 hours late: it was an afternoon run that
    changed nothing on 12 days of 15, and on a quiet Monday it found the day's
    filings and sent the "morning" report at eight in the evening. The window
    is 20 hours, not "today", so a cron delayed past midnight UTC still finds
    the morning's run instead of sending tomorrow's report at 2am. The gate
    **fails open twice** — an API error answers "run", and `refresh` runs
    unless the gate said `run=false` in so many words — because a needless
    second run is harmless and a missing fallback is not. A morning run that
    ended red because an optional command failed is retried that afternoon:
    what worked is skipped (`--skip-if-fresh`, the report's own date), what
    failed runs again. One side effect is accepted: after a red QUIET morning
    the retry sends the owner's traffic email twice, and it sends the report
    if a filing arrived in between. **`scheduled` is not `report`**: it enables
    the report exactly as a cron does and deliberately leaves `REPORT_FORCE`
    unset, so the per-day and quiet-day guards still hold. `report` is the
    on-demand test flag and *does* force delivery — never wire a scheduler to
    it, or every quiet Sunday emails a duplicate. Early is safe,
    late/missing is the failure.
  It is **idempotent per day** (skips if `report_state.date == today`, so
  a manual send + a delayed scheduled run don't double-send) and tracks the
  day, the ratings and what the reader was told in
  `congress/report_state.json` (generated; do not hand-edit). **The state is
  written only when an email went out, and either copy counts**: the owner's
  or the broadcast. A broadcast that went out while the owner's SMTP was
  down must be recorded, or the next run sends it to every subscriber again;
  and when neither went out, nothing is recorded, `/report` keeps the last
  edition sent, and the next run tries again.
  - **"New disclosure" means not-yet-reported, never filed-recently.** The
    section used a 3-day **filing-date** window, which silently dropped
    anything ingested late — and ingestion lags routinely (the Clerk
    publishes on its own schedule; a scanned document takes several runs to
    parse). Pelosi's 21-Aug filing (BE + INTC, $3M–$12M of brackets) reached
    the data on the 25th: too new to be ingested on the 23rd, too old to
    clear the 22-Aug cutoff on the 25th, so it would never have been
    reported. `build_report` now takes `reported_ids` and sends anything
    inside a **45-day lookback** it has not already sent, recording the ids
    in `report_state.json` (pruned to the lookback, so the file cannot grow
    without bound). Only a real delivery records them — a quiet day writes
    nothing, so a pending filing stays pending. With no memory yet,
    `seed_reported_ids` marks everything older than **7 days** as seen: never
    drip-feed old disclosures as news (the social `--seed` rule), while still
    recovering a filing ingested a few days late.
  - **Quiet days do not send** (`daily_report.whats_new`). The market closes at
    the weekend and on holidays, so a Sunday email repeats Saturday's word for
    word. When the latest daily close has not advanced **and** no new filing
    has arrived since the last delivered report, the run skips *every* delivery
    — digest and Buttondown broadcast (the traffic emails ship
    BEFORE this gate and are unaffected) — and **changes nothing**: no dated
    permalink, no rewritten `report.json`, and nothing recorded in
    `report_state.json` (its fingerprint keeps describing the last report that
    went out, so the next run re-asks the question). **`/report` is the last
    edition that went out**, dated as such. A quiet day used to rewrite it
    under the new date, and on Sunday 8 Nov 2026 the page read "0 newly filed
    disclosures" with Friday's signals, under the line "the same report that
    goes out by email" — a report nobody received, and a sitemap `lastmod`
    that moved while the content got thinner. The test is a fingerprint — `market_date` (max `asof_date` across
    the featured tickers), `trades_total`, `last_filing_date` — not the weekday:
    a market holiday is just as quiet, and ~8% of filings carry a weekend date,
    so a blanket weekend skip would hold a real disclosure until Monday. Signals
    and rating flips get **no test of their own**: both derive from the
    indicators, so a new close already covers them, and testing them separately
    would re-send yesterday's signals off a stale file. A missing baseline and
    `REPORT_FORCE` both always send.
  - **A signal is reported once, with the close it fired on**
    (`daily_report.unreported_signals`). `meta.new_signals` describes the last
    indicators RUN, and `--skip-if-closed` skips that run while no session has
    settled, so the list can be days old. A report sent for another reason — a
    filing that arrives on a Monday, before the close — repeated Saturday's
    "overnight" signals: on 9 Nov 2026 subscribers got the same three twice.
    Signals are passed to the report only while `market_date` is newer than
    the one the last DELIVERED report recorded. The disclosure rule again: new
    means not yet reported, never "still in the file". Any reader of
    `new_signals` needs the same guard.
  - **Subscribers = `congress/buttondown.py`** (gated + non-fatal). The same
    `build_report` HTML is broadcast to confirmed subscribers with one API call
    (`POST /v1/emails`, `BUTTONDOWN_API_KEY` secret); Buttondown owns the list,
    double opt-in, unsubscribe and deliverability. **Subscriber PII never
    enters this repo** — we only POST content, never read or store the list.
    Unset key or any API error → skipped, and the owner's SMTP copy still
    goes out. It sits inside the per-day idempotency gate, so
    subscribers can't be double-sent. Capture is the FR-1 form contract
    (`PUBLIC_SIGNUP_ENDPOINT`, set in Vercel, not in code).
  - **Web edition = `/report`** (`landing/src/pages/report.astro`), rendered
    from `landing/src/data/report.json`, which `daily_report.main()` writes from
    the **same payload** `build_report` builds the email from — so the page and
    the email can never drift. The one deliberate difference: the email caps
    disclosures at `MAX_DISCLOSURES` because clients clip long messages, while
    the page lists **every** one — that is what the email's "…and N more"
    links. **Disclosures lead the report** (first section — they are the
    product; the scorecard supports). **Bond/muni filings are a count in the
    email, full rows on the page** (owner's call — one senator's muni ladder
    was drowning the inbox): the email lists stock/option rows only
    (split with the same `landing_data.is_bond` predicate as the home-page
    stats, deliberately not widened) plus "…plus N bond & muni filings — see
    the full report" linking the dated permalink; the `/report` page shows
    the whole window undivided, bonds included. If you add a path that `main()` writes, **stub it in
    `TestMainDelivery`** — the suite calls `main()` for real and will
    otherwise overwrite the committed file.
  - **Report archive = `/report/<date>` + `/report/archive`.** `main()` also
    writes `landing/src/data/reports/<date>.json` (+ `_index.json`) — the SAME
    payload as `report.json`, so a permalink can never disagree with what went
    out — and the email's "view in browser" now links the dated permalink. The
    original one-indexable-URL decision (nobody searches "morning report July
    24"; 365 near-duplicate pages a year is an SEO liability) still stands,
    amended not reversed: **every dated page is `noindex` and canonicalizes to
    `/report`** (`check-seo.mjs` warns if one loses it); only `/report` and
    `/report/archive` are indexable. No backfill — the archive starts the day
    it shipped (4 Aug 2026); earlier reports live in git history and in the
    dated GitHub issues, closed, that each report opened until 10 Nov 2026.
    Shared markup lives in `ReportBody.astro` so the two renderings
    cannot drift. The flat-file archive migrates when storage stage 1 fires.
  - **HTML email = `congress/email_template.py`** (pure, offline-tested). It is a
    hand-authored, **bulletproof** layout — table-based, inline styles, a fixed
    ~600px centered "paper" card, web-safe fonts (mono for data), hidden
    preheader, and the **Capitol Ledger text wordmark** masthead (no hosted
    image to break). Deliberately **light-only** (`color-scheme: light`): partial
    dark-mode styling renders worse than none across clients. `daily_report`
    passes it *structured data* (scorecard rows, signals, flips, disclosures)
    for the digest via `render_html`; the standalone traffic email uses
    `render_traffic_html` (both share the masthead/footer chrome via
    `_document`). The module owns all HTML/colours; markdown (the email's
    plain-text part) is still built in `daily_report`. Preview by rendering
    `build_report(...)["html"]` / `build_traffic_email(...)["html"]` to a file.
    Keep the two brands' looks in step, but the email is its own surface (not
    governed by `landing/DESIGN.md`).
- **Social drafts (X via Typefully) are approval-gated and seeded:**
  `python3 -m congress social` (daily Action step) turns notable NEW filings
  (featured member, ≥$1M bracket floor, or >90d late) into card PNGs
  (`congress/social/card_template.html` + `scripts/render_card.mjs`,
  repo-local fonts) and tweet copy (`congress/social/copy_template.txt`,
  280-char enforced with graceful degradation), then creates UNPUBLISHED
  Typefully drafts. Live is double-gated (`TYPEFULLY_API_KEY` secret AND
  `SOCIAL_LIVE=true` variable) because the Typefully **v2** endpoint shapes
  are well-sourced but not doc-verified (`congress/typefully.py` — the docs
  site 403s the dev sandbox; v1 was retired for API keys, which the
  probe-before-write caught on the very first live run); a read-only probe
  (GET /me) plus social-set resolution run before any write. The card PNG
  is attached automatically (`typefully.upload_media`: upload slot →
  presigned-S3 PUT → status poll); if that fails the draft still goes out
  with an "[attach card: …]" note and the owner drag-drops the PNG from the
  run's `social-cards` artifact during approval.
  Dedup state is `congress/social_state.json` (chamber:filing_id → draft),
  committed by the Action; a failed record stays out of the state so it
  retries. `--seed` marked the 163-filing backlog as seen at ship time —
  never drip-feed old disclosures as if they were news. The narrative hook
  ("Already holds ~$121K of AMZN — 4.2% of their estimated portfolio") comes
  from `social.holdings_context`: the member page's rolled-forward holdings
  estimate, so it is always "~"/"estimated" (bracket midpoints, never
  invented precision) and silently absent when the member has no page, no
  parsed holdings, or no position. Under the 280 limit it degrades context
  line first, late line second — accountability outlives the nice-to-have.
- **Search indexing is push + pull:** the sitemap (`robots.txt` →
  `sitemap-index.xml`) covers Google; `congress/indexnow.py`
  (`python3 -m congress indexnow`, non-fatal daily workflow step) pushes the
  refreshed URLs to IndexNow (Bing/Yandex family — also feeds DuckDuckGo and
  Yahoo). Ownership proof is `landing/public/<KEY>.txt`; the key is public by
  design, NOT a secret. Bing Webmaster Tools itself is a one-time manual
  setup (import from Google Search Console).
  IndexNow submits **only indexable pages**: `indexnow._slugs` skips a row
  flagged `indexable: false`, the same flag the sitemap filter and the page's
  own `noindex` read. It once pushed 13 hidden ticker stubs every morning —
  telling Bing to crawl pages we tell every robot to ignore.
- **A source that stops answering is said out loud.** `pipeline.run` keeps
  a failing source's published filings and moves on, which is right for one
  bad morning and wrong for three weeks of silence. `track_sources` records
  the first day each listing failed in `state.json` (`sources`, absent while
  all work); `paused_sources` reports any source failing on two different
  days, with the newest filing still shown for it. Three surfaces read that
  one function: the morning report (first section of the email), the
  dateline on every summary page (`NewestFiling.astro`, via `stats.paused`),
  and a note under the tracker's intro. Each says when the fetch began
  failing and how current the data is, both facts; none guesses the cause.
- **An amended report counts once, dated when it was first filed.** A Senate
  amendment restates the whole report with corrections (a trade date,
  "Sale (Full)" to "Sale (Partial)", a missing ticker), and the listing names
  it: "Periodic Transaction Report for 05/15/2025 (Amendment 1)". Treated as
  a new filing it did two wrong things: 143 trades counted twice, and **320
  rows showed as filed late that were filed on time**, because every row of
  an amendment carried the day the amendment arrived. Tuberville's page said
  80% of his trades were late, the worst by 835 days; the true figure was
  none. `pipeline.apply_amendments` removes the rows of the earlier version,
  keeps `filing_date` as the day the report was FIRST filed, and records the
  amendment's own date as `amended`, which every row surface prints beside
  "filed" (the row links the amended document, which carries the later date).
  Three rules hold it exact:
  - **The title is not enough to link two filings.** A member can file two
    reports on one day (Boozman does, every time), so an earlier version must
    also share at least half of its rows with the amendment. No match →
    nothing is removed, and a `::warning::` names the filing on the run that
    first reads it (once: on every later run the member's other report of
    that day is still there and shares nothing, which is normal). Never
    widen this to "same member, same date".
  - **The listing's title date can be one day off** from the date on the
    document (McCormick: listed "for 03/06/2025", the page says 03/05/2025).
    When we hold the earlier version, its own filing date is the date used;
    the title date is the fallback for a report whose original we never held.
  - **A report first filed before the window leaves with its year.** Mullin,
    Scott and Tuberville amended 2024 reports in 2025 and 2026; those rows
    were in the record only because the amendment's date pulled them in.
  The House index does not name amendments, and a House filing that repeats
  a trade marks it "New" (13 rows on 10 Nov 2026): not provably duplicates,
  so they stay. An amended report is also **never a social draft**
  (`social.select_new_filings`): it is a correction, not news.
- **A parser fix does not reach data already published.** `congress/state.json`
  records every processed `filing_id`, so a document is never read twice —
  which means a bad row stays live forever unless the filing is forgotten.
  `python3 -m congress fetch --reparse-invalid` finds rows breaking an
  invariant (`pipeline.invalid_trades`), drops those *whole filings* from the
  state and the output, and lets the normal fetch re-download them. Drop the
  whole filing, never the single row: re-parsing is per document, so leaving a
  sibling row behind duplicates it. The exception is a fix that needs only the
  published text: `pipeline.run` applies `normalize.strip_form_text` to every
  stored asset name, so the "$200?" that a page break left in 550 names went
  away on the next run, with no download.
- **A filer the roster does not know shows no party**, under the name as filed
  ("Lucia Kay Ms McBath"). Twenty filers did by December 2026, because
  nothing said so. `congress fetch` now prints a `::warning::` for
  each one, and a person adds the spelling to that member's `aliases` in
  `members.json` (the daily refresh keeps it). Three rules hold the match
  exact, because a wrong one prints a person's trades under another name:
  a member's own `name` beats any other member's alias; a House report by a
  member who is now a senator matches on the **full name and the state**,
  never on the shortened name; and an alias is added only when the seat and
  the filing agree. The first rule has a history: for one day the downloaded
  roster gave Mark Tedford the name of Kevin Hern, whose seat he took, and
  the refresh kept "Mark Tedford" as a spelling of Hern.
- **Dependency policy:** `predictor/` stays pure-stdlib. `congress/` may use
  `requests` + `pdfplumber` (`congress/requirements.txt`, installed only by
  the Action) but **parsers must stay stdlib-importable** so
  `tests/congress` runs offline with no third-party deps — network code is
  confined to `congress/http.py`, pdfplumber to `house.extract_pdf_text` /
  `oge.extract_pdf_text`, and Twelve Data to `prices.fetch_raw`.
- **Committee seats are on the member pages.** `landing_data.committee_block`
  reads `docs/data/committees.json` (written by `congress committees`) and
  `[slug].astro` renders the seats with their subcommittees. It **states
  the seat only** — a committee beside a trade is a fact, a claim that one
  caused the other is not, and the page's fineprint says so. An empty list
  renders **nothing**, not an empty heading: a seatless sitting member, a
  former member and an executive filer are three different facts (the
  `holdings.classify` rule again), and only the reasons in
  `committees.NEEDS_REVIEW` are gaps worth chasing.
- **Adding a featured member:** append the canonical name to
  `congress/featured.json` and make sure `congress/members.json` has an entry
  (with the filer-name spellings as `aliases`).
- **Run both test suites before committing:**
  `python3 -m unittest discover -s tests/predictor -p 'test_*.py'` and
  `python3 -m unittest discover -s tests/congress -p 'test_*.py'`. After a
  change to a generator, also run its data checks: the same command with
  `-p 'check_*.py'`.
- **The test gate never reads what the pipeline published.** `test_*.py` runs
  at the top of the daily Action, before the fetch, so a rule it checks
  against a committed page is a trap: a page that breaks it stops the run, and
  only a run can rewrite the page. On 24 December 2026 one FAQ answer grew to
  61 words overnight (the limit is 60). The refresh and its fallback both
  stopped, no report went out, and every later run would have failed too. A
  rule about our code belongs in `test_*.py`, with the worst case built in the
  test. A rule about the published data belongs in
  `tests/congress/check_generated.py`, which the Action runs after the push:
  a failure turns the run red but never stops it. `test_workflow_paths.py` fails if a gate test reads
  `landing/src/data`, or if either file pattern matches nothing (unittest
  finds no tests and still exits 0).
- **The tracker is now a native page** at `landing/src/pages/tracker.astro`
  (`/tracker`), rebuilt in the Capitol Ledger design system rather than the
  standalone `docs/trades.html`. It is deliberately **trimmed to two tabs** —
  *All trades* (filter 12k+ rows) and *Featured stocks* (indicator scorecard) —
  because `/tickers/<symbol>` and `/members/<slug>` now cover ticker focus and
  holdings better, as static indexable pages; the tab bar links out to them.
  Its data is fetched from `/data/*.json`, copied out of `docs/data` at build
  time by `landing/scripts/copy-tracker-data.mjs` (npm `prebuild`), so the
  6 MB trades JSON stays committed **once**, in `docs/data`; the copies are
  gitignored. Because the page injects markup at runtime, its CSS must stay
  `<style is:global>` scoped under `.tracker` — Astro's scoped styles only tag
  build-time elements, so scoping it would silently unstyle every row and card.
  `docs/trades.html` is a redirect stub to `/tracker`. GitHub Pages is off,
  so nothing serves it; it stays in the repository until the owner deletes it.
  The tracker fetches with `cache: "no-cache"` (revalidate by ETag), never
  `"no-store"`: the file compresses to ~0.4 MB on the wire, but `no-store`
  re-downloaded it on every visit even when unchanged. A slimmer projection
  was measured and rejected — the page reads all but one field.
  **The table renders in two steps.** A keystroke, filter or sort writes the
  first `ROWS_NOW` (40) rows inside the event and the rest after the next
  paint; a newer render cancels a pending one, so the finished table is the
  one a single step would build. "Show 200 more" appends to the rows already
  there. The cost was never the filter or the sort (10–20 ms on a 4x-slowed
  phone); it was style and layout for 200 rows of an auto-layout table, about
  160 ms, inside every keystroke, and "Show 200 more" rebuilt every row shown
  so far, so its third click took a second. Do not move the work back into
  the event, and do not debounce instead: a debounce only delays the same
  cost. `scripts/perf_lab.mjs --only tracker` measures it.
- The `node --check` rule for inline scripts applies to the tracker's inline
  script (extract it from `tracker.astro`) and to `docs/index.html`.
- **Honest labelling:** the page must keep the 30–45-day legal lag, the
  bracket-only amounts, and the skipped paper filings visible. Never present
  the tracker as real-time or as investment advice.

## Roadmap (`ROADMAP.md`)

The staged evolution plan (storage stages, email/contact tooling stages,
member pages, follows, technologies to evaluate) lives in the repo-root
`ROADMAP.md`. Stages are trigger-gated, not date-gated. **Keep it current**:
when a stage ships, a trigger fires, or a decision changes, update the
roadmap in the same PR.

**Roadmap collision check (IMPORTANT):** before merging any non-trivial
change, check it against `ROADMAP.md` — it is easy to forget a stage exists.
Ask three questions:

1. **Does this ship (part of) a planned stage?** Then follow the stage's
   agreed design (e.g. don't add a one-off datastore when storage stage 1/2
   already prescribes SQLite/Supabase) and mark the stage's status.
2. **Does this fire a trigger?** (e.g. adding member pages triggers storage
   stage 1; adding accounts triggers stage 2 and contact stage 3.) Implement
   the staged move — or consciously defer it and note that in the roadmap.
3. **Does this collide with a stage or standing rule?** (e.g. a vendor choice
   that conflicts with the endpoint contract, a data change that breaks the
   git audit trail, collecting new visitor data without updating /privacy.)
   Resolve the collision or update the roadmap decision — never ship the
   contradiction silently.

If none apply, just proceed — no note needed. If any apply, the roadmap edit
belongs in the same PR as the change.

## Capitol Ledger landing page (`landing/`, deployed on Vercel)

A standalone Astro + Tailwind v4 marketing page (email-signup conversion for
trade alerts). Its own bounded context: glossary in `landing/CONTEXT.md`,
decisions in `landing/docs/adr/` (see also the root `CONTEXT-MAP.md`).
Conventions:

- The prototype in `landing/prototype/` is the **visual source of truth**;
  the four agreed deviations are listed in `landing/README.md` — do not
  "fix" them back to the prototype.
- `landing/src/data/*.json` (and `landing/src/data/members/*.json`) are
  **generated** by `python3 -m congress landing` (daily via the Action,
  committed with the trades refresh) — never hand-edit; every number on the
  page must be a true statement about real disclosures. "Late" = past the
  45-day statutory maximum (ADR 0002).
- **Member pages** (`/members/<slug>` + a `/members` index) are static SEO
  pages for a **curated featured set** (`landing_data.MEMBER_PAGE_NAMES` —
  Pelosi, Trump, Greene, Tuberville, Gottheimer, Fields, Cisneros, Armstrong,
  McCormick, McClain Delaney, McGuire), each showing that member's
  disclosed trades, most-traded tickers, filing timeliness and **estimated
  holdings**. The holdings are the annual snapshot **rolled forward** with
  every trade filed since (buys add / sells subtract by bracket midpoint, new
  tickers appear, live options surfaced, expired dropped) — so a recent buy
  that post-dates the annual report shows up. `landing_data.rolled_holdings`
  was a Python port of the tracker's JS `rollForward`; that tab is gone, so it
  is now the **only** implementation. Its option pass sweeps **every**
  disclosed option buy, not only those dated after the snapshot: an option
  bought in the days *before* the snapshot belongs to the annual report, and
  when that report's parser misses it the position exists in no path at all
  (Pelosi's Jan-2027 calls, bought 2025-12-30 against a 2025-12-31 snapshot,
  vanished from her page while AAPL survived by luck). The dedup key
  (ticker, type, strike, expiry) makes the wide sweep safe, and a disclosed
  option **sale** closes the position. **An exercise is a stock row, not an
  option row**: it is filed as `asset_type "Stock"` and still carries the
  `option` sub-object naming the contract it converted, so `_is_option_trade`
  tests `asset_type` alone — testing for the `option` key sent Pelosi's 5,000
  exercised VST shares into the option pass, which dropped them for having no
  expiry left, and it also caught a hedge-fund "Capital call of $3,723.39".
  An exercise also **closes** the contract it consumed, matched by the
  **purchase date its text names** ("purchased 1/14/25") and never by ticker +
  strike: Pelosi holds a GOOGL $150 call bought 2025-12-30 and exercised a
  GOOGL $150 call bought 2025-01-14, so closing by strike deleted the live
  one. An exercise naming no parseable date closes nothing. Options state
  **contracts x 100 = shares** where the filing gave a count (11 of 42 rows do);
  that is the disclosed position's size, **not** a valuation — an option's
  worth needs an option price we do not have, and notional exposure is not
  value. Stocks and options share **one denominator**, so an option carries a
  `pctPortfolio` like any position — excluding them showed Pelosi's $4.85M of
  contracts as 0% of her portfolio. The sum is unit-consistent because both
  `est` values are bracket midpoints; it follows that a deep-in-the-money
  contract is understated, exactly as a stock bought years ago is.
  Stocks and options rank in **one list** (`holdings.ranked`, capped at
  `MEMBER_HOLDINGS_CAP`), because a $3.0M call is the same size position as
  $3.0M of stock — Pelosi's INTC call belongs beside her Netflix and Amex
  holdings, not in a footnote. **One row per ticker**: a member holding both
  the stock and a call on one symbol gets ONE position, because two rows
  naming one company read as a duplicate however they are labelled (Pelosi's
  page listed "BE" twice). Summing is consistent with the shared denominator
  they already feed. A merged row is flagged `hasOptions` and badged, because
  $7.5M must never read as $7.5M of shares; a ticker held ONLY as contracts
  **names the contract** ("$100 call · exp Jun 2027") instead of the company. The detail block below still
  itemises every strike, expiry and contract count. **Two purchases of the
  same contract are two lots**: the dedup key collapses them, so `_add_opt`
  SUMS a purchase dated after the snapshot and takes `max` otherwise — the
  snapshot date is the boundary, because a purchase on or before it is
  already inside the annual report's figure. Pelosi bought 100 BE $100 calls
  on 24 July and 100 more on 28 July; `max` reported 100 contracts worth
  $3.0M instead of 200 worth $3.75M. A total contract count is shown only
  when EVERY lot stated one. `positions` stays a STOCK count and
  `optionsCount` the option count, while `positionsTotal` (both) drives the
  headline, the ring and the "N smaller positions not listed" tail.
  Bracket midpoints, never share counts. Generated by
  `landing_data.member_payload` + `write_member_files` →
  `landing/src/data/members/`; rendered by `src/pages/members/[slug].astro`.
  The `landing` Action step runs **after** the holdings refresh so pages use
  the freshest annual data. Scaling this to
  every member is the storage-stage-1 trigger — see
  `ROADMAP.md` (deliberately deferred; 11 members today). SEO helpers (canonical,
  OG image, JSON-LD) live in the shared `src/components/Seo.astro`.
- **Ticker pages** (`/tickers/<slug>` + a `/tickers` index) are the organic-
  search surface: search demand is on **entities, not dates** ("nvda congress
  trades"), so these — not a dated report archive — are the traffic play. Each
  shows who in Congress traded the symbol, the buy/sell split, and the recent
  trades with a link to every official filing. **The universe is picked by
  substance on every run**, never hand-listed: `landing_data.select_ticker_pages`
  takes **every** symbol clearing `TICKER_PAGE_MIN_TRADES` — there is
  deliberately **no top-N cap**, because one cut 66 symbols that met the bar
  (ORCL 47, IBM 45, LMT 25 …), which is a content gap, not SEO hygiene.
  Featured-watchlist names *below* the bar also get a page, because the
  tracker's Featured tab links per ticker and a link must resolve — but they
  are **`noindex`** (`ticker_is_indexable`), so a 4-trade stub (NU) never
  enters the index and the "no thin indexable pages" rule still holds. A
  ticker with **zero** disclosed trades gets no page at all (the tab says so
  inline, without linking). Anything `noindex` is also excluded from the
  sitemap (the `astro.config.mjs` filter, which likewise drops dated report
  permalinks): advertising a page you tell robots to ignore is a
  contradictory signal.
  Generated by `landing_data.ticker_payload` + `write_ticker_files`;
  rendered by `src/pages/tickers/[slug].astro`, which splits into **two tabs**
  — *Disclosed trades* (default) and *Market & technicals* — sitting directly
  under the headline so the readings are one click away, not one scroll down.
  Both panels ship in the HTML (the switch only hides one, so the page stays
  fully indexable), a synchronous head script sets the class that hides one
  (no flash), and **with JavaScript off both panels show** — the page the
  tabs replaced. `#technical` still deep-links from the tracker: it opens tab
  2, and a switch writes the hash back. Cross-linked with member pages
  in both directions (member chips carry `hasPage`/`slug`; every ticker in a
  member's trades table and holdings list, and on `/late`, links its page
  through `landing_data.page_link`, which returns a slug only when the page
  exists — `check_generated.py` reports any generated link to a missing page),
  and deep-linked from the morning email via `daily_report.ticker_links` at the
  page's clean address. **No link carries a tracking tag** (removed Nov 2026, with
  Buttondown's "UTM information" add-on switched off in its Email settings):
  the tagged addresses leaked onto public pages, Google indexed them as
  separate pages (14% of impressions in three months, and the clean `/tracker`
  got 1 against 123 for its tagged copies), and a search visitor on one
  counted as an email reader — the tags made the number they existed for
  wrong. A test fails if `utm_` returns to any surface the report builds.
  The price: email visits show as direct traffic in Vercel, because email
  apps send no referrer. Turning on Buttondown's click tracking would measure
  the email instead, but it records which subscriber clicked what, and
  `/privacy` says the email address is all we hold: change that page first.
  Scaling to all ~1,400 tickers fires storage stage 1.
- **Every content page ends in a real signup form.** Search traffic lands on
  `/tickers/<symbol>` and `/members/<slug>`, not the home page, so a CTA that
  merely *links* to the signup elsewhere converts at ~zero — it asks an arriving
  reader to navigate away and re-decide. Use `SignupForm.astro`
  (`hero`/`band`/`modal` variants); `/privacy` is the one deliberate exception,
  and the header CTA anchors to the on-page `#join` rather than bouncing home.
  `SignupModal.astro` is the read-triggered dialog — **never an on-arrival
  popup** (Google's intrusive-interstitial policy, and it's what makes people
  bounce): 60% scroll or desktop exit intent, behind a time floor, dismissal
  remembered in `localStorage`, retired for good on subscribe, and not rendered
  at all when `PUBLIC_SIGNUP_ENDPOINT` is unset. It runs on the home page too,
  held back by a **synchronous** geometry check — never open a dialog asking
  for an email over a form already on screen. That check must not be an
  `IntersectionObserver`: its callbacks land at end-of-frame, so a fast scroll
  or an `#anchor` jump onto the form fires the scroll handler first and opens
  the modal on top of it. **Copy constraint: these
  surfaces may not promise a per-ticker or per-member alert** — follows don't
  exist yet (`ROADMAP.md`). Promise the daily email, and lead with the page's own
  real number ("171 disclosed so far").
- **A missing `PUBLIC_SIGNUP_ENDPOINT` is silent and fatal.** Unset, every form
  answers "Signups open soon" and nobody can subscribe — which from the outside
  looks identical to nobody *wanting* to. `src/lib/signup.ts` warns loudly at
  build time; it warns and never throws, so a deploy is never taken down over it.
- **Charts must not out-claim the data.** The holdings ring/bars on member pages
  (`HoldingsChart.astro` + `src/lib/holdings.ts`) render bracket midpoints of a
  **truncated** list, so two things are mandatory: always draw the folded
  remainder (the 16 listed can be 40% of a real portfolio — Greene), and always
  caption ties (Pelosi's top eight are all exactly $15.0M because all eight are
  in the same $5M–$25M band; equal slices mean equal *brackets*). Bar widths are
  clamped — the untracked tail can exceed the largest listed holding and will
  otherwise render past 100% and off the page. Charts are inline SVG built at
  build time; no chart library, no client JS.
- **Titles are capped at 60 chars, the same way.** 114 of 119 indexable titles
  once ran past what Google shows (~580px), the ticker ones to 82, so the cut
  words were the ones naming the page. `seoTitle()` in `src/lib/seo.ts` takes
  candidates in order of preference and returns the first that fits: list the
  `branded()` form first and the brand-free forms after it, so the " · Capitol
  Ledger" suffix is the first thing given up (Google prints the site name above
  the result anyway) and the search term the last. Ticker titles name the
  company — "NVIDIA (NVDA) stock trades by Congress" — through `shortCompany()`,
  because filings carry legal names with share-class notes attached; a name
  still too long falls through to the ticker-only form. `check-seo.mjs` warns
  on any title over 60.
- **Every summary page is dated.** The home stats, `/late`, `/tickers` and
  `/members` carry "Newest filing <date>" (`NewestFiling.astro`, a `<time>`
  element, from `stats.lastFiling`) beside the eyebrow, as the entity pages
  already did — an undated number is one an answer engine cannot place in
  time. The date never breaks across lines (`whitespace-nowrap`).
- **Every ticker and member page answers its own questions.** `landing_data`
  `ticker_faq` / `member_faq` build a Q&A list into each payload — the
  questions people type ("Who in Congress has traded NVDA stock?", "Does
  Nancy Pelosi disclose trades on time?") answered from the page's own
  numbers, the entity named in full, ≤60 words (the gate tests each builder's
  longest case; `check_generated.py` reads every published answer).
  `Faq.astro` renders the list and `faqSchema()` builds the FAQPage markup from
  the SAME list, so what an answer engine quotes is what a reader sees;
  `/how-it-works` uses the same pair. Two rules: a question with no data behind
  it is **omitted**, never answered with a zero ("What does
  she own?" needs parsed holdings), and a yes/no question opens with the word
  that answers it — a first draft opened a clean filing record with "No."
  Google shows FAQ rich results only for government and health sites since
  2023; the block is for answer engines and literal-question searches.
- **"What stocks is Congress buying?" has its own page**
  (`/what-congress-is-buying`, from `landing_data.buying_payload` →
  `landing/src/data/buying.json`, staged in the workflow's `FILES`). It is the
  question in the site's own Search Console data. The window is the last **45
  days of filings counted back from the newest congressional filing**, not from
  today, so a slow week at the Clerk never empties it. **Congress only**: the
  President's managed accounts file hundreds of 278-T purchases and would swamp
  it; the page says so and links his page. Rows rank by **how many members
  bought** — breadth is what "Congress is buying" means — then purchases, then
  the bracket-midpoint estimate. **Options are counted as options** everywhere
  the page and its answers state a total: Pelosi's $7.5M of BE was call
  options, and "stock purchases" would have overstated it. `/tickers` stays the
  all-time most-traded list; the two link to each other.
- **One company, one page.** `landing_data.SAME_COMPANY` folds a ticker onto
  another company's page — GOOG (Alphabet Class C) onto GOOGL, FB (Meta until
  2022) onto META — at the PAGE layer only: the record keeps every trade as
  filed. Selection, the page payload, feed links, member chips, email links
  and the tracker all resolve through `page_ticker()`. A second **share class**
  is named in every count ("168 GOOGL and GOOG trades" — a GOOG trade is not
  a GOOGL trade); an **old name** counts silently (an FB trade IS a META
  trade); each page prints its `aliasNote`. `landing/vercel.json` 308-
  redirects `/tickers/<alias>` to the company page, and a test fails if an
  alias lacks one. Only certain equivalences go in the map: BRCM ("Broadcom
  Corporation", bought in 2016, yet "traded" in 2026) is almost surely AVGO,
  and almost is a guess; GOOGM/GOOGN are convertible preferred, a different
  security.
- **A page file the run did not write is deleted.** Pages are built from every
  JSON file in `landing/src/data/{tickers,members}`, not from the index, and the
  writers used to only add files — so a ticker leaving the universe kept a
  live, indexable page forever. `_prune_pages` removes them; the workflow
  stages the folders, so the deletion is committed.
- **A former member is labelled as one.** The roster marks a member who left
  Congress `sitting: false`, which the committee record carries as
  `former_member`; `member_payload` turns that into `former`, and the page says
  "Former member" in its header, "Former Member of Congress" as the Person's
  `jobTitle`, and names them as one in the first Q&A answer. Greene's page
  called her a sitting member months after she left. `KNOWN_AS` adds the name
  people search by ("MTG" — a real query in Search Console) as the Person's
  `alternateName` and in the title; it lives in `landing_data`, not
  `members.json`, because the roster refresh rebuilds sitting entries.
- **A count that mixes branches says so.** The President's 278-T filings list
  stocks since June 2026, so 58 of 111 ticker pages called him a member of
  Congress ("34 members of Congress have disclosed…" on NVDA). The ticker
  summary now splits `congress` / `executive` and every surface uses
  `filers_label()` — "33 members of Congress and 1 executive-branch filer".
- **Structured data is one entity graph.** `Seo.astro` gives the publisher a
  stable `@id` (`ORG_ID`) with an `alternateName` and a
  `disambiguatingDescription`, and every Dataset, page and breadcrumb points at
  it by id — a namesake publication (readcapitolledger.com) covers the same
  subject, and answer engines match entities by name. The WebSite description
  is **the same on every page**: it describes the site, and it once carried
  each page's own description. The whole record is declared ONCE, as the
  `/tracker` Dataset (`RECORD_ID`), which is the only node offering the
  download (`/data/congress-trades.json`, the file the tracker itself reads);
  ticker, member and late-filer Datasets are slices of it (`isPartOf`), built
  with `dataset()` from `src/lib/seo.ts` so the licence and publisher cannot
  drift. A ticker Dataset is `about` a `Corporation` with its `tickerSymbol`; a
  member page's `Person` carries `sameAs` → the official Bioguide page
  (`bioguide` from `committees.json`) and none at all for an executive filer.
  Breadcrumbs are absolute (`breadcrumbs()`). **No `sameAs` on the
  Organization until real social accounts exist.**
- **The sitemap's `lastmod` comes from the data, never the build.** An entity
  page takes its own newest filing (`lastFiling` in each `_index.json`), the
  summary pages take the newest filing anywhere, `/report` its report date,
  and static pages get **none** — Google trusts the field only while it stays
  accurate, and a build date on an unchanged page teaches it to ignore ours.
  `llms.txt` states the same date as its "Last updated" line.
- **Meta descriptions are capped at 150 chars, structurally.** Google truncates
  what it shows at ~155 desktop / ~120 mobile, and most of our descriptions
  interpolate pipeline data (a company name, a member's name, a trade count) —
  so a page that fits today can overflow after tomorrow's refresh. Compose every
  description with `seoDescription()` from `src/lib/seo.ts`: the first argument
  is the sentence that must survive (front-load the page's own numbers there),
  the rest are tail clauses appended only while they still fit, so a long value
  drops a whole clause instead of being cut mid-word. Guard the data's edges —
  the President discloses ticker-less bonds, so "across N tickers" has to
  disappear rather than render "across 0 tickers". `scripts/check-seo.mjs` runs
  as npm `postbuild` and **warns** about overruns and missing titles; it
  deliberately does not fail the build (a cosmetic overflow must never take the
  deploy down).
- **Authoring notes must not ship. Comments in `.astro` use `{/* … */}`.**
  Astro strips those and **keeps** `<!-- … -->`, so 25 rationale comments in
  the components became **686 comments and 132 KB across 124 published pages**
  — every reader who opened View Source read the design notes. Explain code in
  the frontmatter (`// …`) or in a JSX comment.
  `tests/congress/test_landing_source.py` **fails the offline suite** on any
  HTML comment in a `.astro` file (the Action runs that suite first), and
  `landing/scripts/check-copy.mjs` (npm `postbuild`, next to `check-seo.mjs`)
  **warns** on the other machine-written tells: comments that reached the
  output, emoji in visible copy, three-plus em dashes in one block, and a short
  list of generated-sounding phrases. It warns and never fails, for
  `check-seo`'s reason — a cosmetic count must not take the deploy down. The
  rules themselves live in `landing/DESIGN.md` §7; note that em-dash *density*
  is deliberately not a rule (the prototype runs ~20 per 1,000 words — the tell
  is stacking, not the dash), typographic marks (→ ★ ✕) are not emoji, and the
  AI disclosure on `/how-it-works` stays: removing it would hide something
  true.
- **Performance budgets are checked on every build.**
  `landing/scripts/check-performance.mjs` (npm `postbuild`, after
  `check-copy`) reads `dist/` and warns when a page goes over its budget:
  elements painted before any script runs (3,000), elements in the HTML
  (25,000), and per-page HTML, JS and CSS, font preloads, and the tracker's
  data, all as gzip sizes. It also flags render-blocking or third-party
  scripts, a classic head script over 1 KB, a preload whose file is missing,
  media without width and height, an `/_astro` name without a content hash,
  and fallback font faces that stop matching `global.css` (the mono one must
  stay Courier New: as Arial, the data columns lost their fixed width). It warns and never fails, for `check-seo`'s
  reason, and prints the worst value of each measure on every build. It reads
  files only, so it cannot see rows a script builds (the tracker's table),
  layout shift, or interaction time; `scripts/perf_lab.mjs` measures those
  (below). The
  painted-element budget is the one that found a real problem: the longest
  member page laid out all 1,711 disclosure rows (19,837 elements) before its
  script folded the list, and a filter keystroke there took a phone 1.2 s.
- **A long member trade list is folded at build time.** Past
  `COLLAPSE_AT` (25, when a list has more than 30 rows), the rows and the
  month headings that open past the fold carry the `tfold` class, and a head
  script hides them with a class on `<html>` before the first paint. Every row
  still ships in the HTML, and without JavaScript every row shows. The class
  must come off on every path, or the folded rows would be gone with no "Show
  all" button: the trades script removes it after `apply()` (and when it
  bails out), and a `load` listener removes it if the trades script never ran.
  The script reads the fold from `data-collapse-at`, so there is one number.
  The rows also carry `content-visibility: auto`, which skips layout for rows
  off screen; its size estimate is a row's real height (78px, 70px on phones),
  so the scrollbar holds still. Measured on a 4x-slowed phone profile: the
  first keystroke in the filter went from 1.2 s to 0.2 s, "Show all" from
  1.0 s to 0.26 s, and the load event on the longest page from 1.7 s to
  1.0 s. `tests/congress/test_landing_source.py` holds the rules, and
  `check-performance.mjs` shares the class name (`FOLD_CLASS`).
- **The report's list folds too, with a `<details>` and no script.** Past the
  same numbers (`FOLD_AT` in `ReportBody.astro`), the rest of `/report`'s
  disclosures sit in a closed `<details>`: one filing held 3,013 trades, and
  the signals and rating changes come after the list. It needs no class on
  `<html>` because the page has no filter to keep in step, and
  `check-performance.mjs` counts a closed `<details>` as not painted. Each row
  is `DisclosureRow.astro`, with two rules a test holds: **a date from another
  year than the report's names its year** (that filing's 2019 trades read as
  this year's), and **no screen size hides a part of the row** (phones hid the
  stock symbol, so a reader saw a sale and not of what).
- **Nothing above a page's content may appear after the first paint.** A
  script at the end of the body can run after the browser has painted, so
  whatever it reveals or hides above the content moves the content. Four
  did: the `/tickers` filter bar (CLS 0.073 on a phone), a `?industry=` deep
  link that hid the other stocks (up to 0.31), the star toggle (0.085), and
  the tracker's empty table, whose signup band the rows then pushed off
  screen (0.196 on a desktop, 0.263 on a repeat visit). The pattern: a
  synchronous head script decides what the first paint needs and records it
  on `<html>` (`js`, `has-stars` and `data-industry` on `/tickers`, as
  `tickers/[slug].astro` and the member fold already did); CSS acts on it;
  the end-of-body script takes over and removes the state on every path;
  and a `load` listener undoes it if that script never ran, so a failure
  cannot hide content with no way back. Space that data will fill is held,
  not left empty (`tbl-pending`, a screen's height until the first render).
  Show and hide with classes, never `hidden`, anything CSS must decide:
  Tailwind's `[hidden]` rule is `!important` inside a layer, and no override
  beats it. `tests/congress/test_landing_source.py` holds the rules.
- **Time what a reader waits for, by hand, before and after.**
  `scripts/perf_lab.mjs` (run it from the repo root after `npm run build` in
  `landing/`) serves `landing/dist` over HTTP/2 and drives Chromium on a phone
  profile (CPU 4x slower than the machine; loads on Chrome's slow-4G preset,
  interactions on good 4G) and a desktop one. It prints the median of each
  measure against its budget: LCP 2,000 ms on the phone's first visit, CLS
  0.05 on phone and desktop, and the slowest interaction in each scenario,
  200 ms for typing, filters, sorts and tabs and 300 ms for bulk actions
  ("Show all"). It picks the longest member and ticker pages from the build,
  and loads a `/tickers?industry=` deep link to the smallest industry.
  `--save` and `--baseline` keep and compare the numbers, `--only` narrows
  the run, and it exits 1 when a measure is over budget (2 when it cannot
  start). Compare runs made on one machine: the slowdown is relative, and the
  header prints a fixed loop's time. It stays out of CI because timing on shared runners varies
  too much. Two traps it avoids, both learned the hard way: an ignored
  certificate error turns off Chromium's HTTP cache, so the script makes a
  throwaway certificate (it needs `openssl`) and trusts it by its key; and
  the signup dialog can cover the button a scenario clicks, so each run
  marks it answered.
- **Real-user speed comes from Vercel Speed Insights.** The lab scripts
  estimate; Speed Insights reports LCP, INP and CLS per route from readers'
  own devices. `Seo.astro` loads `@vercel/speed-insights/astro` beside Web
  Analytics, pinned to an exact version because it runs on every page. It
  records nothing until it is switched on in the Vercel project, and
  `/privacy` names it and what each measurement holds (the page, browser,
  device type, operating system, connection speed; nothing that identifies a
  reader or links one page to the next). A test fails if a measurement
  product in `Seo.astro` is not named on `/privacy`: that page promises to
  say so before anything about tracking changes. The free allowance on the
  Hobby plan is a fixed number of events per 30 days; past it, collection
  pauses and nothing is billed. Its script is an inline module, which is
  deferred, so `check-performance.mjs` judges only classic inline scripts
  against its head-script budget.
- **Hashed assets are cached for a year; nothing else is.** `vercel.json`
  sends `public, max-age=31536000, immutable` for `/_astro/*`, so a repeat
  visitor's browser uses the stylesheet, scripts and fonts without asking
  again. Revalidating them costs a round trip before the first paint: on the
  slow-4G phone profile a repeat visit painted at 1.3 s with revalidation and
  0.7 s without. The rule is right only because Astro names every file there
  after a hash of its content, so `check-performance.mjs` warns on an
  `/_astro` name without one, and a test fails if the rule ever covers
  another path: a page or the tracker's daily data cached for a year would
  stay stale in every browser that saw it once. Vercel's Astro preset may
  already send this header; the rule makes it ours either way.
- **Open Graph cards are one per page, and deliberately stable.** Every
  ticker and member page shares its own 1200x630 card from `/og`
  (`congress/social/og_template.html` + `scripts/make_og.mjs`, the same
  repo-local fonts as the social card); every other page keeps the sitewide
  `og.png`. The card carries the **symbol, the company and the seat — never a
  trade count or a price**: the generator commits ~120 binaries, so a card
  built from changing data would rewrite all of them every morning and bloat
  the repo. That is why `make_og.mjs` **skips a card that already exists**
  (`--force` to re-render after a design change) and why the daily step costs
  a second on a normal day. Two guards: the workflow stages
  `landing/public/og` (an unstaged generator output is discarded at the next
  checkout), and `check-seo.mjs` fails a page whose `og:image` points at a
  card that was never rendered — a broken preview is worse than the fallback
  it replaced.
- **The README shows the product, so a redesign replaces its images.**
  `.github/readme/*.jpg` are screenshots of real pages and the real email,
  made by `scripts/readme_shots.mjs` from a fresh `landing` build. Re-run it
  in the same PR as any visible design change; a README that shows the old
  look misleads the first reader who opens the repository.
- **The icon set is generated, not hand-made.** `landing/scripts/make-icons.py`
  (stdlib only, run it manually) writes `favicon.svg`, a real multi-size
  `favicon.ico` (16/32/48, the file Google's separate favicon crawler wants at
  the site root), `favicon-96.png` and `apple-touch-icon.png` from one set of
  rectangles. Change the mark there and re-run; don't hand-edit the outputs.
- **Visual identity manual:** `landing/DESIGN.md` is the design-agnostic
  identity + design system every page and redesign must follow (brand
  essence, color/type/motion/voice rules, the component vocabulary,
  a11y/perf requirements, governance). It is the source of truth for the
  *look*; changing the system (a token, a type rule, a new primitive) means
  editing `DESIGN.md` in the **same PR** as the code. When a design and the
  manual disagree, the manual wins.
- Design tokens live in `src/styles/global.css` `@theme`; no hex values
  outside the token set; zero border-radius; IBM Plex Mono for all
  data/labels/nav/form elements.
- Static output only (no server runtime); the only client JS is the signup
  form script (FR-1 contract: POST `email=` to `PUBLIC_SIGNUP_ENDPOINT`;
  unset endpoint → "Signups open soon").
- **Check every UI change on a phone BEFORE you ship it — a desktop
  screenshot proves nothing.** The filter on `/tickers` looked correct at
  1200px and clipped its placeholder mid-sentence at 375px. Build the site,
  serve `landing/dist` over `python3 -m http.server`, and drive the page with
  Playwright at **320, 375 and 414 px**. Assert three things, because the eye
  misses all of them in a screenshot:
  1. **The document never scrolls sideways**:
     `documentElement.scrollWidth <= clientWidth`.
  2. **No element overflows its own box**: compare `scrollWidth` with
     `clientWidth` per element. Deliberate exceptions exist and must stay —
     the trades table (`.tscroll`) and the mobile menu scroll on purpose.
  3. **Text fits its control**: measure the string against the box width
     (a canvas/probe span), because a clipped placeholder or a truncated
     label still reports zero overflow.
  Prefer a shorter string over a smaller font: 375px is the real floor.
  These checks measure layout, not speed: when a change touches a page's
  markup, CSS or scripts, run `scripts/perf_lab.mjs` before and after as well.
