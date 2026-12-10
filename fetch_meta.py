"""Fetch size denominators: ETF shares outstanding + BTC market-cap series.

Why: a turnover "velocity" needs dollars traded divided by dollars held. OHLCV
alone gives the numerator only. Shares outstanding comes from Yahoo
quoteSummary (needs a crumb), BTC market cap from CoinGecko.
"""
import json
import os
import time
import urllib.parse
import urllib.request
import http.cookiejar

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, "data")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36"

ETFS = ["UUP", "TLT", "SPY", "GLD", "USO"]


def opener():
    cj = http.cookiejar.CookieJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def get(url, op):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with op.open(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def num(d, key):
    v = d.get(key)
    if isinstance(v, dict):
        return v.get("raw")
    return v


def warm_opener():
    """Yahoo only issues a crumb to a session that already holds its cookies."""
    op = opener()
    for warm in ("https://fc.yahoo.com", "https://finance.yahoo.com/quote/SPY"):
        try:
            get(warm, op)
        except Exception:  # noqa: BLE001 - a 404 still plants the cookie
            pass
    return op


def main():
    op = warm_opener()
    crumb = get("https://query1.finance.yahoo.com/v1/test/getcrumb", op).strip()
    print("crumb:", repr(crumb[:20]))
    out = {}
    for sym in ETFS:
        q = urllib.parse.urlencode({
            "modules": "defaultKeyStatistics,summaryDetail,price",
            "crumb": crumb,
        })
        url = f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{sym}?{q}"
        try:
            payload = json.loads(get(url, op))
            res = payload["quoteSummary"]["result"][0]
            dks = res.get("defaultKeyStatistics", {})
            out[sym] = {
                "sharesOutstanding": num(dks, "sharesOutstanding"),
                "totalAssets": num(dks, "totalAssets"),
                "navPrice": num(res.get("summaryDetail", {}), "navPrice"),
                "price": num(res.get("price", {}), "regularMarketPrice"),
            }
            print(sym, out[sym])
        except Exception as e:  # noqa: BLE001
            print("ERR", sym, type(e).__name__, e)
            out[sym] = {"error": str(e)}
        time.sleep(1.0)

    # BTC market cap, 365 daily points (2 years in two calls: max daily = 365)
    try:
        caps = {}
        for days in (365, 730):
            url = ("https://api.coingecko.com/api/v3/coins/bitcoin/market_chart"
                   f"?vs_currency=usd&days={days}&interval=daily")
            payload = json.loads(get(url, op))
            for ts, mc in payload.get("market_caps", []):
                caps[ts] = mc
            time.sleep(2.0)
        out["BTC_MARKETCAP"] = {"points": len(caps), "series": sorted(caps.items())}
        print("BTC mcap points:", len(caps))
    except Exception as e:  # noqa: BLE001
        print("ERR btc mcap", type(e).__name__, e)

    with open(os.path.join(DATA, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(out, f)
    print("written meta.json")


if __name__ == "__main__":
    main()
