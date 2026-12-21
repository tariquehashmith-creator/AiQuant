"use client"

import {useEffect,useState} from "react"
import {Activity,ArrowLeft,ArrowUpRight,ChevronRight,Play,History,SlidersHorizontal,Users,ChartNoAxesCombined,ListFilter,Search} from "lucide-react"
import {Button} from "../../components/ui/button"
import "./screen.css"

type MapN=Record<string,number>
type Profile={id:number,version:number,name:string,weights:number[],windows:number[],minimum:number,turnover:number,max_age:number,threshold:number,blend:number,role_budget:number,anchors:Record<string,number[]>}
type Schedule={profile:number,at_time:string,enabled:boolean}
type Setup={profiles:Profile[],schedule:Schedule,latest:string,start:string,stages:string[],groups:string[][]}
type Finding={role:string,view:string,text:string,refs:MapN}
type Decision={decision:string,baseline:string|null,roles:Finding[],reason:string,disagreement:boolean,uncertainty:string,expires:string,hash:string,cached:boolean,model:string,elapsed_ms:number}
type Decisions=Record<string,Decision>
type Row={symbol:string,name:string,sector:string,score:number|null,rank:number|null,scores:MapN,grade:string,shortlisted:boolean,reasons:string[],series?:number[],start:string,close:number,metrics:MapN,parts:Record<string,number[]>,report:Record<string,string|number>|null,actions:{day:string,kind:string,value:number}[]}
type Summary={id:string,session_day:string,mode:string,status:string,created:string,profile:number,symbol:string|null,stage:number,error?:string,decisions?:Decisions}
type Run=Summary & {source:string,config:Profile,due:string,attempts:number,result:{bars:number,sessions:number,decisions:Decisions,rows:Row[]}}
type Compare=Record<string,{score:number|null,rank:number|null}>
const tabs=["Stock screener","Company analysis","Committee","Decision journal","Settings"]
const icons=[ListFilter,ChartNoAxesCombined,Users,History,SlidersHorizontal]
const factors=["Fundamentals","Momentum","Stability","Liquidity"]
const colors=["#69ead4","#83b6ff","#cbabff","#f6c47a"]
const nameOf=(p:Profile)=>p.name+" · v"+p.version
const stamp=(s:string)=>new Date(s).toLocaleString("en-GB",{timeZone:"Asia/Kolkata",month:"short",day:"numeric",hour:"2-digit",minute:"2-digit",hour12:false})+" IST"
const fmt=(n?:number|null)=>n==null?"—":n.toFixed(2)
const statusColor=(s:string)=>["Favourable","Excellent","Strong","complete"].includes(s)?"good":["Excluded","Hold for review","Reject","failed"].includes(s)?"bad":"muted"

async function api(path:string,body?:object){
  const response=await fetch("/api/screener"+path,{method:body?"POST":"GET",cache:"no-store",
    headers:{"X-Quant":"1","Content-Type":"application/json",...(body?{"Idempotency-Key":crypto.randomUUID()}:{})},
    body:body?JSON.stringify(body):undefined})
  if(response.status===401){location.replace("/");throw Error("Please sign in.")}
  const data=await response.json()
  if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:data.detail?.[0]?.msg||"Screening service unavailable.")
  return data
}

function Trend({series,large=false}:{series?:number[],large?:boolean}){
  if(!series?.length)return <span>—</span>
  const prices=large?series:series.slice(-30)
  const lo=Math.min(...prices),span=Math.max(...prices)-lo||1
  const h=large?132:28,w=large?540:94
  const points=prices.map((p,i)=>[i*w/(prices.length-1),h-2-(h-4)*(p-lo)/span].join(",")).join(" ")
  const stroke=prices[prices.length-1]>=prices[0]?colors[0]:"#ffad89"
  return <svg aria-label="Split-adjusted price trend" role="img" viewBox={`0 0 ${w} ${h}`} width={large?"100%":94} height={large?150:28} preserveAspectRatio="none">
    {large&&[0.25,0.5,0.75].map(y=><path key={y} d={`M0 ${y*h} H${w}`} stroke="#283a4b" strokeDasharray="4 5"/>)}
    <polygon points={`0,${h} ${points} ${w},${h}`} fill={stroke} opacity=".08"/>
    <polyline points={points} stroke={stroke} fill="none" strokeWidth={large?2:1.5} vectorEffect="non-scaling-stroke"/>
  </svg>
}

function Analysis({row:r,run,groups}:{row:Row,run:Run,groups:string[][]}){
  const cfg=run.config
  return <>
    <section className="panel">
      <div className="strip"><div className="mr-auto"><small>{r.symbol} / {r.sector.toUpperCase()}</small><h2>{r.name}</h2></div>
        <strong className="big">{fmt(r.score)}</strong><b className={statusColor(r.grade)}>{r.grade}</b></div>
      {r.reasons.length>0&&<p className="bad mt-3">{r.reasons.join(" · ")}</p>}
      {r.series&&<><Trend series={r.series} large/><div className="strip"><p className="mr-auto">Split-adjusted close · {r.start} to {run.session_day}</p>
        <b>Raw close ₹{fmt(r.close)}</b></div></>}
      {r.actions.map(a=><p key={a.day}>{a.day} · {a.kind} {a.value}</p>)}
    </section>
    {r.score!==null&&<section className="panel mt-4"><h2>Score breakdown</h2>
      <p>Short, medium and long windows · {cfg.windows.join(" / ")} sessions. Each metric blends {cfg.blend}% benchmark and {100-cfg.blend}% peer rank. Factors average their metrics.</p>
      <div className="overflow-auto"><table><thead><tr><th>Metric</th><th>Value</th><th>0 → 100 range</th><th>Benchmark</th><th>Peer</th><th>Blended</th></tr></thead>
        {groups.map((group,i)=><tbody key={i}>
          <tr><td colSpan={6} style={{color:colors[i]}}><b>{factors[i]} · {fmt(r.scores[factors[i]])} × {cfg.weights[i]}% = {fmt(r.scores[factors[i]]*cfg.weights[i]/100)} points</b></td></tr>
          {group.map(k=><tr key={k}><td>{k}</td><td>{fmt(r.metrics[k])}</td><td>{cfg.anchors[k].join(" → ")}</td>
            {r.parts[k].map((v,j)=><td key={j}>{fmt(v)}</td>)}</tr>)}
        </tbody>)}</table></div>
    </section>}
    <section className="panel mt-4"><h2>Statement evidence</h2>
      <p>Simulated trailing year · monetary values in reported units · fixture review dates are simulated.</p>
      <div className="fields mt-4">{Object.entries(r.report||{}).map(([key,v])=><div key={key}><small>{key.toUpperCase()}</small>
        {typeof v==="number"?v.toLocaleString("en-IN"):v||"Unavailable"}</div>)}</div>
      <p className="line">Dataset · {run.source}</p><p>Run · {run.id}</p>
    </section>
  </>
}

function Committee({selected,decisions,select}:{selected:Row,decisions:Decisions,select:(s:string)=>void}){
  const keys=Object.keys(decisions),d=decisions[selected.symbol]
  const paired=Object.values(decisions).filter(item=>item.baseline)
  const changed=paired.filter(item=>item.baseline!==item.decision)
  return <>
    <p className="mb-4">Across this run, the CIO differed from the single analyst on {changed.length} of {paired.length} completed reviews. {keys.length-paired.length} held for review.</p>
    <div className="strip mb-4">{keys.map(s=><button className="tab" key={s} aria-pressed={s===selected.symbol} onClick={()=>select(s)}>{s} · {decisions[s].decision}</button>)}</div>
    {!d?<section className="panel">No saved review for this company in this run.</section>:<>
      <section className="panel">
        <small>{selected.symbol} / SCRIPTED COMMITTEE</small>
        <div className="strip"><h1 className={statusColor(d.decision)}>{d.decision}</h1>
          <span className="pill">{d.cached?"Cached":"Local"} · $0.00</span></div>
        <b>{d.reason}</b>
        <p className="mt-3">Single analyst · {d.baseline||"Abstained"} {d.disagreement?" · Dissent recorded":""} · Expires {d.expires} at close</p>
        <p>{d.uncertainty}</p>
      </section>
      <div className="grid gap-4 md:grid-cols-2 mt-4">{d.roles.map(item=><section className="panel" key={item.role}>
        <div className="strip"><h2 className="mr-auto">{item.role}</h2><b className={statusColor(item.view)}>{item.view}</b></div>
        <p className="my-3">{item.text}</p>
        <div className="strip">{Object.entries(item.refs).map(([label,value])=><span className="ref" key={label}>{label} · {fmt(value)}</span>)}</div>
      </section>)}</div>
      <p className="line">{d.model} · {d.elapsed_ms??0} ms original execution · Evidence and configuration hash · {d.hash}</p>
    </>}
  </>
}

function Settings({setup,current,busy,save}:{setup:Setup,current:number,busy:boolean,save:(path:string,body:object)=>void}){
  const [base,setBase]=useState(current)
  const item=setup.profiles.find(p=>p.id===base)!
  const opts=setup.profiles.map(p=><option value={p.id} key={p.id}>{nameOf(p)}</option>)
  const numeric=(key:string,title:string,value:number,step="1")=><label key={key}>{title}<input name={key} type="number" required defaultValue={value} step={step}/></label>
  return <div className="grid gap-4 items-start lg:grid-cols-[2fr_1fr]">
    <section className="panel"><h2>Scoring profiles</h2>
      <p>Keep the name to create a new version or change it to start a custom profile.</p>
      <label className="block mt-4">Base version<select value={base} onChange={e=>setBase(+e.target.value)}>{opts}</select></label>
      <form key={base} onSubmit={e=>{
        e.preventDefault()
        const data=new FormData(e.currentTarget)
        const n=(key:string)=>Number(data.get(key))
        const anchors=Object.fromEntries(Object.keys(item.anchors).map(k=>[k,[n(k+"0"),n(k+"1")]]))
        save("/profiles",{name:data.get("name"),weights:factors.map(n),windows:[0,1,2].map(i=>n("w"+i)),
          minimum:n("minimum"),turnover:n("turnover"),max_age:n("age"),threshold:n("threshold"),blend:n("blend"),role_budget:n("budget"),anchors})
      }}>
        <label className="block mt-4">Profile name<input name="name" required maxLength={40} defaultValue={item.name}/></label>
        <h2 className="line">Weights · total 100%</h2>
        <div className="fields">{factors.map((f,i)=>numeric(f,f+" %",item.weights[i]))}</div>
        <h2 className="line">Evidence and eligibility</h2>
        <div className="fields">{["Short","Medium","Long"].map((s,i)=>numeric("w"+i,s+" sessions",item.windows[i]))}
          {numeric("minimum","Minimum sessions",item.minimum)}
          {numeric("turnover","Turnover floor (₹ Cr)",item.turnover,"any")}
          {numeric("age","Max report age (days)",item.max_age)}
          {numeric("threshold","Shortlist score",item.threshold,"any")}
          {numeric("blend","Benchmark share %",item.blend)}
          {numeric("budget","Role budget (0–6)",item.role_budget)}
        </div>
        <p className="mt-3">Each review reserves six simulated role slots. A lower budget tests the hold for review outcome. All runs cost $0.</p>
        <details className="line"><summary>Metric benchmarks · 0 and 100 points</summary>
          {Object.entries(item.anchors).map(([k,v])=><div className="bounds" key={k}><span>{k}</span>
            {numeric(k+"0","0",v[0],"any")}{numeric(k+"1","100",v[1],"any")}</div>)}
        </details>
        <Button disabled={busy}>Save profile version</Button>
      </form>
    </section>
    <form className="panel" onSubmit={e=>{
      e.preventDefault();const form=new FormData(e.currentTarget)
      save("/schedule",{enabled:form.has("enabled"),at_time:form.get("time"),profile:Number(form.get("profile"))})
    }}>
      <h2>Weekday schedule</h2>
      <label className="block my-4"><input type="checkbox" name="enabled" defaultChecked={setup.schedule.enabled}/> Automatic screening</label>
      <label>Start (IST)<input type="time" name="time" required min="15:30" max="23:39" defaultValue={setup.schedule.at_time.slice(0,5)}/></label>
      <label className="block my-4">Scheduled profile<select name="profile" defaultValue={setup.schedule.profile}>{opts}</select></label>
      <p>Start between 15:30 and 23:39. Snapshot, validation, ranking, shortlist and committee start at five-minute intervals. Changes apply to future jobs.</p>
      <Button className="mt-4" disabled={busy}>Save schedule</Button>
    </form>
  </div>
}

export default function Screener(){
  const [setup,setSetup]=useState<Setup>()
  const [journal,setJournal]=useState<Summary[]>([])
  const [run,setRun]=useState<Run>()
  const [tab,open]=useState(0),[profile,choose]=useState(1),[day,cut]=useState("")
  const [symbol,select]=useState(""),[filter,setFilter]=useState("All"),[search,find]=useState("")
  const [busy,setBusy]=useState(false),[error,warn]=useState(""),[notice,notify]=useState("")
  const [offset,setOffset]=useState(0),[against,setAgainst]=useState(""),[comparison,compare]=useState<Compare>({})
  const [replaying,replay]=useState(false)
  const pending=run?.status==="queued"
  async function perform(action:()=>Promise<void>){
    setBusy(true);warn("");notify("")
    try{await action()}catch(e){warn((e as Error).message)}finally{setBusy(false)}
  }
  async function historyAt(start=0){
    const list:Summary[]=await api("/runs?offset="+start)
    setJournal(list);setOffset(start)
    return list
  }
  async function inspect(id:string,saved:boolean){
    const detail:Run=await api("/runs/"+id)
    setRun(detail);replay(saved);setAgainst("");compare({});setFilter("All");find("")
    select(detail.symbol||detail.result?.rows?.[0]?.symbol||"")
  }
  useEffect(()=>{perform(async()=>{
    const setup=await api("")
    setSetup(setup);choose(setup.schedule.profile)
    const list=await historyAt()
    if(list.length)await inspect(list[0].id,false)
    const tab=Number(new URLSearchParams(location.search).get("tab"))
    if(tab>0&&tab<tabs.length)open(tab)
  })},[])
  useEffect(()=>{
    if(!pending||!run)return
    let active=true
    const timer=setInterval(async()=>{
      try{
        const item:Run=await api("/runs/"+run.id)
        if(!active)return
        setRun(item)
        if(item.status!=="queued"){
          select(item.symbol||item.result?.rows?.[0]?.symbol||"")
          await historyAt()
        }
      }catch(e){if(active)warn((e as Error).message)}
    },1800)
    return ()=>{active=false;clearInterval(timer)}
  },[run?.id,pending])
  async function submit(target?:string){
    const result=await api("/runs",{profile,day:day||null,symbol:target||null})
    await inspect(result.id,false);await historyAt();open(target?2:0)
  }
  if(!setup)return <main className="wrap"><p role="status">{error||"Connecting to screening services…"}</p></main>
  const profiles=setup.profiles
  const profileName=(id:number)=>nameOf(profiles.find(p=>p.id===id)!)
  const options=profiles.map(p=><option key={p.id} value={p.id}>{nameOf(p)}</option>)
  const data=run?.status==="complete"?run.result:null
  const rows=data?.rows||[], decisions=data?.decisions||{}
  const selected=rows.find(r=>r.symbol===symbol)||rows[0]
  const eligible=rows.filter(r=>r.rank!==null).length
  const candidates=rows.filter(r=>r.shortlisted)
  const visible=rows.filter(r=>(filter==="All"||(filter==="Shortlisted"&&r.shortlisted)||
    (filter==="Excluded"&&r.reasons.length)||(filter==="Watchlist"&&r.grade==="Moderate"))&&
    [r.symbol,r.name,r.sector].join(" ").toLowerCase().includes(search.toLowerCase()))
  const view=(id:string,t:number)=>{select(id);open(t)}
  const companyPicker=<select aria-label="Company" value={selected?.symbol||""} onChange={e=>select(e.target.value)}>
    {rows.map(r=><option key={r.symbol} value={r.symbol}>{r.symbol} · {r.name}{decisions[r.symbol]?" · Reviewed":""}</option>)}</select>
  const research=<Button disabled={busy||!!pending} onClick={()=>perform(()=>submit(selected.symbol))}>Research {selected?.symbol}</Button>
  return <div className="lab">
    <header><div className="wrap flex items-center"><a href="/" className="flex gap-2 items-center font-semibold"><Activity className="logo"/>AI Quant Labs</a>
      <a className="good ml-auto" href="/lab">Strategy lab →</a><span className="pill">Paper · Synthetic</span></div></header>
    <main className="wrap">
      <a href="/" className="muted inline-flex items-center gap-2"><ArrowLeft size={14}/>Dashboard</a>
      <div className="strip mt-4"><div className="mr-auto"><small>RESEARCH / M4</small><h1>{tabs[tab]}</h1></div>
        <div className="muted">Latest synthetic close · {setup.latest}<br/>Schedule · {setup.schedule.enabled?setup.schedule.at_time.slice(0,5)+" IST · "+profileName(setup.schedule.profile):"Paused"}</div>
      </div>
      <nav>{tabs.map((t,i)=>{const Icon=icons[i];return <button key={t} aria-pressed={i===tab} onClick={()=>{
        open(i);notify("");if(i===3)perform(()=>historyAt().then(()=>{}))
        if(i===2&&!decisions[symbol]&&Object.keys(decisions).length)select(Object.keys(decisions)[0])
      }}><Icon size={16}/>{t}</button>})}</nav>
      {tab<3&&<div className="panel strip controls">
        <label>Run profile<select value={profile} onChange={e=>choose(+e.target.value)}>{options}</select></label>
        <label>Reconstruct session<input type="date" value={day} min={setup.start} max={setup.latest} onChange={e=>cut(e.target.value)}/></label>
        {day&&<button className="good" onClick={()=>cut("")}>Use latest</button>}
        <Button className="ml-auto" disabled={busy} onClick={()=>perform(()=>submit())}><Play size={16}/>Run full screen</Button>
      </div>}
      {error&&<p role="alert">{error}</p>}{notice&&<p className="good" role="status">{notice}</p>}
      {tab<3&&run&&<div className="strip run-meta"><b>{replaying?"Saved replay · ":""}{run.mode} · {run.session_day} · {profileName(run.profile)} {run.symbol}</b>
        <span>{run.id.slice(0,8)} · {stamp(run.created)} · {setup.stages[run.stage]} · {run.status}</span></div>}
      {tab<3&&!data&&<div className="panel"><h2>{pending?"Screening in progress":run?.status==="failed"?"Screening failed":"Start a research run"}</h2>
        <p>{run?.error||(pending?"Next stage · "+setup.stages[run.stage]+" · "+stamp(run.due):"Run a screen to rank 50 synthetic companies and review the shortlist.")}</p></div>}
      {tab===0&&data&&run&&<>
        <div className="metrics summary">
          {[["Universe",rows.length,data.bars.toLocaleString()+" daily bars"],["Eligible",eligible,(rows.length-eligible)+" excluded"],
            ["Shortlisted",candidates.length,"Minimum "+run.config.threshold+" points"],["Reviewed",Object.keys(decisions).length,"Scripted · $0.00"]].map(([title,n,caption])=>
            <section className="panel" key={title}><small>{title}</small><b>{n}</b><p>{caption}</p></section>)}
        </div>
        {!candidates.length&&<div className="note">No qualifying opportunities</div>}
        <section className="panel">
          <div className="strip"><h2 className="mr-auto">Company rankings</h2>
          <label className="search"><Search size={15}/><input aria-label="Search companies" placeholder="Symbol or sector" value={search} onChange={e=>find(e.target.value)}/></label>
          <select aria-label="Compare profile" disabled={busy} value={against} onChange={e=>{
            const id=e.target.value
            perform(async()=>{compare(id?await api("/runs/"+run.id+"/compare?profile="+id):{});setAgainst(id)})
          }}><option value="">Compare profile</option>{options}</select></div>
          <div className="strip my-4">{["All","Shortlisted","Watchlist","Excluded"].map(k=><button className="tab" key={k} aria-pressed={filter===k} onClick={()=>setFilter(k)}>{k}</button>)}
            <p className="ml-auto">{visible.length} companies</p></div>
          <div className="overflow-auto"><table><thead><tr><th>#</th><th>Company</th><th>30 sessions</th><th>Score</th>{against&&<th>Comparison<br/>Rank / score</th>}
            {factors.map((f,i)=><th key={f} style={{color:colors[i]}}>{f}<br/>{run.config.weights[i]}%</th>)}<th>Result</th></tr></thead>
            <tbody>{visible.map(r=><tr key={r.symbol}><td className="muted">{r.rank||"—"}</td><td><button className="company" onClick={()=>view(r.symbol,1)}>{r.name} <ArrowUpRight size={13}/></button><p>{r.symbol}</p></td>
              <td><Trend series={r.series}/></td><td><strong>{fmt(r.score)}</strong></td>
              {against&&<td>{comparison[r.symbol]?.rank||"—"} / {fmt(comparison[r.symbol]?.score)}</td>}
              {factors.map((f,i)=><td key={f}>{fmt(r.scores[f])}<div className="track"><div style={{width:(r.scores[f]||0)+"%",background:colors[i]}}/></div></td>)}
              <td><span className={statusColor(r.grade)}>{r.grade}{r.shortlisted?" · Shortlisted":""}</span>
                {r.reasons.map(reason=><p key={reason}>{reason}</p>)}
                {decisions[r.symbol]&&<button className="reviewlink" onClick={()=>view(r.symbol,2)}>{decisions[r.symbol].decision} <ChevronRight size={14}/></button>}</td></tr>)}</tbody></table></div>
          <p className="mt-4">Ranked by score, then symbol. Stability rewards lower volatility. The top five meeting the threshold qualify for review.</p>
        </section>
      </>}
      {(tab===1||tab===2)&&selected&&run&&data&&<>
        <div className="strip mb-4">{companyPicker}{research}
          <button className="good" onClick={()=>open(tab===1?2:1)}>{tab===1?"Committee":"Company analysis"} →</button></div>
        <p className="mb-4">Individual research uses the run controls above and keeps all evidence checks.</p>
        {tab===1?<Analysis row={selected} run={run} groups={setup.groups}/>:<Committee decisions={decisions} selected={selected} select={select}/>}
      </>}
      {tab===3&&<section className="panel"><div className="strip"><h2 className="mr-auto">Run history</h2>
        <button className="tab" disabled={!offset||busy} onClick={()=>perform(async()=>{await historyAt(offset-30)})}>Newer</button>
        <button className="tab" disabled={journal.length<30||busy} onClick={()=>perform(async()=>{await historyAt(offset+30)})}>Older</button></div>
        <p>Replay reads the saved evidence and decisions with zero API calls to external services.</p>
        {journal.length===0&&<p>No saved runs on this page.</p>}
        {journal.map(j=><article key={j.id} className="line strip"><div className="mr-auto"><b>{j.session_day} · {profileName(j.profile)} · {j.mode} {j.symbol}</b>
          <p>{stamp(j.created)} · {j.id.slice(0,8)} · {j.error||setup.stages[j.stage]}</p>
          {Object.entries(j.decisions||{}).map(([s,d])=><span key={s} className={"mr-3 "+statusColor(d.decision)}>{s} · {d.decision}</span>)}</div>
          <button className="tab" disabled={busy} onClick={()=>perform(async()=>{await inspect(j.id,j.status==="complete");open(0)})}>{j.status==="complete"?"Replay":j.status}</button>
        </article>)}</section>}
      {tab===4&&<Settings setup={setup} current={profile} busy={busy} save={(path,body)=>perform(async()=>{
        const saved=await api(path,body);setSetup(await api(""));if(saved.id)choose(saved.id)
        notify(saved.id?"Profile version saved and selected.":"Schedule saved.")
      })}/>}
    </main>
  </div>
}
