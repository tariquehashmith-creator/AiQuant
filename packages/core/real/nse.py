"""Ephemeral on-demand NSE MCP queries. No raw data persistence or model forwarding."""
from calendar import monthrange
from datetime import date,datetime,timedelta
import json
import httpx
from .market import IST,UNIVERSE

URL="https://mcp.nseindia.in/bhavcopy/cm/mcp"


def month_count(start,end):
    """Cover an inclusive date range using NSE's trailing calendar months."""
    for count in (1,2):
        year,month=divmod(end.year*12+end.month-1-count,12)
        if year<1 or start>date(year,month+1,min(end.day,monthrange(year,month+1)[1])):
            return count
    return 3


def trim_history(result,symbol,start,end):
    """Exclude rows and aggregate figures for dates outside the requested range."""
    try:
        payload=result.get("structuredContent")
        if not payload:
            text,=[x["text"] for x in result["content"] if x["type"]=="text"]
            payload=json.loads(text)
        if payload["symbol"]!=symbol or not isinstance(payload["data"],list):
            raise ValueError()
        rows=[]
        for row in payload["data"]:
            if row["symbol"]!=symbol:
                raise ValueError()
            if start<=date.fromisoformat(row["date"])<=end:
                rows.append(row)
    except (KeyError,TypeError,ValueError,AttributeError) as exc:
        raise ValueError("Unexpected NSE history response. Check dates and symbol.") from exc
    return dict(symbol=symbol,from_date=start.isoformat(),to_date=end.isoformat(),
                trading_days=len({r["date"] for r in rows}),data=rows)


def lookup(symbol,start,end):
    if symbol not in UNIVERSE or not start<=end<=datetime.now(IST).date() or end-start>timedelta(days=89):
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
        monthly="months" in schema["properties"]
        if monthly:
            args["months"]=month_count(start,end)
        for k in schema["properties"]:
            key=k.lower().replace("_","")
            if key in ("symbol","ticker","stocksymbol"):
                args[k]=symbol
            if not monthly and key in ("from","fromdate","start","startdate"):
                args[k]=start.isoformat()
            if key in ("to","todate","end","enddate"):
                args[k]=end.isoformat()
        if len(args)!=3 or not set(schema.get("required",[]))<=args.keys():
            raise ValueError("NSE history tool schema changed")
        result=rpc(3,"tools/call",{"name":"get_stock_history","arguments":args})
        if result.get("isError"):
            raise ValueError("NSE declined the preview. Verify symbol, dates and provider terms.")
        if monthly:
            return trim_history(result,symbol,start,end)
        return result.get("structuredContent") or [x["text"] for x in result["content"] if x["type"]=="text"]
