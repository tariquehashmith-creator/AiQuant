"use client"
import {useEffect,useState} from "react"
import {ArrowLeft,BookOpen,FileText,ShieldCheck} from "lucide-react"
import {Button} from "../../components/ui/button"

type Row={id:string,instrument:string,period:string,basis:string,synthetic:boolean,available_at:string,ingested_at:string}
type Fact={label:string,raw:string,inr?:string,page:number,table:string,excerpt:string}
type Card={title:string,reading:string,formula:string,value:string,refs:string[]}
type Note={id:string,created:string,model:string,status:string,response?:{focus:string,rationale:string},charged:string,reserved:string}
type Report=Row & {extraction:{period:string,kind:string,basis:string,unit:string,scanned:number[],issues:string[],facts:Record<string,Fact>},
  source:string,reviewed_at:string,enabled:boolean,cards:Record<string,Card>,notes:Note[],rights:string,
  prices:{day:string,raw:string|null,symbol:string}[]}
const stamp=(s:string)=>new Date(s).toLocaleString("en-GB",{timeZone:"Asia/Kolkata"})+" IST"
async function api(path:string,body?:BodyInit){
  const res=await fetch("/api/"+path,{method:body!==undefined?"POST":"GET",headers:{"X-Quant":"1"},body,cache:"no-store"})
  if(res.status===401){location.replace("/");throw Error("Sign in to continue")}
  const data=await res.json()
  if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"Check the report, source and publication time.")
  return data
}

export default function Research(){
  const [rows,list]=useState<Row[]>([])
  const [item,show]=useState<Report>()
  const [prices,markets]=useState<{id:string,name:string,ingested_at:string}[]>([])
  const [snapshot,setSnapshot]=useState("")
  const [scope,setScope]=useState("")
  const [busy,working]=useState(true)
  const [error,warn]=useState("")
  const [focus,choose]=useState("all")
  const [page,view]=useState(0)
  const [confirmed,confirmReview]=useState(false)
  const [cut,setCut]=useState("")
  const [historical,reconstruct]=useState(false)
  async function perform(action:()=>Promise<void>){
    working(true);warn("")
    try{await action()}catch(err){warn((err as Error).message)}finally{working(false)}
  }
  async function load(id?:string,scopeText=scope,source=snapshot){
    const params=new URLSearchParams(scopeText)
    const reports:Row[]=await api("research?"+params)
    const uid=id||reports[0]?.id
    if(source)params.set("snapshot",source)
    const selected=uid?await api("research/"+uid+"?"+params):undefined
    list(reports);show(selected);setSnapshot(source);setScope(scopeText);choose("all");view(0);confirmReview(false)
  }
  async function fresh(id:string){
    setCut("");reconstruct(false);await load(id,"","")
  }
  useEffect(()=>{perform(async()=>{markets(await api("market"));await load()})},[])
  const doc=item?.extraction
  const latest=item?.notes[0]
  const approved=!!item&&Object.keys(item.cards).length>0
  const link=(n:number)=>"/api/research/"+item?.id+"/pages/"+n
  const source=(n:number)=><button type="button" className="good underline" onClick={()=>view(n)}>Page {n}</button>

  return <main className="wrap market">
    <div className="flex flex-wrap items-center gap-4 mb-8"><a href="/" className="good flex gap-2 items-center"><ArrowLeft size={16}/>Demo dashboard</a>
      <a href="/market" className="good">CSV workspace</a><span className="pill"><ShieldCheck size={16}/>Paper mode</span></div>
    <div className="flex flex-wrap items-center gap-4 mb-6">
      <div className="mr-auto"><small>FINANCIAL STATEMENTS</small><h1>Company research</h1><p>Inspect the source figures behind each observation.</p></div>
      <Button disabled={busy} onClick={()=>perform(async()=>{const ids=await api("research/sample","");await fresh(ids[0])})}><BookOpen size={16}/>Load five samples</Button>
    </div>
    <details className="panel mb-5"><summary className="cursor-pointer font-semibold">Import a financial statement</summary>
      <p className="mt-3">Annual or quarterly PDF · 8 MB maximum · 100 pages or six scanned pages. Use a single reporting basis and unit. Local storage is indefinite.</p>
      <form className="grid md:grid-cols-2 gap-4 mt-4" onSubmit={e=>{
        e.preventDefault()
        const form=new FormData(e.currentTarget)
        perform(async()=>{
          const file=form.get("file") as File
          if(file.size>8000000)throw Error("Choose a PDF up to 8 MB.")
          const p=new URLSearchParams({instrument:String(form.get("company")).trim().toUpperCase(),available_at:form.get("public")+"+05:30",
            rights:String(form.get("terms")),storage_permitted:String(form.has("retain")),external_ok:String(form.has("share"))})
          const result=await api("research/upload?"+p,file)
          await fresh(result.id)
        })
      }}>
        <label>PDF file<input type="file" name="file" accept="application/pdf" required/></label>
        <label>Instrument ID<input name="company" placeholder="AQ01" required maxLength={64}/></label>
        <label>First publicly available (IST)<input type="datetime-local" name="public" required/></label>
        <label>Source and rights reference<input name="terms" maxLength={300} required/></label>
        <label><input type="checkbox" name="retain" required/> I have permission to retain the file locally.</label>
        <label><input type="checkbox" name="share"/> The source permits external AI processing of derived metrics.</label>
        <Button disabled={busy}>Extract locally</Button>
      </form>
    </details>
    <section className="panel mb-4">
      <div className="flex gap-3 flex-wrap items-end">
        <label className="mr-auto max-w-full">Company and period<select disabled={busy||!rows.length} value={item?.id||""} onChange={e=>perform(()=>load(e.target.value))}>
          {!rows.length&&<option value="">No matching reports</option>}
          {rows.map(r=><option key={r.id} value={r.id}>{r.instrument} · {r.period||"Review"} · {r.basis} · {r.id.slice(0,6)}{r.synthetic?" · Sample":""}</option>)}</select></label>
        <label>Cutoff in IST<input type="datetime-local" value={cut} onChange={e=>setCut(e.target.value)}/></label>
        <label><input type="checkbox" checked={historical} onChange={e=>reconstruct(e.target.checked)}/> Reconstruct history</label>
        <Button disabled={busy} onClick={()=>perform(async()=>{
          const q=new URLSearchParams({historical:String(historical)})
          if(cut)q.set("cutoff",cut+"+05:30")
          await load(undefined,q.toString(),"")
        })}>Apply date</Button>
      </div>
      {scope&&<p className="mt-3">{scope.includes("historical=true")?"Reconstruction using later imports":"Recorded locally"} · {new URLSearchParams(scope).get("cutoff")||"Current time"}</p>}
    </section>
    {busy&&<p role="status" className="my-4">Reading the evidence…</p>}
    {error&&<p role="alert" className="my-4">{error}</p>}
    {!item&&!busy&&<section className="panel"><h2>Insufficient evidence</h2><p>Load the synthetic examples, import a PDF or adjust the cutoff.</p></section>}
    {item&&doc&&<>
      <section className="panel mb-4">
        <small>{item.synthetic?"SYNTHETIC EXAMPLE":"OPERATOR IMPORT"} · {doc.scanned.length?"OCR":"PDF TEXT"}</small>
        <h2 className="my-2 capitalize">{item.instrument} · {doc.kind} · {doc.period} · {doc.basis}</h2>
        <p>Published {stamp(item.available_at)} · Imported {stamp(item.ingested_at)}</p>
        <p className="break-all">{item.rights} · SHA-256 {item.source}</p>
      </section>
      {!approved?<section className="panel mb-4"><h2 className="bad">Insufficient evidence</h2>
        {doc.issues.map(s=><p key={s}>{s}</p>)}
        {!doc.issues.length&&<><p>Verify all figures, units, company, period and reporting basis against the source pages below. Unverified amounts are excluded from calculations.</p>
          {!item.reviewed_at&&<div className="flex flex-wrap items-center gap-4 mt-4">
            <label><input type="checkbox" checked={confirmed} onChange={e=>confirmReview(e.target.checked)}/> I verified the extracted figures.</label>
            <Button disabled={busy||!confirmed} onClick={()=>perform(async()=>{await api("research/"+item.id+"/review","");await fresh(item.id)})}>Approve evidence</Button></div>}</>}
      </section>:<>
        <div className="grid gap-4 md:grid-cols-3 mb-4">
          {["growth","cash","leverage"].map(k=><button key={k} className="panel text-left" onClick={()=>choose(k)}>
            <p>{item.cards[k].title}</p><strong className="good text-2xl break-all">{item.cards[k].value}</strong></button>)}
        </div>
        <section className="panel mb-4"><div className="flex gap-3 flex-wrap items-center">
          <h2 className="mr-auto">Research note</h2>
          <Button disabled={busy||!!new URLSearchParams(scope).get("cutoff")} onClick={()=>perform(async()=>{
            await api("research/"+item.id+"/note","");await load(item.id)
          })}>Generate local note</Button>
          {item.enabled&&<Button disabled={busy||!!new URLSearchParams(scope).get("cutoff")} onClick={()=>perform(async()=>{
            if(window.confirm("Send derived observations to the configured OpenAI model? Paid usage applies.")){
              await api("research/"+item.id+"/note?remote=true","");await load(item.id)
            }
          })}>Request paid review</Button>}
        </div>
        {latest?<div className="note"><small>{latest.model} · {stamp(latest.created)} · {latest.status}</small>
          {latest.response&&latest.response.focus!=="abstain"?<>
            <h2>{item.cards[latest.response.focus].title}</h2>
            {Array.from(new Set([latest.response.focus,latest.response.rationale,"risk","counter"])).map(key=>
              <div key={key} className="mt-3">{item.cards[key].reading} <button className="good underline" onClick={()=>choose(key)}>See {item.cards[key].title.toLowerCase()}</button></div>)}
          </>:"Insufficient evidence for a validated note."}
          <p className="mt-3">Run {latest.id.slice(0,8)} · {latest.charged===null?"Reserved":"Charged"} USD {latest.charged??latest.reserved}</p>
        </div>:<p className="mt-2">Local notes use deterministic rules. External analysis requires explicit permission and a configured model. Use the current date view to create a note.</p>}
        <h2 className="mt-6">Evidence explorer</h2>
        <label className="block mt-3">Ask about this statement
          <select value={focus} onChange={e=>choose(e.target.value)}>
            <option value="all">Show all calculations</option>
            <option value="growth">How did revenue change year over year?</option>
            <option value="cash">Did operating cash cover capital expenditure?</option>
            <option value="leverage">How does debt compare with equity?</option>
            <option value="risk">Did cash flow keep pace with reported profit?</option>
            <option value="counter">Could cash alone cover total debt?</option>
          </select>
        </label>
        <div className="flex gap-2 flex-wrap mt-3">{["all",...Object.keys(item.cards)].map(k=>
          <button key={k} className="tab" aria-pressed={focus===k} onClick={()=>choose(k)}>{item.cards[k]?.title||"All"}</button>)}</div>
        {Object.entries(item.cards).filter(([k])=>focus==="all"||focus===k).map(([k,c])=><div className="line" key={k}>
          <strong>{c.title} · {c.value}</strong><p>{c.reading} {c.formula}</p>
          {c.refs.map(ref=><div key={ref}>{doc.facts[ref].label} · {source(doc.facts[ref].page)}</div>)}</div>)}
        </section>
      </>}
      <section className="panel mb-4"><h2><FileText size={18} className="inline"/> {approved?"Source figures":"Unverified extraction"} · INR {doc.unit||"unit unknown"}</h2>
        <div className="overflow-auto"><table><thead><tr>{["Metric","Printed","Normalized INR","Table","Source"].map(t=><th key={t}>{t}</th>)}</tr></thead>
          <tbody>{Object.entries(doc.facts).map(([k,f])=><tr key={k}><td>{f.label}</td><td>{f.raw}</td><td>{f.inr??"Withheld"}</td><td>{f.table??"Unknown"}</td><td>{source(f.page)}</td></tr>)}</tbody></table></div>
      </section>
      {page>0&&<dialog open aria-label="Source page" className="fixed inset-0 m-auto w-[94%] max-w-3xl max-h-[90vh] overflow-auto z-10 bg-slate-900 text-white border border-slate-600 rounded-xl">
        <div className="sticky top-0 bg-slate-900 p-3 flex justify-between"><a className="good" href={link(page)} target="_blank" rel="noreferrer">Original page {page} ↗</a><button onClick={()=>view(0)}>Close</button></div>
        <img className="w-full" src={link(page)} alt={"Source page "+page}/></dialog>}
      <section className="panel"><h2>Price evidence</h2><p>Match by instrument ID. Confirm the snapshot covers the same issuer.</p>
        <select className="mt-3" aria-label="Market snapshot" disabled={busy} value={snapshot} onChange={e=>perform(()=>load(item.id,scope,e.target.value))}>
          <option value="">Choose a CSV snapshot</option>{prices.map(p=><option key={p.id} value={p.id}>{p.name} · {stamp(p.ingested_at)}</option>)}</select>
        {snapshot&&!item.prices.length&&<p>No matching sessions.</p>}
        {item.prices.map(p=><p key={p.day}>{p.day} · {p.symbol} · {p.raw?"₹"+p.raw:"Missing close"}</p>)}</section>
    </>}
  </main>
}
