#!/usr/bin/env python3
"""ledger — the verdict track-record layer (issue #2, R2)

The IC-MEMO archive is already the verdict store; this module makes it *compound*:

  append   --save already appends every archived memo as a pending ledger entry
             ([ticker|date|decision|confidence|pending], idempotent per ticker+date)
  settle   once the holding window (default 5 trading days) has fully traded:
             entry at the FIRST close after the decision date, exit at the close
             `holding` sessions later, raw return + alpha vs the market benchmark
             (US->SPY via CBOE, A-share->000001.SS via Tencent). Never scores a
             bar that is still trading; unresolved windows stay pending. One quick
             LLM call turns the outcome into a 2-4 sentence lesson (window boundary
             stated). Point-in-time discipline per ROADMAP.
  context  renders the PM's track-record block: same-ticker prior outcomes +
           recent cross-ticker lessons (only the PM ever reads this)

Ledger file: env TRADINGAGENTS_LEDGER, else <repo>/memos/ledger.json (local artifact).
Synthetic DEMO entries are recorded but never settled.

Usage:
  python3 scripts/ledger.py --index            # merge-index memos/*.md (settlements preserved)
  python3 scripts/ledger.py --index --rebuild  # DESTRUCTIVE: reset every entry to pending
  python3 scripts/ledger.py --settle           # settle due pending entries (auto-snapshots on any settlement)
  python3 scripts/ledger.py --context NVDA     # print the PM track-record block
"""
import argparse, datetime as dt, json, os, re, subprocess, sys

KIT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER = os.environ.get("TRADINGAGENTS_LEDGER") or os.path.join(KIT, "memos", "ledger.json")
MEMOS = os.environ.get("TRADINGAGENTS_MEMOS") or os.path.join(KIT, "memos")
LANG = os.environ.get("TRADINGAGENTS_LANG") or "en"
HOLDING_DAYS = int(os.environ.get("TRADINGAGENTS_HOLDING_DAYS") or "5")

# Per-decision settlement windows (P1.2, 2026-12-14): an abstention or a hold is
# not a 5-day directional bet — the reflections kept saying "5 days is too short
# to judge the thesis". Directional verdicts keep the 5-session window; PASS/HOLD
# are graded over the thesis horizon (20 sessions), so an abstention is judged on
# what it missed, not on week-noise. The window is chosen at settle time from the
# decision and recorded per entry (holding_days).
WINDOW_DAYS = {"PASS": 20, "HOLD": 20}


def holding_for(decision):
    return WINDOW_DAYS.get(str(decision or "").upper(), HOLDING_DAYS)

BENCHMARKS = {"us": "SPY", "cn": "000001.SS"}  # A-share benchmark = SSE Composite


def tt(en, zh):
    return en if LANG == "en" else zh


# ── ledger store ────────────────────────────────────────────────────────────

def load():
    return json.load(open(LEDGER)) if os.path.exists(LEDGER) else {"entries": []}


def save(ledger):
    os.makedirs(os.path.dirname(LEDGER), exist_ok=True)
    json.dump(ledger, open(LEDGER, "w"), ensure_ascii=False, indent=1)


def memo_head(path):
    """Pull the yaml-head facts out of an archived IC-MEMO."""
    head = open(path, encoding="utf-8").read().split("```yaml", 1)
    if len(head) < 2:
        return None
    y = head[1].split("```", 1)[0]
    g = lambda k: (re.search(rf"^{k}:\s*(.+)$", y, re.M) or [None, None])[1]
    if not (g("ticker") and g("decision")):
        return None
    return {"ticker": g("ticker").strip(), "date": (g("as_of") or "?").strip(),
            "decision": g("decision").strip(), "confidence": g("confidence"),
            "committee": (g("committee") or "?").strip(), "memo": os.path.basename(path)}


def index(rebuild=False):
    """(Re)index archived memos into pending entries; idempotent per (ticker, date)."""
    ledger = {"entries": []} if rebuild else load()
    known = {(e["ticker"], e["date"]) for e in ledger["entries"]}
    for p in (sorted(os.listdir(MEMOS)) if os.path.isdir(MEMOS) else []):  # fresh cwd: no memos yet
        if not p.endswith(".md") or p == "ledger.json":
            continue
        h = memo_head(os.path.join(MEMOS, p))
        if not h or (h["ticker"], h["date"]) in known:
            continue
        h.update({"pending": True, "synthetic": h["ticker"] == "DEMO",
                  "review": h["decision"].upper() == "REVIEW",  # not a verdict — kept on record, never settled
                  "added_at": dt.datetime.now().isoformat(timespec="seconds")})
        ledger["entries"].append(h)
        known.add((h["ticker"], h["date"]))
    save(ledger)
    return ledger


# ── price fetchers (lazy imports; stdlib-only at module level) ─────────────

def _closes_openbb(symbol, start, end):
    from openbb import obb
    df = obb.equity.price.historical(symbol, provider="cboe", start_date=start, end_date=end).to_df()
    return {str(i)[:10]: float(c) for i, c in zip(df.index, df["close"])}


def _closes_tencent(symbol, start, end):
    import urllib.request
    sym = symbol if not symbol.isdigit() else ("sh" if symbol.startswith(("6", "5")) else "sz") + symbol
    sym = {"000001.SS": "sh000001", "399001.SZ": "sz399001"}.get(symbol, sym)  # index aliases
    if sym.isalpha():  # US tickers: us endpoint + us-prefixed symbol (upstream returns boundary bars only — best-effort)
        sym, ep = "us" + sym, "usfqkline"
    else:
        ep = "fqkline"
    url = f"https://web.ifzq.gtimg.cn/appstock/app/{ep}/get?param={sym},day,{start},{end},320,qfq"
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read()
    node = json.loads(raw).get("data") or {}
    if not isinstance(node, dict) or sym not in node:  # unknown-symbol responses carry a list — fail cleanly
        raise ValueError(f"no kline data for {sym} from tencent ({ep})")
    days = node[sym].get("qfqday") or node[sym].get("day") or node[sym].get("kline") or []
    return {d[0][:10].replace("/", "-"): float(d[2]) for d in days}


def _closes_yahoo(symbol, start, end):
    """US fallback #2: Yahoo chart API, rotating both query hosts (S4: both
    free channels rate-limit; the settle loop retries the next day anyway)."""
    import urllib.request
    last = None
    for host in ("query1", "query2"):
        url = (f"https://{host}.finance.yahoo.com/v8/finance/chart/{symbol}"
               f"?period1={_unix(start)}&period2={_unix(end)}&interval=1d")
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}), timeout=15).read()
            res = json.loads(raw)["chart"]["result"][0]
            ts = res.get("timestamp") or []
            closes = res["indicators"]["quote"][0]["close"]
            return {dt.date.fromtimestamp(t).isoformat(): float(c)
                    for t, c in zip(ts, closes) if c is not None}
        except Exception as exc:
            last = exc
    raise last


def _unix(iso):
    import calendar
    return calendar.timegm(dt.date.fromisoformat(iso).timetuple())


def _expected_bars(start, end):
    a, b = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    return max(1, int((b - a).days * 5 / 7))  # ~weekdays in range


def _sufficient(closes, start, end, channel):
    """S5.0 guard: a series that spans a multi-week range with a handful of
    points is boundary garbage, not daily data (tencent usfqkline returns
    exactly 2 bars) — return it as success and settle silently starves."""
    need = max(3, _expected_bars(start, end) // 3)
    if len(closes) < need:
        raise ValueError(f"starved: {len(closes)} bars from {channel} (need >={need} for {start}..{end})")
    return closes


def _closes_relay(symbol, start, end):
    """US fallback #3: yfinance on the SG relay node (S5.0). CBOE 403 and
    Yahoo 429 are region-throttles from this host; the fleet's standing
    pattern (fetch_us_via_relay) already runs yfinance there."""
    import subprocess as sp
    key = os.path.expanduser("~/.ssh/id_ed25519_gwpull")
    host = "ubuntu@43.134.172.70"
    code = ("import json\n"
            "import yfinance as yf\n"
            f"df = yf.Ticker({symbol!r}).history(start={start!r}, end={end!r}, interval='1d')\n"
            "print(json.dumps({str(i)[:10]: float(c) for i, c in zip(df.index, df['Close']) if c == c}))\n")
    r = sp.run(["ssh", "-i", key, "-o", "ConnectTimeout=12", host, "python3", "-"],
               input=code, capture_output=True, text=True, timeout=150)
    if r.returncode != 0 or not r.stdout.strip().startswith("{"):
        raise ValueError(f"relay failed: {((r.stderr or r.stdout) or 'no output')[-90:]}")
    return json.loads(r.stdout)


def _closes_sina(symbol, start, end):
    """US fallback #4: sina US daily kline — CN-native, no key, full history
    in one shot (~1MB). 2026-11-24 outage replacement: cboe 403 / yahoo 429 /
    sg-relay yfinance rate-limited / tencent-usfqkline returns boundary
    garbage only. Cross-checked against eastmoney qfq on 2026-11-23 closes
    (NVDA/AAPL/SPY identical); recent bars are split-adjusted, and only a
    corporate action inside the 5-session window could skew raw vs qfq."""
    import urllib.request
    url = f"https://stock.finance.sina.com.cn/usstock/api/json_v2.php/US_MinKService.getDailyK?symbol={symbol}"
    raw = urllib.request.urlopen(urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Referer": "https://finance.sina.com.cn/"}), timeout=30).read()
    rows = json.loads(raw)
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"no kline data for {symbol} from sina")
    return {r["d"]: float(r["c"]) for r in rows if start <= r["d"] <= end}


def _em_fetch(url):
    """One push2his probe: direct first, then the SG-relay curl hop — the CDN
    blackholes bursty IPs mid-request (TLS ok, instant close; #48), and the
    remote URL must be shlex-quoted (ssh hands argv to the remote shell)."""
    import shlex
    import subprocess as sp
    import urllib.request
    key = os.path.expanduser("~/.ssh/id_ed25519_gwpull")
    host = "ubuntu@43.134.172.70"
    remote = f"curl -s -m 15 {shlex.quote(url)} -H {shlex.quote('User-Agent: Mozilla/5.0')}"
    for fetch in (
        lambda: json.loads(urllib.request.urlopen(urllib.request.Request(
            url, headers={"User-Agent": "Mozilla/5.0"}), timeout=15).read()).get("data"),
        lambda: json.loads(sp.run(["ssh", "-i", key, "-o", "ConnectTimeout=12", host, remote],
                                  capture_output=True, text=True, timeout=40).stdout).get("data"),
    ):
        try:
            data = fetch()
        except Exception:
            continue
        if data and data.get("klines"):
            return data
    return None


def _em_klines_url(secid, start, end):
    return (f"https://push2his.eastmoney.com/api/qt/stock/kline/get?secid={secid}"
            f"&fields1=f1,f2,f3&fields2=f51,f53&klt=101&fqt=1"
            f"&beg={start.replace('-', '')}&end={end.replace('-', '')}")


def _closes_eastmoney(symbol, start, end):
    """US fallback #5: eastmoney push2his daily kline — no key, qfq-adjusted
    (same semantics as tencent qfq). CAUTION: the CDN blackholes bursty IPs
    mid-request (TLS ok, then instant close), so each market probe falls back
    to the SG relay hop on failure; keep request volume low. Market prefix
    probed NASDAQ→NYSE→AMEX (SPY lives on 107); data:null just tries the next."""
    for mkt in ("105", "106", "107"):
        data = _em_fetch(_em_klines_url(f"{mkt}.{symbol}", start, end))
        if data:
            return {k.split(",")[0]: float(k.split(",")[1]) for k in data["klines"]}
    raise ValueError(f"no kline data for {symbol} from eastmoney (105/106/107, direct+relay)")


def _em_secid_cn(symbol):
    """CN secid for push2his: 1.=SH, 0.=SZ (BSE rides the 0. prefix; the SSE
    Composite benchmark is 1.000001). Pure function — CI-tested."""
    alias = {"000001.SS": "1.000001", "399001.SZ": "0.399001"}
    if symbol in alias:
        return alias[symbol]
    if symbol[:2].lower() in ("sh", "sz", "bj"):
        prefix, code = symbol[:2].lower(), symbol[2:]
    else:
        code = symbol
        prefix = "sh" if code.startswith(("6", "5")) else ("bj" if code.startswith(("4", "8")) else "sz")
    return ("1." if prefix == "sh" else "0.") + code


def _closes_eastmoney_cn(symbol, start, end):
    """CN fallback #2 (S6.0-3): same push2his qfq kline, CN secids, same
    dual-hop caveats as the US tier (#48)."""
    secid = _em_secid_cn(symbol)
    data = _em_fetch(_em_klines_url(secid, start, end))
    if not data:
        raise ValueError(f"no kline data for {symbol} from eastmoney-cn ({secid})")
    return {k.split(",")[0]: float(k.split(",")[1]) for k in data["klines"]}


def closes_for(ticker, start, end):
    market = "cn" if (ticker.isdigit() or ticker.lower().startswith(("sh", "sz"))) else "us"
    if market == "cn":
        last = None
        for name, fn in (("tencent", _closes_tencent), ("eastmoney-cn", _closes_eastmoney_cn)):
            try:
                return _sufficient(fn(ticker, start, end), start, end, name), market
            except Exception as exc:
                last = exc
        raise last
    last = None
    for name, fn in (("cboe", _closes_openbb), ("yahoo", _closes_yahoo), ("sg-relay", _closes_relay),
                     ("sina", _closes_sina), ("eastmoney", _closes_eastmoney),
                     ("tencent-us", lambda s, a, b: _closes_tencent(s, a, b))):
        try:
            return _sufficient(fn(ticker, start, end), start, end, name), market
        except Exception as exc:
            last = exc
    raise last  # clean failure: settle records a retriable skip, never starved silence


def settle_return(stock, bench, decision_date, holding=HOLDING_DAYS, today=None):
    """Pure settlement math. Entry = first close STRICTLY after the decision date;
    exit = `holding` sessions later. Returns None while the window has not fully
    traded (exit bar missing, or exit bar is today's live session)."""
    today = today or dt.date.today().isoformat()
    sessions = sorted(d for d in stock if d > decision_date)
    if len(sessions) <= holding:
        return None
    entry_d, exit_d = sessions[0], sessions[holding]
    if exit_d >= today:  # today's bar may still be trading — never score it
        return None
    entry, exit_ = stock[entry_d], stock[exit_d]
    b_sorted = sorted(bench)
    if b_sorted[-1] < exit_d:  # benchmark must have traded through the exit
        return None
    b_entry = bench[max(d for d in b_sorted if d <= entry_d)]   # asof(entry)
    b_exit = bench[min(d for d in b_sorted if d >= exit_d)]     # first close at/after exit
    raw = exit_ / entry - 1
    alpha = raw - (b_exit / b_entry - 1)
    return {"raw_return": round(raw, 4), "alpha": round(alpha, 4),
            "entry_date": entry_d, "exit_date": exit_d, "resolution_date": exit_d}


# ── reflection (one quick-LLM call per settled entry) ───────────────────────

def _key():
    return subprocess.run(["bash", "-c", 'grep -m1 "^export DEEPSEEK_API_KEY=" ~/.bashrc | cut -d= -f2'],
                          capture_output=True, text=True).stdout.strip().strip('"')


def reflect(entry, memo_text):
    prompt = tt(
        "You are a trading analyst reviewing your own past decision now that the outcome is known.\n"
        f"The outcome covers {entry.get('holding_days', HOLDING_DAYS)} trading days from the first close after the decision date, which may be shorter than the horizon the decision was written for.\n"
        "Write exactly 2-4 sentences of plain prose (no bullets, no headers, no markdown).\n\n"
        "Cover in order:\n"
        f"1. What the {entry.get('holding_days', HOLDING_DAYS)}-day alpha shows about the directional call (cite the figure), and say so plainly if the window is too short to judge the thesis.\n"
        "2. Which part of the investment thesis this window supports or undercuts.\n"
        "3. One concrete lesson to apply to the next similar analysis.\n\n"
        "Be specific and terse. Your output will be stored verbatim in a verdict ledger and re-read by future committees, so every word must earn its place.",
        "你是交易分析师，正在复盘自己过去的决策——结果已知。\n"
        f"结果覆盖自决策日次一收盘起 {entry.get('holding_days', HOLDING_DAYS)} 个交易日，可能短于决策本意的持有周期。\n"
        "写恰好 2-4 句平实散文（不要列表/标题/markdown）：1) 这 {0} 日 alpha 对方向判断说明了什么（引用数字）；窗口太短不足以检验论点就直说。2) 这个窗口支持或削弱了论点的哪一部分。3) 一条用于下次同类分析的具体教训。".format(entry.get('holding_days', HOLDING_DAYS)))
    if str(entry.get("decision", "")).upper() in ("PASS", "HOLD"):  # abstention semantics, not a sized bet
        prompt += tt("\nThis was a PASS/HOLD (no position taken or changed): positive alpha means the abstention "
                     "gave up upside; negative alpha means it avoided a drawdown. Weigh accordingly.",
                     "\n这是 PASS/HOLD（未建仓/未变动）：正 alpha=弃权错失上行，负 alpha=避开回撤。请据此权衡。")
    body = {"model": "deepseek-chat", "temperature": 0, "messages": [
        {"role": "system", "content": prompt},
        {"role": "user", "content": tt(
            f"Raw return over {entry.get('holding_days', HOLDING_DAYS)} trading days: {entry['raw_return']:+.1%}\n"
            f"Alpha vs {entry['benchmark']}: {entry['alpha']:+.1%}\n\nOriginal decision ({entry['decision']}@{entry['confidence']}):\n{memo_text[:2000]}",
            f"{entry.get('holding_days', HOLDING_DAYS)} 个交易日 raw return：{entry['raw_return']:+.1%}\n"
            f"相对 {entry['benchmark']} 的 alpha：{entry['alpha']:+.1%}\n\n原判决（{entry['decision']}@{entry['confidence']}）：\n{memo_text[:2000]}")}]}
    r = subprocess.run(["curl", "-s", "-m", "180", "https://api.deepseek.com/chat/completions",
                        "-H", f"Authorization: Bearer {_key()}", "-H", "Content-Type: application/json",
                        "-d", json.dumps(body)], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)["choices"][0]["message"]["content"].strip()
    except Exception:
        return tt("(reflection unavailable this pass)", "（本轮反思不可得）")


# ── settle / context ────────────────────────────────────────────────────────

def settle(only=None):
    ledger = load()
    settled, skipped, incomplete = [], [], []
    for e in ledger["entries"]:
        if not e.get("pending") or e.get("synthetic") or e.get("review"):
            continue
        if only and e["ticker"] != only:
            continue
        d = e["date"]
        if not re.match(r"\d{4}-\d{2}-\d{2}", d):
            skipped.append((e["ticker"], d, "unparseable date"))
            continue
        holding = holding_for(e.get("decision"))
        start = (dt.date.fromisoformat(d) - dt.timedelta(days=10)).isoformat()
        end = (dt.date.fromisoformat(d) + dt.timedelta(days=round((holding + 1) * 7 / 5) + 10)).isoformat()
        try:
            stock, market = closes_for(e["ticker"], start, end)
            bench, _ = closes_for(BENCHMARKS[market], start, end)
            res = settle_return(stock, bench, d, holding=holding)
        except Exception as exc:
            skipped.append((e["ticker"], d, f"{type(exc).__name__}: {str(exc)[:60]}"))
            continue
        if res is None:
            incomplete.append((e["ticker"], d, f"window not fully traded ({len([x for x in stock if x > d])} sessions after decision)"))
            continue  # genuine pending — retry next pass
        e.update(res)
        e.update({"benchmark": BENCHMARKS[market], "holding_days": holding, "pending": False})
        try:
            memo_text = open(os.path.join(MEMOS, e["memo"]), encoding="utf-8").read()
            e["reflection"] = reflect(e, memo_text)
        except Exception:
            e["reflection"] = tt("(reflection unavailable this pass)", "（本轮反思不可得）")
        settled.append((e["ticker"], d, f"{e['alpha']:+.1%}"))
    save(ledger)
    return settled, skipped, incomplete


def context_block(ticker, limit=5):
    """The PM's track-record payload: same-ticker outcomes first, then cross-ticker lessons."""
    entries = [e for e in load()["entries"]
               if not e.get("pending") and not e.get("synthetic") and not e.get("review")]
    if not entries:
        return ""
    same = [e for e in entries if e["ticker"] == ticker][-limit:]
    others = [e for e in entries if e["ticker"] != ticker][-limit:]
    def line(e):
        return (f"[{e['date']} | {e['ticker']} | {e['decision']}@{e['confidence']}] "
                f"over {e['holding_days']}d: raw {e['raw_return']:+.1%}, alpha {e['alpha']:+.1%} "
                f"vs {e['benchmark']} (resolved {e['resolution_date']}) — lesson: {e.get('reflection', '')}")
    parts = []
    if same:
        parts.append(tt("Prior outcomes on this ticker:\n", "本标的既往判决：\n") + "\n".join(line(e) for e in same))
    if others:
        parts.append(tt("Recent lessons from other tickers:\n", "其他标的近期教训：\n") + "\n".join(line(e) for e in others))
    return "\n\n".join(parts)


def report():
    """Write docs/track-record/<today>.md; returns the path. Called by --report
    and automatically by --settle whenever anything settles."""
    import datetime as _dt
    ledger = load()
    rows_real = [e for e in ledger["entries"] if not e.get("pending") and not e.get("synthetic") and not e.get("review")]
    rows_pending = [e for e in ledger["entries"] if e.get("pending") and not e.get("synthetic")]
    out_dir = os.path.join(KIT, "docs", "track-record")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, _dt.date.today().isoformat() + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write("# Track record — real settlements (auto-snapshot)\n\n")
        f.write("> Settlement discipline: entry at the first close strictly after the decision date; exit 5 sessions later for directional verdicts (BUY/OVERWEIGHT/UNDERWEIGHT/SELL), 20 sessions for PASS/HOLD (abstentions are graded on the thesis horizon, not week-noise); never scores the live bar; unresolved windows stay pending. REVIEW entries are not verdicts and never settle. Not investment advice.\n\n")
        if rows_real:
            n = len(rows_real)
            pos = sum(1 for e in rows_real if isinstance(e.get("alpha"), (int, float)) and e["alpha"] > 0)
            f.write(f"**n = {n} settled · {pos} positive alpha / {n - pos} negative — published as-is, losses included.**\n\n")
            f.write("| ticker | decision | conf | entry | exit | raw | alpha |\n|---|---|---|---|---|---|---|\n")
            for e in rows_real:
                f.write(f"| {e['ticker']} | {e['decision']} | {e['confidence']} | {e.get('entry_date','')} | {e.get('exit_date','')} | {e.get('raw_return',''):+.1%} | {e.get('alpha',''):+.1%} |\n" if isinstance(e.get('raw_return'), (int, float)) else f"| {e['ticker']} | {e['decision']} | {e['confidence']} | — | — | — | — |\n")
        else:
            f.write("_No real entry has settled yet — the first settles when its 5-session window completes._\n")
        if rows_pending:
            f.write(f"\nPending real entries ({len(rows_pending)}): " + ", ".join(f"{e['ticker']}@{e['date']}" for e in rows_pending) + "\n")
    return path


def main():
    global LANG
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", action="store_true", help="(merge)index memos/*.md into entries — settlements preserved")
    ap.add_argument("--rebuild", action="store_true", help="DESTRUCTIVE: with --index, resets every entry to pending (drops settlement fields)")
    ap.add_argument("--settle", action="store_true", help="settle due pending entries (prices + reflection; auto-snapshot on any settlement)")
    ap.add_argument("--context", help="print the PM track-record block for a ticker")
    ap.add_argument("--report", action="store_true", help="write docs/track-record/<today>.md snapshot (settled real entries; pending listed separately)")
    ap.add_argument("--lang", choices=("en", "zh"), default=LANG)
    args = ap.parse_args()
    LANG = args.lang
    if args.rebuild and not args.index:
        ap.error("--rebuild only makes sense together with --index")
    if args.index:
        n = len(index(rebuild=args.rebuild)["entries"])
        print(tt(f"ledger indexed: {n} entries → {LEDGER}" + (" (REBUILT — settlements reset)" if args.rebuild else " (merge)"),
                 f"台账索引：{n} 条 → {LEDGER}" + ("（重建——结算已重置）" if args.rebuild else "（合并）")))
    if args.settle:
        settled, skipped, incomplete = settle()
        for t, d, a in settled:
            print(tt(f"settled {t} {d}: alpha {a}", f"已结算 {t} {d}: alpha {a}"))
        for t, d, r in skipped:
            print(tt(f"skipped {t} {d}: {r} (retried next pass)", f"跳过 {t} {d}: {r}（下次重试）"), file=sys.stderr)
        if not settled and not skipped and not incomplete:
            print(tt("nothing due for settlement", "没有到期待结算条目"))
        elif not settled:
            print(tt(f"pending: {len(incomplete)} window(s) not fully traded · {len(skipped)} fetch failure(s) — all retried next pass",
                     f"待结算：{len(incomplete)} 个窗口未走满 · {len(skipped)} 个取数失败——均下次重试"), file=sys.stderr)
        if settled:  # a settlement day is a publishing day — snapshot rides the settle pass
            p = report()
            print(tt(f"snapshot → {p}", f"快照 → {p}"))
    if args.report:
        p = report()
        print(tt(f"report → {p}", f"报告 → {p}"))
    if args.context:
        print(context_block(args.context))


if __name__ == "__main__":
    main()
