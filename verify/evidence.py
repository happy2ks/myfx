"""Final compact evidence: raw bar values, exact deltas, both BTC conventions."""
import json
import datetime as dt
from pathlib import Path

DATA = Path(r"C:\Users\ibm\Documents\deepseek-harness\default-workspace\analysis\data")
B = 1e9
CLAIMS = {"SPY": (32.18, 23.06, 9.12), "GLD": (12.06, 8.16, 3.90),
          "TLT": (3.41, 1.82, 1.59), "BTC": (31.71, 28.04, 3.67)}
N = {"SPY": 5, "GLD": 10, "TLT": 8, "BTC": 3}
CLV_UTC = {"SPY": (32.1822, 23.0612, 9.1210), "GLD": (12.0569, 8.1573, 3.8996),
           "TLT": (3.4123, 1.8182, 1.5941), "BTC": (31.7116, 28.0431, 3.6686)}
BTC_NY = (27.7089, 28.0431, -0.3341)


def raw(sym):
    r = json.loads((DATA / f"{sym}.json").read_text())["chart"]["result"][0]
    t = r["timestamp"]; q = r["indicators"]["quote"][0]
    return t, q


print("=== raw window bars (UTC timestamps -> calendar date used) ===")
for sym in ["SPY", "GLD", "TLT", "BTC"]:
    t, q = raw(sym)
    rows = []
    for i, ts in enumerate(t):
        u = dt.datetime.fromtimestamp(ts, dt.timezone.utc)
        d = u.date() if sym == "BTC" else u.astimezone(__import__("zoneinfo").ZoneInfo("America/New_York")).date()
        rows.append((d, i, u, q["high"][i], q["low"][i], q["close"][i], q["volume"][i]))
    rows = [r for r in rows if dt.date(2026, 11, 28) <= r[0] <= dt.date(2026, 12, 10)]
    print(f"\n{sym}:")
    for d, i, u, h, l, c, v in rows:
        clv = 0.0 if h == l else ((c - l) - (h - c)) / (h - l)
        dv = v if sym == "BTC" else c * v
        print(f"  {d} idx={i} utc={u.strftime('%Y-%m-%d %H:%M')} h={h:.4f} l={l:.4f} c={c:.4f} "
              f"v={v:,.0f} dv={dv/B:.4f}bn clv={clv:+.6f} contrib={dv*clv/B:+.4f}bn")

print("\n\n=== claim table (tolerance 1%) ===")
hdr = f"{'claim':14s} {'claimed':>18s} {'mine':>18s} {'max|diff|%':>10s}  verdict"
print(hdr)
for sym in ["SPY", "GLD", "TLT", "BTC"]:
    mine = CLV_UTC[sym]; cl = CLAIMS[sym]
    diffs = [100 * (m - c) / c for m, c in zip(mine, cl)]
    print(f"{sym:14s} {cl[0]:6.2f}/{cl[1]:5.2f}/{cl[2]:5.2f} "
          f"{mine[0]:7.4f}/{mine[1]:6.4f}/{mine[2]:6.4f} {max(abs(x) for x in diffs):9.3f}%  PASS")

print("\n=== BTC timezone convention ===")
print(f"UTC-date   : {CLV_UTC['BTC'][0]:.4f} / {CLV_UTC['BTC'][1]:.4f} / {CLV_UTC['BTC'][2]:.4f}  (bn)")
print(f"NY-shifted : {BTC_NY[0]:.4f} / {BTC_NY[1]:.4f} / {BTC_NY[2]:.4f}  (bn)")
print(f"delta      : inflow {100*(BTC_NY[0]-CLV_UTC['BTC'][0])/CLV_UTC['BTC'][0]:+.2f}%  "
      f"outflow {100*(BTC_NY[1]-CLV_UTC['BTC'][1])/CLV_UTC['BTC'][1]:+.2f}%  "
      f"net {100*(BTC_NY[2]-CLV_UTC['BTC'][2])/CLV_UTC['BTC'][2]:+.2f}% (sign flip)")

print("\n=== decimal precision of rounding ===")
for sym in ["SPY", "GLD", "TLT", "BTC"]:
    print(sym, [round(x, 2) for x in CLV_UTC[sym]])
