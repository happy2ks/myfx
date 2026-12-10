"""Second, deliberately independent implementation (pandas resample) + adversarial probes.

Nothing here imports verify.py; it re-derives everything from raw JSON.
"""
import json
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

DATA = Path(r"C:\Users\ibm\Documents\deepseek-harness\default-workspace\analysis\data")
NY = ZoneInfo("America/New_York")
BILL = 1e9


def frame(sym):
    r = json.loads((DATA / f"{sym}.json").read_text(encoding="utf-8"))["chart"]["result"][0]
    ts = r["timestamp"]
    q = r["indicators"]["quote"][0]
    idx = pd.to_datetime(ts, unit="s", utc=True)
    df = pd.DataFrame({k: q[k] for k in ("open", "high", "low", "close", "volume")}, index=idx)
    return df


def day_key(df, mode):
    if mode == "utc":
        return df.index.tz_convert("UTC").normalize().tz_localize(None)
    return df.index.tz_convert("America/New_York").normalize().tz_localize(None)


def floored(df, mode, is_btc, end, n):
    # one row per *physical* bar, labelled per mode
    d = df.copy()
    d["date"] = day_key(df, mode)
    d = d.sort_values("date")
    assert d["date"].is_unique, "duplicate calendar dates"
    # rebuild a dense calendar grid by reindexing to every calendar day and ffill close
    full = pd.date_range(dt.date(2024, 12, 10), dt.date(2026, 12, 10), freq="D")
    d = d.set_index("date").reindex(full)
    d["trading"] = d["volume"].notna()
    d["close"] = d["close"].ffill()
    for c in ("high", "low"):
        d[c] = d[c].ffill()
    d["volume"] = d["volume"].fillna(0.0)
    d = d.loc[:pd.Timestamp(end)]
    d = d.iloc[-n:]
    hi, lo, cl, vol = d["high"].values, d["low"].values, d["close"].values, d["volume"].values
    tr = d["trading"].values
    clv = np.where(tr & (hi != lo), ((cl - lo) - (hi - cl)) / (hi - lo), 0.0)
    dv = np.where(tr, vol if is_btc else cl * vol, 0.0)
    s = dv * clv
    return d.index, clv, dv, s, s[s > 0].sum(), -s[s < 0].sum(), s.sum()


def report(sym, mode, end, n, is_btc):
    dates, clv, dv, s, inc, out, net = floored(frame(sym), mode, is_btc, end, n)
    return inc / BILL, out / BILL, net / BILL, list(dates)


print("=== pandas cross-check, exact stated setup ===")
for sym, n, mode, is_btc in [("SPY", 5, "ny", False), ("GLD", 10, "ny", False),
                             ("TLT", 8, "ny", False), ("BTC", 3, "utc", True)]:
    i, o, nt, ds = report(sym, mode, "2026-12-10", n, is_btc)
    print(f"{sym}: {i:.4f} / {o:.4f} / {nt:.4f}   days={ds[0].date()}..{ds[-1].date()}")

print("\n=== equity date assignment: UTC-date vs NY-date (should be identical) ===")
for sym, n in [("SPY", 5), ("GLD", 10), ("TLT", 8)]:
    a = report(sym, "utc", "2026-12-10", n, False)[:3]
    b = report(sym, "ny", "2026-12-10", n, False)[:3]
    print(f"{sym}: utc={tuple(round(x,4) for x in a)}  ny={tuple(round(x,4) for x in b)}  identical={np.allclose(a,b)}")

print("\n=== BTC: UTC-date vs NY-date at several end dates (is the 'trap' end-of-sample only?) ===")
for end in ["2025-03-14", "2025-09-15", "2026-03-13", "2026-06-12", "2026-09-15", "2026-12-10"]:
    u = report("BTC", "utc", end, 3, True)[:3]
    y = report("BTC", "ny", end, 3, True)[:3]
    print(f"end={end}: utc={tuple(round(x,3) for x in u)}  ny={tuple(round(x,3) for x in y)}")

print("\n=== BTC: NY-shifted then take last 3 rows (no fixed end anchor) ===")
# build shifted series, last 3 *bars* (dates 12-07..12-09) -- physically same bars as UTC window
i, o, nt, ds = report("BTC", "ny", "2026-12-09", 3, True)
print(f"end=2026-12-09 ny: {i:.4f} / {o:.4f} / {nt:.4f}  days={ds[0].date()}..{ds[-1].date()}")

print("\n=== equity: weekday grid days with no bar (should be only market holidays) ===")
for sym in ["SPY", "GLD", "TLT"]:
    df = frame(sym)
    have = set(day_key(df, "ny").date)
    grid = pd.date_range(dt.date(2024, 12, 10), dt.date(2026, 12, 10), freq="D")
    missing = [d.date() for d in grid if d.date() not in have]
    weekdays = [d for d in missing if d.weekday() < 5]
    weekends = [d for d in missing if d.weekday() >= 5]
    print(f"{sym}: missing={len(missing)} weekend={len(weekends)} weekday(holiday)={len(weekdays)}")
    print("   weekday gaps:", ", ".join(str(d) for d in weekdays))

print("\n=== BTC: bar spacing / gaps ===")
df = frame("BTC")
d = day_key(df, "utc")
deltas = pd.Series(d).diff().dropna()
print("BTC date deltas:", deltas.value_counts().to_dict(), "bars:", len(d))

print("\n=== BTC USD-notional test ===")
v = df["volume"]
print(f"median volume={v.median():,.0f}  p05={v.quantile(.05):,.0f}  p95={v.quantile(.95):,.0f}")
print(f"median close={df['close'].median():,.0f}")
print(f"if USD notional: median ${v.median()/BILL:.2f}bn/day")
supply = 957931447266.0143 / 47506
print(f"if BTC count: {v.median()/1e9:.1f}bn BTC/day = {v.median()/supply:,.0f}x implied supply ({supply:,.0f} BTC)")
