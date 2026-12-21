"use client"

import {useEffect,useState} from "react"
import {Activity,ArrowLeft,ArrowUpRight,FlaskConical,Play,Library,SlidersHorizontal,ChartNoAxesCombined,Columns2,ShieldCheck,History} from "lucide-react"
import {Button} from "../../components/ui/button"
import {api,Config,Run,Setup,Version,fmt,caption,Options,Trial} from "./model"
import {Builder,options} from "./builder"
import {Comparison,Performance,Robustness} from "./report"
import "./lab.css"

const names=["Strategy library","Strategy builder","Backtest runner","Performance report","Comparison","Robustness lab","AI research lab","Experiment journal"]
const icons=[Library,SlidersHorizontal,Play,ChartNoAxesCombined,Columns2,ShieldCheck,FlaskConical,History]
const title=(v:Version)=>v.name+" · v"+v.version
const phase={"Development":"2017–2020 · 1,008 sessions","Walk-forward":"2021–2023 · three annual folds","Final":"2024–2025 · protected holdout"}

export default function Lab(){
  const [setup,configure]=useState<Setup>()
  const [tab,open]=useState(0),[busy,lock]=useState(false),[error,warn]=useState(""),[notice,notify]=useState("")
  const [draft,edit]=useState<Config>(),[revision,reset]=useState(0),[id,select]=useState(0)
  const [runs,history]=useState<Run[]>([]),[current,view]=useState<Run>(),[offset,page]=useState(0)
  const [picked,pick]=useState<Run[]>([]),[query,find]=useState("")
  const [loadingPick,setLoadingPick]=useState("")
  const [period,choose]=useState("Development"),[scenario,cost]=useState("Standard"),[robust,stress]=useState(false)
  const [seed,randomize]=useState(17),[paths,sample]=useState(1000),[method,search]=useState("Grid"),[count,budget]=useState(10)
  const pending=!!current&&["queued","running"].includes(current.status)
  async function perform(fn:()=>Promise<void>){
    lock(true);warn("");notify("")
    try{await fn()}catch(e){warn((e as Error).message)}finally{lock(false)}
  }
  async function refresh(start=0){
    const list:Run[]=await api("/runs?offset="+start)
    history(list);page(start)
    return list
  }
  async function load(key:string){
    const r:Run=await api("/runs/"+key)
    view(r)
    return r
  }
  useEffect(()=>{perform(async()=>{
    const state:Setup=await api("")
    configure(state);edit(state.templates[0]);select(state.versions[0]?.id||0)
    const list=await refresh()
    const params=new URLSearchParams(location.search),tab=Number(params.get("tab")),runId=params.get("run")
    if(runId){await load(runId);open(3)}
    else if(tab>0&&tab<names.length)open(tab)
    else if(list.length&&["queued","running"].includes(list[0].status))await load(list[0].id)
  })},[])
  useEffect(()=>{
    if(!pending||!current)return
    let active=true,inFlight=false
    const timer=setInterval(async()=>{
      if(inFlight)return
      inFlight=true
      try{
        const r:Run=await api("/runs/"+current.id)
        if(active){
          view(prev=>prev?.id===r.id?r:prev)
          if(["failed","complete"].includes(r.status))await refresh()
        }
      }catch(e){if(active)warn((e as Error).message)}
      finally{inFlight=false}
    },2200)
    return ()=>{active=false;clearInterval(timer)}
  },[pending,current?.id])
  function go(i:number){
    open(i);warn("");notify("")
    if(i===7||i===4||i===3||i===5)perform(async()=>{await refresh()})
    window.scrollTo(0,0)
  }
  function change(cfg:Config){
    edit(cfg);reset(n=>n+1);go(1)
  }
  async function save(cfg:Config){
    const data=await api("/strategies",cfg)
    configure(await api(""));select(data.id);edit(cfg)
    open(2);notify("Version saved. Identical drafts reuse the same version.")
    window.scrollTo(0,0)
  }
  async function launch(research:boolean){
    const final=!research&&period==="Final"
    if(final&&!window.confirm("Freeze this version and open its protected 2024–2025 period? Only one final evaluation is permitted per version."))return
    const body:Options={strategy:id,method:research?method:"",count:research?count:10,seed,
      period:research?"Development":period,robust:final||(!research&&robust),scenario:research||final?"Standard":scenario,
      paths:research?1000:paths,confirm_final:final}
    const result=await api("/runs",body)
    await load(result.id);await refresh();open(research?6:3)
    window.scrollTo(0,0)
  }
  async function revisit(key:string){
    const run=await load(key)
    open(run.options.method?6:3)
    window.scrollTo(0,0)
  }
  function compare(key:string,checked:boolean){
    if(!checked){pick(rows=>rows.filter(row=>row.id!==key));return}
    if(current?.id===key){pick(rows=>[...rows,current]);return}
    setLoadingPick(key)
    perform(async()=>{
      try{
        const row:Run=await api("/runs/"+key)
        pick(rows=>[...rows,row])
      }finally{setLoadingPick("")}
    })
  }
  function proposal(trial:Trial){
    if(current)change({...current.config,...trial.params,name:current.name.slice(0,43)+" · trial "+trial.index,hypothesis:trial.hypothesis})
  }
  async function decision(value:string){
    if(!current||!window.confirm(value+"? This records a research decision only."))return
    await api("/runs/"+current.id+"/review",{decision:value})
    await load(current.id);await refresh()
    notify("Review recorded. No trading permissions changed.")
  }
  if(!setup||!draft)return <main className="wrap"><p>{error||"Opening strategy lab…"}</p></main>
  const versions=setup.versions,selected=versions.find(v=>v.id===id)
  const results=runs.filter(r=>!r.options.method&&r.status==="complete")
  const run=current?.status==="complete"&&!current.options.method?current:undefined
  const profile=<label>Saved strategy<select value={id} onChange={e=>select(+e.target.value)}>
    {versions.map(v=><option key={v.id} value={v.id}>{title(v)}</option>)}</select></label>
  const empty=<section className="panel"><h2>Choose a strategy first</h2><p>Use a library template or save a custom version from the builder.</p>
    <Button className="mt-4" onClick={()=>go(0)}>Open library</Button></section>
  return <div className="strategy">
    <header><div className="wrap flex items-center gap-3"><a href="/" className="flex items-center gap-2 font-semibold"><Activity className="logo"/>AI Quant Labs</a>
      <a className="good ml-auto" href="/screener">Screener</a><span className="pill">Paper · Synthetic</span></div></header>
    <main className="wrap">
      <a className="muted flex gap-2 items-center" href="/"><ArrowLeft size={14}/>Dashboard</a>
      <div className="labrow mt-5"><div className="mr-auto"><small>RESEARCH / M5</small><h1>Strategy lab</h1></div>
        <p>50 fictional companies · 2,520 sessions<br/>Exploratory simulation · no external calls</p></div>
      <div className="labShell">
        <nav>{names.map((label,i)=>{const Icon=icons[i];return <button key={label} aria-pressed={i===tab} onClick={()=>go(i)}><Icon size={16}/>{label}</button>})}</nav>
        <div className="labContent">
          <div className="labrow"><h2 className="mr-auto">{names[tab]}</h2>
            {tab===0&&<Button onClick={()=>change({...setup.templates[0],name:"New strategy",hypothesis:""})}>+ New strategy</Button>}
          </div>
          {error&&<p role="alert" className="labnote">{error}</p>}{notice&&<p role="status" className="labnote good">{notice}</p>}
          {pending&&current&&<section className="panel" role="status"><small>{current.status.toUpperCase()} / {current.id.slice(0,8)}</small>
            <h3>{caption(current)}</h3><p>{current.options.method?current.progress+" / "+current.options.count+" trials":"Simulating the portfolio and benchmarks"}. You can leave this page and reopen the run from the journal.</p></section>}
          {current?.status==="failed"&&<p role="alert">Experiment failed · {current.error}. The attempt is retained in the journal.</p>}
          {tab===0&&<>
            <section className="panel spotlight"><small>REFERENCE STRATEGY / V1</small><h2>60-session momentum</h2>
              <p>Rank at Friday close. Select ten companies, trade at the next eligible open and track results against cash and equal weight.</p>
              <div className="labrow mt-4"><Button disabled={busy} onClick={()=>perform(()=>save(setup.templates[0]))}><Play size={15}/>Use momentum baseline</Button>
                <button className="good" onClick={()=>change(setup.templates[0])}>Inspect rules ↗</button></div>
            </section>
            {!!versions.length&&<section className="panel"><h3>Saved versions</h3>{versions.map(v=><div className="labrow version" key={v.id}>
              <b className="mr-auto">{title(v)}</b><button className="tab" onClick={()=>change(v.config)}>Edit copy</button>
              <button className="tab" onClick={()=>{select(v.id);go(2)}}>Run</button></div>)}</section>}
            <div className="labcards">{setup.templates.map((s,i)=><article key={s.name} className="panel">
              <small>0{i+1} / {s.rebalance.toUpperCase()}</small><h3>{s.name}</h3><p>{s.hypothesis}</p>
              <div className="labrow mt-4"><button className="good mr-auto" onClick={()=>change(s)}>Customize</button>
                <button className="tab" disabled={busy} onClick={()=>perform(()=>save(s))}>Use template ↗</button></div>
            </article>)}</div>
          </>}
          {tab===1&&<Builder key={revision} cfg={draft} setup={setup} set={edit} busy={busy} save={validate=>perform(async()=>{
            if(validate){await api("/validate",draft);notify("Rules passed validation.")}
            else await save(draft)
            window.scrollTo(0,0)
          })}/>}
          {tab===2&&(!selected?empty:<section className="panel">
            <div className="labgrid">{profile}
              <label>Test period<select value={period} onChange={e=>choose(e.target.value)}>{options(Object.keys(phase))}</select></label>
              <label>Trading costs<select disabled={period==="Final"} value={period==="Final"?"Standard":scenario} onChange={e=>cost(e.target.value)}>{options(setup.scenarios)}</select></label>
              <label>Monte Carlo paths<input type="number" min={100} max={3000} value={paths} onChange={e=>sample(+e.target.value)}/></label>
              <label>Random seed<input type="number" value={seed} onChange={e=>randomize(+e.target.value)}/></label>
            </div>
            <div className="labnote"><b>{phase[period as keyof typeof phase]}</b><p>{selected.config.hypothesis}</p>
              <p>₹{fmt(selected.config.capital)} · {selected.config.max_holdings} holdings · {selected.config.allocation} · {selected.config.rebalance}</p></div>
            <label className="labrow mt-4"><input type="checkbox" checked={robust||period==="Final"} disabled={period==="Final"} onChange={e=>stress(e.target.checked)}/>Full robustness tests</label>
            <p className="my-3">{period==="Final"?"Requires a complete standard walk-forward robustness run without warnings. No tuning on this partition.":"Full testing covers four cost scenarios, seven shocks and a parameter grid. Identical requests reopen the saved report."}</p>
            <Button disabled={busy} onClick={()=>perform(()=>launch(false))}><Play size={16}/>Run backtest</Button>
          </section>)}
          {(tab===3||tab===5)&&<>
            <select aria-label="Saved report" value={run?.id||""} onChange={e=>{const key=e.target.value;perform(async()=>{await load(key)})}}>
              <option value="" disabled>Choose a completed backtest</option>{results.map(r=><option key={r.id} value={r.id}>{caption(r)}</option>)}
              {run&&!results.some(r=>r.id===run.id)&&<option value={run.id}>{caption(run)}</option>}
            </select>
            {!run&&!pending&&<p>Run a backtest or open a completed experiment from the journal.</p>}
            {run&&(tab===3?<Performance run={run}/>:<Robustness run={run}/>)}
            {run&&<section className="panel">
              <div className="labrow"><b className="mr-auto">{run.review||"Research only"}</b>
                {run.options.period==="Final"&&!run.report.warnings.length&&<button disabled={busy} className="good" onClick={()=>perform(()=>decision("Approve for M6 review"))}>Approve for M6 review</button>}
                <button className="bad" disabled={busy} onClick={()=>perform(()=>decision("Reject"))}>Reject</button></div>
              <details><summary>Frozen configuration and provenance</summary><p>{run.engine} · {run.fingerprint}</p>
                <p>Dataset · {run.report.checksum}</p><pre>{JSON.stringify({strategy:run.config,run:run.options},null,2)}</pre></details>
            </section>}
          </>}
          {tab===4&&<>
            <section className="panel"><h3>Select up to four runs from the same period</h3>
              {results.length===0&&<p>No completed backtests yet.</p>}
              {results.map(r=><label key={r.id} className="labrow my-3">
                <input type="checkbox" checked={loadingPick===r.id||picked.some(p=>p.id===r.id)} disabled={busy||!!loadingPick||(!picked.some(p=>p.id===r.id)&&(picked.length>=4||
                  (!!picked.length&&picked[0].summary.checksum!==r.summary.checksum)))}
                  onChange={e=>compare(r.id,e.target.checked)}/>{caption(r)}</label>)}
              {loadingPick&&<p role="status">Loading saved report…</p>}
            </section><Comparison runs={picked}/>
          </>}
          {tab===6&&(!selected?empty:<>
            <section className="panel"><small>LOCAL / SCRIPTED RESEARCH</small><h3>Explore concentration and exit rules</h3>
              <p>The researcher proposes a hypothesis. The developer varies holdings, stop, trailing stop and holding period. The analyst compares development results using Sharpe minus drawdown, penalizing sparse trials.</p>
              <div className="labgrid mt-4">{profile}
                <label>Optimizer<select value={method} onChange={e=>search(e.target.value)}>{options(setup.methods)}</select></label>
                <label>Trial budget<input type="number" min={1} max={50} value={count} onChange={e=>budget(+e.target.value)}/></label>
                <label>Search seed<input type="number" value={seed} onChange={e=>randomize(+e.target.value)}/></label></div>
              <Button className="mt-4" disabled={busy} onClick={()=>perform(()=>launch(true))}>Start research cycle</Button>
              <p className="mt-2">Development only · standard costs · maximum 50 trials and 5 generations</p>
            </section>
            {current?.options.method&&<section className="panel"><h3>{caption(current)}</h3>
              {current.report?.best&&<div className="labnote"><b>Highest objective · Trial {current.report.best.index}</b>
                <p>{current.report.best.hypothesis}</p><p>{current.report.best.assessment}</p></div>}
              {current.trials.map(t=><div className="version" key={t.index}>
                <div className="labrow"><b className="mr-auto">Trial {t.index} · Gen {t.generation} · {t.status}</b>
                  {t.stats&&<button className="good" onClick={()=>proposal(t)}>Open as draft ↗</button>}</div>
                <p>{Object.entries(t.params).map(([k,v])=>k+" "+v).join(" · ")}</p>
                {t.stats&&<p>Objective {fmt(t.objective)} · return {fmt(t.stats["Net return %"])}% · drawdown {fmt(t.stats["Drawdown %"])}%</p>}
                <p>{t.assessment}</p></div>)}</section>}
          </>)}
          {tab===7&&<section className="panel"><div className="labrow">
            <input placeholder="Search this page" aria-label="Search experiments" value={query} onChange={e=>find(e.target.value)}/>
            <button className="tab" disabled={busy} onClick={()=>go(7)}>Refresh</button>
            <button className="tab" disabled={!offset||busy} onClick={()=>perform(async()=>{await refresh(offset-50)})}>Newer</button>
            <button className="tab" disabled={runs.length<50||busy} onClick={()=>perform(async()=>{await refresh(offset+50)})}>Older</button></div>
            {!runs.length&&<p>No experiments on this page.</p>}
            {runs.filter(r=>(caption(r)+r.status).toLowerCase().includes(query.toLowerCase())).map(r=>
              <article className="version" key={r.id}><div className="labrow"><b className="mr-auto">{caption(r)}</b>
                <button disabled={busy} className="good" onClick={()=>perform(()=>revisit(r.id))}>{r.status==="complete"?"Replay":"Inspect"} <ArrowUpRight size={14} className="inline"/></button></div>
                <p>{new Date(r.created).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})} IST · {r.status} {r.error} · {r.review||"Unreviewed"}</p>
                {r.summary?.stats&&<p>Net {fmt(r.summary.stats["Net return %"])}% · Score {fmt(r.summary.score)}</p>}
                {r.options.method&&<p>{r.progress} / {r.options.count} trials</p>}
              </article>)}
          </section>}
        </div>
      </div>
    </main>
  </div>
}
