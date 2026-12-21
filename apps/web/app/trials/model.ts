export const sides=["Baseline","Astra"] as const
export type Side=typeof sides[number]
type Pair<T>=Record<Side,T>
type Mandate={paper:{version:string,capital:number,issuer:number,sector:number,daily:number,drawdown:number,holdings:number,costs:Record<string,number|string|boolean>},
  committee:string,phases:string[],events:Record<string,string>,rules:string[],scoring:Record<string,number>}
type Summary={id:string,name:string,state:string,completed:number}
type Account={equity:number,cash:number,peak:number,risk:string,matched:boolean,fresh:boolean,positions:Record<string,number>}
type Observation={equity:number,cash:number,exposure:number,drawdown:number,status:string,sectors:Record<string,number>,risk:string,fees:number,blocked:number,fills:number,cost:number}
type Stats={equity:number,net:number,change:number,drawdown:number,volatility:number,turnover:number,breaches:number,blocked:number,
  fills:number,fees:number,cost:number,reliable:number,abstentions:number,points:Record<string,number>,total:number}
type Finding={net:number,winners:number,losers:number,fees:number,simulated:number,analysis:string,exceptions:string[],contributions:Record<string,number>}
type Result={score:number|null,drawdown:number|null}
export type Study={id:number,step:number,hypothesis:string,gate:string,decision:string,dev:Result,base:Result,validation:Result,benchmark:Result,development:string,validation_id:string}
type Trial=Summary&{issue:string,due:string,retry:string,attempts:number,fingerprint:string,decision:string,rationale:string,
  config:{mandate:Mandate,mode:string,minutes:number,at:string,seed:number}}
export type Detail={trial:Trial,integrity:string,accounts:Pair<Account>,
  days:{step:number,day:string,phase:string,scenario:string,metrics:Pair<Observation>,recorded:string}[],
  report:Pair<Stats>&{verdict:string,margin:number,wins:number,losses:number,comparable:number,phases:(Pair<number>&{phase:string})[]},
  interventions:{symbol:string,verdict:string,step:number,reason:string,weight:number,original:number,estimate:number|null}[],
  events:{id:number,kind:string,note:string,session:number,created:string}[],candidates:Study[],
  weeks:(Pair<Finding>&{week:number,gap:number,comparable:boolean,blocked:Pair<number>})[]}
export type Workspace={current:Detail|null,trials:Summary[],mandate:Mandate,expected:string}
export type Post=(path:string,body:object,id?:string)=>Promise<boolean>
export async function request<T>(url:string,body?:object):Promise<T>{
  const response=await fetch("/api/"+url,{cache:"no-store",...(body?{method:"POST",headers:{"Content-Type":"application/json","X-Quant":"1"},body:JSON.stringify(body)}:{})})
  if(response.status===401){location.replace("/");throw Error("Sign in again.")}
  if(!response.ok){
    const error=await response.json().catch(()=>({}))
    throw Error(typeof error.detail==="string"?error.detail:"Unable to complete the request. Check the settings and connection.")
  }
  return response.json()
}
