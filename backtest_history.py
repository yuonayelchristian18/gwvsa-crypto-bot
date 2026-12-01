"""Compare exit settings on the same 9 months of PEPE data. PAPER ONLY.

backtest_pepe.py is NOT changed. This file makes a patched copy in memory that
can switch the trend-flip exit off and records the fees paid on each trade.
Put it in the same folder as backtest_pepe.py and backtest_history.py.
"""
import types
from pathlib import Path

import backtest_history as hist

SRC = Path(__file__).with_name("backtest_pepe.py").read_text()
EDITS = [
    ("elif trend == -d:", "elif FLIP_EXIT and trend == -d:"),
    ('exit=price, pnl=round(pnl, 2)',
     'exit=price, fee=FEE * q * (price + pos["entry"]), pnl=round(pnl, 2)'),
]
for old, new in EDITS:
    if SRC.count(old) != 1:
        raise RuntimeError(f"backtest_pepe.py changed, cannot patch: {old}")
    SRC = SRC.replace(old, new)


def make_bot(flip_exit, win_usd):
    mod = types.ModuleType("patched_bot")
    mod.__dict__["__name__"] = "patched_bot"
    mod.FLIP_EXIT = flip_exit
    exec(compile(SRC, "backtest_pepe_patched", "exec"), mod.__dict__)
    mod.WIN_USD = win_usd
    return mod


def run(bars, htf, flip_exit, win_usd):
    bot = make_bot(flip_exit, win_usd)
    equity, trades, *_ = bot.simulate(bars, htf, True)
    wins = [t["pnl"] for t in trades if t["pnl"] > 0]
    losses = [-t["pnl"] for t in trades if t["pnl"] <= 0]
    peak = running = bot.CAPITAL
    drop = 0.0
    for t in trades:
        running += t["pnl"]
        peak = max(peak, running)
        drop = max(drop, peak - running)
    reasons = {}
    for t in trades:
        reasons[t["reason"]] = reasons.get(t["reason"], 0) + 1
    return dict(
        flip="on" if flip_exit else "off", win=win_usd, n=len(trades),
        wins=len(wins), end=equity,
        pf=sum(wins) / sum(losses) if sum(losses) else float("inf"),
        fees=sum(t["fee"] for t in trades), drop=drop, reasons=reasons)


def main():
    bars, htf = hist.load()
    print()
    print("flip exit | target | trades | wins | win% | end $ | profit factor | fees $ | worst drop $")
    rows = []
    for flip in (True, False):
        for win in (30.0, 45.0, 80.0):
            r = run(bars, htf, flip, win)
            rows.append(r)
            pct = 100 * r["wins"] / r["n"] if r["n"] else 0
            print(f"{r['flip']:>9} | ${r['win']:<5.0f} | {r['n']:>6} | {r['wins']:>4} | "
                  f"{pct:>3.0f}% | {r['end']:>7.2f} | {r['pf']:>13.2f} | "
                  f"{r['fees']:>7.2f} | {r['drop']:>6.2f}")
    print("\nHow trades ended:")
    for r in rows:
        print(f"  flip {r['flip']}, target ${r['win']:.0f}: {r['reasons']}")


if __name__ == "__main__":
    main()
