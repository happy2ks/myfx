"""Task 0b: inspect the downloaded data and look for a real per-asset period.

Prints unit checks (BTC volume currency), null counts, and the autocorrelation
profile of each asset's signed dollar flow, so the cycle choice is evidence-
based rather than invented.
"""
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")

ASSETS = {
    "USD": ("UUP", "DXY"),
    "UST": ("TLT", "UST10Y"),
    "EQUITY": ("SPY", "SPX"),
    "BTC": ("BTC", None),
    "GOLD": ("GLD", "GOLD"),
    "OIL": ("USO", "OIL"),
}


def load(key):
    with open(os.path.join(DATA, f"{key}.json"), encoding="utf-8") as f:
        payload = json.load(f)
    r = payload["chart"]["result"][0]
    ts = pd.to_datetime(r["timestamp"], unit="s", utc=True).tz_convert("America/New_York").normalize()
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({
        "open": q["open"], "high": q["high"], "low": q["low"],
        "close": q["close"], "volume": q["volume"],
    }, index=ts)
    df = df[~df.index.duplicated(keep="last")].dropna(subset=["close"])
    return df


def acf(x, max_lag=30):
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    denom = float((x * x).sum())
    if denom == 0:
        return np.zeros(max_lag + 1)
    return np.array([float((x[:-k] * x[k:]).sum()) / denom if k else 1.0
                     for k in range(max_lag + 1)])


def periodogram(x):
    x = np.asarray(x, dtype=float)
    x = x - x.mean()
    p = np.abs(np.fft.rfft(x)) ** 2
    freqs = np.fft.rfftfreq(len(x), d=1.0)
    out = []
    for i in range(1, len(p)):
        if freqs[i] > 0:
            out.append((1.0 / freqs[i], p[i]))
    return out


def main():
    print(f"{'asset':7s} {'vehicle':7s} {'rows':>5s} {'vol_med':>12s} {'px':>10s} "
          f"{'dv_med_$B':>10s}  acf_peaks(2-21)   spec_peak")
    for name, (veh, px_key) in ASSETS.items():
        df = load(veh)
        n_null = int(df[["high", "low", "volume"]].isna().any(axis=1).sum())
        df = df.dropna(subset=["high", "low", "volume"])
        hl = (df["high"] - df["low"]).replace(0, np.nan)
        clv = ((df["close"] - df["low"]) - (df["high"] - df["close"])) / hl
        clv = clv.fillna(0.0)
        vol = df["volume"].astype(float)
        dv = df["close"].astype(float) * vol
        net = (clv * dv).fillna(0.0)
        a = acf(net.values)
        peaks = sorted(range(2, 22), key=lambda k: -a[k])[:3]
        spec = [p for p, _ in sorted(periodogram(net.values), key=lambda t: -t[1]) if 3 <= p <= 21][:2]
        print(f"{name:7s} {veh:7s} {len(df):5d} {vol.median():12,.0f} {df['close'].median():10,.2f} "
              f"{dv.median()/1e9:10,.2f}  "
              f"{[(k, round(float(a[k]),3)) for k in peaks]}  "
              f"{[round(s,1) for s in spec]}")
        if n_null:
            print(f"        dropped {n_null} rows with null OHLC/volume")

    btc = load("BTC")
    print("\nBTC volume sanity: median shares=", f"{btc['volume'].median():,.0f}",
          " median close=", f"{btc['close'].median():,.0f}",
          " median close*vol=$B", f"{(btc['volume']*btc['close']).median()/1e9:,.1f}",
          " => volume already in USD" if btc["volume"].median() > 1e6 else " => volume in BTC units")


if __name__ == "__main__":
    main()
