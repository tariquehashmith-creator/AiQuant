import {useState} from "react"
import {Area,AreaChart,CartesianGrid,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts"
import {ArrowUpRight,ChevronRight,ShieldCheck} from "lucide-react"
import {inr,Model,ratio,stamp,usd} from "./model"

export function Overview({data:d}:{data:Model}){
  const [drawdown,change]=useState(false)
  const a=d.current
  const latest=d.runs[0]
  const seed=a?+a.capital*100:0
  let peak=seed
  const curve=d.history.map(h=>{
    peak=Math.max(peak,h.equity)
    return {day:h.day,value:drawdown?100*(h.equity/peak-1):h.equity/100}
  })
  const sectors:Record<string,number>={}
  if(a)for(const s of d.screen){
    const value=(a.positions[s.symbol]||0)*s.close
    if(value)sectors[s.sector]=(sectors[s.sector]||0)+value
  }
  const signal=d.reviews.find(r=>r.decisions?.length)
  return <section className="oq-view">
    <div className="oq-row oq-title"><div><small>CONTROL CENTER / OVERVIEW</small><h1>{a?.name||"Investment overview"}</h1>
      <p>{a?"Synthetic portfolio · "+(a.day||"First session pending")+" · "+(a.running?a.mode+" schedule":a.mode&&a.mode!=="Manual"?"Paused":"Manual sessions"):"Set up a paper portfolio to start tracking exposure and performance."}</p></div>
      <a className="oq-primary" href={a?"/operations#automation":"/paper"}>{a?"Manage automation":"Set up portfolio"} <ArrowUpRight size={16}/></a>
    </div>
    {a&&(a.halt||a.risk||!a.matched||!a.fresh)&&<a href="/paper" className="oq-warning">{a.halt||a.risk||"Review price freshness and reconciliation"} · Inspect portfolio →</a>}
    {d.trial&&<a className="oq-box oq-row" href={"/trials?trial="+d.trial.id}>
      <b>Trial Center · {d.trial.name}</b><span>{d.trial.state} · {d.trial.completed}/60 sessions</span>
      {d.trial.metrics&&<span>Astra gap {inr(d.trial.metrics.Astra.equity-d.trial.metrics.Baseline.equity)}</span>}<ArrowUpRight size={16}/></a>}
    <div className="oq-grid metrics7">
      {[[ "Portfolio value",a?inr(a.equity):"—",a?ratio((a.equity/seed-1)*100)+" since inception":"No account"],
        ["Session P&L",inr(latest?.summary?.change),latest?.summary?.day||"Awaiting first close"],
        ["Invested",a?ratio(100*(1-a.cash/a.equity)):"—",a?Object.keys(a.positions).length+" companies":"No positions"],
        ["Drawdown",a?ratio(100*(1-a.equity/a.peak)):"—","8% review threshold"]].map(([name,value,note])=>
        <div className="oq-box" key={name}><p>{name}</p><strong>{value}</strong><p>{note}</p></div>)}
    </div>
    <div className="oq-grid wide7">
      <div className="oq-box">
        <div className="oq-row"><h2>Portfolio performance</h2>
          <div className="oq-row">{["Equity","Drawdown"].map((x,i)=><button key={x} className="tab" aria-pressed={drawdown===!!i} onClick={()=>change(!!i)}>{x}</button>)}</div></div>
        {curve.length?<div style={{height:225,marginTop:15}}><ResponsiveContainer height="100%" width="100%" minWidth={0}><AreaChart data={curve} margin={{top:12,left:0,right:18}}>
          <defs><linearGradient id="trend7" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="var(--mint)" stopOpacity=".32"/><stop offset="100%" stopColor="var(--mint)" stopOpacity=".02"/></linearGradient></defs>
          <CartesianGrid vertical={false} stroke="var(--line)" strokeDasharray="4 5"/>
          <XAxis dataKey="day" tick={{fill:"var(--muted)",fontSize:11}} minTickGap={26} tickLine={false} axisLine={false}/>
          <YAxis width={93} domain={["auto","auto"]} tick={{fill:"var(--muted)",fontSize:11}} axisLine={false} tickLine={false}
            tickFormatter={v=>drawdown?ratio(v):"₹"+Number(v).toLocaleString("en-IN",{maximumFractionDigits:2})}/>
          <Tooltip contentStyle={{background:"var(--card7)",border:"1px solid var(--line)"}} formatter={v=>drawdown?ratio(Number(v)):inr(Number(v)*100)}/>
          <Area dataKey="value" name={drawdown?"Drawdown":"Equity"} type="linear" dot={curve.length<=12} strokeWidth={2} stroke={drawdown?"#ec9960":"var(--mint)"} fill="url(#trend7)" isAnimationActive={false}/>
        </AreaChart></ResponsiveContainer></div>:<div className="oq-empty"><ShieldCheck size={32}/><b>Waiting for the first simulated close</b><p>Each settled session adds a point to this chart.</p><a className="good" href="/paper">Open portfolio →</a></div>}
      </div>
      <div className="oq-box"><h2>Sector exposure</h2><p>Share of portfolio value</p>
        {a?Object.entries({...sectors,Cash:a.cash}).map(([name,n])=><div className="oq-alloc" key={name}>
          <div className="oq-row">{name}<b>{ratio(100*n/a.equity)}</b></div>
          <div className="oq-track"><div style={{width:ratio(100*n/a.equity),background:name==="Cash"?"#879cbb":"var(--mint)"}}/></div></div>):
          <div className="oq-empty"><b>Mandate limits</b><p>Up to 10% per issuer and 25% per sector. Unused capital stays in cash.</p></div>}
      </div>
    </div>
    <div className="oq-grid triple7">
      <div className="oq-box"><a className="oq-row" href="/operations#watch"><h2>Leading signals</h2><ChevronRight size={16}/></a>
        {d.screen[0]?.rank?d.screen.slice(0,5).map(s=><a className="oq-item" href={"/operations?symbol="+s.symbol+"#watch"} key={s.symbol}>
          <b>{s.symbol}</b><p>{s.sector}</p><b className={s.momentum<0?"bad":"good"}>{ratio(s.momentum)}</b></a>):<p>Rankings appear after the first fresh session.</p>}
        <p>Trailing 60 sessions · synthetic</p></div>
      <div className="oq-box"><h2>Latest decisions</h2>
        {signal?signal.decisions.slice(0,4).map(s=><div className="oq-item" key={s.symbol}><b>{s.symbol}</b><p>{s.verdict}</p>{s.weight}%</div>):
          <p>{d.reviews[0]?.status||"Awaiting review"}. The committee runs on approved hybrid review days.</p>}
        <a className="good" href="/operations#history">Open decision journal →</a></div>
      <div className="oq-box"><h2>Operations</h2>
        <div className="oq-item">Next run <p>{stamp(a?.due)}</p></div>
        <div className="oq-item">Backup <p>{d.backups[0]?.status||"No archive yet"}</p></div>
        <div className="oq-item">Simulated today <p>{usd(d.budget.today)}</p></div>
        <div className="oq-item">Provider spend <p>{usd(Number(d.actual)*100)}</p></div>
        <a className="good" href="/operations#alerts">{d.unread} unread notifications →</a>
      </div>
    </div>
  </section>
}
