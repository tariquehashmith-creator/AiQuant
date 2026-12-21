import {useEffect,useState} from "react"
import {Detail,sides,Study,Post,request} from "./model"
import {inr,ratio,usd,stamp} from "../operations/model"
import {PairTable} from "./performance"

export function Decisions({d,inspect}:{d:Detail,inspect:(i:number)=>void}){
  const [filter,choose]=useState("Changes")
  const changes=d.interventions.filter(x=>x.verdict!=="Accept")
  const ranked=changes.filter(x=>x.estimate!==null).sort((a,b)=>b.estimate!-a.estimate!)
  const rows=filter==="Changes"?changes:d.interventions.filter(x=>filter==="All"||x.verdict===filter)
  return <section className="oq-box"><h2>Decision Intelligence</h2>
    <p>Estimates compare Astra’s proposed shares with the original target from the next open through the fifth close, before fees and execution limits. A hold keeps existing shares. Only completed windows have estimates.</p>
    <div className="oq-grid tr-two tr-estimates">{[["Avoided loss",ranked.find(x=>x.estimate!>0)],["Missed gain",ranked.slice().reverse().find(x=>x.estimate!<0)]].map(([name,x])=>{
      const move=typeof x==="object"?x:undefined
      return <div key={String(name)}><small>{String(name)} · largest estimate</small><strong>{move?inr(move.estimate!):"—"}</strong>
        {move&&<button className="tr-link" onClick={()=>inspect(move.step)}>{move.symbol} · Session {move.step+1} →</button>}</div>})}</div>
    <div className="oq-choice">{["Changes","All","Accept","Hold","Reduce","Exit"].map(x=><button key={x} aria-pressed={x===filter} onClick={()=>choose(x)}>{x}</button>)}</div>
    {!rows.length&&<p>No matching committee decisions.</p>}
    {rows.slice().reverse().map(x=><div className="oq-item" key={x.symbol+x.step}>
      <button className="tr-link" onClick={()=>inspect(x.step)}>S{x.step+1} · {x.symbol} ↗</button>
      <b>{x.verdict} · {x.original}% → {x.verdict==="Hold"?"unchanged":x.weight+"%"}</b>
      <p>{x.reason}</p><span>{x.estimate===null?"No estimate":inr(x.estimate)}</span></div>)}
  </section>
}

export function Risk({d,review}:{d:Detail,review:(side:string)=>void}){
  const last=d.days.at(-1)
  const p=d.trial.config.mandate.paper
  return <><div className="oq-grid tr-two">{sides.map(side=>{
    const a=d.accounts[side],r=d.report[side],m=last?.metrics[side]
    return <section className="oq-box" key={side}><div className="oq-row"><h2>{side}</h2><span>{a.matched?"Matched":"Check ledger"}</span></div>
      <p>{a.fresh?"Current marks":"Stale prices"} · {Object.keys(a.positions).length} holdings · {ratio(m?.exposure||0)} invested</p>
      {a.risk&&<div className="tr-warn">{a.risk}. Increases blocked. {d.trial.state!=="Complete"&&<button className="tr-link" disabled={!a.fresh} onClick={()=>review(side)}>Review restriction →</button>}</div>}
      <div className="oq-item">Peak drawdown <b>{ratio(r.drawdown)}</b></div><div className="oq-item">Risk breaches <b>{r.breaches}</b></div>
      <div className="oq-item">Rejected orders <b>{r.blocked}</b></div>
      <h3>Sector exposure</h3>
      {Object.entries(m?.sectors||{}).map(([k,v])=><div className="oq-alloc" key={k}><div className="oq-row">{k}<b>{ratio(100*v/a.equity)}</b></div>
        <div className="oq-track"><div style={{width:Math.min(100,v/a.equity*100)+"%",background:"var(--mint)"}}/></div></div>)}
      {!Object.keys(a.positions).length&&<p>Cash only</p>}</section>
  })}</div><section className="oq-box"><h2>Shared risk policy</h2>
  <p>{p.issuer}% per issuer · {p.sector}% per sector · {p.holdings} holdings. A {p.daily}% daily loss or {p.drawdown}% drawdown restricts increases on that portfolio. An operator release resets its risk peak. Historical drawdown stays on the scorecard.</p>
  <p>An emergency stop cancels queued orders for both sides. A pause preserves them.</p></section></>
}

function Candidate({x,post,busy}:{x:Study,post:Post,busy:boolean}){
  return <div className="oq-entry"><div className="oq-row"><b>Week {(x.step+1)/5} · {x.hypothesis}</b><span className="tr-up">{x.decision||x.gate}</span></div>
    <p>Scores against the lab reference · Development {x.dev.score??"—"} / {x.base.score??"—"} · Walk-forward {x.validation.score??"—"} / {x.benchmark.score??"—"}</p>
    <p>Validation drawdown {x.validation.drawdown===null?"—":ratio(x.validation.drawdown)} · Reference {x.benchmark.drawdown===null?"—":ratio(x.benchmark.drawdown)}</p>
    <div className="tr-actions">{x.dev.score!==null&&<a className="tr-link" href={"/lab?run="+x.development}>Development ↗</a>}
      {x.validation.score!==null&&<a className="tr-link" href={"/lab?run="+x.validation_id}>Validation ↗</a>}</div>
    {!x.decision&&x.gate!=="Testing"&&<form className="tr-actions" onSubmit={async e=>{
      e.preventDefault();const f=e.currentTarget,body=Object.fromEntries(new FormData(f));f.reset();await post("ops/candidates/"+x.id,body)
    }}><select aria-label="Candidate decision" name="decision">{x.gate==="Reviewable"&&<option>Shortlist</option>}<option>Reject</option></select>
      <input name="password" placeholder="Operator password" aria-label="Candidate password" type="password" required/>
      <button disabled={busy} className="tab">Record choice</button></form>}
  </div>
}

export function Research({d,post,busy}:{d:Detail,post:Post,busy:boolean}){
  return <><section className="oq-box"><h2>Research Lab · {d.weeks.length}/12 reviews</h2>
    <p>Each five-session window produces one isolated experiment. Shortlisting leaves both portfolios unchanged.</p>
    {!d.weeks.length&&<p>Weekly findings will appear after the first five sessions.</p>}
    {d.weeks.slice().reverse().map(w=><details key={w.week}><summary>Week {w.week} · {inr(w.gap)} gap · {w.comparable?"Comparable":"Interrupted"}</summary>
      <PairTable rows={[["Net result",...sides.map(s=>inr(w[s].net))],["Fees",...sides.map(s=>inr(w[s].fees))],
        ["Rejected orders",...sides.map(s=>w.blocked[s])],["Research",...sides.map(s=>usd(w[s].simulated))]]}/>
      {sides.map(s=><div key={s}><h3>{s}</h3><p>{w[s].analysis} {w[s].exceptions.join(" · ")}</p>
        <p>{Object.entries(w[s].contributions).map(([symbol,v])=>symbol+" "+inr(v)).join(" · ")}</p></div>)}</details>)}
    </section><section className="oq-box"><h2>Ranked candidates</h2><p>Passing experiments first, then highest validation score. Repeated hypotheses reuse completed lab runs.</p>
    {d.candidates.map(x=><Candidate key={x.id} x={x} post={post} busy={busy}/>)}</section></>
}

export function Timeline({d,initial}:{d:Detail,initial:number}){
  const [step,select]=useState(initial)
  const [detail,set]=useState<Record<string,unknown>>(),[error,warn]=useState("")
  const day=d.days[step]
  useEffect(()=>{
    let live=true
    set(undefined);warn("")
    if(day)request<Record<string,unknown>>("trials/"+d.trial.id+"/sessions/"+step).then(x=>{if(live)set(x)}).catch(e=>{if(live)warn(e.message)})
    return ()=>{live=false}
  },[d.trial.id,step,!!day,d.trial.completed,d.trial.state])
  return <><section className="oq-box"><div className="oq-row"><h2>Session Timeline</h2>
    {day&&<select aria-label="Inspect session" value={step} onChange={e=>select(+e.target.value)}>{d.days.map(r=>
      <option key={r.step} value={r.step}>Session {r.step+1} · {r.day}</option>)}</select>}</div>
    {day?<><p>{day.phase} · {day.scenario} · Recorded {stamp(day.recorded)}</p>
      <PairTable rows={[["Review",...sides.map(s=>day.metrics[s].status)],["Equity",...sides.map(s=>inr(day.metrics[s].equity))],
        ["Fills",...sides.map(s=>day.metrics[s].fills)],["Restriction",...sides.map(s=>day.metrics[s].risk||"None")]]}/>
      {error&&<p role="alert">{error}</p>}
      {detail&&[...sides,"snapshot"].map(k=><details key={k}><summary>{k==="snapshot"?"Shared market snapshot":k+" · decisions, checks, orders and ledger"}</summary>
        <pre>{JSON.stringify(detail[k],null,2)}</pre></details>)}</>:<p>Waiting for the first session.</p>}</section>
    <section className="oq-box"><h2>Trial events</h2>{d.events.map(x=><div className="oq-item" key={x.id}><b>{x.kind}</b><p>{x.note}</p><span>{stamp(x.created)}</span></div>)}</section></>
}

export function Evaluation({d,decide}:{d:Detail,decide:()=>void}){
  const t=d.trial,r=d.report,m=t.config.mandate
  return <><section className="oq-box"><div className="oq-row"><h2>Final evaluation</h2>
    {!d.integrity&&<div className="tr-actions"><a className="tab" href={"/api/trials/"+t.id+"/export/csv"}>Download CSV</a>
      {r.verdict&&<a className="oq-primary" href={"/api/trials/"+t.id+"/export/pdf"}>Download PDF</a>}</div>}</div>
    {r.verdict?<><strong>{r.verdict} · {r.margin>0?"+":""}{r.margin} points</strong>
      <p>Astra won {r.wins} and lost {r.losses} of {r.comparable} comparable weeks. This recommendation applies only to this synthetic trial.</p>
      <PairTable rows={[...Object.entries(m.scoring).map(([name,max])=>[name+" / "+max,...sides.map(s=>r[s].points[name])]),["Total / 100",r.Baseline.total,r.Astra.total]]}/>
      {t.decision?<p>Operator chose {t.decision} · {t.rationale}</p>:<button className="oq-primary" onClick={decide}>Record operator decision</button>}</>:
      <p>{d.integrity||"A recommendation becomes available after 60 reconciled sessions. CSV contains completed observations."}</p>}
    </section><section className="oq-box"><h2>Frozen scorecard</h2>{m.rules.map(x=><p key={x} className="oq-entry">{x}</p>)}
    <p>Decisions are advisory. A new trial requires a separate approval.</p></section></>
}
