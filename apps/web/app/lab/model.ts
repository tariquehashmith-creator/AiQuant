export type Rule={feature:string,op:string,value:string|number,upper?:number|null}
export type Group={join:"AND"|"OR",rules:(Group|Rule)[]}
export type Values=Record<string,number>
export type Config={
  name:string,hypothesis:string,universe:string[],ranking:string,descending:boolean,entry:Group,exit:Group,
  retain:boolean,rebalance:string,max_holdings:number,capital:number,issuer:number,sector:number,
  allocation:string,amount:number,risk:number,custom:Values,stop:number,target:number,trail:number,atr_stop:number,
  max_days:number,exit_rank:number,order:string,limit_pct:number,
  fees:Record<string,number|boolean|string[]>,scoring:Values
}
export type Version={id:number,version:number,name:string,config:Config}
export type Setup={versions:Version[],templates:Config[],features:string[],operators:string[],symbols:string[],
  sizing:string[],scenarios:string[],methods:string[],engine:string}
export type Options={strategy:number,period:string,scenario:string,robust:boolean,paths:number,seed:number,
  confirm_final:boolean,method:string,count:number}
export type Trial={index:number,generation:number,status:string,objective:number,params:Values,stats:Values,
  hypothesis:string,assessment:string}
export type Report={score:number|null,stats:Values,components:Values,warnings:string[],checksum:string,
  curve:{day:string,equity:number,equal:number,momentum:number,cash:number,free:number,holdings:number,rolling:number,drawdown:number,sharpe:number}[],
  start:string,end:string,monthly:Values,annual:Values,regimes:{name:string,days:number,net:number}[],
  costs:{name:string,value:number}[],bins:{pnl:number,count:number}[],sectors:{name:string,value:number}[],
  monte:{paths:number,loss_pct:number,dd95:number,tail_pct:number,band:Values[]},
  orders:{day:string,symbol:string,signal:string,status:string,side:string,qty:number,price:number,fees:number,
    impact:number,cash:number,reason:string,requested:number,detail?:string,pnl?:number,charges?:Values}[],
  scenarios:Record<string,Values>,benchmarks:Values,positions:{symbol:string,qty:number,basis:number,value:number}[],
  folds:(Values & {year:string})[],stress:(Values & {name:string})[],sensitivity:Values[],reasons:Values,
  attempted:number,successful:number,best?:Trial}
export type Run={id:string,strategy:number,name:string,version:number,options:Options,config:Config,
  status:string,created:string,progress:number,attempts:number,error:string,summary:Report,report:Report,
  fingerprint:string,trials:Trial[],review:string,engine:string}
export const fmt=(n?:number|null)=>n==null?"—":n.toLocaleString("en-IN",{maximumFractionDigits:2})
export const caption=(r:Run)=>r.name+" v"+r.version+" · "+(r.options.method||r.options.period)+" · "+r.options.scenario+" · "+r.id.slice(0,6)
export async function api(path:string,body?:object){
  const response=await fetch("/api/lab"+path,{cache:"no-store",method:body?"POST":"GET",
    headers:{"Content-Type":"application/json","X-Quant":"1"},body:body?JSON.stringify(body):undefined})
  if(response.status===401){location.replace("/");throw Error("Please sign in.")}
  const data=await response.json()
  if(!response.ok){
    const item=data.detail?.[0]
    throw Error(typeof data.detail==="string"?data.detail:item?.msg?item.loc.slice(1).join(" ")+" "+item.msg:"Lab request failed")
  }
  return data
}
