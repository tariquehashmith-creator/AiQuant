"""End-of-day paper simulator. All postings in integer paise. No broker adapter."""
from datetime import date,datetime,time
from decimal import Decimal
from uuid import uuid4
from .store import query
from packages.core.paper.market import quote,POLICY
from . import market,store
from .store import audit,digest,encode

CAPITAL=1_000_000*100
STRATEGY=dict(version="nse-momentum-v1",universe=list(market.UNIVERSE),capital=CAPITAL,
    lookback=60,holdings=5,issuer=10,sector=25,daily=2,drawdown=8,costs=POLICY["costs"],
    rebalance="Friday close",execution="Next session open",life=60)


def initial():
    return dict(cash=CAPITAL,equity=CAPITAL,peak=CAPITAL,risk=False,positions={},pending=[],
                fees=0,traded=0,matched=True,events=[])


def mark(cash,positions,bars,field):
    return cash+sum(q*bars[s][field] for s,q in positions.items())


def room(symbol,positions,bars,equity,field):
    sector=market.UNIVERSE[symbol][1]
    used=sum(q*bars[k][field] for k,q in positions.items() if market.UNIVERSE[k][1]==sector)
    return min(equity//10-positions.get(symbol,0)*bars[symbol][field],equity//4-used)


def affordable(ref,qty,maximum):
    """Find the largest whole-share fill including all fees."""
    low,high=0,min(qty,max(0,maximum//ref))
    while low<high:
        mid=(low+high+1)//2
        if quote(ref,mid,True)[2]<=maximum:
            low=mid
        else:
            high=mid-1
    return low


def verify(old,new,bars):
    cash=old["cash"]
    lots=dict(old["positions"])
    seen=set()
    for line in new["events"]:
        if line["kind"] not in ("Action","Fill"):
            continue
        s=line["symbol"]
        if (line["kind"],s) in seen:
            raise ValueError("Duplicate posting")
        seen.add((line["kind"],s))
        q=line["qty"]
        if line["kind"]=="Fill":
            price,fees,_=quote(bars[s]["open"],abs(q),q>0)
            if line["cash"]!=-price*q-fees or fees!=line["fees"]:
                raise ValueError("Posting does not reconcile")
        cash+=line["cash"]
        lots[s]=lots.get(s,0)+q
        if not lots[s]:
            del lots[s]
    if (cash<0 or cash!=new["cash"] or new["positions"]!=lots or any(q<0 for q in lots.values())
            or new["equity"]!=mark(cash,lots,bars,"close")):
        raise ValueError("Cash or holdings discrepancy")


def advance(old,rows,ranked,baseline=False,missed=False,allow_signal=True,release=False):
    day,bars=rows[-1]
    book=dict(old["positions"])
    cash=old["cash"]
    events=[]
    fees=old["fees"]
    traded=old["traded"]
    peak=old["equity"] if release else old["peak"]
    risk=False if release else old["risk"]
    for s,q in list(book.items()):
        b=bars[s]
        adjusted=Decimal(b["split"])*q
        if adjusted!=int(adjusted):
            raise ValueError("Fractional corporate action requires review")
        book[s]=int(adjusted)
        credit=book[s]*b["dividend"]
        cash+=credit
        if credit or q!=book[s]:
            events.append(dict(kind="Action",symbol=s,qty=book[s]-q,cash=credit))
    def limit(value):
        return value*100<=old["equity"]*98 or value*100<=peak*92
    risk=risk or limit(mark(cash,book,bars,"open"))
    for order in old["pending"]:
        s=order["symbol"]
        q=order["qty"]
        buy=q>0
        b=bars[s]
        if missed or Decimal(b["split"])!=1 or (buy and risk):
            events.append(dict(kind="Expired",symbol=s,reason="Missed open" if missed else
                               "Corporate action" if Decimal(b["split"])!=1 else "Loss guard"))
            continue
        # Capacity comes from the previous completed session, never today's future volume.
        qty=min(abs(q),order["capacity"])
        if buy:
            maximum=min(room(s,book,bars,mark(cash,book,bars,"open"),"open"),cash,order["reserve"])
            qty=affordable(b["open"],qty,maximum)
        else:
            qty=min(qty,book.get(s,0))
        if not qty:
            events.append(dict(kind="Rejected",symbol=s,reason="Capacity, reservation or exposure"))
            continue
        price,charge,_=quote(b["open"],qty,buy)
        qty=qty if buy else -qty
        change=-qty*price-charge
        if cash+change<0:
            events.append(dict(kind="Rejected",symbol=s,reason="Insufficient cash for fees"))
            continue
        cash+=change
        fees+=charge
        traded+=abs(qty*price)
        book[s]=book.get(s,0)+qty
        if not book[s]:
            del book[s]
        events.append(dict(kind="Fill",symbol=s,qty=qty,price=price,fees=charge,cash=change,
                           partial=qty!=q,signal=order["signal"]))
    equity=mark(cash,book,bars,"close")
    risk=risk or limit(equity)
    pending=[]
    available=cash
    if ranked and allow_signal:
        chosen=list(market.UNIVERSE) if baseline else [r["symbol"] for r in ranked[:5] if r["momentum"]>0]
        for s in sorted(set(book)-set(chosen))+chosen:
            ref=bars[s]["close"]
            current=book.get(s,0)
            target=equity//(10*ref) if s in chosen else 0
            qty=target-current
            if not qty:
                continue
            reserve=0
            if qty>0:
                if risk:
                    events.append(dict(kind="Blocked",symbol=s,reason="Loss guard"))
                    continue
                maximum=min(available,room(s,book,bars,equity,"close"))
                qty=affordable(ref,qty,maximum)
                if not qty:
                    events.append(dict(kind="Blocked",symbol=s,reason="Cash or exposure limit"))
                    continue
                reserve=quote(ref,qty,True)[2]
                available-=reserve
            pending.append(dict(symbol=s,signal=day,qty=qty,reserve=reserve,capacity=bars[s]["volume"]//100))
    state=dict(cash=cash,equity=equity,positions=book,pending=pending,peak=max(equity,peak),risk=risk,
               traded=traded,fees=fees,matched=True,events=events,missed=missed)
    verify(old,state,bars)
    return state


def backtest(rows):
    if len(rows)<70:
        raise ValueError("At least 70 complete sessions required for the comparison")
    if any(v["available"][:10]>day for day,bars in rows[:60] for v in bars.values()):
        raise ValueError("Late publication in warm-up history")
    states=[initial(),initial()]
    curve=[]
    orders=[]
    for i in range(60,len(rows)):
        day,bars=rows[i]
        if any(v["available"][:10]>day for v in bars.values()):
            raise ValueError("A late close cannot be used in this reconstruction")
        ranked=market.screen(rows[i-60:i+1]) if date.fromisoformat(day).weekday()==4 else []
        for j,state in enumerate(states):
            states[j]=advance(state,[rows[i]],ranked,bool(j),allow_signal=i+1<len(rows))
            orders.extend(dict(day=day,baseline=bool(j),**e) for e in states[j]["events"])
        curve.append(dict(day=day,strategy=states[0]["equity"],baseline=states[1]["equity"],cash=CAPITAL))
    return dict(curve=curve,orders=orders,policy=STRATEGY,strategy=states[0],baseline=states[1],
                label="Exploratory reconstruction · current universe · simulated costs")


def analyze(c,kind,cutoff=None):
    data=market.latest(c)
    if not data:
        raise ValueError("Verify a market import first")
    rows=market.sessions(data,cutoff)
    if not rows:
        raise ValueError("No verified closes at cutoff")
    result=backtest(rows) if kind=="Backtest" else dict(ranking=market.screen(rows))
    result.update(day=rows[-1][0],digest=data.digest,policy=STRATEGY)
    uid=market.save_run(c,kind,data.id,[STRATEGY,result["day"]],result)
    return dict(id=uid,**result)


def current(c,lock=False):
    return query(c,"SELECT * FROM books ORDER BY opened DESC LIMIT 1"+(" FOR UPDATE" if lock else "")).first()


def last(c,book):
    return query(c,"SELECT * FROM sessions WHERE book=:b ORDER BY day DESC LIMIT 1",b=book.id).first()


def gates(c):
    data=market.latest(c)
    settings=query(c,"SELECT * FROM settings").one()
    def has(kind):
        return bool(data and query(c,"SELECT 1 FROM runs WHERE kind=:k AND source=:s AND result->'policy'=CAST(:p AS jsonb) AND result->>'day'=:day LIMIT 1",
                            k=kind,s=data.id,p=encode(STRATEGY),day=market.sessions(data)[-1][0]).scalar())
    return {"Database":True,"Market":bool(data and len(market.sessions(data))>=70),
            "Filing review":bool(query(c,"SELECT 1 FROM imports WHERE kind='Filing' AND reviewed IS NOT NULL LIMIT 1").scalar()),
            "Screen":has("Screen"),"Backtest and reconciliation":has("Backtest"),
            "Committee":bool(query(c,"SELECT 1 FROM runs WHERE kind='Committee' AND result->>'model'= :model LIMIT 1",
                                model=store.config().active_model).scalar()),
            "Recovery":bool(data and settings.last_backup and settings.backed_market==data.id)}


def activate(c,source,expected):
    query(c,"SELECT pg_advisory_xact_lock(55001)")
    query(c,"SELECT pg_advisory_xact_lock(55002)")
    if not all(gates(c).values()) or digest(STRATEGY)!=expected:
        raise ValueError("Complete all activation gates and review current terms")
    data=market.latest(c)
    if data.id!=source or current(c):
        raise ValueError("Check latest snapshot and existing mandate")
    rows=market.sessions(data)
    day=date.fromisoformat(rows[-1][0])
    if (datetime.now(market.IST).date()-day).days>4:
        raise ValueError("Refresh stale market history")
    uid=uuid4()
    query(c,"INSERT INTO books(id,mandate) VALUES(:i,:m)",i=uid,m=encode(STRATEGY))
    query(c,"INSERT INTO sessions(book,day,source,state) VALUES(:b,:day,:s,:state)",
          b=uid,day=day,s=data.id,state=encode(initial()))
    audit(c,"Paper mandate approved",account=uid,policy=expected)


def settle(c,now):
    b=current(c,True)
    if not b or b.stopped:
        return "Inactive"
    if b.mandate!=STRATEGY:
        raise ValueError("Frozen paper version changed")
    data=market.latest(c)
    prev=last(c,b)
    count=query(c,"SELECT count(*) FROM sessions WHERE book=:b",b=b.id).scalar()-1
    for i,(ds,bars) in enumerate(rows:=market.sessions(data)):
        day=date.fromisoformat(ds)
        if day<=prev.day or day>now.date() or count>=60:
            continue
        if day==now.date() and now.time()<time(16):
            break
        fresh=day==now.date()
        # Only a close recorded before the next opening may authorize a simulated fill.
        missed=not fresh or prev.created.astimezone(market.IST)>=datetime.combine(day,time(9,15),market.IST)
        ranked=market.screen(rows[:i+1]) if fresh and day.weekday()==4 and count<59 else []
        state=advance(prev.state,[(ds,bars)],ranked,missed=missed,release=b.reviewed==prev.day)
        query(c,"INSERT INTO sessions(book,day,source,state) VALUES(:b,:d,:s,:r)",
              b=b.id,d=day,s=data.id,r=encode(state))
        prev=last(c,b)
        count+=1
    query(c,"UPDATE books SET risk=:r,stopped=:stop WHERE id=:b",
          r=prev.state["risk"] and b.reviewed!=prev.day,stop=count==60,b=b.id)
    return f"{count}/60 reconciled · {prev.day}"
