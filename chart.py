"""Render the flow figure as six small multiples plus a latest-window panel.

Six overlaid lines were unreadable, so each asset gets its own panel with the
same y-scale (so heights stay comparable) and a zero line.
"""
import os

import numpy as np
import pandas as pd
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "out")

W, H = 1500, 880
BG = (255, 255, 255)
FG = (32, 32, 36)
GRID = (232, 232, 236)
WARM = 30

COLORS = {
    "USD": (37, 99, 235), "UST": (124, 58, 237), "EQUITY": (16, 150, 100),
    "BTC": (240, 140, 20), "GOLD": (200, 60, 60), "OIL": (90, 90, 100),
}
NAME = {"USD": "美元 USD", "UST": "美债 UST", "EQUITY": "美股 Equity",
        "BTC": "BTC", "GOLD": "黄金 Gold", "OIL": "石油 Oil"}
ORDER = ["USD", "UST", "EQUITY", "BTC", "GOLD", "OIL"]
RELIABLE = {"UST", "EQUITY", "BTC", "GOLD"}


def font(size, bold=False):
    for name in (("msyhbd.ttc" if bold else "msyh.ttc"), "simhei.ttf", "arial.ttf"):
        p = os.path.join(r"C:\Windows\Fonts", name)
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:  # noqa: BLE001
                pass
    return ImageFont.load_default()


def main():
    s = pd.read_csv(os.path.join(OUT, "summary.csv"))
    s["net_b_pct"] = s["net_b_bn"] / s["size_bn"] * 100

    ratio = {}
    for asset in ORDER:
        w = pd.read_csv(os.path.join(OUT, f"windows_{asset}.csv"),
                        index_col=0, parse_dates=True)
        ratio[asset] = (w["net"].rolling(WARM).sum() / w["traded"].rolling(WARM).sum() * 100)
    ratio = pd.DataFrame(ratio)[ORDER]
    ratio = ratio.dropna(how="all")

    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)

    d.text((70, 30), "Flow direction by asset: net flow / traded value (%)",
           font=font(24, True), fill=FG)
    d.text((70, 62), "Trailing 30 windows per asset's own cycle; above 0 = buyers held the close",
           font=font(14), fill=(110, 110, 118))

    cells = []
    gx, gy, pw, ph, gap = 70, 110, 430, 196, 28
    for i, asset in enumerate(ORDER):
        col, row = i % 2, i // 2
        cells.append((asset, gx + col * (pw + gap), gy + row * (ph + gap + 18), pw, ph))

    lo, hi = -45.0, 60.0
    lo = min(lo, float(np.nanmin(ratio.values)))
    hi = max(hi, float(np.nanmax(ratio.values)))

    for asset, cx, cy, pw_, ph_ in cells:
        d.text((cx, cy - 20), NAME[asset], font=font(15, True), fill=FG)
        val = float(ratio[asset].dropna().iloc[-1])
        d.text((cx + pw_ - 4, cy - 20), f"{val:+.1f}%", font=font(14, True),
               fill=COLORS[asset], anchor="ra")
        d.rectangle([cx, cy, cx + pw_, cy + ph_], outline=(214, 214, 219))
        y0 = cy + ph_ * (1 - (0 - lo) / (hi - lo))
        d.line([cx, y0, cx + pw_, y0], fill=(180, 180, 186))
        series = ratio[asset].dropna()
        if len(series) < 2:
            continue
        pts = []
        for i, v in enumerate(series.values):
            xx = cx + pw_ * i / (len(series) - 1)
            yy = cy + ph_ * (1 - (v - lo) / (hi - lo))
            pts.append((xx, yy))
        d.line(pts, fill=COLORS[asset], width=2)
        d.text((cx + 2, cy + ph_ - 16), f"{series.index[0]:%Y-%m}", font=font(11), fill=(140, 140, 146))
        d.text((cx + pw_ - 2, cy + ph_ - 16), f"{series.index[-1]:%Y-%m}",
               font=font(11), fill=(140, 140, 146), anchor="ra")

    # ---- right panel: latest window
    x2, x3, y2, y3 = 1060, 1280, 200, 780
    d.text((x2 - 34, 30), "Latest window", font=font(20, True), fill=FG)
    d.text((x2 - 20, 60), "net flow, % of size", font=font(13), fill=(110, 110, 118))
    d.line([x2 - 20, 88, x2 + 6, 88], fill=(60, 120, 220), width=4)
    d.text((x2 + 14, 80), "CLV", font=font(12), fill=(110, 110, 118))
    d.line([x2 + 60, 88, x2 + 86, 88], fill=(240, 150, 40), width=4)
    d.text((x2 + 94, 80), "return sign", font=font(12), fill=(110, 110, 118))

    rows = s.set_index("asset").loc[ORDER]
    scale = max(4.0, float(np.nanmax(np.abs(rows[["net_pct", "net_b_pct"]].values))))
    mid, half = (x2 + x3) / 2, (x3 - x2) / 2 - 4
    slot = (y3 - y2) / len(rows)
    d.line([mid, y2, mid, y3], fill=(170, 170, 176))
    for i, (asset, r) in enumerate(rows.iterrows()):
        cy = y2 + slot * (i + 0.5)
        mark = "" if asset in RELIABLE else "*"
        d.text((x2 - 44, cy - 8), f"{asset}{mark}", font=font(13), fill=FG, anchor="ra")
        for j, key in enumerate(("net_pct", "net_b_pct")):
            v = float(r[key])
            length = max(-half, min(half, v / scale * half))
            yy = cy - 8 + j * 9
            colour = (60, 120, 220) if j == 0 else (240, 150, 40)
            d.rectangle([min(mid, mid + length), yy, max(mid, mid + length), yy + 7], fill=colour)
        d.text((x3 + 8, cy - 8), f"{int(r['cycle'])}d", font=font(12), fill=(110, 110, 118))
        d.text((x3 + 46, cy - 8), f"{r['net_pct']:+.1f}%", font=font(13), fill=FG)
    d.text((x2 - 20, y3 + 14), "* 规模分母不可靠 (AUM 仅约 1-2 天成交额)",
           font=font(12), fill=(140, 140, 146))

    path = os.path.join(OUT, "flow_overview.png")
    img.save(path)
    print("wrote", path)


if __name__ == "__main__":
    main()
