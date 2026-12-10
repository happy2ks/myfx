"""Task 0c: pick one analysis cycle per asset from the data itself.

Method: Lo-MacKinlay variance-ratio test on daily log returns. VR(q) = 1 means
the q-day move is a random walk; VR<1 means mean reversion at that scale, VR>1
trending. The q with the largest |VR-1| is the scale where that asset's price
behaviour is least random, i.e. the horizon worth analysing.

Also reported: effective sample, and VR on the calendar grid so all six assets
are measured in the same unit (calendar days, non-trading days = flat).
"""
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")

ASSETS = {
    "USD": "DXY",
    "UST": "UST10Y",
    "EQUITY": "SPX",
    "BTC": "BTC",
    "GOLD": "GOLD",
    "OIL": "OIL",
}
CANDIDATES = [3, 4, 5, 6, 7, 8, 10, 12, 14, 21]


def load_close(key):
    with open(os.path.join(DATA, f"{key}.json"), encoding="utf-8") as f:
        payload = json.load(f)
    r = payload["chart"]["result"][0]
    ts = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York").normalize()
    close = pd.Series(r["indicators"]["quote"][0]["close"], index=ts).dropna()
    close = close[~close.index.duplicated(keep="last")].sort_index()
    return close


def to_calendar(close: pd.Series) -> pd.Series:
    grid = pd.date_range(close.index.min(), close.index.max(), freq="D", tz=close.index.tz)
    return close.reindex(grid).ffill()


def variance_ratio(r: np.ndarray, q: int) -> float:
    n = len(r)
    if n < q * 3:
        return float("nan")
    mu = r.mean()
    var1 = ((r - mu) ** 2).sum() / (n - 1)
    # overlapping q-period returns
    agg = np.array([r[i:i + q].sum() for i in range(n - q + 1)])
    varq = ((agg - q * mu) ** 2).sum() / (n - q + 1)
    denom = q * var1
    return float(varq / denom) if denom > 0 else float("nan")


def main():
    rows = []
    for name, key in ASSETS.items():
        close = to_calendar(load_close(key))
        r = np.diff(np.log(close.values))
        scores = {q: variance_ratio(r, q) for q in CANDIDATES}
        best = max((q for q in CANDIDATES if not np.isnan(scores[q])),
                   key=lambda q: abs(scores[q] - 1.0))
        top = sorted((q for q in CANDIDATES if not np.isnan(scores[q])),
                     key=lambda q: -abs(scores[q] - 1.0))[:3]
        rows.append((name, len(r), best, {q: round(scores[q], 3) for q in top}))
        print(f"{name:7s} n={len(r):4d} best_q={best:2d}  top3={[(q, round(scores[q],3)) for q in top]}")

    print("\nfull VR profile")
    print(f"{'asset':7s} " + " ".join(f"{q:>6d}" for q in CANDIDATES))
    for name, key in ASSETS.items():
        close = to_calendar(load_close(key))
        r = np.diff(np.log(close.values))
        print(f"{name:7s} " + " ".join(f"{variance_ratio(r, q):6.2f}" for q in CANDIDATES))


if __name__ == "__main__":
    main()
