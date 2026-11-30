"""Months-long PEPE backtest. PAPER ONLY.

Uses the trading rules in backtest_pepe.py unchanged; only the price data differs.
Keep both files in the same folder.
"""
import csv
import io
import json
import shutil
import tempfile
import urllib.request
import zipfile
from collections import defaultdict
from datetime import datetime, timezone

import backtest_pepe as bot

QUARTERS = ["2026Q1", "2026Q2", "2026Q3"]
URL = "https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_{}.zip"


def read_rows(zf, interval):
    wanted = f"{bot.PAIR}_{interval}.csv"
    name = next((n for n in zf.namelist() if n.split("/")[-1] == wanted), None)
    if name is None:
        raise RuntimeError(f"{wanted} not found in the zip")
    with zf.open(name) as f:
        # columns: time, open, high, low, close, volume, trades (no header)
        for x in csv.reader(io.TextIOWrapper(f, "utf-8")):
            yield dict(t=int(x[0]), o=float(x[1]), h=float(x[2]), l=float(x[3]),
                       c=float(x[4]), v=float(x[5]))


def fill_gaps(rows, interval):
    """Kraken leaves out candles with no trades; add them as flat, zero volume."""
    out, step, added = [], interval * 60, 0
    for t in sorted(rows):
        while out and out[-1]["t"] + step < t:
            p = out[-1]["c"]
            out.append(dict(t=out[-1]["t"] + step, o=p, h=p, l=p, c=p, v=0.0))
            added += 1
        out.append(rows[t])
    print(f"{interval}m candles: {len(out)} ({added} empty ones filled)")
    return out


def load():
    data = {bot.INTERVAL: {}, bot.HTF: {}}
    for quarter in QUARTERS:
        print(f"Downloading {quarter}...", flush=True)
        req = urllib.request.Request(URL.format(quarter),
                                     headers={"User-Agent": "Mozilla/5.0"})
        with tempfile.TemporaryFile() as tmp:
            with urllib.request.urlopen(req, timeout=120) as r:
                shutil.copyfileobj(r, tmp)
            with zipfile.ZipFile(tmp) as zf:
                for interval, rows in data.items():
                    rows.update((b["t"], b) for b in read_rows(zf, interval))
    return fill_gaps(data[bot.INTERVAL], bot.INTERVAL), fill_gaps(data[bot.HTF], bot.HTF)


def date(ts, fmt="%Y-%m-%d"):
    return datetime.fromtimestamp(ts, timezone.utc).strftime(fmt)


def summary(trades):
    equity = peak = bot.CAPITAL
    drop = 0.0
    months = defaultdict(list)
    for t in trades:
        equity += t["pnl"]
        peak = max(peak, equity)
        drop = max(drop, peak - equity)
        months[date(t["time"], "%Y-%m")].append(t["pnl"])
    print(f"Biggest drop from a high: ${drop:.2f}")
    for month, pnl in sorted(months.items()):
        wins = sum(p > 0 for p in pnl)
        print(f"  {month}: {len(pnl)} trades, {wins} wins, ${sum(pnl):+.2f}")


def main():
    bars, htf = load()
    days = max(len(bars) - bot.WARMUP, 1) * bot.INTERVAL / 1440
    print(f"{bot.PAIR} {date(bars[0]['t'])} to {date(bars[-1]['t'])} | "
          f"days tested: {days:.0f}")
    results = {}
    for label, more in (("MORE TRADES (your setting)", True),
                        ("Original filters, for comparison", False)):
        result = bot.simulate(bars, htf, more)
        bot.report(label, result)
        trades = result[1]
        print(f"Trades per week: {len(trades) * 7 / days:.1f}")
        summary(trades)
        results[label] = trades
    with open("gwvsa_pepe_results.json", "w") as f:
        json.dump(results, f, indent=2)


if __name__ == "__main__":
    main()
