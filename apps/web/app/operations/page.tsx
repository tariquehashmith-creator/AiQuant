"use client"
import {useEffect,useState,FormEvent} from "react"
import {ArrowUpRight,Star} from "lucide-react"
import {useOps,stamp,ratio,usd,inr,levels} from "./model"

const sections={automation:"Automation",history:"Job history",watch:"Watchlist",learning:"Learning center",alerts:"Incidents",health:"System health",settings:"Preferences"}
type Section=keyof typeof sections
function Password(){return <label>Operator password<input required name="password" type="password" autoComplete="current-password" maxLength={256}/></label>}
function formData(e:FormEvent<HTMLFormElement>){
  e.preventDefault()
  const form=new FormData(e.currentTarget)
  const pw=e.currentTarget.querySelector<HTMLInputElement>('input[type="password"]')
  if(pw)pw.value=""
  return form
}

function Automation(){
  const {data:d,send,busy}=useOps()
  const a=d.current
  const [mode,setMode]=useState(a.mode||"Manual")
  const [hybrid,overlay]=useState(!!a.hybrid)
  const [learning,learn]=useState(!!a.learning)
  return <div className="oq-grid wide7">
    <form className="oq-box" onSubmit={e=>{
      const f=formData(e)
      send("ops/configure",{account:a.id,approval:a.approval,mode,minutes:Number(f.get("minutes")||a.minutes||1),
        at:f.get("at")||a.at_time||"16:00",hybrid,learning,password:f.get("password")})
    }}>
      <small>OPERATOR AUTHORIZATION</small><h2>Session schedule</h2>
      <p>Changes apply to {a.name} only. Existing reservations retain their original approval. The PC and local services must stay on.</p>
      <div className="oq-choice">{["Manual","Scheduled","Accelerated"].map(s=>
        <button type="button" key={s} aria-pressed={mode===s} onClick={()=>setMode(s)}>{s}</button>)}</div>
      {mode==="Scheduled"?<label>Weekday time in IST<input name="at" type="time" required defaultValue={(a.at_time||"16:00").slice(0,5)}/></label>:
       mode==="Accelerated"?<label>Minutes per synthetic session<input name="minutes" type="number" min={1} max={1440} defaultValue={a.minutes||1} required/></label>:
       <p>Advance manually from the portfolio. No recurring job is scheduled.</p>}
      <label><input type="checkbox" checked={hybrid} onChange={e=>overlay(e.target.checked)}/> Enable scripted committee review</label>
      <p>Committee v1 can hold, reduce or propose an explicit exit based on the same ranked inputs. It cannot add a company or increase the original target. Each reviewed target costs 2 simulated cents.</p>
      <label><input type="checkbox" checked={learning} onChange={e=>learn(e.target.checked)}/> Run weekly research experiments</label>
      <p>Generate a weekly candidate and test it against the M5 benchmark on development and validation data. Results require review. No automatic promotion.</p>
      <Password/>
      <button className="oq-primary" type="submit" disabled={busy||!a.approval||a.expires<=a.step||!!a.halt||!a.fresh||!a.matched}>{mode==="Manual"?"Save manual mode":a.running?"Update schedule":"Start automation"}</button>
    </form>
    <section className="oq-box"><small>PORTFOLIO STATUS</small><h2>{a.name}</h2>
      <div className="oq-item">Mode <b>{a.mode||"Manual"}</b></div>
      <div className="oq-item">Scheduler <b className={a.running?"good":""}>{a.running?"Running":a.mode&&a.mode!=="Manual"?"Paused":"Off"}</b></div>
      <div className="oq-item">Next close <b>{a.next}</b></div>
      <div className="oq-item">Next job <b>{stamp(a.due)}</b></div>
      <div className="oq-item">Approved sessions left <b>{Math.max(0,(a.expires??a.step)-a.step)}</b></div>
      <div className="oq-item">Committee <b>{a.hybrid?"Enabled":"Baseline"}</b></div>
      <div className="oq-item">Learning <b>{a.learning?"Enabled":"Reports only"}</b></div>
      <div className="oq-item">Ledger <b>{a.matched?"Matched":"Mismatch"}</b></div>
      <p>{a.halt||a.risk||(!a.fresh?"Stale prices":"")} {!a.approval||a.expires<=a.step?"Renew the mandate in your portfolio.":""}</p>
      {a.running&&<button className="oq-primary" disabled={busy} onClick={()=>send("ops/pause",{account:a.id})}>Pause automation</button>}
      <p>Pause stops future scheduled jobs. Use the emergency stop to also cancel open orders.</p>
      <a className="good" href="/paper">Inspect mandate and reservations →</a>
    </section>
  </div>
}

function Preferences(){
  const {data:d,send,busy}=useOps()
  const [desktop,set]=useState(localStorage.getItem("aqNotify")==="yes")
  const [error,show]=useState("")
  return <div className="oq-grid wide7"><form className="oq-box" onSubmit={async e=>{
    const f=formData(e)
    await send("ops/settings",{daily:Number(f.get("daily")),monthly:Number(f.get("monthly")),severity:f.getAll("severity"),password:f.get("password")})
  }}><h2>Simulated spending limits</h2>
    <p>Limits apply across portfolios using processing time in India. The provider balance stays separate.</p>
    <div className="oq-item">Today <b>{usd(d.budget.today)} / {usd(d.budget.daily)}</b></div>
    <div className="oq-item">This month <b>{usd(d.budget.month)} / {usd(d.budget.monthly)}</b></div>
    <div className="oq-item">Actual recorded provider spend <b>{usd(Number(d.actual)*100)}</b></div>
    <label>Daily cap in US cents<input required name="daily" type="number" min="0" max="200" defaultValue={d.budget.daily}/></label>
    <label>Monthly cap in US cents<input required name="monthly" type="number" min="0" max="5000" defaultValue={d.budget.monthly}/></label>
    <h3>Desktop severity preferences</h3>
    {levels.map(s=><label key={s}><input name="severity" type="checkbox" value={s} defaultChecked={d.budget.severity.includes(s)}/> {s}</label>)}
    <Password/><button className="oq-primary" disabled={busy}>Save preferences</button>
    </form>
    <section className="oq-box"><h2>Delivery channels</h2>
      <div className="oq-item">In app <b className="good">Always on</b></div>
      <p>Windows notifications use this browser while a signed-in tab is open. Browser and Windows permissions apply.</p>
      <button className="tab" onClick={async()=>{
        if(!desktop&&(!("Notification" in window)||await Notification.requestPermission()!=="granted")){show("Notifications unavailable. Check browser permissions.");return}
        localStorage.setItem("aqNotify",desktop?"no":"yes");set(!desktop);show("")
      }}>{desktop?"Disable":"Enable"} desktop notifications</button>
      <p>{error}</p><div className="oq-item">Email <b>Deferred · M5.5</b></div><div className="oq-item">Telegram <b>Deferred · M5.5</b></div>
    </section></div>
}

export default function Operations(){
  const ctx=useOps()
  const [tab,open]=useState<Section>("automation"),[filter,search]=useState(""),[only,watch]=useState(false)
  useEffect(()=>{
    function route(){const hash=location.hash.slice(1);open(Object.hasOwn(sections,hash)?hash as Section:"automation")
      search(hash==="watch"?new URLSearchParams(location.search).get("symbol")||"":"")}
    route();window.addEventListener("hashchange",route);return ()=>window.removeEventListener("hashchange",route)
  },[])
  if(!ctx)return <main className="wrap">Loading operations…</main>
  const {data:d,send,busy}=ctx,a=d.current
  return <main className="oq-view">
    <div className="oq-row oq-title"><div><small>CONTROL CENTER / {tab.toUpperCase()}</small><h1>{sections[tab]}</h1>
      <p>{a?a.name+" · "+a.id.slice(0,8)+" · "+(a.day||"Before first session"):"No paper portfolio"} · Local simulation</p></div>
      <a href="/" className="good">Overview <ArrowUpRight size={15} className="inline"/></a></div>
    {!a&&["automation","history","learning"].includes(tab)&&<section className="oq-box"><h2>Create a paper portfolio</h2>
      <p>Review the frozen strategy and limits before scheduling sessions.</p><a className="oq-primary" href="/paper">Review mandate →</a></section>}
    {tab==="automation"&&a&&<Automation key={a.id+"-"+a.mode+"-"+a.running}/>}
    {tab==="settings"&&<Preferences/>}
    {tab==="history"&&<>
      <section className="oq-box"><h2>Pipeline monitor</h2><p>Each session runs in one transaction. Expand a row for stage times and daily results.</p>
        {!d.runs.length&&<p>No pipeline runs yet.</p>}
        {d.runs.map(r=><details key={r.id}><summary>#{r.id} · Session {r.step+1} · {r.mode} · {r.status} · {stamp(r.completed||r.due)}</summary>
          <p>{r.attempts} attempts · {r.error||r.summary?.review} · {r.summary?.day} · {inr(r.summary?.change)} P&amp;L · {usd(r.cost)} simulated</p>
          {r.status==="queued"&&<p>Waiting {r.age}s · next attempt {stamp(r.retry)}</p>}
          <div className="oq-chips">{r.stages.map(s=><span key={s.name}>{s.name} · {s.ms} ms</span>)}</div>
          <p>{Object.entries(r.summary?.orders||{}).map(([k,n])=>n+" "+k).join(" · ")}</p>
        </details>)}
      </section>
      <section className="oq-box"><h2>Decision journal</h2>
        {d.reviews.map(r=><details key={r.step}><summary>{r.day} · {r.status}</summary>
          {r.decisions?.map(x=><div className="oq-item" key={x.symbol}><b>{x.symbol} · {x.verdict} · {x.weight}%</b><p>{x.reason}</p></div>)}
          {Object.entries(r.roles).map(([role,reason])=><p key={role}>{role} · {reason}</p>)}
          <a className="good" href="/paper?tab=3">Session evidence →</a></details>)}
      </section>
      <section className="oq-box"><h2>Other background jobs</h2>{d.tasks.map(t=><div key={t.id} className="oq-item"><b>{t.source} · {t.id.slice(0,8)}</b><p>{stamp(t.created)} · {t.attempts} attempts</p><span>{t.status} {t.error}</span></div>)}</section>
    </>}
    {tab==="watch"&&<section className="oq-box">
      <div className="oq-row"><h2>Paper universe</h2><input value={filter} placeholder="Company or sector" aria-label="Filter companies" onChange={e=>search(e.target.value)}/>
        <button className="tab" aria-pressed={only} onClick={()=>watch(!only)}>Starred only · {d.watch.length}</button></div>
      <p>Close and momentum reflect the selected synthetic portfolio session. A star adds a company to your local watchlist.</p>
      {d.screen.filter(s=>(!only||d.watch.includes(s.symbol))&&(s.symbol+" "+s.sector).toLowerCase().includes(filter.toLowerCase())).map(s=>{
        const saved=d.watch.includes(s.symbol)
        return <div key={s.symbol} className="oq-item"><button aria-label={"Watch "+s.symbol} aria-pressed={saved} className={saved?"good":"muted"} disabled={busy}
          onClick={()=>send("ops/watch/"+s.symbol+"?enabled="+!saved)}><Star size={17} fill={saved?"currentColor":"none"}/></button>
          <b>{s.symbol}</b><p>{s.sector} · Rank {s.rank||"—"}</p><span>{inr(s.close)}</span><b>{ratio(s.momentum)}</b></div>})}
    </section>}
    {tab==="learning"&&a&&<>
      <section className="oq-box"><h2>Weekly research</h2><p>Every five sessions · scripted analysis · development and walk-forward tests only</p>
        {!d.weekly.length&&<p>Complete five sessions for the first review.</p>}
        {d.weekly.map(w=><details key={w.id}><summary>Week {(w.step+1)/5} · Net {inr(w.findings.net)} · Fees {inr(w.findings.fees)} · Simulated {usd(w.findings.simulated)}</summary>
          <p>{w.findings.analysis}</p><p>{Object.entries(w.findings.outcomes).map(([s,n])=>s+" "+n).join(" · ")}</p>
          <p>{w.findings.winners} positive and {w.findings.losers} negative contributions including fees</p>
          <div className="oq-chips">{Object.entries(w.findings.contributions||{}).sort((a,b)=>b[1]-a[1]).map(([s,n])=>
            <span className={n<0?"bad":"good"} key={s}>{s} · {inr(n)}</span>)}</div>
          {w.findings.missed.map(m=><p key={m.symbol}>{m.symbol} held · subsequent change {ratio(m.change)}</p>)}
          {w.findings.exceptions.map(x=><p className="bad" key={x}>{x}</p>)}</details>)}
      </section>
      <section className="oq-box"><h2>Experiment queue</h2><p>Compare the candidate with the M5 baseline on its own synthetic laboratory history. Shortlisting never changes an active mandate.</p>
        {!d.candidates.length&&<p>No candidates. Weekly research can be enabled in Automation.</p>}
        {d.candidates.map(c=><div className="oq-entry" key={c.id}><small>#{c.id} · {c.decision||c.gate}</small><h3>{c.hypothesis}</h3>
          {[["Development",c.dev,c.base],["Walk-forward",c.validation,c.benchmark]].map(([label,trial,base]:[string,typeof c.dev,typeof c.dev])=>
            <div key={label} className="oq-item"><b>{label}</b><p>{trial&&base?"Score "+trial.score+" vs "+base.score+" · Drawdown "+ratio(trial.stats["Drawdown %"])+" vs "+ratio(base.stats["Drawdown %"])+" · "+trial.warnings.join(" · "):c.dev_status+" / "+c.validation_status}</p></div>)}
          {c.dev&&<a className="good" href={"/lab?run="+c.development}>Development report →</a>}
          {c.validation&&<a className="good ml-4" href={"/lab?run="+c.validation_id}>Validation report →</a>}
          {!c.decision&&<form onSubmit={e=>{const f=formData(e);send("ops/candidates/"+c.id,{password:f.get("password"),decision:f.get("choice")})}}>
            <select name="choice" aria-label="Research decision"><option disabled={c.gate!=="Reviewable"}>Shortlist</option><option>Reject</option></select><Password/>
            <button className="tab" disabled={busy}>Record decision</button></form>}</div>)}
      </section>
    </>}
    {tab==="alerts"&&<section className="oq-box"><div className="oq-row"><h2>{d.unread} unread</h2><input value={filter} onChange={e=>search(e.target.value)} aria-label="Search incidents" placeholder="Search messages"/></div>
      <p>Acknowledging or resolving a notification leaves trading restrictions in place.</p>
      {d.alerts.filter(x=>(x.message+" "+x.severity+" "+x.code).toLowerCase().includes(filter.toLowerCase())).map(x=><div className="oq-entry" key={x.id}>
        <small className={["Critical","High"].includes(x.severity)?"bad":""}>{x.severity} · {x.account?.slice(0,8)||"System"} · {stamp(x.updated)} · ×{x.occurrences}</small>
        <h3>{x.message}</h3>
        {x.resolved?<p>Resolved · {x.resolution}</p>:!x.acknowledged?<button className="tab" disabled={busy} onClick={()=>send("ops/incidents/"+x.id)}>Acknowledge</button>:
          <form className="oq-row" onSubmit={e=>{const f=formData(e);send("ops/incidents/"+x.id,{resolution:f.get("reason")})}}>
            <input required minLength={3} name="reason" maxLength={300} placeholder="Resolution note"/><button className="tab" disabled={busy}>Resolve</button></form>}
      </div>)}</section>}
    {tab==="health"&&<>
      <section className="oq-box"><h2>Service heartbeat</h2>
        {["worker","scheduler"].map(s=>{const r=d.health.find(x=>x.service===s);return <div key={s} className="oq-item">{s}<p>{stamp(r?.at)}</p><b className={r?.online?"good":"bad"}>{r?.online?"Online":"No recent heartbeat"}</b></div>})}
        <a className="good" href="/operations#history">Inspect jobs and retries →</a></section>
      <section className="oq-box"><div className="oq-row"><h2>Encrypted recovery points</h2><button className="tab" disabled={busy} onClick={()=>send("ops/backup")}>Back up now</button></div>
        <p>7 daily · 4 weekly · 3 monthly. Keep the recovery key separately. Rehearsals restore inside a disposable schema and check ledger balances. They leave the running database intact.</p>
        {d.backups.map(b=><div className="oq-item" key={b.id}><b>#{b.id} · {b.status}</b><p>{stamp(b.completed||b.created)} · {b.error||b.filename}</p>
          {b.status==="verified"&&<button className="good" disabled={busy} onClick={()=>send("ops/rehearse/"+b.id)}>Test restore</button>}</div>)}
      </section></>}
  </main>
}
