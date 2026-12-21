import {useState} from "react"
import {ResponsiveContainer,CartesianGrid,XAxis,YAxis,Line,Tooltip,LineChart,BarChart,Bar,Area,AreaChart} from "recharts"
import {Run,Report,Values,fmt,caption} from "./model"

const palette=["#6ce2cc","#8eafff","#f7bc73","#cb9cf8"]
function Plot({title,data,keys,axis="day",kind="line"}:{title:string,data:object[],keys:string[],axis?:string,kind?:string}){
  const [muted,hide]=useState<string[]>([])
  const Chart=kind==="bar"?BarChart:kind==="area"?AreaChart:LineChart
  return <div className="plot">
    <div className="labrow"><h3 className="mr-auto">{title}</h3>{keys.map((k,i)=>
      <button key={k} aria-pressed={!muted.includes(k)} className="legend" style={{color:palette[i%4]}}
        onClick={()=>hide(muted.includes(k)?muted.filter(s=>s!==k):[...muted,k])}>● {k}</button>)}</div>
    <div style={{height:215,width:"100%",minWidth:0}}>
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <Chart data={data} margin={{top:12,right:14,bottom:6,left:0}}>
          <CartesianGrid vertical={false} stroke="#223545" strokeDasharray="3 6"/>
          <XAxis dataKey={axis} minTickGap={32} tick={{fill:"#9caebb",fontSize:11}} tickLine={false}/>
          <YAxis width={65} tick={{fill:"#9caebb",fontSize:11}} axisLine={false} tickLine={false}
            domain={kind==="line"?["auto","auto"]:undefined} tickFormatter={n=>Number(n).toLocaleString("en",{notation:"compact"})}/>
          <Tooltip contentStyle={{background:"#10202e",border:"1px solid #344454",borderRadius:9}} cursor={{stroke:"#385569",fill:"#1c3041"}}
            formatter={n=>fmt(Number(n))}/>
          {keys.map((key,i)=>kind==="bar"?
            <Bar key={key} dataKey={key} hide={muted.includes(key)} fill={palette[i%4]} isAnimationActive={false} radius={[3,3,0,0]}/>:
            kind==="area"?<Area key={key} dataKey={key} hide={muted.includes(key)} stroke="#ff977c" fill="#a94537" isAnimationActive={false}/>:
            <Line key={key} dataKey={key} hide={muted.includes(key)} stroke={palette[i%4]} strokeWidth={1.8} dot={false} isAnimationActive={false}/>)}
        </Chart>
      </ResponsiveContainer>
    </div>
  </div>
}

function Heat({values,title}:{values:{row:string,column:string,value:number}[],title:string}){
  const [hover,show]=useState("")
  const columns=Array.from(new Set(values.map(v=>v.column)))
  const rows=Array.from(new Set(values.map(v=>v.row)))
  return <div className="plot"><h3>{title}</h3><p>{hover||"Select a cell for its return."}</p>
    <div className="overflow-auto"><table className="heat"><thead><tr><th></th>{columns.map(k=><th key={k}>{k}</th>)}</tr></thead>
      <tbody>{rows.map(r=><tr key={r}><th>{r}</th>{columns.map(c=>{
        const v=values.find(x=>x.row===r&&x.column===c)?.value
        if(v==null)return <td key={c}>—</td>
        const msg=r+" · "+c+" · "+fmt(v)+"%"
        return <td key={c}><button title={msg} onMouseEnter={()=>show(msg)} onClick={()=>show(msg)}
          style={{background:(v>=0?"rgba(49,199,166,":"rgba(225,106,83,")+Math.min(.85,.11+Math.abs(v)/25)+")"}}>{v.toFixed(1)}</button></td>
      })}</tr>)}</tbody></table></div></div>
}

export function Metrics({fields}:{fields:Values}){
  return <div className="labgrid labnums">{Object.entries(fields).map(([k,v])=><div key={k}><p>{k}</p><strong>{fmt(v)}</strong></div>)}</div>
}

function Ledger({report}:{report:Report}){
  const [filter,set]=useState(""),[offset,go]=useState(0)
  const all=report.orders.filter(o=>[o.symbol,o.status,o.reason,o.side].join(" ").toLowerCase().includes(filter.toLowerCase()))
  return <section className="panel">
    <div className="labrow"><h2 className="mr-auto">Order ledger</h2>
      <input aria-label="Filter orders" placeholder="Symbol, status or reason" value={filter} onChange={e=>{set(e.target.value);go(0)}}/>
      <button className="tab" disabled={!offset} onClick={()=>go(offset-25)}>Previous</button>
      <button className="tab" disabled={offset+25>=all.length} onClick={()=>go(offset+25)}>Next</button>
    </div><p>{all.length} events · amounts in ₹ · open an order for the fee breakdown</p>
    <div className="overflow-auto"><table><thead><tr>{["Signal","Session","Company","Side","Status","Filled / requested","Price","Charges","Impact","Cash","P&L","Reason"].map(h=><th key={h}>{h}</th>)}</tr></thead>
    <tbody>{all.slice(offset,offset+25).map((o,i)=><tr key={offset+i}>
      <td>{o.signal||"—"}</td><td>{o.day}</td><td>{o.symbol}</td><td>{o.side}</td>
      <td><details><summary>{o.status}</summary>{Object.entries(o.charges||{}).map(([k,v])=><p key={k}>{k} · {fmt(v/100)}</p>)}{o.detail}</details></td>
      <td>{o.qty} / {o.requested??"—"}</td>{[o.price,o.fees,o.impact,o.cash,o.pnl].map((v,j)=><td key={j}>{v==null?"—":fmt(v/100)}</td>)}<td>{o.reason}</td>
    </tr>)}</tbody></table></div>
    <details><summary>Order reasons and final holdings</summary>
      <Metrics fields={report.reasons}/>
      {report.positions.map(x=><p key={x.symbol}>{x.symbol} · {x.qty} shares · basis ₹{fmt(x.basis)} · value ₹{fmt(x.value)}</p>)}
    </details>
  </section>
}

export function Performance({run}:{run:Run}){
  const r=run.report
  const bucket=r.score==null?"Unscored":r.score>=85?"Excellent":r.score>=75?"Strong":r.score>=60?"Promising":r.score>=40?"Needs improvement":"Weak"
  return <>
    <section className="panel">
      <small>{run.options.period} / {run.options.scenario} costs</small>
      <h2>{run.name} · v{run.version}</h2>
      <p>{r.start} – {r.end} · {run.config.allocation} · {run.config.rebalance} · {fmt(run.config.capital)} INR</p>
      <Metrics fields={Object.fromEntries(["Net return %","CAGR %","Drawdown %","Sharpe","Net profit ₹","Costs ₹","Trades","Exposure %"].map(k=>[k,r.stats[k]]))}/>
      <div className="labnote"><b>{fmt(r.score)} / 100 · {bucket}</b>
        <p>{Object.values(r.components).some(v=>v==null)?"Provisional score · available components only":"All components included"} · simulated results</p>
        {r.warnings.map(w=><p key={w} className="bad">{w}</p>)}
        <details><summary>Scoring breakdown</summary><Metrics fields={r.components}/></details>
      </div>
    </section>
    <section className="panel">
      <Plot title="Portfolio value · ₹" data={r.curve} keys={["equity","free"]}/>
      <Plot title="Benchmark comparison · ₹" data={r.curve} keys={["equity","equal","momentum","cash"]}/>
      <h3>Net return by benchmark · %</h3>
      <Metrics fields={r.benchmarks}/>
      <Plot title="Underwater drawdown · %" data={r.curve} keys={["drawdown"]} kind="area"/>
      <Heat title="Monthly return · %" values={Object.entries(r.monthly).map(([k,v])=>({row:k.slice(0,4),column:k.slice(5),value:v}))}/>
      <h3>Annual return · %</h3><Metrics fields={r.annual}/>
      <Plot title="Rolling 63-session Sharpe" data={r.curve} keys={["sharpe"]}/>
      <Plot title="Rolling 63-session return · %" data={r.curve} keys={["rolling"]}/>
      <Plot title="Realized sales by P&L · ₹" data={r.bins} axis="pnl" keys={["count"]} kind="bar"/>
      <Plot title="Average sector allocation · %" data={r.sectors} axis="name" keys={["value"]} kind="bar"/>
      <Plot title="Trading costs · ₹" data={r.costs} axis="name" keys={["value"]} kind="bar"/>
    </section>
    <section className="panel"><h2>Performance and risk</h2><Metrics fields={r.stats}/></section>
    <Ledger key={run.id} report={r}/>
  </>
}

function Matrix({rows}:{rows:Record<string,Values>}){
  return <div className="overflow-auto"><table><thead><tr><th>Case</th>{["Net return %","CAGR %","Drawdown %","Sharpe","Costs ₹","Trades"].map(k=><th key={k}>{k}</th>)}</tr></thead>
    <tbody>{Object.entries(rows).map(([name,values])=><tr key={name}><td>{name}</td>
      {["Net return %","CAGR %","Drawdown %","Sharpe","Costs ₹","Trades"].map(k=><td key={k}>{fmt(values[k])}</td>)}</tr>)}</tbody></table></div>
}

export function Comparison({runs}:{runs:Run[]}){
  if(!runs.length)return null
  const keys=runs.map(r=>r.id.slice(0,6))
  const curve=runs[0].report.curve.map((point,i)=>({day:point.day,...Object.fromEntries(
    runs.map((r,j)=>[keys[j],(r.report.curve[i].equity/r.config.capital-1)*100]))}))
  return <section className="panel"><Plot title="Cumulative return · %" data={curve} keys={keys}/>
    <Matrix rows={Object.fromEntries(runs.map(r=>[caption(r),r.report.stats]))}/>
    <div className="overflow-auto"><table><thead><tr><th>Metric</th>{keys.map(k=><th key={k}>{k}</th>)}</tr></thead>
    <tbody>{Object.keys(runs[0].report.stats).map(k=><tr key={k}><td>{k}</td>{runs.map(r=><td key={r.id}>{fmt(r.report.stats[k])}</td>)}</tr>)}</tbody></table></div>
  </section>
}

export function Robustness({run}:{run:Run}){
  const r=run.report
  return <>
    <section className="panel"><h2>Trading friction</h2><Matrix rows={r.scenarios}/>
      <h3>Walk-forward · fixed rules, fresh cash each fold</h3>
      {r.folds.length?<Matrix rows={Object.fromEntries(r.folds.map(f=>[f.year,f]))}/>:<p>Choose Walk-forward in the runner for year-by-year validation.</p>}
      <h3>Stress tests</h3>
      {r.stress.length?<Matrix rows={Object.fromEntries(r.stress.map(f=>[f.name,f]))}/>:<p>Enable full robustness in the runner to include stressed executions and shocks.</p>}
      {r.sensitivity.length>0&&<Heat title="Sensitivity · holding count × issuer cap" values={r.sensitivity.map(v=>({row:v.size+" holdings",column:fmt(v.cap)+"% cap",value:v.net}))}/>}
    </section>
    <section className="panel"><h2>Market conditions</h2><p>Compounded returns on matching days. Regime categories may overlap.</p>
      <div className="labgrid mt-3">{r.regimes.map(x=><div key={x.name}><p>{x.name} · {x.days} sessions</p><b>{fmt(x.net)}%</b></div>)}</div>
    </section>
    <section className="panel"><h2>Monte Carlo · {r.monte.paths} paths</h2><p>Seed {run.options.seed} · five-day return blocks · 5th, median and 95th percentiles</p>
      <Plot title="Simulated cumulative return · %" data={r.monte.band} keys={["low","median","high"]} axis="session"/>
      <Metrics fields={{"Loss frequency %":r.monte.loss_pct,"95th percentile drawdown %":r.monte.dd95,"Worst 5% mean return %":r.monte.tail_pct}}/>
    </section>
  </>
}
