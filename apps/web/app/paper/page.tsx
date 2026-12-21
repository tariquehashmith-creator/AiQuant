"use client"

import {useEffect,useState} from "react"
import {Activity,ArrowLeft,ArrowRight,ShieldCheck,OctagonPause} from "lucide-react"
import {Button} from "../../components/ui/button"
import "./paper.css"
import {selectAccount,useOps} from "../operations/model"

type MoneyRow={cash:number,equity:number}
type Account=MoneyRow & {id:string,name:string,step:number,halt:string,risk:string,peak:number,matched:boolean,fresh:boolean}
type Session=MoneyRow & {step:number,day:string,scenario:string,processed:string,matched:boolean,
  review:{status:string,roles:Record<string,string>}}
type Order={id:number,symbol:string,side:string,qty:number,status:string,reason:string,reserved:number,
  filled:number,price:number,fees:number,locked:number,signal_day:string,due_day:string,
  proposal:{reason:string,weight:number,action:string}}
type Data={account?:Account,accounts:{id:string,name:string}[],next:string,today:string,expiry:string,
  previous:number,active:boolean,reserved:number,first:string,last:string,renewal:string,scenarios:string[],
  policy:{version:string,strategy:string,universe:Record<string,string>,fingerprint:string,capital:number,
    duration:number,issuer:number,sector:number,daily:number,drawdown:number},
  holdings:{symbol:string,qty:number,price:number,sector:string}[],orders:Order[],sessions:Session[],
  events:{id:number,step:number,reason:string,event:string,intent:number,created:string}[],
  postings:{id:number,intent:number,symbol:string,shares:number,cash:number,fees:number,capital:number,securities:number}[]}
const money=(n:number)=>n==null?"—":(n/100).toLocaleString("en-IN",{style:"currency",currency:"INR"})
const stamp=(s:string)=>new Date(s).toLocaleString("en-IN",{timeZone:"Asia/Kolkata"})+" IST"
const pct=(n:number)=>n.toFixed(2)+"%"
const tabs=["Orders","Holdings","Ledger","Sessions","Audit log"]
async function api(path:string,body?:object){
  const r=await fetch("/api/"+path,{cache:"no-store",method:body?"POST":"GET",
    headers:{"X-Quant":"1","Content-Type":"application/json"},body:body?JSON.stringify(body):undefined})
  if(r.status===401){location.replace("/");throw Error("Sign in again.")}
  if(!r.ok){
    const message=(await r.json().catch(()=>({}))).detail
    throw Error(typeof message==="string"?message:r.status===429?"Too many attempts. Wait a minute.":"Unable to complete this request.")
  }
  return r.json()
}
function Head({titles}:{titles:string[]}){
  return <thead><tr>{titles.map(t=><th key={t}>{t}</th>)}</tr></thead>
}

export default function Paper(){
  const ctx=useOps()
  const [data,set]=useState<Data>(),[busy,lock]=useState(false),[problem,warn]=useState("")
  const [tab,open]=useState(0),[mode,prompt]=useState(""),[name,rename]=useState("Momentum trial")
  const [reason,note]=useState(""),[scenario,choose]=useState("Normal"),[evidence,inspect]=useState("")
  const [filter,find]=useState(""),[draft,identify]=useState("")
  const a=data?.account,p=data?.policy
  async function perform(fn:()=>Promise<void>){
    lock(true);warn("")
    try{await fn()}catch(e){warn((e as Error).message)}finally{lock(false)}
  }
  async function refresh(id?:string){
    const result=await api("portfolio"+(id?"?account="+id:""))
    set(result);prompt("");note("");inspect("");choose("Normal");find("")
    if(result.account)selectAccount(result.account.id)
  }
  useEffect(()=>{perform(async()=>{
    const saved=localStorage.getItem("aqPortfolio")
    if(saved){
      try{await refresh(saved);return}catch{localStorage.removeItem("aqPortfolio")}
    }
    await refresh()
  })
    const tab=Number(new URLSearchParams(location.search).get("tab"))
    if(tab>0&&tab<tabs.length)open(tab)
  },[])
  useEffect(()=>{
    const selected=ctx?.data.current
    if(!selected||!a||busy)return
    if(selected.id!==a.id||selected.step!==a.step||selected.halt!==a.halt){
      perform(()=>refresh(selected.id))
    }
  },[ctx?.data.current?.id,ctx?.data.current?.step,ctx?.data.current?.halt])
  function request(action:string){
    if(action==="new")identify(crypto.randomUUID())
    prompt(action);note("");warn("")
  }
  const approving=mode==="new"||mode==="renew"
  async function act(action:string,password?:string,order?:number){
    const account=action==="new"?draft:a?.id
    if(approving&&action===mode){
      await api("strategies/"+p.version+"/approve",{account,name:action==="new"?name:a.name,
        fingerprint:p.fingerprint,password,expected:action==="new"?-1:a.step,previous:action==="new"?null:data.previous})
    }else if(action==="advance"){
      await api("paper/advance",{account,step:a.step+1,scenario})
    }else{
      await api("paper/"+action,{account,reason:reason.trim()||"Operator requested "+action,password,order})
    }
    await refresh(account)
  }
  if(!data)return <main className="wrap"><a href="/">Dashboard</a><p>{problem||"Reading paper portfolio…"}</p></main>
  const current=data.sessions?.[0]
  const invested=a?a.equity-a.cash:0
  const orders=data.orders?.filter(o=>[o.symbol,o.reason,o.status,o.side].join(" ").toLowerCase().includes(filter.toLowerCase()))
  const limits=<div className="limits">
    {[[p.issuer,"Per issuer"],[p.sector,"Per sector"],[p.daily,"Daily loss"],[p.drawdown,"Drawdown"]].map(([v,k])=>
      <div key={k}><p>{k}</p><b>{v}%</b></div>)}
  </div>
  return <div className="paper">
    <header><div className="wrap flex items-center"><a href="/" className="flex items-center gap-2 font-semibold"><Activity className="logo"/>AI Quant Labs</a>
      <span className="pill">Paper · Synthetic</span></div></header>
    <main className="wrap">
      <a href="/" className="muted flex gap-2 items-center"><ArrowLeft size={14}/>Dashboard</a>
      <div className="row my-6"><div className="mr-auto"><small>EXECUTION / M6</small><h1>Paper portfolio</h1>
        <p>Local simulation · no broker · manual sessions</p></div>
        {a&&<button className="halt" disabled={busy} onClick={()=>perform(()=>act("halt"))}><OctagonPause size={17}/>Emergency stop</button>}
      </div>
      {problem&&<p role="alert" className="notice">{problem}</p>}
      {a&&<div className="row mb-4">
        <select disabled={busy} aria-label="Portfolio" value={a.id} onChange={e=>{const id=e.target.value;perform(()=>refresh(id))}}>
          {data.accounts.map(item=><option key={item.id} value={item.id}>{item.name} · {item.id.slice(0,6)}</option>)}</select>
        <button className="tab" disabled={busy} onClick={()=>perform(()=>refresh(a.id))}>Refresh</button>
        <button className="tab ml-auto" disabled={busy} onClick={()=>request("new")}>+ New portfolio</button>
      </div>}
      {!a&&<section className="panel intro"><small><ShieldCheck size={16}/> OPERATOR APPROVAL REQUIRED</small>
        <h2>Test a portfolio one session at a time</h2>
        <p>Start with {money(p.capital*100)} in virtual cash. Inspect Friday proposals, advance to the next open and follow each fill into the ledger. You can simulate gaps, missing prices and outages.</p>
        {limits}
        <Button disabled={!!mode||busy} onClick={()=>request("new")}>Review paper mandate <ArrowRight size={16}/></Button></section>}
      {mode&&<form className="panel review" onSubmit={e=>{
        e.preventDefault()
        const form=e.currentTarget
        const password=new FormData(form).get("password") as string
        form.reset()
        perform(()=>act(mode,password||undefined))
      }}>
        <small>OPERATOR REVIEW</small>
        <h2>{approving?"Approve paper mandate":mode==="resume"?"Resume after review":mode==="restore"?"Restore from ledger":"Revoke approval"}</h2>
        {approving?<><p>{p.version} · {money(p.capital*100)} starting capital · {Object.keys(p.universe).length} fictional companies · {p.duration} sessions through {mode==="new"?data.last:data.renewal}.</p>
          <p>Rank by 60-session momentum every Friday. Buy, reduce or exit whole shares at the next simulated weekday open. Target ten holdings. Unfilled quantities expire. This mandate applies only to this synthetic portfolio.</p>
          {limits}
          <details><summary>Frozen universe, costs and policy</summary><pre>{JSON.stringify(p,null,2)}</pre></details>
          {mode==="new"?<label>Portfolio name<input value={name} required maxLength={64} onChange={e=>rename(e.target.value)}/></label>:<b>{a.name}</b>}
        </>:<>
          <p>{mode==="revoke"?"Cancel open orders and stop future orders. Holdings remain on the books.":mode==="restore"?"Rebuild cash and shares from verified postings. The emergency stop stays active.":"Confirm that the incident is resolved. A loss review resets the drawdown reference to current equity. Cancelled orders stay cancelled."}</p>
          <label>Review reason<input required maxLength={300} value={reason} onChange={e=>note(e.target.value)}/></label>
        </>}
        {mode!=="revoke"&&<label>Operator password<input name="password" type="password" autoComplete="current-password" maxLength={256} required/></label>}
        <div className="row mt-4"><Button type="submit" disabled={busy||(!approving&&!reason.trim())}>{approving?"Approve simulation":mode==="resume"?"Confirm resume":mode==="restore"?"Restore balances":"Confirm revocation"}</Button>
          <button type="button" className="tab" onClick={()=>prompt("")}>Cancel</button></div>
      </form>}
      {a&&<>
        {(a.halt||a.risk||!a.matched||!a.fresh)&&<section className="notice" role="alert">
          <b>{a.halt||a.risk||"Stale prices"}</b>
          <p>{!a.matched?"Reconciliation failed. Inspect the ledger before restoring balances.":a.halt?"Orders blocked. Monitoring continues.":a.risk?"New exposure blocked. Reductions are permitted.":"Advance with fresh inputs to restore price checks."}</p>
          <div className="row mt-3">
            {!a.matched&&a.halt&&<button className="tab" onClick={()=>request("restore")}>Review ledger repair</button>}
            {(a.halt||a.risk)&&<button className="tab" disabled={!a.fresh||!a.matched} onClick={()=>request("resume")}>Review and resume</button>}
          </div></section>}
        <section className="panel desk">
          <div className="row"><div className="mr-auto"><small>{data.today||"AWAITING FIRST SESSION"}</small>
            <h2>{money(a.equity)}</h2><p>Portfolio value · {pct(100*(a.equity/(p.capital*100)-1))} since inception</p></div>
            <div><b className={a.matched?"good":"bad"}>{a.matched?"Ledger reconciled":"Ledger mismatch"}</b><p>{a.step<0?"No price observations":a.fresh?"Current session prices":"Stale prices"}</p></div>
          </div>
          <div className="allocation"><div style={{width:pct(100*invested/a.equity)}}/><div style={{width:pct(100*data.reserved/a.equity)}}/></div>
          <div className="limits">{[["Holdings",invested],["Reserved cash",data.reserved],["Available cash",a.cash-data.reserved],["Peak equity",a.peak]].map(([k,v])=>
            <div key={k}><p>{k}</p><b>{money(+v)}</b></div>)}</div>
          <div className="row"><div className="mr-auto"><b>Next session · {data.next}</b>
            <p>{data.active?"Approved through "+data.expiry:"Approval expired or revoked"} · {a.step+1} sessions processed</p></div>
            <select aria-label="Session scenario" value={scenario} onChange={e=>choose(e.target.value)}>{data.scenarios.map(s=><option key={s}>{s}</option>)}</select>
            {ctx?.data.current?.running?<a className="good" href="/operations#automation">Manage automation →</a>:
            <Button disabled={busy||!!mode||!a.matched} onClick={()=>perform(()=>act("advance"))}>Advance session <ArrowRight size={15}/></Button>}
          </div>
          <details><summary>Risk limits and approval</summary>{limits}<p>{a.name} · {a.id} · {p.version}</p>
            <div className="row mt-3">
              <button className="tab" disabled={busy} onClick={()=>perform(()=>act("reconcile"))}>Reconcile now</button>
              {data.active?<button className="bad" onClick={()=>request("revoke")}>Revoke approval</button>:<button className="good" onClick={()=>request("renew")}>Renew approval</button>}
            </div></details>
        </section>
        <nav className="row my-5">{tabs.map((t,i)=><button key={t} className="tab" aria-pressed={tab===i} onClick={()=>open(i)}>{t}</button>)}</nav>
        <section className="panel">
          <div className="row mb-4"><h2 className="mr-auto">{tabs[tab]}</h2>
            {tab===0&&<input type="search" aria-label="Filter orders" placeholder="Symbol, status or reason" value={filter} onChange={e=>find(e.target.value)}/>}
            {current&&<p>{current.review.status} · {stamp(current.processed)}</p>}</div>
          {tab===0&&!orders.length&&<p>No matching orders. Friday reviews run at the close.</p>}
          {tab===1&&!data.holdings.length&&<p>No shares held.</p>}
          <div className="overflow-auto"><table>
          {tab===0&&!!orders.length&&<><Head titles={["ID","Company","Action","Status","Shares","Target","Due","Reserved","Fill","Fees","Decision"]}/>
            <tbody>{orders.map(o=><tr key={o.id}><td>#{o.id}</td><td>{o.symbol}</td><td>{o.side}</td>
              <td className={["Queued","Filled"].includes(o.status)?"good":"bad"}>{o.status}</td><td>{o.filled||0} / {o.qty}</td>
              <td>{o.proposal.weight}%</td><td>{o.due_day}</td><td>{o.locked?o.locked+" shares":money(o.reserved)}</td><td>{money(o.price)}</td><td>{money(o.fees)}</td>
              <td>{o.reason}<p>{o.proposal.reason}</p>{o.status==="Queued"&&<button className="bad" disabled={busy} onClick={()=>perform(()=>act("cancel",undefined,o.id))}>Cancel #{o.id}</button>}</td></tr>)}</tbody></>}
          {tab===1&&!!data.holdings.length&&<><Head titles={["Company","Sector","Shares","Close","Value","Weight"]}/>
            <tbody>{data.holdings.map(h=><tr key={h.symbol}><td>{h.symbol}</td><td>{h.sector}</td><td>{h.qty}</td><td>{money(h.price)}</td><td>{money(h.qty*h.price)}</td><td>{pct(100*h.qty*h.price/a.equity)}</td></tr>)}</tbody></>}
          {tab===2&&<><Head titles={["Posting","Order","Company","Shares","Cash","Securities","Fees","Capital"]}/>
            <tbody>{data.postings.map(r=><tr key={r.id}><td>{r.id}</td><td>{r.intent||"Opening balance"}</td><td>{r.symbol||"—"}</td><td>{r.shares}</td>
            {[r.cash,r.securities,r.fees,r.capital].map((v,i)=><td key={i}>{money(v)}</td>)}</tr>)}</tbody></>}
          {tab===3&&<><Head titles={["Session","Scenario","Value","Cash","Ledger","Review","Evidence"]}/>
            <tbody>{data.sessions.map(s=><tr key={s.step}><td>{s.day}</td><td>{s.scenario}</td><td>{money(s.equity)}</td><td>{money(s.cash)}</td>
              <td>{s.matched?"Matched":"Mismatch"}</td><td>{s.review.status}</td><td><button className="good" onClick={()=>perform(async()=>inspect(JSON.stringify(await api("paper/"+a.id+"/sessions/"+s.step),null,2)))}>Inspect session</button></td></tr>)}</tbody></>}
          {tab===4&&<><Head titles={["Audit ID","Processed · IST","Session","Order","Event","Reason"]}/>
            <tbody>{data.events.map(r=><tr key={r.id}><td>{r.id}</td><td>{stamp(r.created)}</td><td>{r.step+1}</td><td>{r.intent||"—"}</td><td>{r.event}</td><td>{r.reason}</td></tr>)}</tbody></>}
          </table></div>
          {tab===3&&evidence&&<pre>{evidence}</pre>}
          {tab===0&&current&&Object.entries(current.review.roles).map(([k,v])=><p key={k} className="mt-3"><b>{k}</b> · {v}</p>)}
          <p className="mt-4">Showing the latest 60 sessions and up to 150 records per journal. All values are simulated.</p>
        </section>
      </>}
    </main>
  </div>
}
