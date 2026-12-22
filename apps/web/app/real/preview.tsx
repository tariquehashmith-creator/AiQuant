import {useState} from "react"
import {ArrowDownRight,ArrowUpRight,ChartNoAxesCombined} from "lucide-react"
import {Chart,rupees} from "./evidence"

type Price = {date:string,symbol:string,close:number,volume:number,open:number,high:number,low:number}
type Preview = {symbol:string,data:Price[]}

export function lastMonth(){
  const now=new Date(Date.now()+330*60_000)
  const end=now.toISOString().slice(0,10)
  now.setUTCDate(now.getUTCDate()-27)
  return {start:now.toISOString().slice(0,10),end}
}

function StockChart({preview}:{preview:Preview}){
  const rows=preview.data.filter(r=>r.symbol===preview.symbol&&Number.isFinite(r.close)&&r.close>0)
    .sort((a,b)=>a.date.localeCompare(b.date))
  if(!rows.length)return <p role="status">No trading days returned for this range. Try an earlier date.</p>
  const last=rows[rows.length-1],previous=rows[rows.length-2]
  const change=previous?(last.close/previous.close-1)*100:null
  const money=(n:number)=>rupees(Math.round(n*100))
  return <div className="aq-prices">
    <div className="oq-item">
      <div><p>Unadjusted close · {last.date}</p><strong>{money(last.close)}</strong>
        {change!==null&&<span className={change>=0?"good":"bad"}>
          {change>=0?<ArrowUpRight size={15}/>:<ArrowDownRight size={15}/>}
          {change.toFixed(2)}% vs previous session</span>}</div>
      <div><p>Latest volume</p><b>{last.volume.toLocaleString("en-IN")}</b></div>
      <div><p>Sessions</p><b>{rows.length}</b></div>
    </div>
    {rows.length>1&&<Chart rows={rows.map(r=>({day:r.date,close:Math.round(r.close*100)}))} keys={["close"]}/>}
    <details><summary>Daily prices · {preview.symbol}</summary>
      <div className="real-scroll real-list"><table>
        <thead><tr>{["Date","Open","High","Low","Close","Volume"].map(k=><th key={k}>{k}</th>)}</tr></thead>
        <tbody>{rows.slice().reverse().map(r=><tr key={r.date}><td>{r.date}</td>
          {[r.open,r.high,r.low,r.close].map((n,i)=><td key={i}>{money(n)}</td>)}<td>{r.volume.toLocaleString("en-IN")}</td></tr>)}</tbody>
      </table></div>
    </details>
  </div>
}

export function PricePreview({symbol,enabled,preview,busy,fetchPrices}){
  const [range,setRange]=useState(lastMonth)
  const data=preview?.symbol===symbol?preview:undefined
  return <section className="oq-box aq-preview">
    <small><ChartNoAxesCombined size={16}/> NSE · ON DEMAND</small>
    <h2>{symbol} price preview</h2>
    {enabled?<form onSubmit={e=>{e.preventDefault();fetchPrices(range.start,range.end)}}>
      <div className="oq-row">
        {["start","end"].map(k=><label key={k}>{k==="start"?"Start date":"End date"}
          <input type="date" required disabled={busy} value={range[k]} max={k==="end"?lastMonth().end:range.end}
            min={k==="end"?range.start:undefined} onChange={e=>setRange({...range,[k]:e.target.value})}/></label>)}
        <button disabled={busy} className="oq-primary">{data?"Refresh NSE prices":"Fetch NSE prices"}</button>
      </div>
    </form>:<p>Preview disabled. Enable AIQ_NSE_ENABLED in the real workspace.</p>}
    {data&&<StockChart preview={data}/>}
    <p>Up to 90 calendar days. Informational prices stay in this tab and are excluded from AI reviews and stored history.</p>
  </section>
}
