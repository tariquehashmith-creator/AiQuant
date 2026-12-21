"use client"
import {useEffect,useState} from "react"
import {Activity,ArrowRight,CheckCircle2,Database,History,LogOut,Play,ShieldCheck,TriangleAlert} from "lucide-react"
import {Button} from "../components/ui/button"

type Job = {id:string,status:string,created:string}
type Detail = Job & {
  added:number,splits:number,source:string,
  rows:{symbol:string,day:string,price:number|null,result:string}[],
  events:{event:string,at:string}[],
  report:{latest:string,note:string,actions:[string,string,number][],
    screen:{symbol:string,name:string,price:string,eligible:boolean}[]}
}
const date = (value:string) => new Date(value).toLocaleString("en-GB",{timeZone:"Asia/Kolkata",day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit",second:"2-digit"})
const money = (price:string|number|null) => price === null ? "—" : "₹"+Number(price).toFixed(2)
const brand = <strong className="flex items-center gap-3 text-lg"><Activity className="logo"/>AI Quant Labs</strong>

export default function Page(){
  const [signed,sign]=useState<boolean|null>(null)
  const [jobs,list]=useState<Job[]>([])
  const [online,services]=useState<string[]>([])
  const [selected,select]=useState("")
  const [run,show]=useState<Detail>()
  const [error,warn]=useState("")
  const [pending,setPending]=useState(false)
  const [filter,setFilter]=useState("All")
  async function api(path:string, body?:object,key?:string){
    const res=await fetch("/api/"+path,{method:body?"POST":"GET",cache:"no-store",
      headers:{"Content-Type":"application/json","X-Quant":"1",...(key?{"Idempotency-Key":key}:{})},
      body:body?JSON.stringify(body):undefined})
    if(res.status===401){sign(false);throw Error(path==="login"?"Incorrect password.":"")}
    if(!res.ok) throw Error(res.status===429?"Too many attempts. Wait one minute.":"Service unavailable. Check the API and database.")
    return await res.json()
  }
  useEffect(()=>{
    if(signed===false)return
    let active=true
    let timer:ReturnType<typeof setTimeout>
    async function update(){
      try{
        const data = await api("runs")
        if(!active)return
        sign(true); list(data.jobs); services(data.online)
        const id=selected||data.jobs[0]?.id
        const current=id?await api("runs/"+id):undefined
        if(active){show(current);warn("")}
      }catch(e){if(active)warn((e as Error).message)}
      if(active)timer=setTimeout(update,2000)
    }
    update()
    return ()=>{active=false;clearTimeout(timer)}
  },[signed,selected])

  async function act(path:string, password?:string){
    setPending(true);warn("")
    try{
      const result=await api(path,password?{password}:{},path==="runs"?crypto.randomUUID():undefined)
      show(undefined);select(result?.id||"");setFilter("All")
      sign(path!=="logout")
      window.dispatchEvent(new Event("aqRefresh"))
    }catch(e){warn((e as Error).message)}finally{setPending(false)}
  }

  if(!signed)return <main className="login"><form className="panel" onSubmit={e=>{
    e.preventDefault();act("login",String(new FormData(e.currentTarget).get("password")))
  }}>{brand}<h1>Operator access</h1>
    {signed===false?<><label htmlFor="password">Operator password</label>
    <input id="password" name="password" type="password" autoComplete="current-password" required/>
    <Button disabled={pending} className="w-full">Sign in <ArrowRight size={16}/></Button></>:<p>Connecting to local services…</p>}
    {error&&<p role="alert">{error}</p>}<small><ShieldCheck size={15}/> Paper mode · Synthetic data only</small>
  </form></main>

  const ready=run?.status==="complete"
  const counts=(value:string)=>run?.rows.filter(row=>row.result===value).length||0
  return <><header><div className="wrap flex items-center justify-between">{brand}
    <span className="pill"><ShieldCheck size={15}/> Paper mode</span>
    <button aria-label="Exit demo" onClick={()=>act("logout")}><LogOut size={18}/></button>
  </div></header>
  <main className="wrap">
    <div className="flex items-center gap-4 flex-wrap mb-8">
      <div className="mr-auto"><small>DATA QUALITY / SYNTHETIC DEMO</small>
      <h1>Market coverage</h1><p>Two instruments · Two sessions · Raw closing prices</p></div>
      <a className="good" href="/market">CSV workspace →</a>
      <a className="good" href="/research">Company research →</a>
      <a className="good" href="/screener">Stock screener →</a>
      <a className="good" href="/lab">Strategy lab →</a>
        <a className="good" href="/paper">Paper portfolio →</a>
      <Button disabled={pending||run?.status==="queued"} onClick={()=>act("runs")}><Play size={15} fill="currentColor"/>Run check</Button>
    </div>
    {error&&<p role="alert">{error}</p>}
    <div className="toolbar flex items-center gap-4 flex-wrap">
      <History size={17}/><select aria-label="Run history" value={selected} onChange={e=>{select(e.target.value);show(undefined)}}>
        <option value="">Latest run</option>
        {jobs.map(j=><option key={j.id} value={j.id}>{date(j.created)} · {j.id.slice(0,8)}</option>)}
      </select>
      <span className="mr-auto">{run&&date(run.created)+" IST"}</span>
      {["worker","scheduler"].map(s=><span key={s} className={online.includes(s)?"good":"bad"}>● {s} {online.includes(s)?"online":"offline"}</span>)}
    </div>
    {!ready&&<section className="panel" role="status">{!run?"Waiting for a run. Start a check or wait for the scheduler.":run.status==="failed"?"Check failed. Inspect the audit trail below.":"Coverage check queued…"}</section>}
    {run&&ready&&<>
      <div className="metrics grid grid-cols-2 lg:grid-cols-4 gap-4">
        {[["Accepted",counts("Accepted"),run.added+" new prices"],["Rejected",counts("Duplicate"),"Duplicate record"],["Missing",counts("Missing"),"Expected price"],["Splits",run.report.actions.length,run.splits+" new actions"]].map(([title,n,subtitle],i)=>
        <div className="panel" key={title}><div className="flex justify-between">{title}{i===0?<CheckCircle2 size={18} className="good"/>:i===3?<Database size={18}/>:<TriangleAlert size={18} className="bad"/>}</div><b>{n}</b><p>{subtitle}</p></div>)}
      </div>
      <div className="grid lg:grid-cols-[1.55fr_1fr] gap-4">
        <section className="panel"><h2>Price validation</h2>
          <div className="flex gap-2 flex-wrap my-5">{["All","Accepted","Duplicate","Missing"].map(f=><button key={f} className="tab" aria-pressed={filter===f} onClick={()=>setFilter(f)}>{f}</button>)}</div>
          <div className="overflow-auto"><table><thead><tr><th>Symbol</th><th>Session</th><th>Close</th><th>Result</th></tr></thead>
          <tbody>{run.rows.map((row,i)=>(filter==="All"||filter===row.result)&&<tr key={i}><td>{row.symbol}</td><td>{row.day}</td><td>{money(row.price)}</td><td className={row.result==="Accepted"?"good":"bad"}>{row.result}</td></tr>)}</tbody></table></div>
        </section>
        <section className="panel"><h2>Coverage screen</h2><p className="mt-2">Latest session · {run.report.latest}</p>
          {run.report.screen.map(item=><div key={item.symbol} className="line flex justify-between items-center gap-2"><div><strong>{item.name}</strong><p>{item.symbol} · {item.eligible?money(item.price):"Missing close"}</p></div><span className={item.eligible?"good":"bad"}>{item.eligible?"Eligible":"Excluded"}</span></div>)}
          {run.report.actions.map(([s,d,n])=><p key={s}>{s} · {n}:1 split on {d}</p>)}
          <div className="note"><small>LOCAL FIXTURE MODEL</small>{run.report.note}</div>
        </section>
      </div>
    </>}
    {run&&<section className="panel mt-4"><h2>Audit trail</h2><p className="break-all mt-2">Audit ID · {run.id}</p>
      {run.events.map((e,i)=><div className="mt-3" key={i}><span className="muted mr-4">{date(e.at)} IST</span>{e.event}</div>)}
      {run.source&&<p className="break-all mt-5">SHA-256 · {run.source}</p>}
    </section>}
  </main></>
}
