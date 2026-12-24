"""Point-in-time backtest of the consensus rules. Writes BACKTEST.md and backtest_signals.csv."""
import io
import logging
import sys

import numpy as np
import pandas as pd

import consensus_bot as b

log = logging.getLogger("backtest")
GENESIS = pd.Timestamp("2009-01-03")
M2_LAG = 56        # days before a weekly M2 figure was public (conservative)
FEE = 0.0025       # cost of each switch between cash and BTC
SKIP = {"rhodl": "no free data", "reserve": "no free data",
        "dom": "no free history", "alt": "free data only allows a survivor-biased rebuild"}
KEYS = [i[1] for i in b.INDICATORS if i[1] not in SKIP]
NAMES = {i[1]: i[2] for i in b.INDICATORS}


# ------------------------------------------------------------------ data
def load():
    cbbi = b.get(b.CBBI_URL).json()["Confidence"]
    fng = b.get("https://api.alternative.me/fng/?limit=0").json()["data"]
    m2 = pd.read_csv(io.StringIO(b.fred_csv()))
    data = {
        "px": b.btc(), "mvrv": b.cm("CapMVRVCur"), "mcap": b.cm("CapMrktCurUSD"),
        "rcap": b.realized_cap(), "iss": b.issuance_usd(),
        "spx": b.yf_one("^GSPC", "max"), "dxy": b.yf_one("DX-Y.NYB", "max"),
        "cbbi": pd.Series({pd.to_datetime(int(k), unit="s").normalize(): v for k, v in cbbi.items()},
                          dtype=float),
        "fng": pd.Series({pd.to_datetime(int(r["timestamp"]), unit="s").normalize(): float(r["value"])
                          for r in fng}),
        "m2": pd.Series(pd.to_numeric(m2.iloc[:, 1], errors="coerce").values,
                        index=pd.to_datetime(m2.iloc[:, 0])),
    }
    # complete days only: today's candle is still moving
    return {k: s[s.index < b.TODAY].dropna().sort_index() for k, s in data.items()}


def cut(data, day):
    return {k: s[s.index <= day] for k, s in data.items()}


# ------------------------------------------------------------------ indicators
def wilder(close, n=14):
    """Wilder averages of gains and losses, seeded with a simple mean (same as the bot)."""
    delta = close.diff().iloc[1:]
    out = []
    for side in (delta.clip(lower=0), -delta.clip(upper=0)):
        seed = pd.Series([side.iloc[:n].mean()], index=[side.index[n - 1]])
        out.append(pd.concat([seed, side.iloc[n:]]).ewm(alpha=1 / n, adjust=False).mean())
    return out


def rsi_from(gain, loss):
    return 100 - 100 / (1 + gain / loss)


def rsi_daily(px):
    gain, loss = wilder(px)
    out = rsi_from(gain, loss)
    out.iloc[:70 - 14] = np.nan   # the bot needs 70 changes
    return out.reindex(px.index)


def rsi_weekly(px, n=14):
    """Each day: completed weeks plus that day's price as the unfinished week."""
    weekly = px.resample("W-SUN").last().dropna()
    gain, loss = wilder(weekly)
    label = px.index + pd.to_timedelta(6 - px.index.weekday, unit="D")
    pos = weekly.index.get_indexer(label)
    out = np.full(len(px), np.nan)
    for i, k in enumerate(pos):
        if k < 70 or weekly.index[k - 1] not in gain.index:
            continue
        d = px.iloc[i] - weekly.iloc[k - 1]
        g = (gain[weekly.index[k - 1]] * (n - 1) + max(d, 0)) / n
        l = (loss[weekly.index[k - 1]] * (n - 1) + max(-d, 0)) / n
        out[i] = rsi_from(g, l)
    return pd.Series(out, index=px.index)


def build(data, m2_lag=M2_LAG):
    """One row per day; each cell uses only data dated on or before that day."""
    raw = data["px"]
    days = pd.date_range(raw.index[0], raw.index[-1])
    px = raw.reindex(days).ffill()
    on = lambda s, limit: s.reindex(days.union(s.index)).ffill(limit=limit).reindex(days)
    f = pd.DataFrame(index=days)
    f["mvrv"] = on(data["mvrv"], 5)
    f["nupl"] = on(((data["mcap"] - data["rcap"]) / data["mcap"]).dropna(), 5)
    f["puell"] = on((data["iss"] / data["iss"].rolling(365).mean()).dropna(), 5)
    f["mayer"] = px / px.rolling(200).mean()
    f["wma200"] = 100 * (px / px.rolling(1400).mean() - 1)
    f["ma2y"] = px / px.rolling(730).mean()
    age = np.asarray((days - GENESIS).days, dtype=float)
    age[age <= 0] = np.nan
    f["ahr999"] = (px / np.exp(np.log(px).rolling(200).mean())) * (px / 10 ** (5.84 * np.log10(age) - 17.01))
    f["rsi_d"] = rsi_daily(px)
    f["rsi_w"] = rsi_weekly(px)
    f["pi"] = px.rolling(111).mean() / (2 * px.rolling(350).mean())
    f["cbbi"] = 100 * on(data["cbbi"], 7)
    spx = data["spx"].reindex(pd.date_range(data["spx"].index[0], days[-1])).ffill()
    f["spx"] = 100 * (px / px.shift(90) - (spx / spx.shift(90)).reindex(days))
    f["fng"] = on(data["fng"], 7)
    m2 = data["m2"]
    before = m2.reindex(m2.index - pd.Timedelta(weeks=52), method="ffill")
    yoy = pd.Series(100 * (m2.values / before.values - 1), index=m2.index).dropna()
    yoy.index = yoy.index + pd.Timedelta(days=m2_lag)
    f["m2"] = on(yoy, 100)
    f["dxy"] = on((data["dxy"] / data["dxy"].rolling(50).mean()).dropna(), 7)
    return f


# ------------------------------------------------------------------ scoring
def scores(f, strict=0.0, keys=KEYS):
    """+1 value, -1 risk, 0 neutral, NaN missing. strict>0 makes every threshold harder to hit."""
    out = pd.DataFrame(index=f.index)
    for _, key, _, _, vop, vlv, rop, rlv, _, _ in b.INDICATORS:
        if key not in keys:
            continue
        v = vlv - abs(vlv) * strict if vop == "<" else vlv + abs(vlv) * strict
        r = rlv - abs(rlv) * strict if rop == "<" else rlv + abs(rlv) * strict
        x = f[key]
        s = np.where(b.compare(x, vop, v), 1.0, np.where(b.compare(x, rop, r), -1.0, 0.0))
        out[key] = np.where(x.isna(), np.nan, s)
    return out


def signals(s, votes=10, share=False):
    value, risk, n = (s == 1).sum(axis=1), (s == -1).sum(axis=1), s.notna().sum(axis=1)
    need = np.ceil(n * 10 / 19) if share else votes
    out = pd.Series("HOLD", index=s.index)
    out[value >= need] = "BUY"
    out[risk >= need] = "SELL"
    out[n < 10] = "NO DATA"
    return out


# ------------------------------------------------------------------ evaluation
def forward(px, horizon):
    """Return from the NEXT day's close (when you could act) to `horizon` days later."""
    return px.shift(-(1 + horizon)) / px.shift(-1) - 1


def episodes(mask, gap=30):
    out = []
    for day in mask.index[mask]:
        if out and (day - out[-1][1]).days <= gap:
            out[-1][1] = day
            out[-1][2] += 1
        else:
            out.append([day, day, 1])
    return out


def simulate(px, sig, fee=FEE):
    """Cash until a BUY, BTC until a SELL. Acts at the next day's close."""
    target = sig.map({"BUY": 1.0, "SELL": 0.0}).ffill().fillna(0.0)
    held = target.shift(2).fillna(0.0)    # signal t, trade at close t+1, earn from t+2
    ret = px.pct_change().fillna(0.0)
    traded = held.diff().abs().fillna(0.0)
    equity = ((1 + held * ret) * (1 - fee * traded)).cumprod()
    return equity, int((traded > 0).sum()), float(held.mean())


def stats(equity):
    years = (equity.index[-1] - equity.index[0]).days / 365.25
    return (equity.iloc[-1], equity.iloc[-1] ** (1 / years) - 1,
            (equity / equity.cummax() - 1).min())


def saver(px, buy_day):
    """Save $1 a day; spend all savings at the next close after a flagged day."""
    act = buy_day.shift(1, fill_value=False).to_numpy(dtype=bool)
    cash = coins = 0.0
    for price, go in zip(px.to_numpy(), act):
        cash += 1
        if go:
            coins += cash / price
            cash = 0.0
    return (coins * px.iloc[-1] + cash) / len(px)


def shift_test(fwd, mask, runs=5000):
    """Slide the BUY pattern to random dates: how often does luck do as well?"""
    ok = fwd.notna().to_numpy()
    r, m = fwd.to_numpy()[ok], mask.to_numpy()[ok]
    if m.sum() == 0 or len(r) < 800:
        return None
    rng = np.random.default_rng(7)
    real = r[m].mean()
    fake = [r[np.roll(m, k)].mean() for k in rng.integers(365, len(r) - 365, runs)]
    return float(np.mean(np.array(fake) >= real))


# ------------------------------------------------------------------ self checks
def check_no_peeking(data, full, days):
    bad = []
    for day in days:
        part = build(cut(data, day)).loc[day]
        for key in KEYS:
            x, y = part[key], full.loc[day, key]
            if not ((pd.isna(x) and pd.isna(y)) or np.isclose(x, y, rtol=1e-7, atol=1e-7)):
                bad.append(f"{key} on {day.date()}: {x} vs {y}")
    return bad


def check_matches_bot(data, days):
    """Run the live bot's own functions as if it were `day`; compare with the backtest."""
    saved = (b.TODAY, b.btc, b.cm, b.yf_one)
    table = build(data, m2_lag=0)
    funcs = {i[1]: i[3] for i in b.INDICATORS}
    bad, n = [], 0
    try:
        for day in days:
            part = cut(data, day)
            cmx = {"CapMVRVCur": part["mvrv"], "CapMrktCurUSD": part["mcap"],
                   "CapRealUSD": part["rcap"], "IssTotUSD": part["iss"]}
            yfx = {"^GSPC": part["spx"], "DX-Y.NYB": part["dxy"]}
            b.TODAY, b.btc = day, lambda p=part: p["px"]
            b.cm = lambda m, c=cmx: c[m]
            b.yf_one = lambda t, period, y=yfx: y[t]
            for key in ("mvrv", "nupl", "puell", "mayer", "wma200", "ma2y", "ahr999",
                        "rsi_d", "rsi_w", "pi", "spx", "dxy"):
                x, y = float(funcs[key]()), float(table.loc[day, key])
                n += 1
                if not np.isclose(x, y, rtol=2e-3, atol=2e-3):
                    bad.append(f"{key} on {day.date()}: bot {x:.5f} vs backtest {y:.5f}")
    finally:
        b.TODAY, b.btc, b.cm, b.yf_one = saved
    return bad, n


# ------------------------------------------------------------------ report
def pct(x, sign=True):
    return "n/a" if x is None or pd.isna(x) else (f"{x:+.0%}" if sign else f"{x:.0%}")


def table(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + \
           ["| " + " | ".join(str(c) for c in r) + " |" for r in rows] + [""]


def summary_row(label, px, sig, f365):
    buy, sell = sig == "BUY", sig == "SELL"
    eq, trades, _ = simulate(px, sig)
    mult, cagr, dd = stats(eq)
    r = f365[buy].dropna()
    return [label, int(buy.sum()), int(sell.sum()), len(episodes(buy)), pct(r.median() if len(r) else None),
            pct((r > 0).mean() if len(r) else None, False), f"{mult:,.1f}x", pct(dd)]


def report(data, full, checks):
    s = scores(full)
    start = s.index[s.notna().sum(axis=1) >= 10][0]
    s, px = s[start:], data["px"].reindex(full.index).ffill()[start:]
    sig = signals(s)
    fwd = {h: forward(px, h) for h in (90, 180, 365)}
    buy, sell = sig == "BUY", sig == "SELL"
    avail = s.notna().sum(axis=1)

    out = ["# Backtest: would these rules have worked?", "",
           f"Data from **{px.index[0].date()}** to **{px.index[-1].date()}**, run {b.stamps()}.  ",
           f"{len(KEYS)} of 19 indicators can be tested. Left out: "
           + ", ".join(f"{NAMES[k]} ({why})" for k, why in SKIP.items()) + ".", "",
           "[Back to the dashboard](README.md)", "", "## Read this first", "",
           "- The thresholds were chosen by people who had **already seen this price history**. "
           "Results like these flatter any such rule; the future will probably be worse.",
           "- CBBI history is recalculated with hindsight, and so is the Ahr999 price model. "
           "A test without CBBI is in the stress table.",
           "- Bitcoin has had very few full cycles. A handful of BUY periods is not statistical proof.",
           "- Money supply is delayed 8 weeks to mimic publication; later revisions are not removed.", "",
           "## Self-checks", ""]
    out += table(["Check", "Result"], checks)

    out += ["## How often each signal appeared", ""]
    out += table(["Signal", "Days", "Share of days"],
                 [[k, int((sig == k).sum()), pct((sig == k).mean(), False)] for k in ("BUY", "HOLD", "SELL")])
    out += [f"Indicators available per day ranged from {avail.min()} to {avail.max()}. "
            "With fewer available, 10 votes is harder to reach.", ""]

    out += ["## What happened after each signal", "",
            "Returns are measured from the day after the signal. \"All days\" is what you got by picking any day.", ""]
    rows = []
    for label, m in (("BUY days", buy), ("HOLD days", sig == "HOLD"), ("SELL days", sell),
                     ("All days", sig != "NO DATA")):
        row = [label]
        for h in (90, 180, 365):
            r = fwd[h][m].dropna()
            row += [pct(r.median() if len(r) else None), pct((r > 0).mean() if len(r) else None, False)]
        rows.append(row)
    out += table(["Days", "90d median", "90d up", "180d median", "180d up", "1y median", "1y up"], rows)
    luck = [[f"{h} days", "n/a" if (p := shift_test(fwd[h], buy)) is None else pct(p, False)]
            for h in (90, 180, 365)]
    out += ["**Luck test:** the BUY pattern was slid to 5,000 random dates. This is the share of "
            "slides that did at least as well on average (under 5% is hard to put down to luck).", ""]
    out += table(["Horizon", "Luck does as well"], luck)

    out += ["## Every BUY period", "",
            "BUY days less than 30 days apart count as one period. \"Worst further fall\" is the largest "
            "drop below the entry price in the following year.", ""]
    for name, mask in (("BUY", buy), ("SELL", sell)):
        rows = []
        for first, last, n in episodes(mask):
            i = px.index.get_loc(first) + 1
            if i >= len(px):
                entry, fall, later = px.iloc[-1], None, [None] * 3
            else:
                entry = px.iloc[i]
                fall = min(px.iloc[i:i + 366].min() / entry - 1, 0)
                later = [fwd[h][first] for h in (90, 180, 365)]
            rows.append([first.date(), last.date(), n, f"${entry:,.0f}", *[pct(x) for x in later], pct(fall)])
        if name == "SELL":
            out += ["## Every SELL period", ""]
        out += table(["From", "To", "Signal days", "Entry", "After 90d", "After 180d", "After 1y",
                      "Worst further fall"], rows) if rows else [f"**{name} never appeared.**", ""]

    out += ["## Following the signals with money", "",
            f"Start in cash, buy everything on BUY, sell everything on SELL, {FEE:.2%} cost per trade. "
            "Taxes and interest on cash are ignored.", ""]
    eq, trades, inside = simulate(px, sig)
    hold = px / px.iloc[0]
    rows = []
    for label, e in (("Follow the signals", eq), ("Buy and hold from the start", hold)):
        mult, cagr, dd = stats(e)
        rows.append([label, f"{mult:,.1f}x", pct(cagr), pct(dd)])
    if buy.any():
        first = buy.idxmax()
        i = min(px.index.get_loc(first) + 1, len(px) - 2)
        mult, cagr, dd = stats(px.iloc[i:] / px.iloc[i])
        rows.append([f"Buy and hold from the first BUY ({first.date()})", f"{mult:,.1f}x", pct(cagr), pct(dd)])
    out += table(["Approach", "Money multiplied by", "Per year", "Worst drop"], rows)
    out += [f"Trades: {trades}. Share of time holding BTC: {pct(inside, False)}.", "",
            "**Saving $1 a day** (value at the end per $1 put aside):", ""]
    out += table(["Plan", "Value per $1"], [
        ["Buy bitcoin every day", f"${saver(px, pd.Series(True, index=px.index)):,.2f}"],
        ["Hold savings as cash, buy only on BUY days", f"${saver(px, buy):,.2f}"]])

    out += ["## Stress tests", "",
            "A sound rule should give similar answers when its settings are nudged.", ""]
    head = ["Version", "BUY days", "SELL days", "BUY periods", "1y median after BUY", "1y up",
            "Money x", "Worst drop"]
    f365 = fwd[365]
    rows = [summary_row("**Your rules**", px, sig, f365)]
    for v in (8, 9, 11, 12):
        rows.append(summary_row(f"{v} votes needed", px, signals(s, v), f365))
    rows.append(summary_row("10/19 share of available votes", px, signals(s, share=True), f365))
    for k, label in ((-0.2, "20% looser"), (-0.1, "10% looser"), (0.1, "10% stricter"), (0.2, "20% stricter")):
        rows.append(summary_row(f"Thresholds {label}", px, signals(scores(full, k)[start:]), f365))
    for label, drop in (("Without CBBI", {"cbbi"}), ("Without money and market comparisons", {"m2", "dxy", "spx"})):
        rows.append(summary_row(label, px, signals(s[[k for k in KEYS if k not in drop]]), f365))
    out += table(head, rows)

    out += ["## By market era", ""]
    rows = []
    for label, a, z in (("Before 2018", "2009", "2017"), ("2018 to 2021", "2018", "2021"),
                        ("2022 onwards", "2022", "2035")):
        p = px.loc[a:z]
        if len(p) > 30:
            m = buy.loc[a:z]
            r = f365.loc[a:z][m].dropna()
            eq_, _, _ = simulate(p, sig.loc[a:z])
            rows.append([label, int(m.sum()), int(sell.loc[a:z].sum()), pct(r.median() if len(r) else None),
                         f"{stats(eq_)[0]:,.1f}x", f"{p.iloc[-1] / p.iloc[0]:,.1f}x"])
    out += table(["Era (starts in cash)", "BUY days", "SELL days", "1y median after BUY",
                  "Follow signals", "Buy and hold"], rows)

    out += ["## Each indicator on its own", "",
            "Median 1-year return after the days it voted VALUE or RISK.", ""]
    rows = []
    for k in KEYS:
        v, r = s[k] == 1, s[k] == -1
        have = s[k].notna()
        med = lambda m: pct(f365[m].median())
        rows.append([NAMES[k], str(s.index[have][0].date()), pct(v[have].mean(), False), med(v),
                     pct(r[have].mean(), False), med(r), med(have)])
    out += table(["Indicator", "History from", "VALUE days", "1y after VALUE", "RISK days",
                  "1y after RISK", "1y after any day"], rows)

    c = s.corr()
    pairs = sorted(((c.loc[a, z], a, z) for i, a in enumerate(KEYS) for z in KEYS[i + 1:]
                    if pd.notna(c.loc[a, z])), reverse=True)[:8]
    out += ["## Indicators that mostly repeat each other", "",
            "1.00 means two indicators always vote the same way.", ""]
    out += table(["Pair", "Overlap"], [[f"{NAMES[a]} + {NAMES[z]}", f"{v:.2f}"] for v, a, z in pairs])
    out += ["Daily detail: [backtest_signals.csv](backtest_signals.csv) · "
            "On-chain data: Coin Metrics Community (CC BY-NC 4.0) · Not financial advice.", ""]

    daily = pd.DataFrame({"btc_price": px.round(2), "signal": sig, "value": (s == 1).sum(axis=1),
                          "risk": (s == -1).sum(axis=1), "available": avail}).join(full.loc[start:, KEYS].round(5))
    return "\n".join(out), daily


def main():
    data = load()
    for k, v in data.items():
        log.info("%s: %d rows, %s to %s", k, len(v), v.index[0].date(), v.index[-1].date())
    full = build(data)
    rng = np.random.default_rng(1)
    pool = full.index[1500:-1]
    days = [full.index[-1]] + list(pool[np.sort(rng.choice(len(pool), 25, replace=False))])
    peek = check_no_peeking(data, full, days)
    mismatch, compared = check_matches_bot(data, days)
    for line in peek + mismatch:
        log.error(line)
    checks = [["No future data used (26 dates rebuilt with later data deleted)",
               "PASS" if not peek else f"FAIL ({len(peek)})"],
              [f"Backtest equals live bot calculations ({compared} comparisons)",
               "PASS" if not mismatch else f"FAIL ({len(mismatch)}): " + "; ".join(mismatch[:6])]]
    try:
        both = pd.concat([b.yf_one("BTC-USD", "max"), b.cm("PriceUSD")], axis=1, join="inner").dropna()
        gap = (both.iloc[:, 0] / both.iloc[:, 1] - 1).abs()
        checks.append([f"Two independent BTC price sources agree ({len(both)} days)",
                       f"{'PASS' if gap.median() < 0.01 else 'FAIL'}: typical gap {gap.median():.2%}, "
                       f"days over 5% apart: {int((gap > 0.05).sum())}"])
    except Exception as exc:
        checks.append(["Two independent BTC price sources agree", f"NOT RUN: {type(exc).__name__}"])
    text, daily = report(data, full, checks)
    with open("BACKTEST.md", "w", encoding="utf-8") as fh:
        fh.write(text)
    daily.to_csv("backtest_signals.csv", index_label="date")
    print(text)
    if peek or mismatch:
        sys.exit("self-check failed")


if __name__ == "__main__":
    main()
