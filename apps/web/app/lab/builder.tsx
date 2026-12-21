import {useState} from "react"
import {Button} from "../../components/ui/button"
import {Config,Setup,Group,Rule} from "./model"

export function options(items:string[]){return items.map(v=><option key={v} value={v}>{v}</option>)}

function Rules({g,set,setup,level=0}:{g:Group,set:(v:Group)=>void,setup:Setup,level?:number}){
  const add=(item:Rule|Group)=>set({...g,rules:[...g.rules,item]})
  return <div className="rulebox">
    <div className="labrow">
      <select aria-label="Join conditions" value={g.join} onChange={e=>set({...g,join:e.target.value as Group["join"]})}>{options(["AND","OR"])}</select>
      <button type="button" className="tab" onClick={()=>add({feature:"M4 score",op:">=",value:75})}>+ Condition</button>
      {level<3&&<button type="button" className="tab" onClick={()=>add({join:"OR",rules:[]})}>+ Group</button>}
    </div>
    {g.rules.map((r,i)=>{
      const replace=(value:Group|Rule)=>set({...g,rules:g.rules.map((x,j)=>j===i?value:x)})
      return <div className="labrow mt-2" key={i}>
        {"rules" in r?<Rules g={r} set={replace} setup={setup} level={level+1}/>:<>
          <select aria-label="Feature" value={r.feature} onChange={e=>replace({...r,feature:e.target.value})}>{options(setup.features)}</select>
          <select aria-label="Comparison" value={r.op} onChange={e=>replace({...r,op:e.target.value,...(e.target.value==="between"?{value:0,upper:100}:{upper:null})})}>{options(setup.operators)}</select>
          {r.op!=="between"&&<select aria-label="Reference" value={typeof r.value==="number"?"":r.value}
            onChange={e=>replace({...r,value:e.target.value||0})}><option value="">Value</option>{options(setup.features)}</select>}
          {typeof r.value==="number"&&<input aria-label="Threshold" type="number" step="any" value={r.value}
            onChange={e=>replace({...r,value:+e.target.value})}/>}
          {r.op==="between"&&<input aria-label="Upper bound" type="number" step="any" value={r.upper??0} onChange={e=>replace({...r,upper:+e.target.value})}/>}
        </>}
        <button type="button" className="bad" onClick={()=>set({...g,rules:g.rules.filter((_,j)=>j!==i)})}>Remove</button>
      </div>
    })}
  </div>
}

export function Builder({cfg,setup,set,save,busy}:{cfg:Config,setup:Setup,set:(v:Config)=>void,save:(validate:boolean)=>void,busy:boolean}){
  const [custom,setCustom]=useState(Object.entries(cfg.custom).map(x=>x.join("=")).join(", "))
  const change=(patch:Partial<Config>)=>set({...cfg,...patch})
  const field=(key:keyof Config,label:string,values?:string[])=><label key={key}>{label}
    {values?<select value={String(cfg[key])} onChange={e=>change({[key]:e.target.value})}>{options(values)}</select>:
      <input type="number" step="any" value={Number(cfg[key])} onChange={e=>change({[key]:+e.target.value})}/>}</label>
  return <>
    <section className="panel">
      <div className="labgrid">
        <label>Strategy name<input required maxLength={64} value={cfg.name} onChange={e=>change({name:e.target.value})}/></label>
        <label>Hypothesis<input required maxLength={500} value={cfg.hypothesis} onChange={e=>change({hypothesis:e.target.value})}/></label>
      </div>
      <div className="labgrid mt-4">
        {field("ranking","Rank by",setup.features)}
        <label>Direction<select value={cfg.descending?"High first":"Low first"} onChange={e=>change({descending:e.target.value==="High first"})}>{options(["High first","Low first"])}</select></label>
        {field("rebalance","Rebalance",["Daily","Weekly","Monthly"])}
      </div>
      <details><summary>Universe · {cfg.universe.length||50} companies</summary>
        <p>No selection includes all eligible companies. Sector membership repeats in blocks of five.</p>
        <div className="labrow mt-3">{setup.symbols.map(s=><button className="tab" key={s} aria-pressed={cfg.universe.includes(s)}
          onClick={()=>change({universe:cfg.universe.includes(s)?cfg.universe.filter(v=>v!==s):[...cfg.universe,s]})}>{s}</button>)}</div>
      </details>
    </section>
    {(["entry","exit"] as const).map(k=><section className="panel" key={k}>
      <h2>{k==="entry"?"Entry":"Exit"} conditions</h2>
      <p>{k==="entry"?"Empty admits every eligible company on rebalance days.":"Exit rules run at each close. Empty leaves exits to rank changes and risk rules."} Returns and margins are percentages. Regime and the scripted committee proxy use −1, 0 or 1.</p>
      <Rules g={cfg[k]} set={v=>change({[k]:v})} setup={setup}/>
      {k==="exit"&&<>
        <label className="labrow my-4"><input type="checkbox" checked={cfg.retain} onChange={e=>change({retain:e.target.checked})}/>Keep existing holdings until an exit rule or eligibility loss</label>
        <div className="labgrid">{field("stop","Stop loss %")}{field("target","Take profit %")}{field("trail","Trailing stop %")}
          {field("atr_stop","ATR multiple")}{field("max_days","Holding limit (sessions)")}{field("exit_rank","Exit below rank")}</div>
        <p className="mt-2">Zero disables a limit. Protective stops take priority when both barriers are crossed.</p>
      </>}
    </section>)}
    <section className="panel"><h2>Portfolio construction</h2>
      <div className="labgrid mt-3">
        {field("capital","Starting cash ₹")}{field("allocation","Allocation",setup.sizing)}
        {field("max_holdings","Maximum holdings")}{field("issuer","Company limit %")}{field("sector","Sector limit %")}
        {field("order","Order",["Market","Limit"])}
        {cfg.order==="Limit"&&field("limit_pct","Limit offset %")}
        {cfg.allocation==="Fixed amount"&&field("amount","Amount ₹")}
        {cfg.allocation==="Risk per trade"&&field("risk","Risk %")}
      </div>
      {cfg.allocation==="Custom"&&<label>Custom weights in percent, e.g. LAB01=10, LAB02=5
        <input value={custom} onChange={e=>{
          const text=e.target.value
          setCustom(text)
          change({custom:Object.fromEntries(text.split(",").filter(x=>x.trim()).map(x=>{
            const [s,v]=x.split("=");return [s.trim().toUpperCase(),Number(v)]
          }))})
        }}/></label>}
      <details><summary>Cost profile · synthetic</summary>
        <p>Rates in basis points unless marked. Fixed brokerage adds to percentage brokerage. Zero cap means uncapped. Depository charge applies per sale.</p>
        <div className="labgrid mt-3">{Object.entries(cfg.fees).map(([key,v])=>typeof v==="number"&&<label key={key}>{key.replaceAll("_"," ")} {["fixed","cap","depository"].includes(key)?"₹":["gst","participation"].includes(key)?"%":"bp"}
          <input type="number" min="0" step="any" value={v} onChange={e=>change({fees:{...cfg.fees,[key]:+e.target.value}})}/></label>)}</div>
        <div className="labrow mt-3"><label><input type="checkbox" checked={!!cfg.fees.dynamic} onChange={e=>change({fees:{...cfg.fees,dynamic:e.target.checked}})}/> Dynamic slippage</label>
          {["Brokerage","Exchange","Regulator"].map(k=>{
            const list=cfg.fees.taxable as string[]
            return <label key={k}><input type="checkbox" checked={list.includes(k)} onChange={e=>change({fees:{...cfg.fees,taxable:e.target.checked?[...list,k]:list.filter(s=>s!==k)}})}/> GST on {k}</label>
          })}</div>
      </details>
      <details><summary>Strategy scoring · total 100%</summary><div className="labgrid mt-3">{Object.entries(cfg.scoring).map(([k,v])=>
        <label key={k}>{k}<input type="number" value={v} onChange={e=>change({scoring:{...cfg.scoring,[k]:+e.target.value}})}/></label>)}</div></details>
      <div className="labrow mt-5"><button className="tab" disabled={busy} onClick={()=>save(true)}>Validate rules</button>
        <Button disabled={busy} onClick={()=>save(false)}>Save strategy version</Button></div>
    </section>
  </>
}
