"""17-indicator Bitcoin consensus bot: README dashboard + CSV log (Telegram optional)."""
import csv
import html
import io
import logging
import os
import sys
import time
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import requests
import yfinance as yf

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("consensus")

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                         "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"}
TIMEOUT = 15
BUY_VOTES = 10   # indicators that must say Value for BUY (checked first)
SELL_VOTES = 5   # indicators that must say Risk for SELL
CHART_START = "2022-01-01"
CHART_FILE = "signal_chart.png"
NOW = datetime.now(timezone.utc)
TODAY = pd.Timestamp(NOW.date())
CM_URL = "https://community-api.coinmetrics.io/v4/timeseries/asset-metrics"
CBBI_URL = "https://colintalkscrypto.com/cbbi/data/latest.json"
FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=WM2NS"
EXCLUDE = {"BTC", "USDT", "USDC", "DAI", "USDS", "USDE", "FDUSD", "TUSD", "PYUSD", "USD1",
           "USDD", "BUSD", "USDG", "RLUSD", "USDF", "BUIDL", "USYC", "XAUT", "PAXG",
           "WBTC", "WETH", "STETH", "WSTETH", "WEETH", "WBETH", "CBBTC", "BSC-USD",
           "SUSDE", "SUSDS", "RETH", "BTCB", "LBTC", "JITOSOL", "RSETH"}


# ---------------------------------------------------------------- data helpers
def get(url, params=None, tries=3):
    """GET with browser headers, timeout and a short retry."""
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT)
            r.raise_for_status()
            return r
        except requests.RequestException as exc:
            status = getattr(exc.response, "status_code", None)
            if attempt == tries - 1 or status in (400, 401, 403, 404, 429):
                raise
            time.sleep(3 * (attempt + 1))


def cached(fn):
    """Fetch each source once; remember failures so they are not retried 10 times."""
    store = {}

    def wrapper(*args):
        if args not in store:
            try:
                store[args] = (True, fn(*args))
            except Exception as exc:
                store[args] = (False, exc)
        ok, result = store[args]
        if not ok:
            raise result
        return result
    return wrapper


def fresh(series, max_age_days, label):
    series = series.replace([np.inf, -np.inf], np.nan).dropna()
    if series.empty or (TODAY - series.index[-1]).days > max_age_days:
        raise ValueError(f"{label}: data missing or stale")
    return series


def naive_days(index):
    index = pd.DatetimeIndex(index)
    if index.tz is not None:
        index = index.tz_convert("UTC").tz_localize(None)
    return index.normalize()


@cached
def cm(metric):
    """One CoinMetrics metric per request, so a paid-only metric cannot break the others."""
    url = CM_URL
    params = {"assets": "btc", "metrics": metric, "frequency": "1d",
              "start_time": "2010-07-18", "page_size": 10000}
    rows = []
    while url:
        body = get(url, params).json()
        rows += body["data"]
        url, params = body.get("next_page_url"), None
    s = pd.Series({r["time"][:10]: r.get(metric) for r in rows}, dtype="object")
    s.index = pd.to_datetime(s.index)
    return fresh(pd.to_numeric(s, errors="coerce").sort_index(), 5, metric)


def realized_cap():
    try:
        return cm("CapRealUSD")
    except Exception:
        # Same quantity by definition: market cap / (market cap / realized cap)
        return (cm("CapMrktCurUSD") / cm("CapMVRVCur")).dropna()


def issuance_usd():
    try:
        return cm("IssTotUSD")
    except Exception:
        return (cm("SplyCur").diff() * cm("PriceUSD")).dropna()


def yf_closes(tickers, **kwargs):
    df = yf.download(tickers, auto_adjust=True, progress=False, timeout=TIMEOUT, **kwargs)
    close = df["Close"]  # works for flat and MultiIndex columns
    if isinstance(close, pd.Series):
        close = close.to_frame(tickers if isinstance(tickers, str) else tickers[0])
    close.index = naive_days(close.index)
    return close


@cached
def yf_one(ticker, period):
    s = yf_closes(ticker, period=period).iloc[:, 0].dropna()
    if s.empty:
        raise ValueError(f"no Yahoo data for {ticker}")
    return s


@cached
def btc():
    """Daily BTC closes: Yahoo (recent + live), CoinMetrics for pre-2014 history."""
    parts = []
    for loader in (lambda: yf_one("BTC-USD", "max"), lambda: cm("PriceUSD")):
        try:
            parts.append(loader())
        except Exception as exc:
            log.warning("BTC price source failed: %s", exc)
    if not parts:
        raise ValueError("no BTC price source")
    s = parts[0] if len(parts) == 1 else parts[0].combine_first(parts[1])
    return fresh(s.sort_index(), 3, "BTC price")


def sma(n):
    value = btc().rolling(n).mean().iloc[-1]
    if pd.isna(value):
        raise ValueError(f"not enough history for {n}-day average")
    return value


def price():
    return float(btc().iloc[-1])


def rsi(close, n=14):
    delta = close.diff().dropna()
    if len(delta) < n * 5:
        raise ValueError("not enough history for RSI")
    avg = []
    for side in (delta.clip(lower=0), -delta.clip(upper=0)):
        # Wilder: seed with a simple mean, then smooth with alpha = 1/n
        seeded = pd.concat([pd.Series([side.iloc[:n].mean()]), side.iloc[n:]])
        avg.append(seeded.ewm(alpha=1 / n, adjust=False).mean().iloc[-1])
    gain, loss = avg
    return 100.0 if loss == 0 else 100 - 100 / (1 + gain / loss)


# ---------------------------------------------------------------- indicators
def mvrv():
    return cm("CapMVRVCur").iloc[-1]


def nupl():
    mcap = cm("CapMrktCurUSD")
    return ((mcap - realized_cap()) / mcap).dropna().iloc[-1]


def puell():
    iss = issuance_usd()
    return iss.iloc[-1] / iss.rolling(365).mean().iloc[-1]


def ahr999():
    geo_mean = np.exp(np.log(btc().tail(200)).mean())
    age = (TODAY - pd.Timestamp("2009-01-03")).days
    model = 10 ** (5.84 * np.log10(age) - 17.01)
    return (price() / geo_mean) * (price() / model)


def weekly_rsi():
    return rsi(btc().resample("W-SUN").last().dropna())


def pi_cycle():
    return sma(111) / (2 * sma(350))


@cached
def dominance():
    try:
        return get("https://api.coingecko.com/api/v3/global").json()["data"]["market_cap_percentage"]["btc"]
    except Exception as exc:
        log.warning("CoinGecko global failed (%s), using CoinPaprika", exc)
        return get("https://api.coinpaprika.com/v1/global").json()["bitcoin_dominance_percentage"]


def top_coins():
    """[(SYMBOL, usd_price)] by market cap."""
    try:
        rows = get("https://api.coingecko.com/api/v3/coins/markets",
                   {"vs_currency": "usd", "order": "market_cap_desc", "per_page": 100, "page": 1}).json()
        coins = [(c["symbol"].upper(), c["current_price"]) for c in rows]
    except Exception as exc:
        log.warning("CoinGecko markets failed (%s), using CoinPaprika", exc)
        rows = get("https://api.coinpaprika.com/v1/tickers").json()
        rows = sorted((c for c in rows if c.get("rank", 0) > 0), key=lambda c: c["rank"])[:100]
        coins = [(c["symbol"].upper(), c["quotes"]["USD"]["price"]) for c in rows]
    return [(s, p) for s, p in coins if s not in EXCLUDE and p]


def altseason():
    # Neither free API has a 90-day change field, so 90d returns come from Yahoo.
    coins = top_coins()[:80]
    closes = yf_closes([f"{s}-USD" for s, _ in coins], period="6mo")
    start = TODAY - pd.Timedelta(days=90)
    btc_return = price() / btc().asof(start) - 1
    results = []
    for symbol, live in coins:
        col = f"{symbol}-USD"
        if col not in closes:
            continue
        s = closes[col].dropna()
        # Skip stale, too-young, or wrong-coin tickers (Yahoo reuses symbols)
        if s.empty or (TODAY - s.index[-1]).days > 3 or s.index[0] > start:
            continue
        if abs(s.iloc[-1] / live - 1) > 0.15:
            continue
        results.append(s.iloc[-1] / s.asof(start) - 1 > btc_return)
        if len(results) == 40:
            break
    if len(results) < 25:
        raise ValueError(f"only {len(results)} usable altcoins")
    return 100 * sum(results) / len(results)


def cbbi():
    data = get(CBBI_URL).json()["Confidence"]
    s = pd.Series({pd.to_datetime(int(k), unit="s"): v for k, v in data.items()}).sort_index()
    return 100 * fresh(s.astype(float), 7, "CBBI").iloc[-1]


def daily_filled(ticker):
    """Forward-fill weekends and holidays onto a daily calendar."""
    s = fresh(yf_one(ticker, "1y"), 7, ticker)
    return s.reindex(pd.date_range(s.index[0], TODAY)).ffill()


def btc_vs_spx():
    spx, start = daily_filled("^GSPC"), TODAY - pd.Timedelta(days=90)
    return 100 * ((price() / btc().asof(start)) - (spx.iloc[-1] / spx.asof(start)))


def fear_greed():
    return float(get("https://api.alternative.me/fng/?limit=1").json()["data"][0]["value"])


def fred_csv():
    """FRED can stall requests posing as a browser from cloud servers, so try plain first."""
    error = None
    for headers in ({}, HEADERS, {}):
        try:
            r = requests.get(FRED_URL, headers=headers, timeout=TIMEOUT)
            r.raise_for_status()
            return r.text
        except requests.RequestException as exc:
            log.warning("FRED attempt failed: %s", type(exc).__name__)
            error = exc
    raise error


def m2_yoy():
    df = pd.read_csv(io.StringIO(fred_csv()))
    s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values,
                  index=pd.to_datetime(df.iloc[:, 0]))
    s = fresh(s, 100, "M2")
    return 100 * (s.iloc[-1] / s.asof(s.index[-1] - pd.Timedelta(weeks=52)) - 1)


def dxy_ratio():
    raw = fresh(yf_one("DX-Y.NYB", "1y"), 7, "DXY")
    # 50 TRADING days; weekends simply carry Friday's reading forward
    return raw.iloc[-1] / raw.rolling(50).mean().iloc[-1]


# (category, key, name, function, value_op, value_level, risk_op, risk_level, format, flip_tolerance)
# flip_tolerance: None = 5% of the threshold; a number = absolute distance.
A, B, C, D, E = ("On-Chain", "Price & Valuation", "Technical",
                 "Market Structure & Cycles", "Sentiment & Macro")
INDICATORS = [
    (A, "mvrv", "MVRV Ratio", mvrv, "<", 1.0, ">", 2.5, "{:.2f}", None),
    (A, "nupl", "NUPL", nupl, "<", 0.0, ">", 0.70, "{:.3f}", 0.02),
    (A, "puell", "Puell Multiple", puell, "<", 0.50, ">", 2.20, "{:.2f}", None),
    (B, "mayer", "Mayer Multiple", lambda: price() / sma(200), "<", 0.80, ">", 2.20, "{:.2f}", None),
    (B, "wma200", "200-Week MA Heatmap", lambda: 100 * (price() / sma(1400) - 1), "<", 0, ">", 200, "{:+.1f}%", 5),
    (B, "ma2y", "2-Year MA Multiplier", lambda: price() / sma(730), "<", 1.0, ">", 5.0, "{:.2f}x", None),
    (B, "ahr999", "Ahr999 Index", ahr999, "<", 0.45, ">", 4.0, "{:.2f}", None),
    (C, "rsi_d", "RSI (14-Day)", lambda: rsi(btc()), "<", 30, ">", 75, "{:.1f}", None),
    (C, "rsi_w", "RSI (14-Week)", weekly_rsi, "<", 35, ">", 80, "{:.1f}", None),
    (C, "pi", "Pi Cycle (111d / 2x350d)", pi_cycle, "<", 0.75, ">=", 1.0, "{:.3f}", None),
    (D, "dom", "BTC Dominance", dominance, ">", 58, "<", 42, "{:.1f}%", None),
    (D, "alt", "Altcoin Season Index", altseason, "<", 25, ">", 75, "{:.0f}%", None),
    (D, "cbbi", "CBBI", cbbi, "<", 25, ">", 85, "{:.0f}", None),
    (D, "spx", "BTC vs S&P 500 (90d)", btc_vs_spx, "<", -20, ">", 50, "{:+.1f}%", None),
    (E, "fng", "Fear & Greed", fear_greed, "<", 25, ">", 75, "{:.0f}", None),
    (E, "m2", "US M2 YoY", m2_yoy, ">", 5.0, "<", 0.0, "{:+.2f}%", 0.25),
    # 0.5% tolerance: 5% would be wider than the whole 1.00-1.03 band
    (E, "dxy", "DXY / 50d SMA", dxy_ratio, "<", 1.0, ">", 1.03, "{:.3f}", 0.005),
]
ICON = {1: "🟢 VALUE", 0: "🟡 NEUTRAL", -1: "🔴 RISK", None: "⚠️ N/A"}


def compare(x, op, level):
    return {"<": x < level, ">": x > level, ">=": x >= level}[op]


def evaluate():
    rows = []
    for cat, key, name, fn, vop, vlv, rop, rlv, fmt, tol in INDICATORS:
        row = {"cat": cat, "key": key, "name": name, "raw": None, "score": None,
               "shown": "N/A", "flip": False,
               "rule": f"Buy {vop} {fmt.format(vlv)} · Sell {rop} {fmt.format(rlv)}"}
        try:
            x = float(fn())
            if not np.isfinite(x):
                raise ValueError("result is not a number")
            row["raw"], row["shown"] = x, fmt.format(x)
            row["score"] = 1 if compare(x, vop, vlv) else -1 if compare(x, rop, rlv) else 0
            row["flip"] = any(abs(x - t) <= (tol if tol is not None else 0.05 * abs(t))
                              for t in (vlv, rlv))
            log.info("%s = %s", name, row["shown"])
        except Exception as exc:
            log.error("%s failed: %s", name, exc)
        rows.append(row)
    return rows


SIGNALS = {"BUY": "🟢 BUY / ACCUMULATE", "SELL": "🔴 SELL / DISTRIBUTE", "HOLD": "⚪ STAY OUT",
           "KEEP": "🟠 HOLD (stop buying)"}


def decide(value, risk):
    return "BUY" if value >= BUY_VOTES else "SELL" if risk >= SELL_VOTES else "HOLD"


def with_keep(signals):
    """A HOLD day after a BUY, with no SELL since, becomes KEEP (keep buying)."""
    buying, out = False, []
    for s in signals:
        buying = True if s == "BUY" else False if s == "SELL" else buying
        out.append("KEEP" if s == "HOLD" and buying else s)
    return out


def summarize(rows):
    counts = {k: sum(r["score"] == k for r in rows) for k in (1, 0, -1, None)}
    signal = SIGNALS[decide(counts[1], counts[-1])]
    if counts[None] > 9:
        signal = "⚠️ INSUFFICIENT DATA"
    return signal, counts


# ---------------------------------------------------------------- outputs
def stamps():
    east = NOW.astimezone(ZoneInfo("America/New_York"))
    return f"{NOW:%Y-%m-%d %H:%M} UTC | {east:%Y-%m-%d %I:%M %p %Z}"


def scorecard(c):
    return f"Value {c[1]} | Neutral {c[0]} | Risk {c[-1]} | N/A {c[None]}"


def write_history(rows, signal, counts, btc_price):
    path = "signal_history.csv"
    fields = ["date_utc", "btc_price", "signal", "value", "neutral", "risk", "na"] + [r["key"] for r in rows]
    history = []
    if os.path.exists(path):
        with open(path, newline="", encoding="utf-8") as f:
            history = [h for h in csv.DictReader(f) if h["date_utc"] != str(NOW.date())]
    entry = {"date_utc": str(NOW.date()), "btc_price": btc_price, "signal": signal,
             "value": counts[1], "neutral": counts[0], "risk": counts[-1], "na": counts[None]}
    entry.update({r["key"]: "" if r["raw"] is None else round(r["raw"], 6) for r in rows})
    history.append(entry)  # re-running on the same day replaces that day's row
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(history)
    return history


def chart_data():
    """Daily price and vote counts: backtest file for the past, live log after it."""
    frames = []
    for path, date_col in (("backtest_signals.csv", "date"), ("signal_history.csv", "date_utc")):
        if os.path.exists(path):
            f = pd.read_csv(path)[[date_col, "btc_price", "value", "risk"]]
            frames.append(f.rename(columns={date_col: "date"}))
    d = pd.concat(frames).dropna()
    d["date"] = pd.to_datetime(d["date"])
    d = d.drop_duplicates("date", keep="last").sort_values("date")  # live log wins
    d["sig"] = with_keep([decide(v, r) for v, r in zip(d["value"], d["risk"])])  # over all history
    return d[d["date"] >= CHART_START].reset_index(drop=True)


def write_chart():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as md
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D

    d = chart_data()
    x, y = md.date2num(d["date"]), d["btc_price"].to_numpy()
    sig = d["sig"].tolist()
    color = {"BUY": "#008300", "KEEP": "#f08c00", "HOLD": "#b5b3ac", "SELL": "#d03b3b"}
    label = {"BUY": "BUY", "KEEP": "HOLD", "HOLD": "STAY OUT", "SELL": "SELL"}
    fig, (ax, lane) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, facecolor="#fcfcfb",
                                   gridspec_kw={"height_ratios": [8, 1.3], "hspace": 0.05})
    points = np.c_[x, y]
    ax.add_collection(LineCollection(np.stack([points[:-1], points[1:]], axis=1),
                                     colors=[color[s] for s in sig[1:]],
                                     linewidths=[1.6 if s == "HOLD" else 3 for s in sig[1:]],
                                     capstyle="round"))
    ax.plot(x[-1], y[-1], "o", ms=8, color=color[sig[-1]])
    ax.set_xlim(x[0], x[-1] + 20)
    ax.set_ylim(0, y.max() * 1.12)
    ax.yaxis.set_major_formatter(lambda v, _: f"${v / 1000:,.0f}k")
    ax.grid(axis="y", color="#e6e5e0", lw=0.8)
    ax.set_title(f"Bitcoin price and signal  |  {d['date'].iloc[-1]:%d %b %Y}: "
                 f"${y[-1]:,.0f}, {label[sig[-1]]}", loc="left", fontsize=12, color="#0b0b0b", pad=28)
    ax.legend(handles=[Line2D([], [], color=color[k], lw=4, label=label[k]) for k in color],
              loc="lower left", bbox_to_anchor=(0, 1.0), ncol=4, frameon=False)
    for name, level in (("BUY", 1), ("SELL", 0)):
        for kind in (("BUY", "KEEP") if name == "BUY" else ("SELL",)):
            lane.vlines(x[[s == kind for s in sig]], level + 0.08, level + 0.92, color=color[kind], lw=1.2)
    lane.set_ylim(0, 2)
    lane.set_yticks([1.5, 0.5], ["BUY", "SELL"], fontsize=9)
    lane.xaxis.set_major_locator(md.YearLocator())
    lane.xaxis.set_major_formatter(md.DateFormatter("%Y"))
    for a in (ax, lane):
        a.set_facecolor("#fcfcfb")
        a.tick_params(length=0, colors="#52514e")
        for spine in a.spines.values():
            spine.set_visible(False)
    fig.savefig(CHART_FILE, dpi=150, bbox_inches="tight")
    plt.close(fig)


def write_readme(rows, signal, counts, price_text, history):
    out = ["# 🧭 BTC Compass", "", f"**Updated:** {stamps()}  ",
           f"**BTC price:** {price_text}", "", f"## {signal}", "", f"**{scorecard(counts)}**", "",
           f"BUY needs {BUY_VOTES}+ Value votes. SELL needs {SELL_VOTES}+ Risk votes. "
           "After a BUY it says HOLD (stop buying, keep what you have) until a SELL. After a SELL it says STAY OUT (of the market) until the next BUY.", ""]
    if os.path.exists(CHART_FILE):
        out += [f"![Bitcoin price coloured by signal since 2022]({CHART_FILE})", "",
                "_Past days use the 15 indicators that could be backtested; new days use all that work. "
                "The colours apply today's rule to the past._", ""]
    category = None
    for r in rows:
        if r["cat"] != category:
            category = r["cat"]
            out += ["", f"### {category}", "", "| Indicator | Value | Signal | Thresholds |", "|---|---|---|---|"]
        flag = " **[NEAR FLIP]**" if r["flip"] else ""
        rule = r["rule"].replace("<", "&lt;").replace(">", "&gt;")
        out.append(f"| {r['name']} | {r['shown']} | {ICON[r['score']]}{flag} | {rule} |")
    out += ["", "## Last 30 runs", "", "| Date (UTC) | BTC | Signal | Value / Neutral / Risk / N/A |", "|---|---|---|---|"]
    for h in reversed(history[-30:]):
        p = f"${float(h['btc_price']):,.0f}" if h["btc_price"] else "N/A"
        out.append(f"| {h['date_utc']} | {p} | {h['signal']} | {h['value']} / {h['neutral']} / {h['risk']} / {h['na']} |")
    if os.path.exists("BACKTEST.md"):
        out += ["", f"**[Backtest report](BACKTEST.md)** (main results use SELL at 10, not {SELL_VOTES})"]
    out += ["", "[Full history](signal_history.csv) · On-chain data: Coin Metrics Community (CC BY-NC 4.0) · "
            "Not financial advice."]
    with open("README.md", "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")


def telegram_lines(rows, signal, counts, price_text):
    esc = html.escape  # "<" and ">" must be escaped in HTML mode
    lines = ["<b>₿ Bitcoin Consensus</b>", f"<i>{stamps()}</i>", f"BTC: <b>{price_text}</b>",
             "", f"<b>{signal}</b>", scorecard(counts)]
    category = None
    for r in rows:
        if r["cat"] != category:
            category = r["cat"]
            lines += ["", f"<b>{esc(category)}</b>"]
        flag = " <b>[NEAR FLIP]</b>" if r["flip"] else ""
        lines.append(f"{ICON[r['score']]} {esc(r['name'])}: <code>{r['shown']}</code>{flag}")
        lines.append(f"    <i>{esc(r['rule'])}</i>")
    return lines + ["", "<i>Not financial advice.</i>"]


def send_telegram(lines):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        log.info("Telegram not set up: dashboard only")
        return
    chunks = [""]
    for line in lines:  # split between lines, so HTML tags are never cut in half
        if len(chunks[-1]) + len(line) + 1 > 3900:
            chunks.append("")
        chunks[-1] += line + "\n"
    for chunk in chunks:
        try:
            r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                              json={"chat_id": chat, "text": chunk, "parse_mode": "HTML"},
                              headers=HEADERS, timeout=TIMEOUT)
        except requests.RequestException as exc:
            sys.exit(f"Telegram connection failed: {type(exc).__name__}")  # never log the token
        if not r.ok:
            sys.exit(f"Telegram error {r.status_code}: {r.text}")


def main():
    rows = evaluate()
    signal, counts = summarize(rows)
    if signal == SIGNALS["HOLD"]:  # still in a buying stretch?
        try:
            past = chart_data()
            past = past[past["date"] < TODAY]
            if len(past) and past["sig"].iloc[-1] in ("BUY", "KEEP"):
                signal = SIGNALS["KEEP"]
        except Exception as exc:
            log.error("keep-buying check failed: %s", exc)
    try:
        btc_price = round(price(), 2)
    except Exception:
        btc_price = ""
    price_text = f"${btc_price:,.0f}" if btc_price else "N/A"
    history = write_history(rows, signal, counts, btc_price)
    try:
        write_chart()
    except Exception as exc:
        log.error("chart failed: %s", exc)
    write_readme(rows, signal, counts, price_text, history)
    send_telegram(telegram_lines(rows, signal, counts, price_text))
    log.info("Done: %s", signal)


if __name__ == "__main__":
    main()
