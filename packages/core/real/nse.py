"""Ephemeral on-demand NSE MCP queries. No raw data persistence or model forwarding."""
from datetime import date,timedelta
import json
import httpx
from .market import UNIVERSE

URL="https://mcp.nseindia.in/bhavcopy/cm/mcp"


def lookup(symbol,start,end):
    if symbol not in UNIVERSE or not start<=end<=date.today() or end-start>timedelta(days=89):
        raise ValueError("Choose an approved symbol and up to 90 calendar days")
    headers={"Accept":"application/json, text/event-stream"}
    with httpx.Client(timeout=15,follow_redirects=False) as client:
        def rpc(n,method,params):
            body={"jsonrpc":"2.0","method":method,"params":params}
            if n:
                body["id"]=n
            with client.stream("POST",URL,headers=headers,json=body) as r:
                r.raise_for_status()
                if not n:
                    return
                if n==1 and r.headers.get("mcp-session-id"):
                    headers["Mcp-Session-Id"]=r.headers["mcp-session-id"]
                raw=bytearray()
                for chunk in r.iter_bytes():
                    raw.extend(chunk)
                    if len(raw)>1500000:
                        raise ValueError("NSE response exceeds preview limit")
                text=raw.decode()
                if "event-stream" in r.headers.get("content-type",""):
                    messages=[json.loads(line[5:]) for line in text.splitlines() if line.startswith("data:")]
                else:
                    messages=[json.loads(text)]
                for msg in messages:
                    if msg.get("id")==n and "result" in msg:
                        return msg["result"]
                raise ValueError("No matching NSE response")
        handshake=rpc(1,"initialize",{"protocolVersion":"2025-06-18","capabilities":{},
                     "clientInfo":{"name":"AIQuant","version":"1"}})
        headers["MCP-Protocol-Version"]=handshake["protocolVersion"]
        rpc(None,"notifications/initialized",{})
        tool=next((t for t in rpc(2,"tools/list",{})["tools"] if t["name"]=="get_stock_history"),None)
        if not tool:
            raise ValueError("NSE history tool unavailable")
        schema=tool["inputSchema"]
        args={}
        for k in schema["properties"]:
            key=k.lower().replace("_","")
            if key in ("symbol","ticker","stocksymbol"):
                args[k]=symbol
            if key in ("from","fromdate","start","startdate"):
                args[k]=start.isoformat()
            if key in ("to","todate","end","enddate"):
                args[k]=end.isoformat()
        if len(args)!=3 or not set(schema.get("required",[]))<=args.keys():
            raise ValueError("NSE history tool schema changed")
        result=rpc(3,"tools/call",{"name":"get_stock_history","arguments":args})
        if result.get("isError"):
            raise ValueError("NSE declined the preview. Verify symbol, dates and provider terms.")
        return result.get("structuredContent") or [x["text"] for x in result["content"] if x["type"]=="text"]
