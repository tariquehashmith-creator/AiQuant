"use client"
import {useEffect,useState,FormEvent} from "react"
import {Activity,Archive,BookOpen,BriefcaseBusiness,ChartNoAxesCombined,Database,FlaskConical,
  Landmark,Layers,LogOut,PanelLeft,RefreshCw,Search,Settings,Sun,Timer,Wallet} from "lucide-react"
import {Upload,Evidence,Chart,Analysis,rupees,stamp,usd} from "./evidence"
import "./real.css"

const nav=[
  ["home","Overview",Layers],["data","Data Center",Database],["explore","Stock Explorer",ChartNoAxesCombined],
  ["fundamentals","Fundamental Analysis",BookOpen],["screen","Stock Screener",Search],["lab","Strategy Lab",FlaskConical],
  ["research","Astra Research",Activity],["committee","Investment Committee",Landmark],["journal","Research Journal",Archive],
  ["portfolio","Portfolio & trial",BriefcaseBusiness],["automation","Automation",Timer],["cost","Cost Center",Wallet],
  ["settings","Integration Settings",Settings]
] as const

async function api(path="",body?:object){
  const res=await fetch("/api/real"+path,body?{method:"POST",headers:{"X-Quant":"1","Content-Type":body instanceof Blob?"application/octet-stream":"application/json"},
    body:body instanceof Blob?body:JSON.stringify(body)}:{cache:"no-store"})
  if(res.status===401){location.replace("/");throw Error("Sign in required")}
  const v=await res.json()
  if(!res.ok)throw Error(typeof v.detail==="string"?v.detail:"Check the submitted fields")
  return v
}

export default function Workspace(){
  const [d,set]=useState<any>(),[tab,select]=useState("home"),[mobile,toggle]=useState(false),[light,theme]=useState(false)
  const [busy,lock]=useState(false),[error,warn]=useState(""),[note,notify]=useState("")
  const [item,inspect]=useState<any>(),[result,show]=useState<any>(),[series,plot]=useState<any>(),[preview,peek]=useState<any>()
  const [symbol,pick]=useState("RELIANCE"),[cutoff,until]=useState("")
  async function refresh(){set(await api())}
  async function task(work:()=>Promise<void>){
    lock(true);warn("");notify("")
    try{await work()}catch(e){warn((e as Error).message)}finally{lock(false)}
  }
  useEffect(()=>{
    function change(){
      const hash=location.hash.slice(1)
      select(nav.some(([key])=>key===hash)?hash:"home");toggle(false);warn("");notify("");peek(null);window.scrollTo(0,0)
    }
    theme(localStorage.getItem("aqTheme")==="light")
    change();task(refresh)
    window.addEventListener("hashchange",change)
    return ()=>window.removeEventListener("hashchange",change)
  },[])
  const connected=!!d?.connected
  const settings=d?.settings||{},budget=d?.budget||{},book=d?.book,last=d?.sessions?.[0]
  const sources:any[]=d?.imports||[],runs:any[]=d?.runs||[]
  const active=book&&!book.stopped
  const title=nav.find(([k])=>k===tab)?.[1]
  function command(action:string,extra:object={}){
    task(async()=>{
      const r=await api("/do/"+action,extra)
      await refresh()
      if(r.id){
        show(await api("/runs/"+r.id))
        if(action==="committee")location.hash="committee"
      }
      if(action==="verify")inspect(await api("/items/"+item.id))
      notify(r.message||"Run recorded")
    })
  }
  function confirm(action:string,label:string,source?:string,expected="",description="",disabled=false){
    return <form key={action+(source||"")+expected} onSubmit={e=>{
      e.preventDefault()
      const password=new FormData(e.currentTarget).get("password")
      e.currentTarget.reset()
      command(action,{source,expected,password})
    }}>
      <fieldset disabled={busy||!connected||disabled}>
        {description&&<label><input type="checkbox" required/>{description}</label>}
        <label>Operator password<input name="password" type="password" autoComplete="off" required maxLength={256}/></label>
        <button className="oq-primary">{label}</button>
      </fieldset></form>
  }
  function action(key:string,label:string,extra:object={},disabled=false){
    return <button className="oq-primary" disabled={busy||!connected||disabled} onClick={()=>command(key,extra)}>{label}</button>
  }
  const gates=<section className="oq-box"><h2>Paper readiness</h2>
    {Object.entries(d?.gates||{"Database":false}).map(([key,v])=><div className="oq-item" key={key}>{key}<b className={v?"good":"muted"}>{v?"Passed":"Pending"}</b></div>)}
    <p>Each pass applies to this workspace. A separate operator approval starts the trial.</p></section>
  function list(items:any[],history=false){
    return <section className="oq-box"><h2>{history?"Saved runs":"Source register"} · {items.length}</h2>
      {!items.length&&<p>No records yet.</p>}
      <div className="real-list">{items.map(x=><button className="oq-item" disabled={busy} key={x.id} onClick={()=>task(async()=>{
        if(history){
          show(await api("/runs/"+x.id))
          location.hash=x.kind==="Screen"?"screen":x.kind==="Backtest"?"lab":"committee"
        }else inspect(await api("/items/"+x.id))
      })}>
        <span><b>{x.symbol||x.kind} · {x.day||x.period||x.coverage+" sessions"}</b><br/>{stamp(x.created)} IST</span>
        <span className="good">{history?x.decision||"Open":x.reviewed?"Verified":x.issues.length?"Quarantined":"Review"} →</span></button>)}</div></section>
  }
  const evidence=<Evidence item={item} confirm={confirm}/>
  const filings=sources.filter(x=>x.kind==="Filing")
  const filter=<label>Through date · optional<input type="date" value={cutoff} onChange={e=>{until(e.target.value);plot(null);show(null)}}/></label>
  const summary=<div className="oq-grid metrics7">{[
    ["Verified sessions",d?.latest?.count||0],["Filings reviewed",filings.filter(x=>x.reviewed).length],
    ["Today's allowance used",usd(budget.daily)],["Paper sessions",Math.max(0,(d?.sessions?.length||0)-1)+" / 60"]
  ].map(([k,v])=><div className="oq-box" key={k}><p>{k}</p><strong>{v}</strong></div>)}</div>
  function previewNse(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    const form=new FormData(e.currentTarget)
    task(async()=>peek((await api("/preview?symbol="+symbol+"&start="+form.get("start")+"&end="+form.get("end"),{})).preview))
  }
  return <div className={"oq-shell real"+(mobile?" expanded":"")+(light?" light":"")}>
    <aside className="oq-side">
      <a className="oq-logo" href="#home"><Activity size={23}/><b>AI Quant Labs</b></a>
      {nav.map(([key,label,Icon],i)=><div key={key}>
        {[0,2,6,9].includes(i)&&<small>{({0:"Workspace",2:"Analysis",6:"Research",9:"Operations"})[i]}</small>}
        <a className={tab===key?"chosen":""} href={"#"+key} onClick={()=>toggle(false)}><Icon size={17}/>{label}</a></div>)}
      <p>Private workspace<br/>Paper execution only</p>
    </aside>
    {mobile&&<button className="oq-shade" aria-label="Close menu" onClick={()=>toggle(false)}/>}
    <div className="oq-top">
      <button className="real-menu" aria-label="Toggle menu" onClick={()=>toggle(!mobile)}><PanelLeft size={19}/></button>
      <select aria-label="Workspace" value="Real data" onChange={()=>location.assign("/")}><option>Synthetic</option><option>Real data</option></select>
      <span className="oq-spacer"/>
      <button aria-label="Refresh workspace" disabled={busy} onClick={()=>task(refresh)}><RefreshCw size={17}/></button>
      <button aria-label="Change theme" onClick={()=>{theme(!light);localStorage.setItem("aqTheme",light?"dark":"light")}}><Sun size={18}/></button>
      <button aria-label="Sign out" onClick={async()=>{await fetch("/api/logout",{method:"POST",headers:{"X-Quant":"1"}});location.replace("/")}}><LogOut size={17}/></button>
    </div>
    <div className="oq-strip"><strong>{d?.fixture?"Disposable rehearsal":connected?"Supabase":"Disconnected"} · Paper only</strong>
      <span>{d?.latest?.day||"No verified close"}</span><a href="#cost">Paid AI {settings.paid?"enabled":"off"}</a>
      {active&&<button className="oq-stop" onClick={()=>command("stop",{source:book.id})}>Stop paper</button>}</div>
    <main className="oq-view">
      <div className="oq-title"><small>REAL DATA · NSE CASH</small><h1>{title}</h1></div>
      {error&&<div role="alert" className="oq-warning">{error}</div>}
      {(busy||note)&&<div className="real-note" role="status">{busy?"Working…":note}</div>}
      {d&&!connected&&<section className="oq-box"><h2>Connect the private database</h2><p>Configure .env.real, install the schema and check the runtime role using docs/M5.5-real-workspace.md. Synthetic records remain in the local workspace.</p></section>}
      {d&&<>
      {tab==="home"&&<>{summary}<div className="oq-grid wide7"><div>
        <section className="oq-box"><div className="oq-row"><h2>Initial coverage</h2><a className="good" href="#data">Import data →</a></div>
          {Object.keys(d.universe).map(s=><a className="oq-item" href="#explore" key={s} onClick={()=>{pick(s);plot(null)}}><b>{s}</b><p>{d.universe[s][0]}</p>{d.universe[s][1]}</a>)}</section>
        </div><div>{gates}{list(runs.slice(0,3),true)}</div></div></>}
      {tab==="data"&&<div className="oq-grid wide7"><div>
        <Upload d={d} busy={busy} submit={body=>task(async()=>{
          const r=await api("/import",body);await refresh();inspect(await api("/items/"+r.id));notify("Staged for review")
        })}/>{evidence}</div>{list(sources)}</div>}
      {tab==="explore"&&<>
        <section className="oq-box"><div className="oq-row"><select aria-label="Stock" value={symbol} onChange={e=>{pick(e.target.value);plot(null);peek(null)}}>
          {Object.keys(d.universe).map(k=><option key={k}>{k}</option>)}</select>{filter}
          <button className="oq-primary" disabled={busy||!d.latest} onClick={()=>task(async()=>plot(await api("/prices?symbol="+symbol+(cutoff?"&cutoff="+cutoff:""))))}>Load history</button></div>
          {series&&<><h2>{series.symbol} · {rupees(series.series.at(-1).close)}</h2><p>Split-adjusted close in green · raw close in blue</p>
            <Chart rows={series.series} keys={["adjusted","close"]}/>
            <div className="real-scroll real-list"><table><thead><tr>{["Date","Open","High","Low","Close","Volume","Split","Dividend"].map(v=><th key={v}>{v}</th>)}</tr></thead>
              <tbody>{series.series.slice().reverse().map(b=><tr key={b.day}><td>{b.day}</td>{["open","high","low","close"].map(k=><td key={k}>{rupees(b[k])}</td>)}<td>{b.volume}</td><td>{b.split}</td><td>{rupees(b.dividend)}</td></tr>)}</tbody></table></div></>}
        </section>
        <section className="oq-box"><h2>On-demand NSE preview · {d.nse?"available":"disabled"}</h2>
          <p>Informational only. Sends the selected symbol and dates to NSE. Preview data stays out of research and stored market history.</p>
          {d.nse&&<form onSubmit={previewNse} className="oq-row"><label>Start<input type="date" name="start" required/></label><label>End<input type="date" name="end" required/></label><button className="oq-primary" disabled={busy}>Request preview</button></form>}
          {preview&&<pre>{JSON.stringify(preview,null,2)}</pre>}</section></>}
      {tab==="fundamentals"&&<div className="oq-grid wide7"><div>{item?.kind==="Filing"?evidence:<section className="oq-box"><h2>Select a statement</h2><a className="good" href="#data">Stage a PDF or XBRL file →</a></section>}</div>{list(filings)}</div>}
      {(tab==="lab"||tab==="screen")&&<>
        <section className="oq-box"><h2>{tab==="lab"?"Friday momentum · ₹10 lakh":"Rank all ten companies"}</h2>
          <p>{tab==="lab"?"Top five positive scores, 10% per issuer, 25% per sector. Fills use the next session’s open with simulated charges. At least 70 sessions required.":"Split-adjusted prices over 61 verified closes. Ties sort by symbol."}</p>
          {filter}{action(tab==="lab"?"Backtest":"Screen",tab==="lab"?"Run backtest":"Run screen",{cutoff:cutoff||null},!d.latest)}</section>
        {result?.kind===(tab==="lab"?"Backtest":"Screen")&&<Analysis result={result}/>}
        {list(runs.filter(x=>x.kind===(tab==="lab"?"Backtest":"Screen")),true)}</>}
      {tab==="research"&&<div className="oq-grid wide7"><div><section className="oq-box">
        <h2>Filing review · {d.model}</h2><p>Choose a verified filing with external processing rights. The analyst, challenger and CIO each receive calculated metrics. Every new call requires a budget reservation.</p>
        {item?.kind==="Filing"&&item.reviewed&&item.rights.external?confirm("committee","Run committee",item.id,d.policy,
          "I authorize up to three paid model calls for "+item.symbol+" · "+item.period+".",!settings.paid):<a className="good" href="#settings">Review permissions →</a>}
      </section>{item?.kind==="Filing"&&evidence}</div>{list(filings.filter(x=>x.reviewed&&x.rights.external))}</div>}
      {tab==="committee"&&<>
        {result?.kind==="Committee"&&<section className="oq-box"><small>{result.model} · {result.period}</small><h2>{result.symbol} · {result.baseline} → {result.final}</h2>
          {result.roles.map(r=><div className="oq-entry" key={r.role}><h3>{r.role} · {r.assessment}</h3><p>{r.focus}</p><p>{r.challenge}</p><b>{r.action}</b> · {r.citations.join(", ")}</div>)}
          <button className="good" onClick={()=>task(async()=>{inspect(await api("/items/"+result.sourceId));location.hash="fundamentals"})}>Trace citations →</button></section>}
        {list(runs.filter(r=>r.kind==="Committee"),true)}</>}
      {tab==="journal"&&<div className="oq-grid wide7">{list(runs,true)}<section className="oq-box"><h2>Audit history</h2>
        {d.audit?.map(x=><details key={x.id}><summary>{stamp(x.created)} · {x.event}</summary><pre>{JSON.stringify(x.details,null,2)}</pre></details>)}</section></div>}
      {tab==="portfolio"&&<>{summary}<div className="oq-grid wide7"><div><section className="oq-box">
        <h2>{book?book.stopped?"Frozen paper book":book.risk?"Loss guard active":"Active paper book":"Review the 60-session mandate"}</h2>
        <p>₹10 lakh · Friday ranking · next open · 10% per stock · 25% per sector · 2% daily loss and 8% drawdown guards. Missed opens expire. No live orders.</p>
        <details><summary>Mandate and cost assumptions</summary><pre>{JSON.stringify(book?.mandate||d.strategy,null,2)}</pre></details>
        {!book?confirm("activate","Start paper trial",d.latest?.id,d.mandate,"I approve this forward-only paper mandate.",!d.gates||!Object.values(d.gates).every(Boolean)):
          <><h3>{last.day} · Equity {rupees(last.state.equity)} · Cash {rupees(last.state.cash)}</h3>
          {active&&action("settle","Reconcile verified sessions")}
          {active&&book.risk&&confirm("release","Release guard",book.id,last.day,"I reviewed the loss and approve resetting the high-water mark.")}
          {d.sessions.length>1&&<Chart rows={[...d.sessions].reverse().map(x=>({day:x.day,equity:x.state.equity}))} keys={["equity"]}/>}
          {d.sessions.map(s=><details key={s.day}><summary>{s.day} · {rupees(s.state.equity)} · Reconciled</summary><pre>{JSON.stringify(s.state,null,2)}</pre></details>)}</>}
        </section></div>{gates}</div></>}
      {tab==="automation"&&<div className="oq-grid wide7"><div><section className="oq-box"><h2>Local worker · {settings.auto?"scheduled":"paused"}</h2>
        <p>Staged files require review. Daily tasks catch up within the same IST day. Check blocked tasks and retry manually.</p>
        {settings.auto?action("pause","Pause schedule"):confirm("auto","Enable schedule",undefined,"","I approve daily local processing and encrypted backups. Paid automation has separate controls.")}
        <div className="oq-row">{action("scan","Scan inbox",{},!d.inbox)}{action("backup","Back up and verify")}</div>
        <p>Last verified archive · {stamp(settings.last_backup)} IST</p></section>
        <section className="oq-box"><h2>Recent jobs</h2>{d.jobs?.map(j=><div key={j.id} className="oq-item">{j.label} · {j.job}<p>{j.detail}</p><b>{j.status}</b></div>)}</section></div>
        <section className="oq-box"><h2>Schedule · IST</h2>{Object.keys(d.schedule).map(k=><div key={k} className="oq-item">{k}<b>{d.schedule[k]}</b></div>)}</section></div>}
      {tab==="cost"&&<>
        <div className="oq-grid metrics7">{[["Daily · $2",budget.daily],["Monthly · $50",budget.monthly],["Charged · all time",budget.actual],["Reserved",budget.pending]].map(([label,v])=>
          <section className="oq-box" key={label}><p>{label}</p><strong>{usd(v)}</strong></section>)}</div>
        <section className="oq-box"><h2>{budget.threshold?budget.threshold+"% budget threshold reached":"Research ledger"}</h2>
          <p>IST periods include unresolved reservations. Automated requests pause at 90%. Synthetic costs stay separate.</p>
          {settings.paid&&action("disable","Disable all paid research")}
          {d.calls?.map(x=><div className="oq-item" key={x.id}><b>{x.role} · {x.status}</b><p>{x.model} · {stamp(x.created)} · {x.elapsed} ms<br/>
            {x.usage&&x.usage.input+" in / "+x.usage.output+" out"} · {x.source}</p>{usd(x.charged??x.reserved)}</div>)}
        </section></>}
      {tab==="settings"&&<div className="oq-grid wide7"><section className="oq-box">
        <h2>Model and permissions</h2><p>{d.model} · {d.ready?"Configured":"Access and pricing unverified"}</p>
        <p>USD per million tokens · {d.rates[0]} input / {d.rates[1]} output · {d.rates[2]} input ceiling · 768 output ceiling</p>
        <p>Limits of $2 per day and $50 per month apply across roles. Verify the model ID, current provider rates and access before approval.</p>
        {settings.paid?action("disable","Disable all paid research"):confirm("paid","Allow manual paid research",undefined,d.policy,"I verified access, model pricing and the token bound.",!d.ready)}
        {settings.paid&&!settings.unattended&&confirm("unattended","Allow scheduled paid calls",undefined,d.policy,"I approve up to five filing reviews daily under these limits.",!settings.auto||!d.gates?.Committee)}
        {settings.unattended&&<p>Scheduled spending permission recorded</p>}
      </section><section className="oq-box"><h2>Integrations</h2>
        {["Database · "+(connected?d.fixture?"Rehearsal":"Verified":"Disconnected"),"Inbox · "+(d.inbox?"Configured":"Off"),"NSE preview · "+(d.nse?"Enabled":"Off"),"Dhan · Deferred","Broker orders · Disabled"].map(t=><div className="oq-item" key={t}>{t}</div>)}
        <p>Keep credentials in the local backend configuration. Refresh after restarting the worker and API.</p></section></div>}
      </>}
    </main>
  </div>
}
