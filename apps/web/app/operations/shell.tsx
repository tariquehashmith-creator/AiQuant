"use client"
import {useState,useEffect,useRef,ReactNode} from "react"
import {usePathname} from "next/navigation"
import {Activity,LayoutDashboard,Database,BookOpen,ScanLine,FlaskConical,Wallet,Workflow,History,BrainCircuit,Bell,
  HeartPulse,Settings2,PanelLeft,Search,Sun,Moon,ShieldAlert,LogOut,Sparkles,X,Star,ArrowUpRight,ClipboardList,GitCompareArrows} from "lucide-react"
import {Ops,Model,inr,stamp,usd,selectAccount,ratio} from "./model"
import {Overview} from "./overview"

const links=[
  ["Overview","/",LayoutDashboard],["Watchlist","/operations#watch",Star],["Market imports","/market",Database],
  ["Screening","/screener",ScanLine],["Company notes","/research",BookOpen],["Committee review","/screener?tab=2",ClipboardList],
  ["Strategies","/lab",FlaskConical],["Portfolios","/paper",Wallet],["Automation","/operations#automation",Workflow],
  ["Trial Center","/trials",GitCompareArrows],["Job history","/operations#history",History],["Learning center","/operations#learning",BrainCircuit],
  ["Incidents","/operations#alerts",Bell],["System health","/operations#health",HeartPulse],["Preferences","/operations#settings",Settings2]
] as const

function Assistant({data,close}:{data:Model,close:()=>void}){
  const [q,type]=useState(""),[question,ask]=useState("What needs attention?")
  const a=data.current
  const answer=()=>{
    const text=question.toLowerCase()
    const sym=text.match(/\bp\d{2}\b/i)?.[0].toUpperCase()
    if(/fail|job|pipeline|schedule/.test(text)){
      const r=data.runs.find(x=>x.error)
      return r?"Session "+(r.step+1)+" · "+r.error+" · "+r.attempts+" attempts. See job history.":"No recent pipeline failure. Next scheduled run · "+stamp(a?.due)
    }
    if(/best|highest|leader/.test(text)){
      const top=data.leading[0]
      return top?top.name+" v"+top.version+" · "+top.score+" / 100. Highest provisional score among standard-cost, full-robustness development runs. Compare risks in the strategy lab.":"No completed standard-cost, full-robustness development runs yet."
    }
    if(/strategy|learn|improv|experiment|draft/.test(text)){
      const c=data.candidates[0]
      return c?"Latest experiment #"+c.id+" · "+c.hypothesis+" "+c.gate+". Inspect both comparisons in Learning center.":"No weekly experiment yet. You can open the strategy builder to draft a research idea."
    }
    if(/cost|budget/.test(text))return "Simulated today · "+usd(data.budget.today)+" of "+usd(data.budget.daily)+". Recorded provider spend · $"+Number(data.actual).toFixed(2)+"."
    if(!a)return "No portfolio selected. Review the paper mandate before starting a trial."
    if(sym||/reject|order|decision/.test(text)){
      const o=data.orders.find(o=>sym?o.symbol===sym:o.status==="Rejected")
      const d=data.reviews.flatMap(x=>x.decisions||[]).find(x=>x.symbol===sym)
      return [o&&("Order #"+o.id+" · "+o.symbol+" · "+o.status+" · "+o.reason),d&&(d.verdict+" · "+d.reason)].filter(Boolean).join(" / ")||"No matching decision in the recent portfolio history."
    }
    if(/risk|exposure|decline|loss|drawdown/.test(text))return a.name+" · "+ratio(100*(1-a.cash/a.equity))+" invested. Drawdown from the current peak · "+ratio(100*(1-a.equity/a.peak))+". "+(a.halt||a.risk||"No active risk block.")+" Latest movement · "+inr(data.runs[0]?.summary?.change)
    return a.halt||a.risk||data.alerts.find(x=>!x.resolved)?.message||"No open incidents. Ask about exposure, costs, the pipeline, a P01–P50 decision or weekly research."
  }
  return <aside className="oq-drawer"><div className="oq-row"><h2>Astra assistant</h2><button aria-label="Close assistant" onClick={close}><X size={18}/></button></div>
    <p>Scripted · read-only · {a?.name||"Local workspace"}</p>
    <a className="good" href="/real#research">Open real-data Astra Research →</a>
    <h3>{question}</h3><div className="oq-answer">{answer()}</div>
    {["What needs attention?","What is my exposure?","Why was an order rejected?","Did the pipeline fail?","What did we learn?","Highest strategy score?","Show costs"].map(t=>
      <button className="tab" key={t} onClick={()=>ask(t)}>{t}</button>)}
    <form className="oq-row" onSubmit={e=>{e.preventDefault();ask(q);type("")}}><input aria-label="Ask Astra" placeholder="Ask about P01…" value={q} required onChange={e=>type(e.target.value)}/><button className="good">Ask</button></form>
    <a href="/lab?tab=1" className="good">Draft a strategy <ArrowUpRight size={14} className="inline"/></a>
  </aside>
}

export default function Shell({children}:{children:ReactNode}){
  const path=usePathname()
  const [data,set]=useState<Model>(),[error,warn]=useState(""),[busy,lock]=useState(false)
  const [light,theme]=useState(false),[small,fold]=useState(false),[mobile,toggle]=useState(false)
  const [assistant,show]=useState(false),[search,find]=useState(""),[active,locate]=useState("")
  const [result,notify]=useState(""),seq=useRef(0)
  async function refresh(){
    const id=localStorage.getItem("aqPortfolio"),n=++seq.current
    try{
      const res=await fetch("/api/ops"+(id?"?account="+encodeURIComponent(id):""),{cache:"no-store"})
      if(n!==seq.current)return
      if(res.status===401){set(undefined);if(location.pathname!=="/")location.replace("/");return}
      if(!res.ok)throw Error()
      const model:Model=await res.json()
      if(n!==seq.current)return
      if(id&&!model.accounts.some(a=>a.id===id))localStorage.removeItem("aqPortfolio")
      set(model);warn("")
      if(localStorage.getItem("aqNotify")==="yes"&&"Notification" in window&&Notification.permission==="granted"){
        for(const item of model.alerts.slice(0,10)){
          if(!item.acknowledged&&!item.resolved&&model.budget.severity.includes(item.severity)){
            const key="aqAlert-"+item.id
            if(!localStorage.getItem(key)){
              try{new Notification("AI Quant Labs · "+item.severity,{body:item.message,tag:item.code});localStorage.setItem(key,"sent")}catch{}
            }
          }
        }
      }
    }catch{warn("Operations unavailable. Displayed values may be stale.")}
  }
  useEffect(()=>{
    if(path==="/real")return
    theme(localStorage.getItem("aqTheme")==="light");fold(localStorage.getItem("aqFold")==="yes")
    const change=()=>{locate(location.pathname+location.search+location.hash);toggle(false)}
    change();refresh()
    const tick=setInterval(refresh,10000)
    window.addEventListener("aqRefresh",refresh);window.addEventListener("hashchange",change)
    return ()=>{clearInterval(tick);window.removeEventListener("aqRefresh",refresh);window.removeEventListener("hashchange",change)}
  },[path])
  useEffect(()=>{
    if(!result)return
    const timer=setTimeout(()=>notify(""),6000)
    return ()=>clearTimeout(timer)
  },[result])
  async function send(route:string,body:object={}){
    lock(true);notify("")
    try{
      const res=await fetch("/api/"+route,{method:"POST",headers:{"Content-Type":"application/json","X-Quant":"1"},body:JSON.stringify(body)})
      if(res.status===401){location.replace("/");return false}
      if(!res.ok){const info=await res.json();throw Error(typeof info.detail==="string"?info.detail:"Check the submitted values.")}
      await refresh()
      notify("Saved · "+route.split("/").at(-1));return true
    }catch(e){notify((e as Error).message);return false}finally{lock(false)}
  }
  const a=data?.current
  const health=data?.health.filter(x=>x.online).length||0
  const value=data?{data,busy,send}:null
  if(path==="/real")return <>{children}</>
  return <Ops.Provider value={value}><div className={data?"oq-shell"+(light?" light":"")+(small?" folded":"")+(mobile?" expanded":""):""}>
    {data&&<><aside className="oq-side"><a className="oq-logo" href="/"><Activity size={23}/><b>AI Quant Labs</b></a>
      <select className="oq-select" aria-label="Workspace" value="Synthetic" onChange={()=>location.assign("/real")}><option>Synthetic</option><option>Real data</option></select>
      {links.map(([label,url,Icon],i)=><div key={url}>
        {[0,2,6,8,13].includes(i)&&<small>{({0:"Workspace",2:"Research",6:"Investing",8:"Operations",13:"System"})[i]}</small>}
        <a href={url} className={active===url||(active==="/operations"&&i===8)||(path==="/trials"&&url===path)?"chosen":""} title={label} onClick={()=>toggle(false)}>
          <Icon size={17}/><span>{label}</span>{label==="Incidents"&&!!data.unread&&<b>{data.unread}</b>}</a></div>)}
      <a href="/real#research" title="Real-data Astra Research"><Sparkles size={17}/><span>Astra Research ↗</span></a>
      <p>Local environment<br/>Synthetic inputs only</p>
    </aside>
    {mobile&&<button className="oq-shade" aria-label="Close menu" onClick={()=>toggle(false)}/>}
    <div className="oq-top">
      <button title="Toggle menu" aria-label="Toggle menu" onClick={()=>{
        if(innerWidth<=960)toggle(!mobile);else{fold(!small);localStorage.setItem("aqFold",!small?"yes":"no")}
      }}><PanelLeft size={19}/></button>
      <div className="oq-search"><Search size={15}/><input aria-label="Search paper companies" placeholder="Company or sector" value={search} onChange={e=>find(e.target.value)}/>
        {search&&<div>{data.screen.filter(s=>(s.symbol+" "+s.sector).toLowerCase().includes(search.toLowerCase())).slice(0,8).map(s=>
          <a key={s.symbol} href={"/operations?symbol="+s.symbol+"#watch"}>{s.symbol} · {s.sector}</a>)}<button onClick={()=>find("")}>Clear</button></div>}</div>
      {a&&path!=="/trials"&&<select className="oq-select" aria-label="Active portfolio" value={a.id} onChange={e=>selectAccount(e.target.value)}>{data.accounts.map(r=><option value={r.id} key={r.id}>{r.name} · {r.id.slice(0,5)}</option>)}</select>}
      <span className="oq-spacer"/>
      <button title="Ask Astra" aria-label="Open Astra assistant" className="good" onClick={()=>show(!assistant)}><Sparkles size={18}/></button>
      <a aria-label="View incidents" className="oq-bell" href="/operations#alerts"><Bell size={17}/>{!!data.unread&&<b>{data.unread}</b>}</a>
      <button title="Change theme" aria-label="Change theme" onClick={()=>{theme(!light);localStorage.setItem("aqTheme",!light?"light":"dark")}}>{light?<Moon size={17}/>:<Sun size={17}/>}</button>
      <button title="Sign out" aria-label="Sign out" onClick={async()=>{if(await send("logout"))location.replace("/")}}><LogOut size={17}/></button>
    </div>
    <div className="oq-strip"><strong>● Paper</strong><span>{path==="/trials"?"Synthetic forward trial":(a?.day||"No session")+" · "+(a?.day?(a.fresh?"Fresh":"Stale"):"Synthetic")}</span>
      <a href="/operations#health">{health}/2 services</a><a href="/operations#settings">Sim. {usd(data.budget.today)} / {usd(data.budget.daily)}</a>
      {a&&path!=="/trials"&&<button className="oq-stop" disabled={busy} aria-label="Stop selected portfolio" onClick={()=>send("paper/halt",{account:a.id,reason:"Global emergency stop"})}><ShieldAlert size={14}/>{a.halt?"Halted":"Stop "+a.name.slice(0,20)}</button>}</div>
    {assistant&&<Assistant data={data} close={()=>show(false)}/>}
    {result&&<button className="oq-toast" onClick={()=>notify("")}>{result} ×</button>}
    </>}
    {error&&<p className="oq-error">{error}</p>}
    {data&&path==="/"&&<Overview data={data}/>}
    <div className="oq-content">{children}</div>
  </div></Ops.Provider>
}
