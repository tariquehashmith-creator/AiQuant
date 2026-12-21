import {useState} from "react"
import {CartesianGrid,Line,LineChart,ResponsiveContainer,Tooltip,XAxis,YAxis} from "recharts"
import {ArrowUpRight,GitCompareArrows} from "lucide-react"
import {Detail,sides} from "./model"
import {inr,ratio,usd} from "../operations/model"

export function PairTable({rows}:{rows:(string|number)[][]}){
  return <div className="tr-table"><table><thead><tr><th>Measure</th><th>Baseline</th><th>Astra</th></tr></thead>
    <tbody>{rows.map(([name,a,b])=><tr key={name}><td>{name}</td><td>{a}</td><td>{b}</td></tr>)}</tbody></table></div>
}

const colors=["var(--baseline8)","var(--mint)"]
export function Chart({d,initial="Equity"}:{d:Detail,initial?:string}){
  const [field,choose]=useState(initial)
  const data=d.days.map(({step,day,metrics})=>{
    const value=(m:typeof metrics.Astra)=>field==="Equity"?m.equity/100:field==="Drawdown"?-m.drawdown:m.exposure
    return {n:step+1,day,Baseline:value(metrics.Baseline),Astra:value(metrics.Astra)}
  })
  const cash=field==="Equity"
  return <section className="oq-box tr-chart"><div className="oq-row"><h2>Portfolio comparison</h2>
    <div className="tr-tabs">{["Equity","Drawdown","Exposure"].map(x=><button key={x} aria-pressed={field===x} onClick={()=>choose(x)}>{x}</button>)}</div></div>
    <div className="tr-key">{sides.map((s,i)=><span key={s}><i style={{background:colors[i]}}/>{s}</span>)}</div>
    {data.length?<div style={{height:254}}><ResponsiveContainer width="100%" height="100%" minWidth={0}>
      <LineChart data={data} syncId="paired" margin={{left:0,right:18,top:12,bottom:0}}>
        <CartesianGrid stroke="var(--line)" vertical={false} strokeDasharray="3 5"/>
        <XAxis dataKey="n" tick={{fill:"var(--muted)",fontSize:11}} tickLine={false} axisLine={false} minTickGap={18}/>
        <YAxis width={cash?90:55} tick={{fill:"var(--muted)",fontSize:11}} axisLine={false} tickLine={false}
          domain={["auto","auto"]} tickFormatter={n=>cash?"₹"+Number(n).toLocaleString("en-IN",{maximumFractionDigits:1}):Number(n).toFixed(1)+"%"}/>
        <Tooltip labelFormatter={n=>"Session "+n+" · "+(data[Number(n)-1]?.day||"")} contentStyle={{background:"var(--card7)",border:"1px solid var(--line)",borderRadius:10}}
          formatter={v=>cash?inr(Number(v)*100):ratio(Number(v))}/>
        {sides.map((s,i)=><Line key={s} dataKey={s} stroke={colors[i]} dot={data.length<10} strokeWidth={2.4} isAnimationActive={false}/>)}
      </LineChart></ResponsiveContainer></div>:<div className="oq-empty"><GitCompareArrows/><b>Waiting for the first pair of closes</b>
      <p>Each session adds one point to both curves.</p></div>}
  </section>
}

export function Overview({d,go}:{d:Detail,go:(i:number)=>void}){
  const r=d.report, gap=r.Astra.equity-r.Baseline.equity, day=d.days.at(-1)
  const moves=d.interventions.filter(x=>x.verdict!=="Accept")
  const week=d.weeks.at(-1)
  return <>
    <div className="oq-grid triple7 tr-kpis">{sides.map((s,i)=><div key={s} className="oq-box">
      <div className="oq-row"><span><i style={{background:colors[i]}}/>{s}</span><span>{ratio(r[s].change)}</span></div>
      <strong>{inr(r[s].equity)}</strong><p>{inr(d.accounts[s].cash)} cash · {r[s].fills} fills</p></div>)}
      <div className="oq-box"><div className="oq-row"><span>Astra − Baseline</span><GitCompareArrows size={17}/></div>
      <strong className={gap<0?"tr-down":"tr-up"}>{gap>0?"+":""}{inr(gap)}</strong><p>{(r.Astra.change-r.Baseline.change).toFixed(3)} percentage points</p></div>
    </div>
    <div className="oq-grid wide7"><Chart d={d}/><div className="oq-box"><div className="oq-row"><h2>Session health</h2><button className="tr-link" onClick={()=>go(3)}>Risk <ArrowUpRight size={14}/></button></div>
      {[["Market phase",day?.phase||"Pending"],["Last scenario",day?.scenario||"Pending"],["Ledgers",d.integrity?"Review required":"Matched"],
       ["Committee changes",moves.length],["Research spend",usd(r.Astra.cost)+" simulated"],["Provider spend","$0.00"]].map(([k,v])=>
        <div className="oq-item" key={k}><span>{k}</span><b>{v}</b></div>)}
    </div></div>
    <div className="oq-grid tr-two"><div className="oq-box"><div className="oq-row"><h2>Weekly research</h2><button className="tr-link" onClick={()=>go(4)}>All reviews →</button></div>
      {week?<><h3>Week {week.week} · {inr(week.gap)} gap</h3><p>{week.Astra.analysis}</p>
        <p>{d.candidates.find(x=>x.step===week.week*5-1)?.hypothesis}</p></>:<p>The first review runs after session five.</p>}</div>
      <div className="oq-box"><div className="oq-row"><h2>Recent activity</h2><button className="tr-link" onClick={()=>go(5)}>Timeline →</button></div>
      {d.events.slice(0,3).map(e=><div className="oq-item" key={e.id}><b>{e.kind}</b><p>{e.note}</p></div>)}</div></div>
  </>
}

export function Performance({d}:{d:Detail}){
  const r=d.report
  return <><Chart d={d}/><Chart d={d} initial="Drawdown"/>
    <div className="oq-grid tr-two"><section className="oq-box"><h2>Trading metrics</h2><PairTable rows={[
      ["Net return",...sides.map(s=>ratio(r[s].change))],["Net result",...sides.map(s=>inr(r[s].net))],
      ["Peak drawdown",...sides.map(s=>ratio(r[s].drawdown))],["Daily volatility",...sides.map(s=>ratio(r[s].volatility))],
      ["Gross turnover",...sides.map(s=>ratio(r[s].turnover))],["Trading fees",...sides.map(s=>inr(r[s].fees))],
      ["Fills",...sides.map(s=>r[s].fills)],["Abstentions",...sides.map(s=>r[s].abstentions)],
      ["Reliable sessions",...sides.map(s=>r[s].reliable)],["Simulated cost",...sides.map(s=>usd(r[s].cost))]
    ]}/></section><section className="oq-box"><h2>Net change by market phase</h2><p>Includes trading costs. The active phase updates at each close.</p>
      <PairTable rows={r.phases.map(p=>[p.phase,...sides.map(s=>inr(p[s]))])}/></section></div></>
}
