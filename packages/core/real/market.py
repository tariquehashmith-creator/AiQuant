"""Authorized NSE cash files. Raw daily prices in paise and explicit trading calendar."""
import csv
import io
from datetime import datetime,date,timedelta,timezone
from decimal import Decimal,InvalidOperation
from zoneinfo import ZoneInfo
from uuid import uuid4
from .store import query
from .store import digest,encode,audit

IST=ZoneInfo("Asia/Kolkata")
UNIVERSE={
    "RELIANCE":("Reliance Industries","Energy"), "HDFCBANK":("HDFC Bank","Banks"),
    "ICICIBANK":("ICICI Bank","Banks"),"TCS":("Tata Consultancy Services","IT"),
    "INFY":("Infosys","IT"),"LT":("Larsen & Toubro","Infrastructure"),
    "SUNPHARMA":("Sun Pharma","Healthcare"),"MARUTI":("Maruti Suzuki","Automobile"),
    "HINDUNILVR":("Hindustan Unilever","Consumer"),"BHARTIARTL":("Bharti Airtel","Telecom")}
HEADER="date,symbol,open,high,low,close,volume,split,dividend,available_at"
PRICES=("open","high","low","close")


def instant(value):
    ts=datetime.fromisoformat(value)
    if ts.tzinfo is None or ts>datetime.now(timezone.utc):
        raise ValueError("Expected a published timestamp with timezone")
    return ts.astimezone(IST)


def amount(value,positive=True):
    if len(value)>18 or not value.replace(".","",1).isdigit():
        raise ValueError("Expected INR amount")
    n=Decimal(value)*100
    if not n.is_finite() or n<0 or (positive and not n) or n>10**12 or n!=n.to_integral_value():
        raise ValueError("Expected nonnegative INR with paise precision")
    return int(n)


def parse(raw):
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig"),newline=""))
    if reader.fieldnames!=HEADER.split(","):
        raise ValueError("Download the CSV header and keep its column order")
    days={}
    issues=[]
    for i,r in enumerate(reader,2):
        if i>30001:
            raise ValueError("Limit each import to 30,000 records")
        try:
            if None in r or None in r.values():
                raise ValueError("Column count")
            day=date.fromisoformat(r["date"])
            if day.isoformat()!=r["date"]:
                raise ValueError("Use YYYY-MM-DD")
            public=instant(r["available_at"])
            symbol=r["symbol"]
            holiday=symbol=="HOLIDAY"
            entry=days.setdefault(str(day),dict(holiday=holiday,bars={},available=public.isoformat()))
            if entry["holiday"]!=holiday or symbol in entry["bars"]:
                raise ValueError("Duplicate symbol or conflicting calendar")
            if holiday:
                if any(r[k] for k in (*PRICES,"volume","split","dividend")) or entry.get("confirmed"):
                    raise ValueError("Invalid or duplicate holiday")
                entry["confirmed"]=True
                continue
            if symbol not in UNIVERSE:
                raise ValueError("Unknown symbol")
            if public.date()<day or (public.date()==day and (public.hour,public.minute)<(15,30)):
                raise ValueError("Premature publication timestamp")
            bar={k:amount(r[k]) for k in PRICES}
            if (bar["high"]<max(bar.values()) or bar["low"]>min(bar.values())
                    or not r["volume"].isdigit() or not 0<int(r["volume"])<10**13):
                raise ValueError("Invalid OHLC range or volume")
            split=Decimal(r["split"] or 1)
            if not split.is_finite() or not 0<split<=1000 or split.as_tuple().exponent < -6:
                raise ValueError("Invalid new shares per old share")
            entry["bars"][symbol]=dict(bar,volume=int(r["volume"]),split=str(split),
                dividend=amount(r["dividend"] or 0,False),available=public.isoformat())
            entry["available"]=max(entry["available"],public.isoformat())
        except (ValueError,InvalidOperation,OverflowError) as e:
            issues.append(f"Row {i} · "+(str(e)[:90] if type(e) is ValueError else "Invalid number"))
            if len(issues)>=30:
                break
    return days,issues


def validate(days):
    if not days:
        return ["Empty market snapshot"]
    start,end=map(date.fromisoformat,(min(days),max(days)))
    if (end-start).days>8000 or end>datetime.now(IST).date():
        return ["Unsupported date range"]
    issues=[]
    for i in range((end-start).days+1):
        d=start+timedelta(days=i)
        row=days.get(str(d))
        if not row and d.weekday()<5:
            issues.append(f"{d} · Missing session or holiday")
        if row and not row["holiday"]:
            missing=set(UNIVERSE)-row["bars"].keys()
            if missing:
                issues.append(f"{d} · Missing "+", ".join(sorted(missing)))
        if len(issues)>=30:
            break
    if not any(not x["holiday"] for x in days.values()):
        issues.append("No trading sessions")
    return issues


def latest(c):
    return query(c,"""SELECT id,digest,payload,reviewed,rights FROM imports
        WHERE kind='Market' AND reviewed IS NOT NULL ORDER BY reviewed DESC LIMIT 1""").first()


def save(c,kind,raw,rights,payload):
    uid=uuid4()
    key=digest(raw)
    if not query(c,"""INSERT INTO imports(id,kind,digest,raw,rights,payload)
        VALUES(:id,:k,:d,:b,:r,:p) ON CONFLICT DO NOTHING RETURNING id""",
        id=uid,k=kind,d=key,b=raw,r=encode(rights),p=encode(payload)).scalar():
        raise ValueError("Already imported. Review the existing record.")
    audit(c,"Imported",source=uid,kind=kind,digest=key)
    return uid


def stage(c,raw,rights):
    days,issues=parse(raw)
    prev=latest(c)
    base=None
    if days and prev:
        old=prev.payload["days"]
        if min(days)>max(old):
            base=str(prev.id)
            days={**old,**days}
        elif any(days.get(k)!=v for k,v in old.items()):
            issues.append("History changed. Provide an append-only update with unchanged earlier prices.")
    issues+=validate(days)
    payload=dict(days=days,base=base,issues=issues[:30],coverage=len([v for v in days.values() if not v["holiday"]]))
    return save(c,"Market",raw,rights,payload)


def review(c,uid):
    query(c,"SELECT pg_advisory_xact_lock(55001)")
    r=query(c,"""SELECT kind,reviewed,payload,encode(sha256(raw),'hex')=digest AS intact
        FROM imports WHERE id=:id FOR UPDATE""",id=uid).first()
    if not r or r.reviewed or r.payload["issues"] or not r.intact:
        raise ValueError("Only an intact, pending, issue-free import can be verified")
    if r.kind=="Market":
        prev=latest(c)
        if prev:
            last=max(prev.payload["days"])
            history={k:v for k,v in r.payload["days"].items() if k<=last}
            if history!=prev.payload["days"] or max(r.payload["days"])<=last:
                raise ValueError("Current dataset changed. Reconcile missing dates first.")
    else:
        prior=query(c,"""SELECT payload FROM imports WHERE kind='Filing' AND reviewed IS NOT NULL
            AND payload->>'symbol'=:s AND payload->>'period'=:p AND payload->>'basis'=:b
            AND payload->>'frequency'=:f ORDER BY reviewed DESC LIMIT 1""",s=r.payload["symbol"],
            p=r.payload["period"],b=r.payload["basis"],f=r.payload["frequency"]).scalar()
        if prior and prior["available"]>=r.payload["available"]:
            raise ValueError("Duplicate or older statement. Resolve conflicting publication dates.")
    query(c,"UPDATE imports SET reviewed=clock_timestamp() WHERE id=:id",id=uid)
    audit(c,"Verified",source=uid)


def sessions(snapshot,cutoff=None):
    rows=[]
    for day,entry in sorted(snapshot.payload["days"].items()):
        if cutoff and (day>str(cutoff) or entry["available"][:10]>str(cutoff)):
            if day<=str(cutoff):
                raise ValueError("Incomplete history at cutoff. A close was published late.")
            break
        if not entry["holiday"]:
            rows.append((day,entry["bars"]))
    return rows


def series(rows,symbol):
    result=[]
    factor=Decimal(1)
    for day,bars in reversed(rows):
        b=bars[symbol]
        result.append(dict(day=day,**b,adjusted=round(float(Decimal(b["close"])/factor),4)))
        factor*=Decimal(b["split"])
    return result[::-1]


def screen(rows):
    if len(rows)<61:
        raise ValueError("At least 61 verified trading sessions required")
    ranking=[]
    for s,(company,sector) in UNIVERSE.items():
        bars=series(rows[-61:],s)
        values=[x["adjusted"] for x in bars]
        if not min(values):
            raise ValueError("Check split history")
        ranking.append(dict(symbol=s,company=company,sector=sector,close=bars[-1]["close"],
            volume=bars[-1]["volume"],momentum=round(100*(values[-1]/values[0]-1),4),
            change=round(100*(values[-1]/values[-2]-1),4),sma20=round(sum(values[-20:])/20,2),
            sma50=round(sum(values[-50:])/50,2)))
    return sorted(ranking,key=lambda x:(-x["momentum"],x["symbol"]))


def save_run(c,kind,source,key,result):
    uid=uuid4()
    fp=digest([kind,str(source),key])
    query(c,"""INSERT INTO runs(id,kind,source,fingerprint,result) VALUES(:id,:k,:s,:f,:v)
        ON CONFLICT DO NOTHING""",id=uid,k=kind,s=source,f=fp,v=encode(result))
    return query(c,"SELECT id FROM runs WHERE fingerprint=:f",f=fp).scalar_one()
