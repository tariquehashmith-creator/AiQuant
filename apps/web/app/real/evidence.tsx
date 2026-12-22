import {FormEvent,useState} from "react"
import {ResponsiveContainer,LineChart,Line,CartesianGrid,XAxis,YAxis,Tooltip} from "recharts"

export const rupees=(n:number)=>"₹"+(n/100).toLocaleString("en-IN",{maximumFractionDigits:2})
export const stamp=(v:string)=>v?new Date(v).toLocaleString("en-IN",{timeZone:"Asia/Kolkata",dateStyle:"medium",timeStyle:"short"}):"—"
export const usd=(v:number)=>"$"+Number(v||0).toFixed(5)

export function Chart({rows,keys}){
  return <div style={{height:280,minWidth:0,marginTop:18,overflow:"clip"}}><ResponsiveContainer>
    <LineChart data={rows} margin={{right:14,top:12}}>
      <CartesianGrid stroke="var(--line)" vertical={false}/>
      <XAxis dataKey="day" tick={{fontSize:10}} stroke="var(--muted)" minTickGap={40}/>
      <YAxis domain={["auto","auto"]} tickFormatter={rupees} stroke="var(--muted)" tick={{fontSize:10}} width={83}/>
      <Tooltip formatter={rupees} contentStyle={{background:"var(--card7)",border:"1px solid var(--line)"}}/>
      {keys.map((k,i)=><Line key={k} dataKey={k} stroke={["#31bea3","#779ff5","#c49b53"][i]} strokeWidth={2} dot={false} isAnimationActive={false}/>)}
    </LineChart>
  </ResponsiveContainer></div>
}

export function Evidence({item,confirm}){
  if(!item)return null
  const [link,...sourceNotes]=item.rights.source.split(" | ")
  const archive=/^https:\/\/archives\.nseindia\.com\/corporate\/[\w.-]+\.pdf#page=\d+$/.test(link)&&sourceNotes.length>0
  return <section className="oq-box">
    <small>{item.kind.toUpperCase()} · {item.reviewed?"VERIFIED":item.issues.length?"QUARANTINED":"AWAITING REVIEW"}</small>
    <h2>{item.symbol?item.symbol+" · "+item.period+" · "+item.frequency+" · "+item.basis:item.coverage+" sessions"}</h2>
    {archive?<><a className="good" href={link} target="_blank" rel="noreferrer">Open original NSE filing ↗</a>
      <p>{sourceNotes.join(" · ")}</p><p>Page numbers below refer to the saved excerpt.</p></>:<p>{item.rights.source}</p>}
    <p>{item.available?stamp(item.available)+" IST":item.first+" to "+item.last}</p>
    <p>SHA-256 · {item.digest}</p>
    <a className="good" href={"/api/real/items/"+item.id+"?download=true"}>{archive?"Download saved excerpt":"Download original file"} ↓</a>
    {item.issues.map((v,i)=><p className="bad" key={i}>{v}</p>)}
    {item.base&&<p>Extends import {item.base}</p>}
    {item.facts&&<>
      <h3>Source figures · normalized units</h3>
      {Object.keys(item.facts).map(k=>{
        const f=item.facts[k]
        return <div className="oq-item" key={k}><b>{k}</b><p>{f.ref}<br/>{f.entity||f.excerpt}<br/>{f.raw} {f.unit}</p><b>{f.value}</b></div>
      })}
      <h3>Calculated metrics</h3>
      {!Object.keys(item.metrics).length&&<p>Insufficient verified inputs for ratios.</p>}
      {Object.keys(item.metrics).map(k=><div className="oq-item" key={k}><b>{k}</b><p>{item.metrics[k].formula}</p><b>{item.metrics[k].value} {item.metrics[k].unit}</b></div>)}
      {item.flags.map(v=><p className="bad" key={v}>{v}</p>)}
      <p>OpenRouter {item.rights.openrouter?"permitted":"blocked"} · OpenAI {item.rights.external?"permitted":"blocked"}</p>
    </>}
    {!item.reviewed&&!item.issues.length&&confirm("verify","Verify source",item.id,"","I checked the issuer, dates, completeness, units and values against the original.")}
  </section>
}

export function Upload({d,busy,submit,issuer=""}){
  const [filing,choose]=useState(!!issuer)
  function send(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const form=new FormData(e.currentTarget)
    const rights={source:form.get("source"),storage:form.has("storage"),external:form.has("external"),
      openrouter:form.has("openrouter"),automation:form.has("automation")}
    const statement=filing?{symbol:form.get("symbol"),basis:form.get("basis"),frequency:form.get("frequency"),
      period:form.get("period"),available:form.get("available")+"+05:30",mapping:form.get("mapping")}:undefined
    const head=JSON.stringify({kind:filing?"Filing":"Market",rights,statement})
    submit(new Blob([head,"\n",form.get("file") as File]))
  }
  return <section className="oq-box"><h2>Stage a source</h2>
    <div className="oq-choice">{["Market CSV","Issuer filing"].map((v,i)=><button key={v} aria-pressed={filing===!!i} onClick={()=>choose(!!i)}>{v}</button>)}</div>
    <form onSubmit={send} key={String(filing)}>
      {filing?<>
        <div className="oq-row">
          <select aria-label="Issuer" name="symbol" defaultValue={issuer||undefined}>{Object.keys(d.universe).map(k=><option key={k}>{k}</option>)}</select>
          <select aria-label="Basis" name="basis"><option>Standalone</option><option>Consolidated</option></select>
          <select aria-label="Frequency" name="frequency"><option>Annual</option><option>Quarterly</option></select>
        </div>
        <label>Period end<input name="period" type="date" required/></label>
        <label>Published at · IST<input name="available" type="datetime-local" required/></label>
        <label>PDF rows · field | page | unique prefix | numeric column | unit
          <textarea name="mapping" placeholder="revenue|1|Revenue from operations|1|crore" rows={3}/></label>
        <details><summary>Supported fields and units</summary><p>{d.fields.join(", ")}</p><p>{d.units.join(", ")}</p></details>
      </>:<>
        <p>Provide raw INR prices and volumes for all ten stocks each session. Use HOLIDAY for closed weekdays and an offset on every publication timestamp.</p>
        <a className="good" href={"data:text/csv;charset=utf-8,"+encodeURIComponent(d.header+"\n")} download="daily.csv">Download CSV header ↓</a>
      </>}
      <label>{filing?"PDF or XBRL":"Daily prices"}<input type="file" name="file" required accept={filing?".pdf,.xbrl,.xml":".csv"}/></label>
      <label>Source and licence reference<input name="source" minLength={4} maxLength={300} required placeholder="Issuer URL or dataset reference"/></label>
      <label><input name="storage" type="checkbox" required/>I have permission for private analysis, database storage and encrypted backups.</label>
      {filing&&<>
        <label><input name="openrouter" type="checkbox"/>Allow OpenRouter and its model host to process public metrics. These providers may log requests.</label>
        <label><input name="external" type="checkbox"/>Allow processing of derived metrics by OpenAI</label>
        <label><input name="automation" type="checkbox"/>Allow scheduled OpenAI research on this filing</label>
      </>}
      <button className="oq-primary" disabled={busy||!d.connected}>Stage for review</button>
    </form>
  </section>
}

export function Analysis({result}){
  if(!result)return null
  return <section className="oq-box">
    <small>{result.day} · {result.kind.toUpperCase()}</small>
    {result.ranking?<><h2>60-session momentum</h2><div className="real-scroll"><table>
      <thead><tr>{["Stock","Industry","Close","1D","60D","SMA 20","SMA 50","Volume"].map(t=><th key={t}>{t}</th>)}</tr></thead>
      <tbody>{result.ranking.map(r=><tr key={r.symbol}><td>{r.symbol}</td><td>{r.sector}</td><td>{rupees(r.close)}</td>
        <td>{r.change}%</td><td>{r.momentum}%</td><td>{rupees(r.sma20)}</td><td>{rupees(r.sma50)}</td><td>{r.volume}</td></tr>)}</tbody>
    </table></div></>:<>
      <h2>{result.label}</h2><p>Momentum in green · equal weight in blue · cash in gold</p>
      <Chart rows={result.curve} keys={["strategy","baseline","cash"]}/>
      {["strategy","baseline"].map(key=><div className="oq-item" key={key}><b>{key}</b>
        <p>Fees {rupees(result[key].fees)} · Traded {rupees(result[key].traded)}</p>
        <b>{rupees(result[key].equity)}</b></div>)}
      <details><summary>Simulated postings · {result.orders.length}</summary><pre>{JSON.stringify(result.orders,null,2)}</pre></details>
    </>}
    <p>Run fingerprint · {result.fingerprint}</p>
  </section>
}
