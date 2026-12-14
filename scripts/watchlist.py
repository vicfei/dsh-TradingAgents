#!/usr/bin/env python3
"""watchlist — decision supply: convene the committee on rotating tickers.

The ledger only compounds when new verdicts keep arriving; the record stalled
for three weeks (2026-11-25 → 12-14) with nothing to settle because nothing
new was decided. This script picks the next batch from data/watchlist.json
(US + CN pools), preferring tickers with no archived decision yet, then the
longest-stale; a ticker that still has a pending entry is never stacked. Each
pick runs the engine with --save, so the memo is archived, the ledger
merge-indexes it, and the next committee session reads the [T#] lessons
before ruling. Settlements stay on the daily 06:30 cron.

Stateless by design: the rotation state IS the ledger — no extra bookkeeping
file to drift out of sync.

Usage:
  python3 scripts/watchlist.py                  # scan: 2 US + 2 CN (defaults)
  python3 scripts/watchlist.py --us 1 --cn 0    # smaller batch (committee run each)
  python3 scripts/watchlist.py --dry-run        # show the pick, convene nothing
"""
import argparse, json, os, subprocess, sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WATCHLIST = os.environ.get("TRADINGAGENTS_WATCHLIST") or os.path.join(KIT, "data", "watchlist.json")

MARKETS = ("us", "cn")


def looks_cn(ticker):
    t = ticker.lower()
    return t.isdigit() or (t[:2] in ("sh", "sz", "bj") and t[2:].isdigit())


def pick_batch(pools, entries, us_n, cn_n):
    """Pure rotation: never-decided first, then longest-stale; pending never stacked.

    entries = ledger entries (same shape as ledger.json). Returns {"us": [...], "cn": [...]}.
    """
    last = {}          # ticker -> latest decision date seen
    pending = set()    # tickers with an unresolved window — never stack a second call
    for e in entries:
        if e.get("synthetic") or e.get("review"):
            continue
        t = e["ticker"]
        if e.get("pending"):
            pending.add(t)
        if t not in last or e["date"] > last[t]:
            last[t] = e["date"]
    out = {}
    for m, n in (("us", us_n), ("cn", cn_n)):
        cands = [t for t in pools.get(m, []) if t not in pending]
        # oldest first; never-decided sorts as "" (empty string sorts first)
        out[m] = sorted(cands, key=lambda t: (last.get(t, ""), t))[:n]
    return out


def convene(ticker, timeout_s=900):
    """Build the card first, then run one committee session with --save.

    The engine's inline card path falls back to the packaged DEMO card when a
    channel hiccups, and the S1 guard (rightly) refuses to rule on synthetic
    data under a real ticker — caught live on the first scan (2026-12-14).
    fetch_card.py carries the full channel ladder and fails honestly, which is
    what a scheduled scan needs.
    """
    card = os.path.join(KIT, "cards", f"{ticker}.json")
    r0 = subprocess.run([sys.executable, os.path.join(KIT, "scripts", "fetch_card.py"),
                         "--ticker", ticker],
                        cwd=KIT, capture_output=True, text=True, timeout=300)
    if r0.returncode != 0:
        tail = (r0.stderr or r0.stdout).strip().splitlines()
        return r0.returncode, "", tail[-1] if tail else "fetch_card.py failed"
    r = subprocess.run([sys.executable, os.path.join(KIT, "scripts", "tradingagents.py"),
                        "--ticker", ticker, "--data", card, "--save"],
                       cwd=KIT, capture_output=True, text=True, timeout=timeout_s)
    verdict = ""
    for line in r.stdout.splitlines():
        s = line.strip()
        if s.startswith("Verdict ") or "Verdict **" in s:  # memo heads it as a markdown bullet
            verdict = s.lstrip("- ").strip()[:120]
    return r.returncode, verdict, (r.stderr or r.stdout).strip().splitlines()[-1] if (r.stderr or r.stdout).strip() else ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--us", type=int, default=2, help="US tickers to convene this pass (default 2)")
    ap.add_argument("--cn", type=int, default=2, help="CN tickers to convene this pass (default 2)")
    ap.add_argument("--dry-run", action="store_true", help="show the pick, convene nothing")
    ap.add_argument("--lang", choices=("en", "zh"), default=os.environ.get("TRADINGAGENTS_LANG") or "en")
    args = ap.parse_args()
    pools = json.load(open(WATCHLIST, encoding="utf-8"))
    for m in MARKETS:  # honest misconfiguration beats a silent wrong market
        bad = [t for t in pools.get(m, []) if looks_cn(t) != (m == "cn")]
        if bad:
            sys.exit(f"watchlist.json market mismatch: {bad} filed under '{m}'")

    sys.path.insert(0, os.path.join(KIT, "scripts"))
    import ledger as L
    entries = L.load()["entries"]
    batch = pick_batch(pools, entries, args.us, args.cn)
    picks = [t for m in MARKETS for t in batch[m]]
    if not picks:
        print("watchlist: every pool ticker is pending — nothing to convene this pass")
        return
    print(f"watchlist pick (us={batch['us']} cn={batch['cn']})")
    if args.dry_run:
        return
    failures = 0
    for t in picks:
        try:
            code, verdict, tail = convene(t)
        except subprocess.TimeoutExpired:
            code, verdict, tail = 124, "", "timeout"
        print(f"{'OK  ' if code == 0 else 'FAIL'} {t}: {verdict or tail}")
        failures += code != 0
    if failures:
        sys.exit(f"{failures} committee run(s) failed — see output above; nothing stacked, retried next pass")


if __name__ == "__main__":
    main()
