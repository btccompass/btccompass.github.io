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


def cycles(chart):
    """A cycle runs from its first green BUY to the highest price before the next cycle.
    A BUY more than 2.5 years after the last cycle began starts a new one."""
    starts = []
    for i in chart.index[chart.sig == "BUY"]:
        if not starts or (chart.date[i] - chart.date[starts[-1]]).days > 913:
            starts.append(i)
    out = []
    for n, a in enumerate(starts):
        ongoing = n == len(starts) - 1
        part = chart.loc[a:(len(chart) if ongoing else starts[n + 1]) - 1]
        top = part.btc_price.idxmax()
        def point(i):
            return [chart.date[i].strftime("%Y-%m-%d"), round(chart.btc_price[i])]
        sells = chart.loc[a:top][lambda d: d.sig == "SELL"]
        out.append({"start": point(a), "top": point(top), "ongoing": ongoing,
                    "end": point(len(chart) - 1 if ongoing else top),
                    "firstSell": point(sells.index[0]) if len(sells) else None,
                    "bestSell": point(sells.btc_price.idxmax()) if len(sells) else None})
    return out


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
            "since": since, "cycles": cycles(chart), "value": v, "neutral": n, "risk": r, "na": na, "buyNeed": b.BUY_VOTES,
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
summary{-webkit-tap-highlight-color:transparent}
.val strong{display:block;font-size:17px}
.pill{display:inline-block;font-size:11px;font-weight:700;border-radius:10px;padding:2px 8px;color:var(--c);
background:color-mix(in srgb,var(--c) 16%,transparent)}
details{margin-top:4px}summary{font-size:12px;color:#969cab;cursor:pointer}
.warn{background:#4a3710;border-radius:12px;padding:10px 12px;margin-bottom:12px;font-size:13px;display:none}
.act{font-size:18px;font-weight:600;margin-top:2px}
.bar{height:12px;border-radius:6px;background:#2b303d;position:relative;margin-bottom:14px}
.bar i{display:block;height:100%;border-radius:6px;background:var(--c)}
.bar u{position:absolute;top:-4px;bottom:-4px;width:3px;background:#f2f3f5;border-radius:2px}
.chips{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:12px}
.chips button{border-radius:12px;padding:8px 4px;line-height:1.25}
.chips small{display:block;font-size:11px;font-weight:400;opacity:.75}
.facts{margin-top:10px}
.fact{display:flex;justify-content:space-between;gap:10px;padding:9px 0;border-top:1px solid #242835;font-size:14px}
.fact span:last-child{text-align:right}
.fact[data-i]{cursor:pointer}
.group{padding:0 16px}
.group>summary{list-style:none;display:flex;justify-content:space-between;align-items:center;padding:14px 0;color:#f2f3f5;font-size:15px}
.group>summary::-webkit-details-marker{display:none}
.group>summary b::after{content:" ▾";color:#969cab}
.group[open]>summary b::after{content:" ▴"}
.group .ind:first-of-type{border-top:1px solid #242835}
</style></head><body>
<div class="warn" id="stale">This reading is more than 2 days old. The daily update may have stopped.</div>
<h1 style="font-size:20px;text-align:center;margin-bottom:12px">🧭 BTC Compass</h1>
<div id="hero"></div>
<h2>Price and signals</h2>
<div class="card">
<div class="chips" id="tabs"></div>
<div class="read" id="read"></div>
<svg id="chart" viewBox="0 0 500 250"></svg>
<div class="key"><span><b style="background:#2fbf71"></b>Buy</span><span><b style="background:#ffa01f"></b>Keep buying</span><span><b style="background:#667085"></b>Stay out</span><span><b style="background:#ff5c61"></b>Sell</span></div>
<div class="facts" id="facts"></div>
<details><summary>About the past colours</summary><p class="muted">They apply today's rule to older data with 15 indicators (fewer in the early years). Nobody was shown these signals at the time.</p></details>
</div>
<h2>Why: the indicators</h2>
<div id="list"></div>
<p class="muted">Tap a group to open it. Free public data, including Coin Metrics Community (CC BY-NC 4.0). Not financial advice.</p>
<script>
const D=__DATA__;
const $=id=>document.getElementById(id), NAME={B:"BUY",K:"KEEP BUYING",H:"STAY OUT",S:"SELL"}, COL={B:"#2fbf71",K:"#ffa01f",H:"#667085",S:"#ff5c61"};
const money=v=>"$"+Math.round(v).toLocaleString("en-US");
const when=(s,o)=>new Date(s+"T12:00:00Z").toLocaleDateString("en-GB",o);
const day=s=>when(s,{day:"numeric",month:"short",year:"numeric"}), month=s=>when(s,{month:"short",year:"numeric"});
if(Date.now()-new Date(D.date+"T12:00:00Z")>2.5*864e5)$("stale").style.display="block";

const cls=D.signal==="NO DATA"?"NO":D.signal, total=D.items.length;
const act={BUY:"Good time to buy",KEEP:"Carry on with your regular buys",SELL:"Time to sell",HOLD:"Be out of the market","NO DATA":"Too much data is missing"}[D.signal];
const bar=(label,n,need,c)=>`<div class="${c}"><div class="row"><span>${label}</span><span><b>${n}</b> of ${total} · needs ${need}</span></div>
<div class="bar"><i style="width:${100*n/total}%"></i><u style="left:${100*need/total}%"></u></div></div>`;
$("hero").innerHTML=`<div class="card hero ${cls}"><div class="muted">${day(D.date)} · BTC ${money(D.price)}</div>
<div class="sig" style="${D.signal==="KEEP"||D.signal==="HOLD"?"font-size:42px":""}">${D.signal==="KEEP"?"KEEP BUYING":D.signal==="HOLD"?"STAY OUT":D.signal}</div><div class="act">${act}</div>
<div class="meter">${bar("Say cheap",D.value,D.buyNeed,"BUY")}${bar("Say expensive",D.risk,D.sellNeed,"SELL")}</div></div>`;

const yr=s=>s.slice(0,4);
const views=D.cycles.map((c,i)=>({label:c.ongoing?"Now":`Cycle ${i+1}`,sub:c.ongoing?`since ${month(c.start[0])}`:`${yr(c.start[0])}–${yr(c.top[0])}`,from:c.start[0],to:c.end[0],c}));
views.push({label:"Everything",sub:`${yr(D.series[0][0])}–${yr(D.date)}`,from:"0",to:"9",c:null});
let view=[];
const fact=(a,b,extra="")=>`<div class="fact" ${extra}><span class="muted">${a}</span><span>${b}</span></div>`;
const below=(p,top)=>Math.round(100*(1-p/top));
function facts(v){
  const c=v.c;
  if(!c){$("facts").innerHTML=D.cycles.map((c,i)=>fact(c.ongoing?"Now":`Cycle ${i+1} ›`,
      c.ongoing?`first BUY ${money(c.start[1])}`:`${money(c.start[1])} → ${money(c.top[1])}`,`data-i="${i}"`)).join("");
    $("facts").querySelectorAll("[data-i]").forEach(el=>el.onclick=()=>draw(+el.dataset.i));return;}
  const sell=(p)=>p?`${money(p[1])} · ${month(p[0])}<br><span class="muted">${below(p[1],c.top[1])?below(p[1],c.top[1])+"% under the top":"right at the top"}</span>`:"none";
  $("facts").innerHTML=fact("First BUY",`${money(c.start[1])} · ${month(c.start[0])}`)+
    fact(c.ongoing?"Highest since":"Top price",`${money(c.top[1])} · ${month(c.top[0])}`)+
    (c.ongoing?fact("Today",money(D.price)):fact("Price rose",`${(c.top[1]/c.start[1]).toFixed(c.top[1]/c.start[1]<10?1:0)}×`))+
    fact("First SELL",sell(c.firstSell))+(c.bestSell&&c.bestSell[0]!==c.firstSell[0]?fact("Highest SELL",sell(c.bestSell)):"");
}
function draw(t){
  const v=views[t];
  [...$("tabs").children].forEach((b,i)=>b.className=i===t?"on":"");
  view=D.series.filter(r=>r[0]>=v.from&&r[0]<=v.to);
  const p=view.map(r=>r[1]), lo=Math.min(...p), hi=Math.max(...p), n=view.length;
  const log=hi/lo>20, f=x=>log?Math.log(x):x;
  const X=i=>8+i*484/Math.max(n-1,1), Y=x=>30+(f(hi)-f(x))*190/((f(hi)-f(lo))||1);
  let out="", i=0;
  while(i<n-1){ let j=i+1; while(j<n-1&&view[j+1][2]===view[i+1][2])j++;
    const s=view[i+1][2];
    out+=`<polyline fill="none" stroke="${COL[s]}" stroke-width="${s==="H"?1.8:3.6}" stroke-linejoin="round" stroke-linecap="round" points="${view.slice(i,j+1).map((r,k)=>X(i+k)+","+Y(r[1])).join(" ")}"/>`; i=j; }
  const tag=(k,text,y)=>{const x=X(k), a=x<130?"start":x>370?"end":"middle";
    return `<circle cx="${x}" cy="${Y(view[k][1])}" r="6" fill="#f2f3f5" stroke="#0d0f14" stroke-width="2"/><text x="${x}" y="${y}" text-anchor="${a}" fill="#f2f3f5" font-size="17" font-weight="600">${text}</text>`;};
  const top=p.indexOf(hi);
  if(v.c){out+=tag(0,`First BUY ${money(view[0][1])}`,Y(view[0][1])<120?18:244)+(top?tag(top,`${v.c.ongoing?"High":"Top"} ${money(hi)}`,18):"");}
  else{out+=tag(top,`Top ${money(hi)}`,18)+`<text x="8" y="244" fill="#969cab" font-size="15">${log?"Early years stretched so you can see them":""}</text>`;}
  out+=`<line id="cur" y1="24" y2="226" stroke="#f2f3f5" stroke-width="1" opacity="0"/><circle id="dot" r="6" opacity="0"/>`;
  $("chart").innerHTML=out; show(n-1,false); facts(v);
  $("chart").onpointermove=$("chart").onpointerdown=e=>{
    const box=$("chart").getBoundingClientRect(), k=Math.max(0,Math.min(n-1,Math.round(((e.clientX-box.left)*500/box.width-8)*(n-1)/484)));
    show(k,true); $("cur").setAttribute("x1",X(k)); $("cur").setAttribute("x2",X(k)); $("cur").setAttribute("opacity",.6);
    for(const [a,val] of [["cx",X(k)],["cy",Y(view[k][1])],["fill",COL[view[k][2]]],["opacity",1]])$("dot").setAttribute(a,val); };
}
function show(k,touched){const r=view[k];$("read").innerHTML=touched?`<b>${day(r[0])}</b> · ${money(r[1])} · <b style="color:${r[2]==="H"?"#aab1c0":COL[r[2]]}">${NAME[r[2]]}</b>`:'<span class="muted">Slide your finger on the chart to see any day</span>';}
views.forEach((v,i)=>{const b=document.createElement("button");b.innerHTML=`${v.label}<small>${v.sub}</small>`;b.onclick=()=>draw(i);$("tabs").appendChild(b);});
draw(views.length-1);

const PILL={"1":["BUY","CHEAP"],"0":["HOLD","IN BETWEEN"],"-1":["SELL","EXPENSIVE"],"null":["NO","NO DATA"]};
[...new Set(D.items.map(i=>i.cat))].forEach(cat=>{
  const items=D.items.filter(i=>i.cat===cat), count=s=>items.filter(i=>i.score===s).length;
  const tally=[[1,"BUY","cheap"],[0,"HOLD","in between"],[-1,"SELL","expensive"],[null,"NO","no data"]].filter(t=>count(t[0])).map(([s,c,w])=>`<span class="pill ${c}">${count(s)} ${w}</span>`).join(" ");
  $("list").insertAdjacentHTML("beforeend",`<details class="card group"><summary><b>${cat}</b><span>${tally}</span></summary>`+items.map(i=>{
    const [c,t]=PILL[String(i.score)];
    return `<div class="ind"><div><b>${i.name}</b><div class="muted">${i.plain}</div><div class="muted">${i.flip?"⚡ Close to changing · ":""}Cheap ${i.buy.replace("<","&lt;")} · Expensive ${i.sell.replace("<","&lt;")}</div></div>
<div class="val"><strong>${i.shown}</strong><span class="pill ${c}">${t}</span></div></div>`}).join("")+"</details>");});
</script>
</body></html>
"""

if __name__ == "__main__":
    text = TEMPLATE.replace("__DATA__", json.dumps(payload()).replace("</", "<\\/"))
    with open("index.html", "w", encoding="utf-8") as f:
        f.write(text)
