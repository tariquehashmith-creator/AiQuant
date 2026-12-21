"use client"
import {useCallback,useEffect,useRef,useState} from "react"
import {ArrowRight,Check,GitCompareArrows,Pause,Play,Plus,ShieldAlert,SkipForward} from "lucide-react"
import {inr,stamp,useOps} from "../operations/model"
import {Detail,Workspace,Post,request,sides} from "./model"
import {Overview,Performance} from "./performance"
import {Research,Timeline,Risk,Evaluation,Decisions} from "./review"
import "./trials.css"

const tabs=["Overview","Performance","Decision Intelligence","Risk Monitor","Research Lab","Session Timeline","Final Evaluation"]

function Wizard({w,cancel,busy,post}:{w:Workspace,cancel:()=>void,busy:boolean,post:Post}){
  const [mode,set]=useState("Accelerated"),[review,show]=useState(false)
  const [id]=useState(()=>crypto.randomUUID())
  const [seed]=useState(()=>crypto.getRandomValues(new Uint32Array(1))[0]>>>1)
  const m=w.mandate,p=m.paper
  return <form onSubmit={e=>{
    e.preventDefault()
    if(!review){show(true);return}
    const f=new FormData(e.currentTarget)
    post("trials",{id,name:f.get("name"),mode,seed:Number(f.get("seed")),minutes:Number(f.get("minutes")||1),
      at:f.get("at")||"16:00",expected:w.expected,password:f.get("password")},id)
  }}>
    <div className="oq-grid tr-setup">
      <section className="oq-box">
        <small>0{review?2:1} / 02 &nbsp; · &nbsp; {review?"ACTIVATION":"CONFIGURATION"}</small>
        <h2>New paired trial</h2>
        <p>Compare momentum with scripted Astra over 60 synthetic sessions. Both start with {inr(p.capital*100)}.</p>
        <label>Trial name<input name="name" required pattern=".*\S.*" maxLength={64} defaultValue={"Forward trial "+(w.trials.length+1)} readOnly={review}/></label>
        <h3>Run mode</h3>
        <div className="tr-modes">{[["Manual","Advance one session at a time."],["Accelerated","Run at a fixed interval while the worker is online."],["Scheduled","Run once per weekday at the selected IST time."]].map(([key,text])=>
          <button type="button" disabled={review&&key!==mode} key={key} aria-pressed={mode===key} onClick={()=>set(key)}>
            <span><b>{key}</b><span>{text}</span></span>{mode===key&&<Check size={18}/>}</button>)}</div>
        <div className="oq-grid tr-two">
          {mode==="Accelerated"&&<label>Interval in minutes<input type="number" name="minutes" min={1} max={1440} required defaultValue={1} readOnly={review}/></label>}
          {mode==="Scheduled"&&<label>Weekday time (IST)<input name="at" type="time" required defaultValue="16:00" readOnly={review}/></label>}
          <label>Market seed<input type="number" name="seed" required min={0} max={2147483647} defaultValue={seed} readOnly={review}/></label>
        </div>
        {review&&<><p>Activation funds two new simulated accounts and enables {mode.toLowerCase()} execution. Weekly studies run separately. No provider calls or real trades.</p>
          <label>Operator password<input name="password" type="password" autoComplete="current-password" required/></label>
          <label><input type="checkbox" required/>I approve these frozen versions, limits and scoring rules.</label></>}
        <div className="tr-actions"><button className="oq-primary" disabled={busy}>{review?"Activate trial":"Review configuration"} <ArrowRight size={16}/></button>
          {review&&<button type="button" className="tab" onClick={()=>show(false)}>Edit</button>}
          {w.current&&<button type="button" className="tab" onClick={cancel}>Cancel</button>}</div>
      </section>
      <div><section className="oq-box tr-recipe"><small><GitCompareArrows size={16}/> SHARED MANDATE</small><h2>One market, two portfolios</h2>
        <p>{p.version} · {m.committee}</p>
        <div className="oq-item">Universe <b>50 companies · P01–P50</b></div>
        <div className="oq-item">Exposure caps <b>{p.issuer}% issuer · {p.sector}% sector</b></div>
        <div className="oq-item">Loss triggers <b>{p.daily}% daily · {p.drawdown}% drawdown</b></div>
        <div className="oq-item">Trading <b>Friday close · next open</b></div>
        <p>Up to {p.holdings} holdings each. Each Astra proposal costs two simulated cents against shared processing-day limits. Exhausting a limit withholds new recommendations.</p>
        <details><summary>Cost assumptions</summary>{Object.entries(p.costs).map(([k,v])=><p key={k}>{k} · {String(v)}</p>)}</details>
        <details open={review}><summary>Scoring and verdict rules</summary>{m.rules.map(s=><p key={s}>{s}</p>)}</details>
      </section>
      <section className="oq-box"><h2>Market sequence</h2><p>Ten sessions per phase. Strategies see only the current and earlier observations.</p>
        <div className="tr-phases">{m.phases.map((x,i)=><div key={x}><small>{i*10+1}–{(i+1)*10}</small>{x}</div>)}</div>
        <details><summary>Planned stress events</summary>{Object.entries(m.events).map(([k,v])=><p key={k}>Session {k} · {v}</p>)}</details>
      </section></div>
    </div></form>
}

function Monitor({d,post,busy}:{d:Detail,post:Post,busy:boolean}){
  const [tab,go]=useState(0),[step,select]=useState(-1),[prompt,ask]=useState("")
  const t=d.trial,running=t.state==="Running",complete=t.state==="Complete"
  const command=(action:string,extra:object={})=>post("trials/"+t.id,{action,expected:t.completed,...extra})
  const pending=t.retry||t.due
  return <>
    <section className="oq-box tr-progress"><div className="oq-row"><div>
      <div className="tr-actions"><b>{t.name}</b><span className="tr-badge">{t.state}</span><span>{t.config.mode}</span></div>
      <p>Session {t.completed} / 60 · {d.days.at(-1)?.day||"Awaiting first close"}{pending&&running?" · "+(t.retry?"Retry ":"Next ")+stamp(pending):""}</p></div>
      {!complete&&<div className="tr-actions">
        {running&&t.config.mode==="Manual"&&<button className="oq-primary" disabled={busy||!!t.retry} onClick={()=>command("Advance")}><SkipForward size={15}/> Advance session</button>}
        {running?<button className="tab" disabled={busy} onClick={()=>command("Pause")}><Pause size={15}/> Pause</button>:
          <button className="tab" disabled={busy} onClick={()=>ask("Resume")}><Play size={15}/> Resume</button>}
        {t.state!=="Stopped"&&<button className="oq-stop" title="Cancel pending orders on both sides" disabled={busy} onClick={()=>command("Stop")}><ShieldAlert size={15}/> Emergency stop</button>}
      </div>}</div>
      <div className="tr-meter" aria-label="Trial progress" role="progressbar" aria-valuenow={t.completed} aria-valuemax={60}>{Array.from({length:60},(_,i)=><i key={i} className={i<t.completed?"filled":""}/>)}</div>
      <details><summary>Frozen configuration · seed {t.config.seed}</summary><p>{t.config.mandate.paper.version} · {t.config.mandate.committee} · {t.config.mode==="Scheduled"?t.config.at+" IST":t.config.mode==="Accelerated"?t.config.minutes+" min":"Manual steps"}</p><p>Configuration fingerprint · {t.fingerprint}</p></details>
    </section>
    {(t.issue||d.integrity)&&<div role="alert" className="tr-warn">{d.integrity||t.issue}</div>}
    {!complete&&sides.some(s=>d.accounts[s].risk)&&<div className="tr-warn">New exposure restricted for {sides.filter(s=>d.accounts[s].risk).join(" and ")}. <button onClick={()=>go(3)}>Review risk →</button></div>}
    {prompt&&<form className="oq-box" onSubmit={async e=>{
      e.preventDefault();const f=new FormData(e.currentTarget)
      const release=prompt==="Astra"||prompt==="Baseline"
      if(await command(release?"Release":prompt,{password:f.get("password"),reason:f.get("reason"),decision:f.get("decision"),side:release?prompt:null}))ask("")
    }}>
      <h2>{prompt==="Resume"?"Resume this pair":prompt==="Decide"?"Record final decision":"Lift "+prompt+" restriction and reset its risk peak"}</h2>
      {prompt==="Decide"&&<label>Operator decision <select name="decision" defaultValue={d.report.verdict}>{["Continue","Extend","Revise","Retire"].map(s=><option key={s}>{s}</option>)}</select></label>}
      <label>Review reason<input required name="reason" maxLength={300}/></label>
      <label>Operator password<input type="password" required name="password" autoComplete="current-password"/></label>
      <div className="tr-actions"><button className="oq-primary" disabled={busy}>Confirm review</button><button type="button" className="tab" onClick={()=>ask("")}>Cancel</button></div>
    </form>}
    <div className="tr-nav">{tabs.map((x,i)=><button key={x} aria-pressed={tab===i} onClick={()=>{select(-1);go(i)}}>{x}</button>)}</div>
    {tab===0&&<Overview d={d} go={go}/>}
    {tab===1&&<Performance d={d}/>}
    {tab===2&&<Decisions d={d} inspect={i=>{select(i);go(5)}}/>}
    {tab===3&&<Risk d={d} review={ask}/>}
    {tab===4&&<Research d={d} post={post} busy={busy}/>}
    {tab===5&&<Timeline d={d} initial={step<0?Math.max(0,t.completed-1):step}/>}
    {tab===6&&<Evaluation d={d} decide={()=>ask("Decide")}/>}
  </>
}

export default function Trials(){
  const ops=useOps()
  const [w,set]=useState<Workspace>(),[busy,lock]=useState(false),[creating,create]=useState(false)
  const [error,warn]=useState(""),[stale,flag]=useState(false)
  const seq=useRef(0),selected=useRef("")
  const refresh=useCallback(async (id=selected.current)=>{
    const n=++seq.current
    try{
      const state=await request<Workspace>("trials"+(id?"?trial="+encodeURIComponent(id):""))
      if(n!==seq.current)return
      selected.current=state.current?.trial.id||""
      set(state);flag(false)
    }catch{if(n===seq.current)flag(true)}
  },[])
  const ready=!!ops
  useEffect(()=>{
    if(!ready)return
    selected.current=new URLSearchParams(location.search).get("trial")||""
    refresh()
    const timer=setInterval(()=>refresh(),8000)
    return ()=>{clearInterval(timer);seq.current++}
  },[ready,refresh])
  const post:Post=async(path,body,id)=>{
    lock(true);warn("")
    try{
      await request(path,body)
      if(id){selected.current=id;create(false)}
      await refresh();window.dispatchEvent(new Event("aqRefresh"));return true
    }catch(e){warn((e as Error).message);await refresh();return false}finally{lock(false)}
  }
  const d=w?.current
  return <main className="oq-view tr-view">
    <div className="oq-row oq-title"><div><small>OPERATIONS / SYNTHETIC</small><h1>Trial Center</h1></div>
      {d&&!creating&&<div className="tr-actions"><select aria-label="Select trial" disabled={busy} value={d.trial.id} onChange={e=>{selected.current=e.target.value;warn("");refresh()}}>
        {w?.trials.map(t=><option key={t.id} value={t.id}>{t.name} · {t.completed}/60 · {t.id.slice(0,5)}</option>)}</select>
        <button className="tab" onClick={()=>{create(true);warn("")}}><Plus size={16}/> New trial</button></div>}</div>
    {stale&&<p role="alert" className="tr-warn">Trial data unavailable or stale. <button onClick={()=>refresh("")}>Reload latest</button></p>}
    {error&&<p role="alert" className="tr-warn">{error}</p>}
    {w?(creating||!d?<Wizard w={w} cancel={()=>{create(false);warn("")}} busy={busy} post={post}/>:<Monitor key={d.trial.id} d={d} post={post} busy={busy}/>):!stale&&<p>Loading trials…</p>}
  </main>
}
