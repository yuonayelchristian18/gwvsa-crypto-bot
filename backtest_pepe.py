"""Long PEPE backtest. PAPER ONLY. Put next to backtest_pepe.py (strategy unchanged)."""
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

import backtest_pepe as bot

DAYS = 120
STEP = bot.INTERVAL * 60
CACHE = f"candles_{bot.PAIR}_{DAYS}d.json"


def get_trades(since):
    url = f"https://api.kraken.com/0/public/Trades?pair={bot.PAIR}&since={since}&count=1000"
    for attempt in range(8):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "gwvsa-paper"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.load(r)
            if not data.get("error"):
                res = data["result"]
                key = next(k for k in res if k != "last")
                return res[key], res["last"]
            print("Kraken:", data["error"])
        except Exception as e:
            print("Retrying:", e)
        time.sleep(5 * (attempt + 1))
    raise RuntimeError("Download failed, run it again")


def download():
    if os.path.exists(CACHE):
        with open(CACHE) as f:
            return json.load(f)
    end = int(time.time()) // STEP * STEP       # skip the unfinished candle
    start = end - DAYS * 86400
    since, candles, pages = str(start * 10**9), {}, 0
    while True:
        trades, last = get_trades(since)
        for x in trades:
            price, vol, ts = float(x[0]), float(x[1]), float(x[2])
            if not start <= ts < end:
                continue
            t = int(ts) // STEP * STEP
            b = candles.get(t)
            if b is None:
                candles[t] = dict(t=t, o=price, h=price, l=price, c=price, v=vol)
            else:
                b["h"], b["l"] = max(b["h"], price), min(b["l"], price)
                b["c"] = price
                b["v"] += vol
        pages += 1
        if not trades or last == since or float(trades[-1][2]) >= end:
            break
        since = last
        if pages % 50 == 0:
            done = (float(trades[-1][2]) - start) / (end - start)
            print(f"Downloading... {done:.0%}", flush=True)
        time.sleep(1.1)
    if not candles:
        raise RuntimeError("No trades returned")

    bars, prev = [], None
    for t in range(min(candles), end, STEP):    # fill quiet candles
        b = candles.get(t) or dict(t=t, o=prev, h=prev, l=prev, c=prev, v=0.0)
        bars.append(b)
        prev = b["c"]
    with open(CACHE, "w") as f:
        json.dump(bars, f)
    return bars


def higher_timeframe(bars):
    size, out = bot.HTF * 60, {}
    for b in bars:
        t = b["t"] // size * size
        if t not in out:
            out[t] = dict(b, t=t)
        else:
            x = out[t]
            x["h"], x["l"] = max(x["h"], b["h"]), min(x["l"], b["l"])
            x["c"] = b["c"]
            x["v"] += b["v"]
    end = bars[-1]["t"] + STEP
    return [x for t, x in sorted(out.items()) if t + size <= end]


def monthly(trades):
    months = {}
    for t in trades:
        key = datetime.fromtimestamp(t["time"], timezone.utc).strftime("%Y-%m")
        months.setdefault(key, []).append(t["pnl"])
    print("By month:")
    for key, p in sorted(months.items()):
        print(f"  {key}: {len(p)} trades, {sum(x > 0 for x in p)} wins, ${sum(p):+.2f}")


if __name__ == "__main__":
    bars = download()
    htf = higher_timeframe(bars)
    days = max(len(bars) - bot.WARMUP, 1) * bot.INTERVAL / 1440
    print(f"LONG TEST | {bot.PAIR} {bot.INTERVAL}m | PAPER ONLY | days tested: {days:.1f}")
    for label, more in (("MORE TRADES", True), ("Original filters", False)):
        result = bot.simulate(bars, htf, more)
        bot.report(label, result)
        print(f"Trades per week: {len(result[1]) * 7 / days:.1f}")
        monthly(result[1])
