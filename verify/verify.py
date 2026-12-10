"""Independent verification of CLV dollar-volume flow claims.

Written from scratch; does not import or read any existing analysis code.
Definitions are taken verbatim from the task statement.
"""
import json
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = Path(r"C:\Users\ibm\Documents\deepseek-harness\default-workspace\analysis")
DATA = BASE / "data"
NY = ZoneInfo("America/New_York")
START = dt.date(2024, 12, 10)
END = dt.date(2026, 12, 10)
BILLION = 1e9

# claimed values: (inflow, outflow, net) in $bn
CLAIMS = {
    "SPY": (32.18, 23.06, 9.12),
    "GLD": (12.06, 8.16, 3.90),
    "TLT": (3.41, 1.82, 1.59),
    "BTC": (31.71, 28.04, 3.67),
}
WINDOW = {"SPY": 5, "GLD": 10, "TLT": 8, "BTC": 3}


def load(sym):
    """Return list of bar dicts with UTC timestamps."""
    d = json.loads((DATA / f"{sym}.json").read_text(encoding="utf-8"))
    r = d["chart"]["result"][0]
    ts = r["timestamp"]
    q = r["indicators"]["quote"][0]
    bars = []
    for i, t in enumerate(ts):
        u = dt.datetime.fromtimestamp(t, dt.timezone.utc)
        rec = {k: q[k][i] for k in ("open", "high", "low", "close", "volume")}
        rec["utc"] = u
        bars.append(rec)
    return bars


def assign_dates(bars, mode):
    """mode 'utc' or 'ny'. Return dict date -> bar (reports collisions)."""
    out = {}
    dup = []
    for b in bars:
        if mode == "utc":
            d = b["utc"].date()
        else:
            d = b["utc"].astimezone(NY).date()
        if d in out:
            dup.append(d)
        out[d] = b
    return out, dup


def build_grid(bymap):
    """Calendar-day grid; carry previous close (and OHLC), volume 0 when absent."""
    grid = []
    prev_close = None
    missing_head = 0
    d = START
    while d <= END:
        b = bymap.get(d)
        if b is None:
            if prev_close is None:
                missing_head += 1
                grid.append({"date": d, "trading": False, "close": None,
                             "high": None, "low": None, "volume": 0.0})
            else:
                grid.append({"date": d, "trading": False, "close": prev_close,
                             "high": prev_close, "low": prev_close, "volume": 0.0})
        else:
            prev_close = b["close"]
            grid.append({"date": d, "trading": True, "close": b["close"],
                         "high": b["high"], "low": b["low"],
                         "volume": b["volume"]})
        d += dt.timedelta(days=1)
    return grid, missing_head


def clv(hi, lo, c):
    if hi is None or lo is None or c is None:
        return 0.0
    if hi == lo:
        return 0.0
    return ((c - lo) - (hi - c)) / (hi - lo)


def flows(grid, is_btc, n):
    """Trailing n calendar days ending END. Returns totals in dollars + detail."""
    win = grid[-n:]
    rows = []
    inflow = outflow = net = 0.0
    for g in win:
        cl = 0.0 if not g["trading"] else clv(g["high"], g["low"], g["close"])
        if is_btc:
            dv = g["volume"] if g["trading"] else 0.0   # already USD notional
        else:
            dv = (g["close"] or 0.0) * (g["volume"] or 0.0)
        signed = dv * cl
        net += signed
        if cl > 0:
            inflow += signed
        elif cl < 0:
            outflow += -signed
        rows.append((g["date"], g["trading"], g["close"], g["volume"], cl, dv, signed))
    return inflow, outflow, net, rows


def show(sym, label, res):
    inflow, outflow, net, rows = res
    print(f"\n=== {sym} [{label}] window {WINDOW[sym]} calendar days "
          f"{rows[0][0]}..{rows[-1][0]} ===")
    for (d, tr, c, v, cl, dv, sv) in rows:
        print(f"  {d} trading={str(tr):5s} close={c if c is None else round(c,6):>12} "
              f"vol={v if v is None else round(v,2):>16} CLV={cl:+.6f} "
              f"dv={dv/BILLION:9.4f}bn signed={sv/BILLION:+9.4f}bn")
    print(f"  inflow={inflow/BILLION:.4f} outflow={outflow/BILLION:.4f} net={net/BILLION:.4f}")
    return inflow / BILLION, outflow / BILLION, net / BILLION


def pct_closeness(mine, claim):
    return 100.0 * (mine - claim) / claim if claim else float("nan")


def main():
    print(f"grid: {START} .. {END}  ({(END-START).days+1} calendar days)")

    for sym in ["SPY", "GLD", "TLT", "BTC"]:
        bars = load(sym)
        mode = "utc" if sym == "BTC" else "ny"
        bymap, dup = assign_dates(bars, mode)
        grid, missing_head = build_grid(bymap)
        ntr = sum(1 for g in grid if g["trading"])
        print(f"\n#### {sym}: bars={len(bars)} mapped_dates={len(bymap)} "
              f"dup={len(dup)} grid_trading_rows={ntr} missing_head={missing_head}")
        print(f"     first bar UTC {bars[0]['utc']} -> date {next(iter(sorted(bymap)))}")
        print(f"     last  bar UTC {bars[-1]['utc']} -> date {max(bymap)}")
        is_btc = sym == "BTC"
        res = flows(grid, is_btc, WINDOW[sym])
        inc, out, net = show(sym, "as-stated", res)
        ci, co, cn = CLAIMS[sym]
        print(f"  CLAIM inflow={ci} outflow={co} net={cn}")
        for name, mine, claim in (("inflow", inc, ci), ("outflow", out, co), ("net", net, cn)):
            print(f"    {name:7s} mine={mine:8.4f} claim={claim:7.2f} diff={mine-claim:+8.4f} "
                  f"({pct_closeness(mine,claim):+7.2f}%)")

    # ---------------- BTC timezone trap ----------------
    print("\n\n################ BTC TIMEZONE TRAP ################")
    bars = load("BTC")
    for mode in ("utc", "ny"):
        bymap, dup = assign_dates(bars, mode)
        grid, mh = build_grid(bymap)
        print(f"\n--- BTC dates via {mode}; mapped last date={max(bymap)}, "
              f"grid trading rows={sum(1 for g in grid if g['trading'])}, dup={len(dup)}, missing_head={mh}")
        inc, out, net = show("BTC", f"date-mode={mode}", flows(grid, True, 3))
    print("\nNote: 'ny' grid ends 2026-12-09 (last bar shifted back one day); "
          "2026-12-10 is a carry-forward with volume 0.")

    # ---------------- extra diagnostics / alternative interpretations ----------------
    print("\n\n################ ALTERNATIVE INTERPRETATIONS ################")
    for sym in ["SPY", "GLD", "TLT", "BTC"]:
        bars = load(sym)
        mode = "utc" if sym == "BTC" else "ny"
        bymap, _ = assign_dates(bars, mode)
        n = WINDOW[sym]
        # (A) last n *trading* bars instead of calendar days
        tb = [b for d, b in sorted(bymap.items()) if d <= END]
        sub = tb[-n:]
        inc = out = net = 0.0
        for b in sub:
            cl = clv(b["high"], b["low"], b["close"])
            dv = b["volume"] if sym == "BTC" else b["close"] * b["volume"]
            s = dv * cl
            net += s
            inc += s if cl > 0 else 0
            out += -s if cl < 0 else 0
        print(f"(A) {sym} last {n} TRADING bars only: inflow={inc/BILLION:.4f} "
              f"outflow={out/BILLION:.4f} net={net/BILLION:.4f}")
        # (B) calendar window one day earlier (12-05..12-09 etc.)
        grid, _ = build_grid(bymap)
        res = flows(grid, sym == "BTC", n)
        inc2, out2, net2, rows = res
        # shift window back 1 day: rebuild
        win = grid[-(n + 1):-1]
        inc = out = net = 0.0
        for g in win:
            cl = 0.0 if not g["trading"] else clv(g["high"], g["low"], g["close"])
            dv = (g["volume"] if g["trading"] else 0.0) if sym == "BTC" else (g["close"] or 0) * (g["volume"] or 0)
            s = dv * cl
            net += s
            inc += s if cl > 0 else 0
            out += -s if cl < 0 else 0
        print(f"(B) {sym} calendar window shifted 1 day back ({win[0]['date']}..{win[-1]['date']}): "
              f"inflow={inc/BILLION:.4f} outflow={out/BILLION:.4f} net={net/BILLION:.4f}")
        # (C) dv = true coin-notional for BTC (close*volume) to show magnitude absurdity
        if sym == "BTC":
            inc = out = net = 0.0
            win = [g for g in grid[-n:]]
            for g in win:
                cl = 0.0 if not g["trading"] else clv(g["high"], g["low"], g["close"])
                dv = (g["close"] or 0) * (g["volume"] or 0)
                s = dv * cl
                net += s
                inc += s if cl > 0 else 0
                out += -s if cl < 0 else 0
            print(f"(C) BTC if volume were COIN count (close*volume): inflow={inc/BILLION:.4f} "
                  f"outflow={out/BILLION:.4f} net={net/BILLION:.4f}")

    # ---------------- BTC volume magnitude ----------------
    print("\n\n################ BTC VOLUME MAGNITUDE ################")
    bars = load("BTC")
    vols = sorted(b["volume"] for b in bars)
    n = len(vols)
    med = (vols[n // 2] if n % 2 else 0.5 * (vols[n // 2 - 1] + vols[n // 2]))
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    px = meta["BTC_SPOT"]["price"]
    mc = meta["BTC_SPOT"]["market_cap"]
    supply = mc / px
    print(f"BTC bars={n} median_daily_volume={med:.4e}  mean={sum(vols)/n:.4e}")
    print(f"meta price={px} market_cap={mc:.4e} implied_supply={supply:,.0f} BTC")
    print(f"median volume in USD = ${med/BILLION:.2f}bn ; vs meta vol24h ${meta['BTC_SPOT']['vol24h']/BILLION:.2f}bn")
    print(f"if coin count: {med:,.0f} BTC/day = {med/supply:,.2f}x total supply; "
           f"median dv if coins = ${med*px/1e12:.2f} trillion/day")


if __name__ == "__main__":
    main()
