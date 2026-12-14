# ROADMAP — dsh-tradingagents (replanned 2026-11-17)

North star: **top-20 DSH plugin within 30 days (≈150–300★), aiming for 1000★**
(reference: dsh-code 1001★ community #1; dsh-trading 42★; jevcore 105★).

**Window assessment (2026-11-17):** the upstream Tauric repo has entered a polishing
phase (0.7.1 is all fixes; Trading-R1 in early access splits their focus) — the window
for claiming the DSH-native slot is open. Diagnosis: **the M0.5 launch battle was never
executed** (engineering jumped M0 → M1) while the north star is stars and distribution
ran at zero. Replanning principle: **distribution first, then the moat, then ecosystem.**
Work is tracked in GitHub issues/milestones (R1–R4); development proceeds by
issue → branch → PR.

## Shipped baseline (history)

- **M0 engine** (2026-11-16): 6-role committee + evidence tags + PASS-first verdicts +
  IC-MEMO v0.1 + offline DEMO (PASS@55)
- **WP1 data** (2026-11-16): fetch_card 3-tier ladder (yfinance → Tencent → SG relay)
- **M1 main line** (2026-11-17): OpenBB rich cards (CBOE quote/K-line/IV30 + SEC 10-K +
  nasdaq news, zero-key, Yahoo-free; NVDA PASS@72); four-master guest seats (DEMO split
  verdict); npm 0.1.0 distribution-vehicle bundle; CI green badge
- **Reverse-engineering archive:** `docs/upstream-architecture.md`,
  `docs/upstream-features.md` — the basis of this replan
- **English-first conversion** (2026-11-17, owner directive, issue #1): engine
  output/memos/cards default to English (`--lang zh` fallback); README/SKILL/ROADMAP/
  templates in English; demo assets regenerated from an English run

## R1 · Launch battle (this week, 11-17 → 11-21) — turn engineering into stars

> The one blocker was owner action and is done: npm publish (OTP manual,
> guide `docs/PUBLISH-0.1.0.md`).

- [x] **npm 0.1.0 published** (owner OTP 2026-11-17) → registry latest=0.1.0; fresh
      `npm i -g` → `tradingagents demo` 31s full committee smoke
- [x] npm 0.1.1 (English engine) and **0.1.2** (R2: verdict ledger + six-value
      vocabulary) published same day; 0.1.2 fresh-install smoke caught the
      settle-in-fresh-cwd crash, fixed in PR #15 (rides in 0.1.3)
- [x] Demo assets (2026-11-17): assets/demo.png terminal card (real 0.1.0 run data;
      visually accepted) on the README first screen + assets/demo.cast replayable;
      asciinema.org anonymous uploads are dead (302 login), animated version needs an
      owner account — English version shipped with #1
- [x] README comparison table: "Model calls dozens (tool loops × debates)" +
      "zero-key Yahoo-free market data" rows
- [x] Marketplace entry verified (2026-11-17): the real gate is
      awesome-dsh-plugin/awesome-dsh-plugin (24.9k★, one-file submission under
      data/plugins/) → dsh-market (12.7k★) auto-aggregates; submission drafted
      (docs/marketplace-submission/, monorepo subpackage format); **`dsh plugin add
      dsh-tradingagents` install verified** (0.2.2-rc.1, 803ms) — external PR awaits
      owner gate
- [x] Launch post copy v1 (docs/launch-post.md EN+CN + channel checklist) — external
      posting gated on owner review
- [ ] Channel checklist execution: awesome-dsh PR (awaiting owner) → X / V2EX / Juejin /
      Jike posts (copy awaiting owner) / Discord; Trendshift badge (needs baseline stars)
- [ ] Star dashboard: the gap-radar family download board auto-discovers 0.1.0 (no
      action needed) + daily star log; channel-conversion review on day 7
- [ ] super-agent listing: bundle form is ready; listing inside @vicfei/dsh-super-agent
      is the sibling window's asset — owner/that window executes

## R2 · Track-record loop (11-22 → 11-28) — the committee learns its own scorecard

> Formerly M3, pulled forward. The upstream's deepest moat; borrow the thinking, not the
> code (Apache-2.0 clean-room). Our edge: the CBOE channel never gets Yahoo-throttled,
> and IC-MEMO is already the verdict archive format. Issues #2 #3.

- [x] Verdict ledger (2026-11-17): `scripts/ledger.py` — `[date|ticker|decision|confidence|pending]`
      over IC-MEMO archives (append-only + idempotent per ticker+day; --save auto-appends;
      synthetic DEMO entries recorded but never settled)
- [x] Settlement (2026-11-17): entry at the first close after the decision date, exit
      `holding` sessions later (default 5, env `TRADINGAGENTS_HOLDING_DAYS`), raw return +
      **alpha vs benchmark** asof-both-ends (US→SPY via CBOE, A-share→000001.SS via
      Tencent fqkline); never scores the live bar; unresolved windows stay pending;
      resolution_date recorded. Live-verified both markets (NVDA -2.87% vs SPY, 600519
      +2.46% vs SSE on backdated test entries; math unit-tested in CI)
- [x] Reflection (2026-11-17): one quick-LLM call, 2-4 sentences, window boundary stated
- [x] Re-injection (2026-11-17): PM payload carries same-ticker outcomes + cross-ticker
      lessons ([T#] citations) — only the PM reads them
- [x] `tradingagents settle` subcommand (2026-11-17): indexes memos then settles due
      entries (npm CLI; engine: `python3 scripts/ledger.py --settle`)
- [x] Verdict dual exit + five tiers (2026-11-17, PR #14): BUY/OVERWEIGHT/HOLD/UNDERWEIGHT/
      SELL + PASS (first-class) + REVIEW sentinel — `resolve_verdict()` normalizes casing,
      rejects out-of-vocabulary or missing decisions to REVIEW (not a verdict, never
      silently PASS/Hold); memo renders a REVIEW banner; ledger records REVIEW entries
      but never settles or scores them; resolve_verdict unit-tested in CI; live run on
      the six-value vocabulary verified
- [ ] Content ammunition: first critical review post ("the committee's first track
      record") — settlement data is exclusive material

## R3 · Input & rendering (11-29 → 12-05) — visible quality

- [x] IC-MEMO single-page HTML render (2026-11-17, PR #17): `--html` / scripts/render_html.py —
      static single file, sidebar TOC, yaml block, tables, mobile/print CSS, zero external
      assets; renderer structure unit-tested in CI. Along the way it exposed and fixed two
      English-first leaks: the engine prompt now enforces output language, and the bundled
      DEMO data card was translated (synthetic numbers unchanged)
- [x] `--portfolio` three-state input (2026-11-17, PR #19): held / flat / not-provided
      strictly distinct — omitting the flag never renders as a flat book; non-finite
      quantities rejected; the PM payload gets a holdings block (size_hint must relate
      to the existing position); memo yaml records the state; three-state discipline
      unit-tested in CI (issue #5)
- [x] `--date` historical as-of mode (2026-11-17, PR #20): OpenBB rich-card path only
      (US) — bars/technicals/52w truncated at the date, SEC statements cut by period end
      with an explicit filing-lag caveat (openbb carries no filing dates; stated openly,
      not faked), live quote/IV/news withheld (no point-in-time source); auto mode
      refuses the Tencent fallback under as-of (a current card must never pose as
      historical); parse_as_of rejects bad formats and future dates (CI-tested).
      Verified live: NVDA 2025-06-15 → FY2025 statements, FY2026 correctly absent,
      June-2025 close price. A committee run on an as-of card records that decision
      date — the settle loop then grades it against the real window (backtest
      primitive) (issue #6)
- [x] Cost guard (2026-11-17, PR #21): llm() accumulates real provider usage — every
      memo footer reports calls + in/out tokens (verified live: 6 calls · 12,360 in /
      5,167 out); `--max-calls N` aborts cleanly before the (N+1)-th call with an
      explicit message (verified trip at 2); take_usage parser unit-tested in CI
      (issue #7)
- [x] `--rounds N` debate rounds (2026-11-17, PR #22): bull opening + N×(bear cross-exam +
      bull response); the final round keeps the focused rebuttal prompt (strongest attacks
      only, ≤3 items); rounds=1 is exactly the original shape; live-verified rounds=2 →
      8 calls (2N+4) with multi-turn separators in the memo, default → 6 calls unchanged
      (issue #8)

## R4 · Ecosystem & portfolio committee (12-06 → 12-15) — the two wings of scale

- [x] **Portfolio committee** (2026-11-17, PR #23): `tradingagents portfolio --tickers ...`
      — one analyst pass per ticker (tags carry ticker suffixes [A#-TICKER]), one allocation
      debate (bull proposes weights citing facts, bear challenges, guardrails [G#]: 40%
      single-name cap overridable only explicitly, concentration limits, a stated-plainly
      correlation caveat — no correlation data is in evidence, drawdown triggers), PM
      outputs weights + cash_pct summing to 100 (a wrong total is flagged on the memo,
      never silently rescaled; a literal Cash key inside weights is normalized).
      DEPLOY/HOLD/PASS + REVIEW sentinel, same as the base committee. N+5 calls
      (live: 3 tickers → 8 calls, 42s; the PM walked guardrail compliance per weight and
      refused to claim diversification without correlation evidence). IC-MEMO portfolio
      variant documented in the template (issue #9)
- [x] cordis typed-tools plugin module 0.2.0 (2026-11-17, PR #26): real patch insert +
      lib/index.js registering `committee_session` and `verdict_settle` on ctx.tools via
      @deepseek-ai/dsh-tools defineTool (dsh-market-specimen archaeology; DSL pitfalls
      documented in plugin-spec.md). Verified: stub-ctx contract test (registration +
      real settle execution + render) and `dsh plugin add` of the local tarball into a
      live profile (211ms, patch/module/bin all in place). Publish 0.2.0 = owner OTP
      (issue #10)
- [x] Backtest grid + track-record page (2026-11-17, PR #24): scripts/backtest.py —
      iter_grid (never past today) / per-cell as-of card → committee into a **run-local
      isolated ledger** (a sweep never floods the ledger real sessions read back) /
      settlement grades each traded window / summarize by decision bucket (direction
      hit-rate for directed calls, null for HOLD — no direction claimed; PASS/REVIEW
      counted, never scored) / `--report` writes track-record.md + .html with the
      one-sampling-not-repeatable disclosure. Live-verified: AAPL × 2 dates → 2 HOLD
      settled at +2.8% / -0.3% alpha vs SPY, isolated run dir, report rendered
      (issue #11 in-repo scope)
- [ ] IC-MEMO standalone spec repo + multi-language SDK (Python/TS) + community
      persona-pack SDK (issue #12, split out of #11)

## Explicit non-goals (nailed down at replan)

- No LangGraph/heavy-framework migration (the deterministic CLI is the selling point);
  no agentic tool loops (they dilute the "no numbers outside the data card" covenant —
  if ever done, as an opt-in `--agentic` mode whose data citations still become cards);
  no interactive TUI (DSH is headless by nature); no ChatGPT OAuth (the key is already
  there); no separate Trader role (the PM's size_hint covers it); no risk-layer
  debate-ification (the risk officer "sets guardrails and never decides" is the
  auditability selling point); no checkpoint resume (a 6-10-call pipeline is too short
  until proven otherwise)

## Discipline (non-negotiables)

- Evidence tags and the PASS verdict are the product's soul; no feature dilutes them;
- Real-data mode forbids model-invented numbers (nothing outside the data card);
  synthetic mode must be conspicuously marked;
- Ledger/settlement point-in-time discipline: entry at the first close after the
  decision date, never score the live bar, unresolved windows stay pending, resolved
  entries carry resolution_date;
- Backtests and sweeps always use an isolated ledger, never polluting the context live
  runs read back;
- A not-investment-advice footer on every IC-MEMO.

## Star strategy (unchanged, executed in R1)

1. **Name as traffic**: keep the full TradingAgents name for upstream search overflow;
   README credit + Not affiliated
2. **Keyword matrix**: topics tradingagents/ai-hedge-fund/deepseek-harness/dsh/
   multi-agent-trading/investment-committee/bull-bear/quant; bilingual description
3. **Comparison table opener**: a searcher sees the position in 10 seconds (the rea play)
4. **Zero-friction demo**: offline DEMO, zero keys, zero network, ~40s to a full
   IC-MEMO; PASS abstention + persona splits are the spread hooks
5. **Open-format positioning**: IC-MEMO as a standalone spec (the VIDEO.md play)
6. **Track record as content**: from R2 on, every settlement batch is exclusive
   publishing material

## S5 · First blood & the format play (2026-11-22 → 12-06) — closed out by S6

→ full plan: [docs/plan-S5.md](docs/plan-S5.md) (through amendment v3).

- [x] S5.0 settle integrity repair (#42) + first real track-record snapshot —
      **first settlement landed 2026-11-24: NVDA@2026-11-13, +8.1% alpha**
      (US chain rebuilt same day: #47–#49; #32 closed)
- [x] S5.2' in-repo schema discipline + dsh-ui verdict card (#43/#44) +
      `--report` snapshot (#45) — the standalone ic-memo repo play was
      cancelled by owner ruling 2026-11-23 (adoption first)
- [x] 0.3.1 on npm (settle integrity + validator + card + snapshot; tag v0.3.1)
- [ ] S5.1 residue → rides inside S6.2 (posting owner-gated; day-7 review 11-29)

## S6 · A-share parity & the compounding ledger (2026-11-25 → 12-15) — CURRENT

→ full plan: [docs/plan-S6.md](docs/plan-S6.md) · tracker: issue #50.
Replan driven by three new facts: first real settlement landed; CN audit
(the A-share card carries ~60% of the US card — rich-card dead code, no
as-of, no microstructure, single settle channel); TradingAgents-CN (33k★)
validates the pain and confirms the settlement moat is uncontested.

- [x] S6.0 CN parity (2026-11-25): rich card #55 · microstructure #57 ·
      as-of CN + CN backtest unblocked #59 · ticker unification #55 ·
      settle channel #2 #53
- [x] S6.1 settlement compounding: [T#] re-injection observed live
      (600519 2026-11-25 OVERWEIGHT@62 — the [T2]/[T3] lesson changed the
      size decision); n≥5 review rides the 11-28 cron (n=3 as of 11-25,
      all-positive alpha)
- [ ] S6.2 conversion residue — **owner-owned track** (carved out
      2026-11-25): first-blood post; day-7 channel review 11-29
- [x] S6.3 chip-distribution (筹码分布) in-card derived evidence (#61)
- [x] S6.4 release train: 0.4.0 (this PR; npm publish = owner terminal)

## P1 · decision supply & honest windows (2026-12-14 →) — CURRENT

Driver: the 12-14 audit — record flipped to n=6 (3 pos / 3 neg), the loop idled
11-25 → 12-14 with nothing to settle (no new decisions), snapshots stalled at
11-25, and reflections keep saying "5 days is too short to judge".

- [x] P1.0 ledger safety + self-publishing snapshots (#66): `--index` merges
      (settlements preserved; `--rebuild` is the explicit destructive path,
      sealed unit gate); every settlement day auto-writes the track-record
      snapshot; n=6 catch-up published as-is
- [x] P1.1 decision supply — `scripts/watchlist.py` weekly scan: rotation
      state IS the ledger (never-decided first, then longest-stale; pending
      never stacked), pools in `data/watchlist.json`, engine runs with
      `--save` so memos archive and the ledger merge-indexes; cron Mondays
      07:00 (after the 06:30 settle, so fresh lessons feed the new sessions)
- [ ] P1.2 per-decision settlement windows: PASS/HOLD graded on a 20-session
      window (abstentions and holds are not 5-day directional bets); BUY/
      OVERWEIGHT/UNDERWEIGHT/SELL stay 5
- [ ] P1.3 first live scan verified end-to-end (watchlist → memos → pending
      → auto-settle + auto-snapshot on the 06:30 cron)
