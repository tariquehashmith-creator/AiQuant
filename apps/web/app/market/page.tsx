"use client"

import {useEffect,useState} from "react"
import {ArrowLeft,Download,Upload,ShieldCheck} from "lucide-react"
import {Button} from "../../components/ui/button"

type Source={name:string, terms:string,retention:string,cost:string,refresh:string,automation:boolean,third_party_ai:boolean,storage_permitted:boolean}
type Entry={id:string,name:string,ingested_at:string}
type Cell={id:string,symbol:string,day:string,raw:string|null,adjusted:string|null,volume:string|null,status:string}
type RecordRow={kind:string,id:string,symbol:string,end:string,day:string,value:string,event_at:string,available_at:string}
type Report=Entry & {source:string,provider:Source,cutoff:string,historical:boolean,cells:Cell[],issues:{line:number,reason:string}[],actions:RecordRow[],members:RecordRow[],filings:RecordRow[],holidays:string[]}

const synthetic:Source={name:"Synthetic sample",terms:"Local fixture only",retention:"Local workspace",cost:"Free",refresh:"Manual",automation:false,third_party_ai:false,storage_permitted:true}
const stamp=(t:string)=>new Date(t).toLocaleString("en-GB",{timeZone:"Asia/Kolkata",hour12:false})+" IST"
async function request(path:string, body?:object){
  const response=await fetch("/api/market"+path,{cache:"no-store",method:body?"POST":"GET",
    headers:{"X-Quant":"1","Content-Type":"application/json"},body:body?JSON.stringify(body):undefined})
  if(response.status===401){location.replace("/");throw Error("Sign in to continue.")}
  const result=await response.json()
  if(!response.ok)throw Error(typeof result.detail==="string"?result.detail:"Check the file and provider fields.")
  return result
}

export default function Market(){
  const [history,list]=useState<Entry[]>([])
  const [report,show]=useState<Report>()
  const [error,warn]=useState("")
  const [busy,setBusy]=useState(false)
  const [cutoff,setCutoff]=useState("")
  const [historical,setHistorical]=useState(false)
  const [instrument,filter]=useState("")
  const [session,select]=useState("")
  async function perform(fn:()=>Promise<void>){
    warn("");setBusy(true)
    try{await fn()}catch(e){warn((e as Error).message)}finally{setBusy(false)}
  }
  async function open(id?:string){
    const items:Entry[]=await request("")
    list(items);filter("");select("");setCutoff("");setHistorical(false)
    const current=id||items[0]?.id
    if(current)show(await request("/"+current))
  }
  useEffect(()=>{perform(()=>open())},[])
  async function upload(bytes:ArrayBuffer,provider:Source){
    if(bytes.byteLength>500000)throw Error("Choose a CSV up to 500 KB.")
    const content=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(bytes)
    const result=await request("",{content,provider})
    await open(result.id)
  }
  const visible=report?.cells.filter(r=>(!instrument||r.id===instrument)&&(!session||r.day===session))||[]
  const accepted=visible.filter(r=>r.raw!==null).length
  const ids=Array.from(new Set(report?.cells.map(r=>r.id)))
  const days=Array.from(new Set(report?.cells.map(r=>r.day))).sort()
  return <main className="wrap market">
    <div className="flex items-center mb-8"><a className="good flex gap-2 items-center" href="/"><ArrowLeft size={16}/>Demo dashboard</a>
      <span className="pill"><ShieldCheck size={16}/>Paper mode</span></div>
    <div className="flex items-center gap-4 flex-wrap mb-6">
      <div className="mr-auto"><small>MARKET DATA / MANUAL IMPORTS</small><h1>CSV workspace</h1>
        <p>Review closing prices by instrument and trading session.</p></div>
      <a className="good flex gap-2 items-center" href="/api/market/sample" download><Download size={16}/>Template</a>
      <Button disabled={busy} onClick={()=>perform(async()=>{
        const res=await fetch("/api/market/sample")
        if(!res.ok)throw Error("Sign in to load the sample.")
        await upload(await res.arrayBuffer(),synthetic)
      })}>Load sample</Button>
    </div>
    <details className="panel mb-5"><summary className="cursor-pointer font-semibold">Import a permitted CSV</summary>
      <p className="mt-3">Use the template header. Up to 2,000 rows and 500 KB. Files stay in this database until removed. Only use sources permitting ongoing local storage.</p>
      <form className="mt-4 grid md:grid-cols-2 gap-4" onSubmit={e=>{
        e.preventDefault()
        const form=new FormData(e.currentTarget)
        const file=form.get("csv") as File
        const text=(key:string)=>String(form.get(key)).trim()
        perform(async()=>{
          if(file.size>500000)throw Error("Choose a CSV up to 500 KB.")
          await upload(await file.arrayBuffer(),{name:text("name"),terms:text("terms"),cost:text("cost"),
            retention:text("retention"),refresh:text("refresh"),storage_permitted:form.has("storage"),
            third_party_ai:form.has("ai"),automation:form.has("auto")})
        })
      }}>
        <label>CSV file<input required type="file" name="csv" accept=".csv"/></label>
        {[["name","Provider"],["terms","Access terms or reference"],["retention","Retention rights"],["cost","Cost"],["refresh","Refresh schedule"]].map(([k,title])=>
          <label key={k}>{title}<input name={k} maxLength={k==="terms"?500:100} required/></label>)}
        <label><input name="auto" type="checkbox"/> Automation permitted</label>
        <label><input name="ai" type="checkbox"/> Third-party AI processing permitted</label>
        <label><input required name="storage" type="checkbox"/> I can import and retain this file locally.</label>
        <Button disabled={busy}><Upload size={16}/>Import CSV</Button>
      </form>
      <p className="mt-3">Permissions are recorded only. Automated downloads and AI processing are disabled.</p>
    </details>
    {busy&&<p role="status">Loading data…</p>}
    {error&&<p role="alert" className="mb-4">{error}</p>}
    {!report&&!busy&&!error&&<section className="panel"><h2>No snapshots yet</h2><p>Load the synthetic sample to explore a split, a rename and a corrected filing.</p></section>}
    {report&&<>
      <section className="panel mb-4">
        <div className="flex gap-4 flex-wrap items-end">
          <label className="mr-auto min-w-0 max-w-full">Snapshot<select aria-label="Snapshot" disabled={busy} value={report.id} onChange={e=>perform(()=>open(e.target.value))}>
            {history.map(item=><option key={item.id} value={item.id}>{item.name} · {stamp(item.ingested_at)}</option>)}</select></label>
          <label>Cutoff in IST<input type="datetime-local" value={cutoff} onChange={e=>setCutoff(e.target.value)}/></label>
          <label>Availability<select value={historical?"history":"recorded"} onChange={e=>setHistorical(e.target.value==="history")}>
            <option value="recorded">Recorded locally</option><option value="history">Historical reconstruction</option></select></label>
          <Button disabled={busy} onClick={()=>perform(async()=>{
            const params=new URLSearchParams({historical:String(historical)})
            if(cutoff)params.set("cutoff",cutoff+"+05:30")
            show(await request("/"+report.id+"?"+params));filter("");select("")
          })}>Apply cutoff</Button>
        </div>
        <p className="mt-4">{report.historical?"Historical reconstruction · Later imports allowed":"Recorded locally"} · Showing data through {stamp(report.cutoff)}</p>
      </section>
      <div className="metrics grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[["Covered",accepted+" / "+visible.length],["Missing",visible.length-accepted],["Quarantined rows",report.issues.length],["Corporate actions",report.actions.length]].map(([key,value])=>
          <div key={key} className="panel">{key}<b>{value}</b></div>)}
      </div>
      <section className="panel">
        <div className="flex items-center flex-wrap gap-3 mb-4"><h2 className="mr-auto">Session coverage</h2>
          <select aria-label="Instrument" value={instrument} onChange={e=>filter(e.target.value)}><option value="">All instruments</option>{ids.map(id=><option key={id}>{id}</option>)}</select>
          <select aria-label="Session" value={session} onChange={e=>select(e.target.value)}><option value="">All sessions</option>{days.map(d=><option key={d}>{d}</option>)}</select>
        </div>
        <div className="overflow-auto"><table><thead><tr>{["Instrument","Symbol","Session","Raw ₹","Split-adjusted ₹","Volume","Status"].map(t=><th key={t}>{t}</th>)}</tr></thead>
          <tbody>{visible.map(c=><tr key={c.id+c.day}><td>{c.id}</td><td>{c.symbol}</td><td>{c.day}</td><td>{c.raw??"—"}</td><td>{c.adjusted??"—"}</td><td>{c.volume??"—"}</td>
            <td className={c.raw?"good":"bad"}>{c.status}</td></tr>)}</tbody></table></div>
        {!visible.length&&<p>No eligible sessions for this selection.</p>}
        <p className="mt-4">Raw prices are kept for simulation. Research prices reflect splits only. Holidays excluded · {report.holidays.join(", ")||"None"}</p>
      </section>
      <div className="grid lg:grid-cols-2 gap-4 mt-4">
        <section className="panel"><h2>Events and filings</h2>
          {[...report.actions,...report.filings,...report.members].map((r,i)=><div key={i} className="line">
            {r.id} · {r.kind} · {r.symbol||r.value||r.day}{r.end&&" until "+r.end}
            <p>{stamp(r.event_at)} · Public {stamp(r.available_at)}</p></div>)}</section>
        <div><section className="panel mb-4"><h2>File validation</h2>
          {report.issues.length?report.issues.map(r=><div className="line bad" key={r.line}>Row {r.line} · {r.reason}</div>):<p>No quarantined records.</p>}
          <p>File checks cover the entire snapshot, independent of the cutoff.</p></section>
          <section className="panel break-all"><h2>Source record</h2>
            <p className="my-3">{report.provider.name} · {report.provider.terms}</p>
            <p>Retention · {report.provider.retention}</p><p>{report.provider.cost} · {report.provider.refresh}</p>
            <p>Automation allowed · {report.provider.automation?"Yes":"No"}</p><p>External AI allowed · {report.provider.third_party_ai?"Yes":"No"}</p>
            <p className="mt-3">SHA-256 · {report.source}</p></section>
        </div>
      </div>
    </>}
  </main>
}
