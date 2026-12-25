"""Builds the phone-friendly dashboard (index.html) from the saved CSV files. No downloads."""
import json
import pandas as pd
import consensus_bot as b

PLAIN = {
    "mvrv": "Market price vs what holders paid", "nupl": "Unrealised profit across the network",
    "puell": "Miner income vs its yearly average",
    "mayer": "Price vs 200-day average",
    "wma200": "Price above or below 200-week average", "ma2y": "Price vs 2-year average",
    "ahr999": "Long-term accumulation gauge", "rsi_d": "Daily momentum", "rsi_w": "Weekly momentum",
    "pi": "Cycle-top moving averages", "dom": "Bitcoin's share of all crypto",
    "alt": "How many altcoins beat bitcoin", "cbbi": "Combined bull-run index",
    "spx": "Bitcoin vs US stocks, 90 days", "fng": "Market mood",
    "m2": "US money supply growth", "dxy": "US dollar strength"}


def payload():
    hist = pd.read_csv("signal_history.csv")
    last = hist.iloc[-1]
    items = []
    for cat, key, name, _, vop, vlv, rop, rlv, fmt, tol in b.INDICATORS:
        x = last.get(key)
        item = {"cat": cat, "name": name.rstrip("*"), "plain": PLAIN[key], "score": None, "shown": "No data",
                "flip": False, "buy": f"{vop} {fmt.format(vlv)}", "sell": f"{rop} {fmt.format(rlv)}"}
        if pd.notna(x):
            item["shown"] = fmt.format(x)
            item["score"] = 1 if b.compare(x, vop, vlv) else -1 if b.compare(x, rop, rlv) else 0
            item["flip"] = bool(any(abs(x - t) <= (tol if tol is not None else 0.05 * abs(t))
                                    for t in (vlv, rlv)))
        items.append(item)
    v, n, r, na = (int(last[c]) for c in ("value", "neutral", "risk", "na"))
    b.CHART_START = "2000-01-01"  # the app shows the whole history
    chart = b.chart_data()
    series = [[d.strftime("%Y-%m-%d"), round(p), s[0]]
              for d, p, s in zip(chart.date, chart.btc_price, chart.sig)]
    signal = "NO DATA" if na > 9 else chart.sig.iloc[-1]
    buys = chart.date[chart.sig == "BUY"]
    since = buys.iloc[-1].strftime("%Y-%m-%d") if len(buys) else None
    return {"date": str(last.date_utc), "price": float(last.btc_price), "signal": signal,
            "since": since, "value": v, "neutral": n, "risk": r, "na": na, "buyNeed": b.BUY_VOTES,
            "sellNeed": b.SELL_VOTES, "items": items, "series": series}


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>BTC Compass</title>
<meta name="theme-color" content="#0d0f14">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black">
<meta name="apple-mobile-web-app-title" content="BTC Compass">
<link rel="apple-touch-icon" href="icon-180.png">
<link rel="manifest" href="manifest.webmanifest">
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0d0f14;color:#f2f3f5;font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
padding:calc(16px + env(safe-area-inset-top)) 14px 40px;max-width:560px;margin:auto}
.BUY{--c:#2fbf71}.KEEP{--c:#ffa01f}.SELL{--c:#ff5c61}.HOLD{--c:#aab1c0}.NO{--c:#8b909a}
.card{background:#171a22;border:1px solid #242835;border-radius:18px;padding:16px;margin-bottom:12px}
.hero{text-align:center;background:radial-gradient(120% 100% at 50% 0,color-mix(in srgb,var(--c) 28%,#171a22),#171a22 70%)}
.muted{color:#969cab;font-size:13px}
.price{font-size:22px;font-weight:600;margin-top:2px}
.sig{font-size:64px;font-weight:800;letter-spacing:2px;color:var(--c);line-height:1.15;margin-top:8px}
.meter{margin-top:14px;text-align:left}
.row{display:flex;justify-content:space-between;font-size:13px;margin-bottom:5px}
.dots{display:flex;gap:3px;margin-bottom:12px}
.dots i{flex:1;height:10px;border-radius:3px;background:#2b303d}
.dots i.on{background:var(--c)}
.dots i.need{box-shadow:4px 0 0 -2px #f2f3f5}
h2{font-size:13px;text-transform:uppercase;letter-spacing:1px;color:#969cab;margin:20px 4px 8px}
.tabs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:10px}
button{font:inherit;color:#969cab;background:#222632;border:0;border-radius:20px;padding:7px 14px}
button.on{background:#f2f3f5;color:#0d0f14;font-weight:600}
svg{display:block;width:100%;touch-action:pan-y}
.read{font-size:13px;min-height:20px;margin-bottom:6px}
.key span{margin-right:12px;font-size:12px;color:#969cab}
.key b{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:5px}
.ind{display:flex;justify-content:space-between;gap:10px;padding:12px 0;border-top:1px solid #242835}
.ind:first-child{border-top:0}
.ind .muted{font-size:12px}
.val{text-align:right;white-space:nowrap}
.val strong{display:block;font-size:17px}
.pill{display:inline-block;font-size:11px;font-weight:700;border-radius:10px;padding:2px 8px;color:var(--c);
background:color-mix(in srgb,var(--c) 16%,transparent)}
details{margin-top:4px}summary{font-size:12px;color:#969cab;cursor:pointer}
.warn{background:#4a3710;border-radius:12px;padding:10px 12px;margin-bottom:12px;font-size:13px;display:none}
</style></head><body>
<div class="warn" id="stale">This reading is more than 2 days old. The daily update may have stopped.</div>
<h1 style="font-size:20px;text-align:center;margin-bottom:12px">🧭 BTC Compass</h1>
<div id="hero"></div>
<div class="card">
<div class="tabs" id="tabs"></div><div class="read" id="read"></div><svg id="chart" viewBox="0 0 500 270"></svg>
<div class="key"><span><b style="background:#2fbf71"></b>Buy</span><span><b style="background:#ffa01f"></b>Keep buying</span><span><b style="background:#667085"></b>Hold</span><span><b style="background:#ff5c61"></b>Sell</span></div>
<p class="muted" style="margin-top:8px">Past colours apply today's rule to older data with 15 indicators. Fewer existed in the early years.</p>
</div>
<div id="list"></div>
<p class="muted">BTC Dominance, on-chain and market data from free public sources; Coin Metrics Community (CC BY-NC 4.0). Not financial advice.</p>
<script>
const D=__DATA__;
const $=id=>document.getElementById(id), NAME={B:"BUY",K:"KEEP BUYING",H:"HOLD",S:"SELL"}, COL={B:"#2fbf71",K:"#ffa01f",H:"#667085",S:"#ff5c61"};
const money=v=>"$"+Math.round(v).toLocaleString("en-US");
const day=s=>new Date(s+"T12:00:00Z").toLocaleDateString("en-GB",{day:"numeric",month:"short",year:"numeric"});
if(Date.now()-new Date(D.date+"T12:00:00Z")>2.5*864e5)$("stale").style.display="block";
const cls=D.signal==="NO DATA"?"NO":D.signal;
const why={KEEP:`Keep buying: the last BUY was ${D.since?day(D.since):""} and there has been no SELL since.`,BUY:`${D.value} indicators say cheap. BUY needs ${D.buyNeed}.`,SELL:`${D.risk} indicators say risky. SELL needs ${D.sellNeed}.`,
HOLD:"Not enough votes for BUY or SELL.","NO DATA":"Too many indicators are missing."}[D.signal];
const dots=(n,need,c)=>`<div class="dots ${c}">`+Array.from({length:D.items.length},(_,i)=>`<i class="${i<n?"on":""} ${i==need-1?"need":""}"></i>`).join("")+"</div>";
$("hero").innerHTML=`<div class="card hero ${cls}"><div class="muted">${day(D.date)}</div><div class="price">BTC ${money(D.price)}</div>
<div class="sig" style="${D.signal==="KEEP"?"font-size:42px":""}">${D.signal==="KEEP"?"KEEP BUYING":D.signal}</div><div>${why}</div><div class="meter">
<div class="row"><span>Buy votes</span><span><b>${D.value}</b> of ${D.buyNeed} needed</span></div>${dots(D.value,D.buyNeed,"BUY")}
<div class="row"><span>Sell votes</span><span><b>${D.risk}</b> of ${D.sellNeed} needed</span></div>${dots(D.risk,D.sellNeed,"SELL")}
<div class="muted">${D.neutral} neutral${D.na?` · ${D.na} without data`:""}</div></div></div>`;

const ago=days=>new Date(Date.parse(D.date+"T12:00:00Z")-days*864e5).toISOString().slice(0,10);
const RANGES={"All":"0","5 years":ago(1826),"Since 2022":"2022-01-01","1 year":ago(365),"90 days":ago(90),"30 days":ago(30)};
let view=[];
function draw(label){
  view=D.series.filter(r=>r[0]>=RANGES[label]);
  [...$("tabs").children].forEach(t=>t.className=t.textContent===label?"on":"");
  const p=view.map(r=>r[1]), lo=Math.min(...p), hi=Math.max(...p), n=view.length;
  const log=hi/lo>20, f=v=>log?Math.log(v):v;   // long ranges need a log scale
  const X=i=>4+i*450/Math.max(n-1,1), Y=v=>18+(f(hi)-f(v))*190/((f(hi)-f(lo))||1);
  let out=`<text x="4" y="14" fill="#969cab" font-size="18">High ${money(hi)}</text><text x="4" y="229" fill="#969cab" font-size="18">Low ${money(lo)}</text><text x="454" y="229" text-anchor="end" fill="#969cab" font-size="14">${view[0][0].slice(0,4)} – ${view[n-1][0].slice(0,4)}${log?" · log scale":""}</text>`;
  let i=0;
  while(i<n-1){ let j=i+1; while(j<n-1&&view[j+1][2]===view[i+1][2])j++;
    const s=view[i+1][2];
    out+=`<polyline fill="none" stroke="${COL[s]}" stroke-width="${s==="H"?1.6:3.2}" stroke-linejoin="round" stroke-linecap="round" points="${view.slice(i,j+1).map((r,k)=>X(i+k)+","+Y(r[1])).join(" ")}"/>`; i=j; }
  [["B",234,"BUY"],["S",252,"SELL"]].forEach(([s,y,t])=>{
    out+=`<rect x="4" y="${y}" width="454" height="14" rx="3" fill="#20242f"/>`;
    view.forEach((r,k)=>{if(r[2]===s||(s==="B"&&r[2]==="K"))out+=`<rect x="${X(k)-.8}" y="${y}" width="${Math.max(1.6,450/n)}" height="14" fill="${COL[r[2]]}"/>`});
    out+=`<text x="498" y="${y+12}" text-anchor="end" fill="#969cab" font-size="14">${t}</text>`;});
  out+=`<line id="cur" y1="14" y2="266" stroke="#f2f3f5" stroke-width="1" opacity="0"/><circle id="dot" r="5" fill="${COL[view[n-1][2]]}" cx="${X(n-1)}" cy="${Y(view[n-1][1])}"/>`;
  $("chart").innerHTML=out; show(n-1,false);
  $("chart").onpointermove=$("chart").onpointerdown=e=>{
    const box=$("chart").getBoundingClientRect(), k=Math.max(0,Math.min(n-1,Math.round(((e.clientX-box.left)*500/box.width-4)*(n-1)/450)));
    show(k,true); $("cur").setAttribute("x1",X(k)); $("cur").setAttribute("x2",X(k)); $("cur").setAttribute("opacity",.6);
    $("dot").setAttribute("cx",X(k)); $("dot").setAttribute("cy",Y(view[k][1])); $("dot").setAttribute("fill",COL[view[k][2]]); };
}
function show(k,touched){const r=view[k];$("read").innerHTML=`<b>${day(r[0])}</b> · ${money(r[1])} · <b style="color:${r[2]==="H"?"#aab1c0":COL[r[2]]}">${NAME[r[2]]}</b>`+(touched?"":' <span class="muted">· drag on chart</span>');}
Object.keys(RANGES).forEach(l=>{const t=document.createElement("button");t.textContent=l;t.onclick=()=>draw(l);$("tabs").appendChild(t);});
draw("Since 2022");

const PILL={"1":["BUY","BUY"],"0":["HOLD","NEUTRAL"],"-1":["SELL","SELL"],"null":["NO","NO DATA"]};
[...new Set(D.items.map(i=>i.cat))].forEach(cat=>{
  $("list").insertAdjacentHTML("beforeend",`<h2>${cat}</h2><div class="card" style="padding:4px 16px">`+D.items.filter(i=>i.cat===cat).map(i=>{
    const [c,t]=PILL[String(i.score)];
    return `<div class="ind"><div><b>${i.name}</b><div class="muted">${i.plain}</div>
<details><summary>${i.flip?"⚡ Close to changing · ":""}When it votes</summary><div class="muted">Buy ${i.buy.replace("<","&lt;")} · Sell ${i.sell.replace("<","&lt;")}</div></details></div>
<div class="val"><strong>${i.shown}</strong><span class="pill ${c}">${t}</span></div></div>`}).join("")+"</div>");});
</script></body></html>
"""

if __name__ == "__main__":
    text = TEMPLATE.replace("__DATA__", json.dumps(payload()).replace("</", "<\\/"))
    text = text.replace("BTC Dominance, on-chain and market data from free public sources;", "Free public data, including")
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(text)
