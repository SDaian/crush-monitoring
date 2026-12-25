# Roadmap — Capitol Ledger

The staged evolution of the app, as agreed in design discussions. Stages are
gated by **triggers, not dates**: each move happens when its trigger is real,
never before — premature infrastructure is how small products die. Keep this
file current when a stage ships or a decision changes.

**Public surface:** `/roadmap` (`landing/src/pages/roadmap.astro`, shipped
2026-08-16) tells customers the same story in outcomes — shipped / now /
next / later — never infrastructure. When a stage here ships or a plan
changes, update that page in the same PR. Its future items carry **no
dates** (triggers, not dates, applies to the copy too), and follows stay in
the future tense until they exist (the standing conversion-surface rule).

## 1. Data storage

Guiding principle: **git + JSON is the canonical, auditable record** — every
published number traceable to a commit is part of the brand. Databases get
added *around* that record, never instead of it.

| Stage | Trigger | Move | Status |
|---|---|---|---|
| 0 — JSON in git | — (current) | Pipeline writes JSON, the daily Action commits it, static pages read it. Free audit log, zero infra. | ✅ live |
| 1 — SQLite in the pipeline | Member/ticker pages or query-heavy generators | The Action loads trades into a local SQLite (stdlib `sqlite3`, keeps the offline-test dependency policy); generators become SQL; output stays the same small JSONs. No servers. DuckDB is the alternative if the queries turn analytical. | planned — **consciously deferred twice**: member pages shipped (2026-07-21) for 5 curated filers, grown to 10 (2026-08-02), and **ticker pages shipped (2026-07-24) for the top 24 symbols by disclosed trades** (`landing_data.select_ticker_pages`). Both slice the trades JSON in memory per build with no perf issue (~12.6k rows, 35 pages, <5s). The trigger fires when either scales to the full cross-product — *every* member (~535) or *every* ticker (~1,400) — where per-build JSON scans stop being cheap. |
| 2 — Serverless Postgres | User accounts / follows / per-user alerts | Neon, Supabase or Vercel Postgres for **user data only** (multi-writer, private — wrong fit for git). Supabase preferred: bundles auth + row-level security. The public trade record keeps publishing to git/JSON. | planned |

Scale reality check: congressional trading is tens of thousands of rows per
year. A single Postgres handles this product at any success level; free tiers
run out long before Postgres does. Turso (edge SQLite) and parquet-on-object-
storage with DuckDB were considered and parked as over-engineering here.

## 2. Contact & email handling

Guiding principle: **pages commit to a contract, not a vendor** — forms POST
form-encoded fields to a `PUBLIC_*_ENDPOINT` env var, so providers swap
without touching a page.

| Stage | Trigger | Move | Status |
|---|---|---|---|
| 0 — Endpoint unset | — | Forms show the "opens soon" pre-launch state. | ✅ live |
| 1 — Web3Forms (contact) + Buttondown (signup/digest) | Launch | Free tiers, zero backend; contact key + signup endpoint set in Vercel env. | 🟡 contact live (Web3Forms, 2026-07-13); **send side shipped 2026-07-28** (`congress/buttondown.py`, gated on `BUTTONDOWN_API_KEY`) and `/privacy` now names Buttondown. Remaining: set `PUBLIC_SIGNUP_ENDPOINT` in Vercel to turn capture on. |
| 2 — Own function + Resend | Volume or customization outgrows the form vendor | A small Vercel serverless function emailing via Resend; same endpoint contract. | if needed |
| 3 — Supabase | User accounts exist (storage stage 2) | Contact messages and subscriptions become rows with auth context (support threads, per-user preferences). | with follows |

### Stage 1 design — trade-alert subscribe → daily digest (Buttondown)

Three pieces — capture, store, send. The report **content already exists**
(`daily_report.build_report` → HTML), so this is wiring, not new logic.

- **The constraint that drives the choice:** the site is **static** and cannot
  hold a secret API key in the browser. Buttondown exposes a **public
  form-submit endpoint** (no backend), so the existing FR-1 signup form POSTs
  straight to it. Resend would require a serverless function to protect the key
  — that's stage 2, adopted deliberately later.
- **Capture:** the signup form (FR-1: POST `email=` to
  `PUBLIC_SIGNUP_ENDPOINT`) points at Buttondown's subscribe endpoint.
- **Store:** the email lives in **Buttondown's managed subscriber list** —
  **never in git** (git is the public audit record; subscriber PII stays out of
  it — see the standing rule below). Buttondown handles **double opt-in**
  (GDPR), unsubscribe, and a hosted archive. A database only enters at stage 3
  (Supabase), when accounts/follows exist.
- **Send:** the daily Action reuses the digest HTML from `build_report` and
  makes **one API call** (`POST /v1/emails`, `BUTTONDOWN_API_KEY` secret) to
  broadcast it to all confirmed subscribers — one content source, no
  re-authoring in a GUI. **Gated + non-fatal** (key unset → skip, keeping
  today's owner-only email; same pattern as the analytics `VERCEL_TOKEN`) and
  **idempotent per day** via the existing `report_state.date`, so no
  double-sends. Unsubscribe/bounce/deliverability handled by Buttondown.
- **Cost:** free ≤100 subscribers, then ~$9/mo to 1,000. (Buttondown's
  transactional/API send is on the paid tier as of 2026-04.)
- **Pre-first-send checklist (compliance/deliverability):**
  1. Verify a **sending domain** (SPF/DKIM/DMARC) → `daily@capitolledger.io`.
  2. **Double opt-in** on (Buttondown default).
  3. **Physical mailing address** + unsubscribe link in the email footer
     (CAN-SPAM; Buttondown auto-adds unsubscribe).
  4. **Update `/privacy`** to name Buttondown as the processor **before**
     collecting real emails (standing rule below).
- **Scale trigger → stage 2 (Resend + one Vercel function):** past ~1k
  subscribers (cost), or when we want to fully own the HTML/personalization, or
  add per-member follows. Resend is priced **by contacts, not emails sent**, so
  a daily blast adds no per-send cost; free ≤1,000 contacts, then $40/mo to 5k.
  Same `PUBLIC_*_ENDPOINT` contract, so the page doesn't change.

## 3. Product

In rough priority order; each item states its blocking dependency.

- **Launch checklist** — the concrete pre-launch items live in
  `landing/README.md` (signup provider, Web3Forms key, register
  `capitolledger.io`, real domain in `astro.config.mjs`, trademark clearance,
  real contact address in `/privacy`, replace the placeholder testimonials).
- **Member pages (`/members/<slug>`)** — ✅ shipped 2026-07-21. The SEO play:
  "Nancy Pelosi stock trades" is where the search volume lives. Statically
  generated from the tracked data (`landing_data.member_payload` +
  `write_member_files` → `landing/src/data/members/*.json`; rendered by
  `landing/src/pages/members/[slug].astro` + a `/members` index). Live for the
  curated set — Pelosi, Trump, Greene, Tuberville, Gottheimer, Fields
  (`MEMBER_PAGE_NAMES`) — each showing their disclosed trades, most-traded
  tickers, filing timeliness and estimated holdings. Linked from the header
  nav, the footer sitemap, and the footer's named-member copy. Scaling this to
  *every* member is what fires storage stage 1 (see the storage table); the
  static-JSON approach is a conscious deferral, fine at 10 members.
- **Tracker on the apex domain** — ✅ shipped 2026-07-24. The standalone
  GitHub Pages tracker was rebuilt as a native `/tracker` page in the landing
  app so inbound links, brand and analytics all land on one domain instead of
  splitting between `github.io` and the site. Trimmed to the two tabs a
  client-side app is actually needed for (filtering the full record; the daily
  indicator scorecard) — ticker focus and holdings are now static pages.
  **Completed 2026-07-28** when the apex domain went live: `docs/trades.html`
  is now a canonical + meta-refresh stub pointing at `/tracker` (GitHub Pages
  cannot serve real 301s, so the canonical tag is what transfers the ranking
  signals), the World Cup page's cross-link points at the new URL, and the
  morning email links to `capitolledger.io/tracker`. `docs/data/*.json` stays
  in git as the single source the Vercel build copies from.
- **Morning report web edition (`/report`)** — ✅ shipped 2026-07-28. Closes
  the email→app loop: the email's "view in browser" and its truncation note
  both land here, and the page carries every disclosure the email had to cut.
  Renders `landing/src/data/report.json`, written by `daily_report` from the
  same payload as the email.
- **Ticker pages** — ✅ shipped 2026-07-24 (`landing_data.ticker_payload` /
  `write_ticker_files` → `landing/src/data/tickers/*.json`; rendered by
  `landing/src/pages/tickers/[slug].astro` + a `/tickers` index). The organic
  search demand is on **entities, not dates** ("nvda congress trades"), so this
  — not a dated report archive — is the traffic play. The universe is picked by
  **substance each run**: the top `TICKER_PAGE_COUNT` symbols clearing
  `TICKER_PAGE_MIN_TRADES`, never the featured watchlist, because a pile of
  thin auto-generated pages is an SEO liability on a young domain (a featured
  name like NU with 4 disclosed trades would be a stub). Cross-linked with
  member pages both ways, and deep-linked from the daily email with UTM tags so
  Vercel analytics attributes the traffic (the tags were removed in Nov 2026:
  their tagged copies got indexed as separate pages, see CLAUDE.md). Scaling to
  all ~1,400 tickers fires storage stage 1.
- **Conversion surfaces** — ✅ shipped 2026-07-28. Organic traffic arrived on
  the ticker and member pages and converted at zero, because the only email
  input on the site was on the home page; every other page merely *linked* to
  it. `SignupForm.astro` now closes all 36 content pages (`/privacy` excepted),
  and `SignupModal.astro` catches readers who leave before the footer — gated on
  a read signal, never on arrival, and held back whenever a form is already on
  screen (including on the home page, whose closing CTA still only links back
  up to the hero form — worth making a real form too). **Standing constraint:** the copy on these
  surfaces may not promise a per-ticker or per-member alert until follows
  actually exist (below). Today's honest promise is the whole daily email.
- **Personal section** (decided 2026-08-16, widens the earlier "member and
  ticker follows" entry — the site already promises "Member and ticker follows
  are next"). Two stages, so infrastructure waits for its trigger:
  - **Stage A — no login (`localStorage`)**: ✅ shipped 2026-08-16. ★ star
    stocks and members (`StarButton.astro`, key `cl-stars`; the ticker and
    member indexes mark starred entries, and `/tickers` gains a "★ Starred"
    toggle that renders only when stars exist), and saved tracker filters
    (key `cl-tracker-filters`; filter fields and sort persist, `shown` never
    does, and Clear also forgets the saved set). No account, no database, no
    `/privacy` change — nothing leaves the browser, and every star button
    says so. Proves demand for stage B.
  - **Stage B — accounts (Supabase)**: the trigger is wanting the
    **personalized email**, not saving stars. Unlocks the three server
    features: the personalized digest (your follows first, then everything
    new — the one-daily-email promise stays), **"new filing by a favorite"
    alerts** (the killer feature: someone subscribing from `/tickers/nvda`
    wants NVDA, and today we send them everything), and **portfolio overlap**
    (enter the tickers you hold → which members trade them; reuses the
    sector + ticker-index machinery). Stage A stars migrate up on first
    login. Fires storage stage 2 and contact stage 3.
  - **Privacy rule, set now before any code:** a favorites list here is a
    financial-interest signal tied to an email address. Store nothing we do
    not need, row-level security from day one, no analytics on favorites,
    and `/privacy` updates in the same PR that ships accounts.
  - **Cut for now, kept on the list:** private notes on a member or stock
    (small, revisit after stage B), and public shared watchlists (large —
    moderation burden; deliberately not planned).
- **Ticker pages, full universe** — same machinery as member pages, second
  wave.
- **Feed curation preference** — surface featured members in the landing feed
  when present (owner request, parked during the design review).

## 4. Technologies to evaluate / discover

Not commitments — things to test when their stage approaches.

- **Storage**: DuckDB (analytical SQL over the trade history), Turso/libSQL
  (edge reads if latency ever matters), parquet snapshots for research use.
- **Email**: Resend (transactional), Buttondown vs. Loops vs. Listmonk
  (self-hosted) for the digest as subscriber count grows.
- **Auth**: Supabase Auth first; Clerk if auth UX needs outgrow it.
- **Search**: Pagefind (static, no server — fits the site) for member/ticker
  search before any database-backed search.
- **Analytics**: Vercel Web Analytics is live (cookieless). ✅ Its public Web
  Analytics API now feeds a traffic block into the morning report
  (`congress/analytics.py`, gated on `VERCEL_TOKEN`). Evaluate Plausible if
  deeper funnels are needed while keeping the privacy page honest.
- **Monitoring**: GitHub Actions already alerts on pipeline failure via the
  daily report; add uptime checks (e.g. UptimeRobot free) at launch.
- **Scheduling**: a Raspberry Pi cron dispatches the daily workflow at 09:00
  Europe/Madrid (`scheduled=true`), because GitHub cron runs in UTC and drops
  runs. ✅ Shipped 2026-08-23. The Pi is the **clock only** — the job still
  runs on GitHub's free public-repo runners. Moving execution to a self-hosted
  runner was considered and **rejected**: the repo is public, so runner
  minutes are already free, and a self-hosted runner on a public repo puts
  every pipeline secret on a home machine that a fork PR could reach. Revisit
  only if the repo goes private again. **Trigger for uptime checks**: the Pi
  is now a single point of failure for on-time delivery; the `20 8 * * *`
  fallback cron covers a missed day, but a silent Pi is invisible until the
  email is late.
  Since 25 Dec 2026 a second line on the Pi starts `warm-prices.yml` after the
  US close, so the paced price fetch no longer delays the morning report.
- **PDF extraction**: OpenDataLoader PDF (Apache 2.0, Java 11+ engine with a
  Python wrapper; layout analysis + built-in OCR) — evaluated 2026-08-17 and
  parked. It would recover only the scanned-no-text annual FDs (Khanna,
  McCaul, and Trump's ~250-page OGE 278); the daily PTR path is born-digital
  and pdfplumber already parses it clean, so a JVM in the Action is a poor
  trade today. **Trigger**: scanned annual FDs block more featured members
  than a couple, or holdings coverage becomes a headline feature. Adoption
  would confine it behind one `extract_*` seam like pdfplumber, keeping the
  parsers stdlib-importable (the dependency policy stands).

## Standing rules

- **Collision check on every ship:** before merging a non-trivial change,
  check it against this file — does it ship a stage, fire a trigger, or
  collide with a stage or rule below? (Full checklist in `CLAUDE.md` →
  "Roadmap collision check".) Roadmap updates ride in the same PR.
- Every number on a public page must trace to an official filing (see
  `landing/docs/adr/0001`); no stage may break that.
- The privacy page is updated **before** any change to what is collected —
  new tools that touch visitor data (analytics, forms, auth) update
  `/privacy` in the same PR.
- Honest labelling everywhere: estimates marked as estimates, placeholders
  replaced before launch, no feature promised on the site before it's on
  this roadmap.
