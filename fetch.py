"""Fetch daily OHLCV for the six macro assets from Yahoo Finance.

Task 0: proves which symbols actually return data, how many rows, and where
the gaps are, before any analysis code is written.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
os.makedirs(DATA, exist_ok=True)

SYMBOLS = {
    "DXY": "DX-Y.NYB",
    "UUP": "UUP",
    "UST10Y": "^TNX",
    "TLT": "TLT",
    "SPX": "^GSPC",
    "SPY": "SPY",
    "BTC": "BTC-USD",
    "GOLD": "GC=F",
    "GLD": "GLD",
    "OIL": "CL=F",
    "USO": "USO",
}

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"


def fetch(symbol: str, rng: str = "2y") -> dict:
    q = urllib.parse.urlencode({"range": rng, "interval": "1d", "events": "div,split"})
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    last = None
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001 - network layer, report and retry
            last = e
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"{symbol}: {last}")


def main() -> int:
    report = []
    for key, sym in SYMBOLS.items():
        try:
            payload = fetch(sym)
        except Exception as e:  # noqa: BLE001
            report.append({"key": key, "symbol": sym, "ok": False, "error": str(e)})
            print(f"FAIL {key:8s} {sym:10s} {e}")
            continue
        path = os.path.join(DATA, f"{key}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f)
        res = payload.get("chart", {}).get("result")
        if not res:
            print(f"EMPTY {key} {sym} {payload.get('chart', {}).get('error')}")
            report.append({"key": key, "symbol": sym, "ok": False, "error": "empty"})
            continue
        r0 = res[0]
        ts = r0.get("timestamp") or []
        ind = r0.get("indicators", {})
        quote = (ind.get("quote") or [{}])[0]
        vols = quote.get("volume") or []
        n_vol = sum(1 for v in vols if v is not None)
        report.append({
            "key": key,
            "symbol": sym,
            "ok": True,
            "rows": len(ts),
            "volume_rows": n_vol,
            "first": time.strftime("%Y-%m-%d", time.gmtime(ts[0])) if ts else None,
            "last": time.strftime("%Y-%m-%d", time.gmtime(ts[-1])) if ts else None,
            "currency": r0.get("meta", {}).get("currency"),
        })
        print(f"OK   {key:8s} {sym:10s} rows={len(ts):4d} vol={n_vol:4d} "
              f"{report[-1]['first']}..{report[-1]['last']}")
        time.sleep(1.2)
    with open(os.path.join(DATA, "_fetch_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
