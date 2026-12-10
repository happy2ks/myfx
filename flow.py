"""Six-asset flow / velocity analysis on six per-asset windows.

Data pitfalls handled here, each of which silently corrupts the result:
  * BTC volume from Yahoo is already USD notional -> never multiply by price.
  * Cash indices (DXY, SPX, UST10Y) carry no volume -> flow is measured on the
    tradable wrapper (UUP, SPY, TLT) and the index is context only.
  * BTC bars are stamped 00:00 UTC; US bars 00:00/09:30 ET. Normalising both to
    ET would shift BTC by one day and manufacture a fake lead/lag, so BTC is
    dated in UTC.
  * ETF AUM is a poor denominator when it is only a few days of turnover
    (UUP ~0.5bn, USO ~1.9bn); every turnover figure for those two is flagged.
"""
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
OUT = os.path.join(BASE, "out")
os.makedirs(OUT, exist_ok=True)

CFG = {
    "USD":    dict(label="美元",   vehicle="UUP", cycle=7,  aum_ok=False,
                   why="CFTC周五持仓 + Fed H.4.1周四; 7天覆盖一个完整披露-反应周期"),
    "UST":    dict(label="美债",   vehicle="TLT", cycle=8,  aum_ok=True,
                   why="国债拍卖-结算-再投资循环; 8天覆盖一次完整拍卖周"),
    "EQUITY": dict(label="美股",   vehicle="SPY", cycle=5,  aum_ok=True,
                   why="5个交易日 = 一个交易周; 周度资金流报告与周五期权到期"),
    "BTC":    dict(label="BTC",    vehicle="BTC", cycle=3,  aum_ok=True,
                   why="24/7无休市无结算; 3天覆盖周末-工作日流动性切换"),
    "GOLD":   dict(label="黄金",   vehicle="GLD", cycle=10, aum_ok=True,
                   why="CFTC COT周报 + 伦敦两次定盘; 10天 = 两个COT周期, 过滤单周噪声"),
    "OIL":    dict(label="石油",   vehicle="USO", cycle=7,  aum_ok=False,
                   why="EIA周三库存 -> 周三到周三; 7天与披露节奏同频"),
}


def load(key):
    with open(os.path.join(DATA, f"{key}.json"), encoding="utf-8") as f:
        payload = json.load(f)
    r = payload["chart"]["result"][0]
    ts = pd.to_datetime(r["timestamp"], unit="s", utc=True)
    if key == "BTC":
        ts = ts.normalize()                       # crypto day = UTC day
    else:
        ts = ts.tz_convert("America/New_York").normalize()
    ts = ts.tz_localize(None)                     # keep the calendar date only
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({"high": q["high"], "low": q["low"],
                       "close": q["close"], "volume": q["volume"]}, index=ts)
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.dropna(subset=["close"])


def build(asset, m, grid):
    cfg = CFG[asset]
    raw = load(cfg["vehicle"])
    trading = raw["volume"].notna() & (raw["volume"].fillna(0) > 0)
    df = raw.reindex(grid)
    df["close"] = df["close"].ffill().bfill()
    df["volume"] = df["volume"].fillna(0.0)
    df["high"] = df["high"].fillna(df["close"])
    df["low"] = df["low"].fillna(df["close"])
    live = trading.reindex(grid).fillna(False)

    span = (df["high"] - df["low"]).replace(0, np.nan)
    clv = (((df["close"] - df["low"]) - (df["high"] - df["close"])) / span).fillna(0.0)
    clv = clv.where(live, 0.0)

    if asset == "BTC":
        dv = df["volume"].astype(float)           # USD notional already
        supply_now = m["BTC_SPOT"]["market_cap"] / m["BTC_SPOT"]["price"]
        supply = supply_now - 450.0 * (grid[-1] - grid).days.values
        size = df["close"].astype(float).values * supply
    else:
        dv = df["volume"].astype(float) * df["close"].astype(float)
        aum_now = float(m[cfg["vehicle"]]["totalAssets"])
        size = aum_now * (df["close"].astype(float) / float(df["close"].iloc[-1]))

    # CLV-weighted split so that net == inflow - outflow exactly; a plain
    # volume split by sign of CLV would not reconcile with the net series.
    mfv = clv * dv
    # Second, independent proxy: sign of the daily return instead of CLV.
    # Agreement between the two is the only robustness check available without
    # a paid flow feed, so both are carried through.
    ret = df["close"].astype(float).pct_change().fillna(0.0)
    mfv2 = dv.where(ret > 0, 0.0) - dv.where(ret < 0, 0.0)
    return pd.DataFrame({
        "close": df["close"], "clv": clv, "dv": dv, "size": size, "live": live,
        "inflow": mfv.where(mfv > 0, 0.0),
        "outflow": (-mfv).where(mfv < 0, 0.0),
        "net": mfv,
        "net_b": mfv2,
        "inflow_b": dv.where(ret > 0, 0.0),
        "outflow_b": dv.where(ret < 0, 0.0),
    }, index=grid)


def windows(df, L):
    def r(s):
        return s.rolling(L, min_periods=L).sum()

    w = pd.DataFrame({"inflow": r(df["inflow"]), "outflow": r(df["outflow"]),
                      "net": r(df["net"]), "size": df["size"], "traded": r(df["dv"]),
                      "net_b": r(df["net_b"]),
                      "inflow_b": r(df["inflow_b"]), "outflow_b": r(df["outflow_b"])})
    w["gross"] = w["inflow"] + w["outflow"]
    w["turnover"] = w["gross"] / w["size"]          # CLV-weighted "effective" turnover
    w["turnover_traded"] = w["traded"] / w["size"]  # full traded value / size
    w["velocity"] = w["turnover_traded"] / L        # per-day recycling speed
    w["direction"] = w["net"] / w["traded"].replace(0, np.nan)
    live_dv = df["dv"].where(df["live"])
    norm = live_dv.rolling(252, min_periods=120).median().ffill()
    w["activity"] = w["traded"] / (L * norm)
    return w


def main():
    m = json.load(open(os.path.join(DATA, "meta.json"), encoding="utf-8"))
    closes = {k: load(v["vehicle"]) for k, v in CFG.items()}
    grid = pd.date_range(min(c.index.min() for c in closes.values()),
                         max(c.index.max() for c in closes.values()),
                         freq="D")

    rows, allw, daily = [], {}, {}
    for asset, cfg in CFG.items():
        df = build(asset, m, grid)
        w_all = windows(df, cfg["cycle"])
        w_all.to_csv(os.path.join(OUT, f"windows_{asset}.csv"))
        w = w_all.dropna(subset=["net", "size", "activity"])
        L = cfg["cycle"]
        last = w.iloc[-1]

        def med(s):
            return float(np.median(s))

        rows.append({
            "asset": asset, "vehicle": cfg["vehicle"], "cycle": L, "n_windows": len(w),
            "inflow_bn": last["inflow"] / 1e9, "outflow_bn": last["outflow"] / 1e9,
            "net_bn": last["net"] / 1e9,
            "net_pct": last["net"] / last["size"] * 100,
            "direction": last["direction"],
            "turnover_pct": last["turnover_traded"] * 100,
            "velocity_pct_day": last["velocity"] * 100,
            "annual_x": last["velocity"] * 365,
            "activity": last["activity"],
            "aum_ok": cfg["aum_ok"],
            "size_bn": last["size"] / 1e9,
            "med_net_bn": med(w["net"]) / 1e9,
            "pos_share": float((w["net"] > 0).mean() * 100),
            "med_activity": med(w["activity"]),
            "z_last": float((last["net"] - w["net"].mean()) / w["net"].std()),
            "net_b_bn": last["net_b"] / 1e9,
            "inflow_b_bn": last["inflow_b"] / 1e9,
            "outflow_b_bn": last["outflow_b"] / 1e9,
            "agree": float(np.corrcoef(df["net"], df["net_b"])[0, 1]),
        })
        w.to_csv(os.path.join(OUT, f"windows_{asset}_clean.csv"))
        allw[asset] = w
        daily[asset] = (df["net"] / df["size"] * 1e4).rename(asset)

    s = pd.DataFrame(rows)
    s.to_csv(os.path.join(OUT, "summary.csv"), index=False, encoding="utf-8")

    d = pd.DataFrame(daily)
    corr = d.corr().round(3)
    corr.to_csv(os.path.join(OUT, "corr_daily_netflow.csv"))

    lead = {}
    base = d["EQUITY"]
    for a in CFG:
        if a == "EQUITY":
            continue
        lead[a] = {k: round(float(base.corr(d[a].shift(k))), 3) for k in range(-5, 6)}
    pd.DataFrame(lead).T.to_csv(os.path.join(OUT, "leadlag_equity.csv"))
    d.fillna(0).cumsum().to_csv(os.path.join(OUT, "cum_netflow_bp.csv"))

    with pd.option_context("display.width", 250, "display.max_columns", 40):
        print(s.round(2).to_string(index=False))
        print("\ncorr:")
        print(corr.to_string())
        print("\nlead/lag (k>0 = asset lags equity):")
        print(pd.DataFrame(lead).T.round(3).to_string())


if __name__ == "__main__":
    main()
