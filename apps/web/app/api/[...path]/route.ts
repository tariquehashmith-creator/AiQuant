import {NextRequest} from "next/server"

// Resolve the internal service at runtime so tests have their own API and database.
async function forward(req: NextRequest) {
  const origin = process.env.QUANT_API_ORIGIN || "http://127.0.0.1:8000"
  const headers = new Headers()
  for(const name of ["content-type","cookie","x-quant","idempotency-key"]){
    const value=req.headers.get(name)
    if(value)headers.set(name,value)
  }
  const url=origin+req.nextUrl.pathname.slice(4)+req.nextUrl.search
  if(req.method==="POST" && Number(req.headers.get("content-length"))>8000000){
    return Response.json({detail:"Maximum upload size is 8 MB"},{status:413})
  }
  const response=await fetch(url,{method:req.method,headers,cache:"no-store",redirect:"error",
    body:req.method==="POST"?await req.arrayBuffer():undefined})
  const outgoing=new Headers({"Cache-Control":"no-store"})
  for(const name of ["content-type","content-disposition","set-cookie"]){
    const value=response.headers.get(name)
    if(value)outgoing.set(name,value)
  }
  return new Response(response.body,{status:response.status,headers:outgoing})
}

export {forward as GET,forward as POST}
