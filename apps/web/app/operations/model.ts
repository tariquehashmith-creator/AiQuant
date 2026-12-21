import {createContext,useContext} from "react"

export type Account={id:string,name:string,step:number,day:string,next:string,fresh:boolean,halt:string,risk:string,matched:boolean,
  equity:number,cash:number,peak:number,capital:string,positions:Record<string,number>,mode:string,running:boolean,
  minutes:number,at_time:string,due:string,hybrid:boolean,learning:boolean,approval:number,expires:number}
export type Stock={symbol:string,sector:string,momentum:number,rank:number,close:number,volume:number}
type Alert={id:number,account:string,code:string,severity:string,message:string,occurrences:number,updated:string,acknowledged:string,resolved:string,resolution:string}
type Trial={score:number,stats:Record<string,number>,warnings:string[]}
type Candidate={id:number,hypothesis:string,decision:string,gate:string,validation:Trial,benchmark:Trial,dev:Trial,base:Trial,
  development:string,validation_id:string,validation_status:string,dev_status:string,strategy:number}
export type Model={accounts:Account[],current:Account|null,unread:number,alerts:Alert[],watch:string[],screen:Stock[],
  trial?:{id:string,name:string,state:string,completed:number,metrics?:Record<string,{equity:number}>},
  actual:number,budget:{daily:number,monthly:number,today:number,month:number,severity:string[]},
  health:{service:string,at:string,online:boolean}[],
  history:{day:string,step:number,equity:number,cash:number,scenario:string,matched:boolean}[],
  reviews:{day:string,status:string,step:number,roles:Record<string,string>,decisions?:{symbol:string,reason:string,weight:number,verdict:string}[]}[],
  orders:{id:number,symbol:string,side:string,status:string,reason:string,reserved:number,qty:number}[],
  runs:{id:number,step:number,due:string,mode:string,retry:string,completed:string,status:string,attempts:number,error:string,
    age:number,cost:number,summary?:{day:string,change:number,review:string,orders:Record<string,number>},stages:{name:string,ms:number}[]}[],
  weekly:{id:number,step:number,findings:{analysis:string,net:number,fees:number,simulated:number,
    outcomes:Record<string,number>,exceptions:string[],missed:{symbol:string,change:number}[],
    contributions:Record<string,number>,winners:number,losers:number}}[],
  leading:{name:string,version:number,id:string,score:string}[],
  candidates:Candidate[],tasks:{id:string,source:string,status:string,attempts:number,error:string,created:string}[],
  backups:{id:number,status:string,created:string,completed:string,error:string,filename:string,digest:string}[]}
export const Ops=createContext<{data:Model,busy:boolean,send:(path:string,body?:object)=>Promise<boolean>}|null>(null)
export const useOps=()=>useContext(Ops)
export const inr=(value:number)=>value==null?"—":(value/100).toLocaleString("en-IN",{style:"currency",currency:"INR"})
export const usd=(cents:number)=>"$"+(cents/100).toFixed(2)
export const stamp=(value:string)=>value?new Date(value).toLocaleString("en-IN",{day:"numeric",month:"short",hour:"2-digit",minute:"2-digit",second:"2-digit",timeZone:"Asia/Kolkata"})+" IST":"—"
export const ratio=(v:number)=>Number.isFinite(v)?v.toFixed(v!==0&&Math.abs(v)<.01?4:2)+"%":"—"
export function selectAccount(id:string){
  localStorage.setItem("aqPortfolio",id)
  window.dispatchEvent(new Event("aqRefresh"))
}
export const levels=["Critical","High","Warning","Information","Opportunity"]
