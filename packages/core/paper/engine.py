"""One locked PostgreSQL transaction per operator command or synthetic session."""
from types import SimpleNamespace
from collections import Counter
import json

from packages.core.db import query
from . import ledger, market
from .market import POLICY, UNIVERSE, VERSION, day, quote


def account(c, uid, *, lock=True):
    row = query(c,"SELECT * FROM paper_accounts WHERE id=:a"+(" FOR UPDATE" if lock else ""),
                a=uid).mappings().first()
    if not row:
        raise ValueError("Unknown paper portfolio")
    return SimpleNamespace(**row)


def standalone(c, uid):
    if query(c,"SELECT 1 FROM trial_portfolios WHERE account=:a",a=uid).scalar():
        raise ValueError("Manage paired accounts in Trial Center")


def event(c,a,kind,reason,intent=None):
    query(c,"""INSERT INTO paper_events(account,step,event,reason,intent)
          VALUES(:a,:step,:kind,:reason,:intent)""",a=a.id,step=a.step,kind=kind,reason=reason,intent=intent)


def store(c,a):
    query(c,"""UPDATE paper_accounts SET step=:step,cash=:cash,positions=:book,equity=:equity,
        peak=:peak,halt=:halt,risk=:risk,matched=:matched,fresh=:fresh WHERE id=:a""",
        a=a.id,step=a.step,cash=a.cash,book=json.dumps(a.positions),equity=a.equity,
        peak=a.peak,halt=a.halt,risk=a.risk,matched=a.matched,fresh=a.fresh)


def approval(c,a):
    return query(c,"SELECT * FROM paper_approvals WHERE account=:a AND revoked IS NULL",a=a.id).first()


def approve(c, uid, name, fingerprint, expected, previous=None):
    if fingerprint!=POLICY["fingerprint"] or not name.strip():
        raise ValueError("Review the current mandate and portfolio name")
    capital = POLICY["capital"]*100
    created = query(c,"""INSERT INTO paper_accounts(id,name,policy,cash,equity,peak)
        VALUES(:a,:name,:policy,:n,:n,:n) ON CONFLICT(id) DO NOTHING RETURNING id""",
        a=uid,name=name.strip(),policy=json.dumps(POLICY),n=capital).scalar()
    a = account(c,uid)
    standalone(c,uid)
    if a.policy!=POLICY or a.name!=name.strip() or a.step!=expected:
        raise ValueError("Portfolio or session changed. Refresh before approving.")
    old = approval(c,a)
    if old and old.expires>a.step:
        return
    latest = query(c,"SELECT max(id) FROM paper_approvals WHERE account=:a",a=uid).scalar()
    if latest!=previous:
        raise ValueError("Approval history changed. Review the mandate again.")
    if created:
        ledger.fund(c,a)
    if a.halt or a.risk or not a.fresh or not ledger.matches(c,a):
        raise ValueError("Resolve portfolio alerts before approving")
    if old:
        query(c,"UPDATE paper_approvals SET revoked=clock_timestamp() WHERE id=:id",id=old.id)
    expires = a.step+POLICY["duration"]
    query(c,"""INSERT INTO paper_approvals(account,policy,effective,expires)
        VALUES(:a,:p,:start,:end)""",a=uid,p=json.dumps(POLICY),start=a.step+1,end=expires)
    event(c,a,"Approved",f"Operator approved {VERSION} through {day(expires)}")


def queued(c,a):
    return query(c,"""SELECT * FROM paper_orders WHERE account=:a AND status='Queued'
                    ORDER BY (side='Buy'),id""",a=a.id).all()


def finish(c,a,order,status,reason):
    query(c,"""UPDATE paper_orders SET status=:status,reason=:reason,reserved=0,locked=0
        WHERE id=:id AND account=:a AND status='Queued' RETURNING id""",
        id=order.id,a=a.id,status=status,reason=reason).scalar_one()
    event(c,a,status,reason,order.id)


def cancel_all(c,a,reason):
    for order in queued(c,a):
        finish(c,a,order,"Cancelled",reason)


def reconcile(c,a):
    a.matched = ledger.matches(c,a)
    if not a.matched:
        a.halt = "Ledger mismatch"
        event(c,a,"Halted",a.halt)
        cancel_all(c,a,a.halt)
    return a.matched


def mark(a,bars,field):
    return a.cash+sum(qty*bars[s][field] for s,qty in a.positions.items())


def losses(c,a,value):
    if a.risk:
        return
    if value*100<=a.equity*(100-POLICY["daily"]):
        a.risk = "Daily loss limit reached"
    elif value*100<=a.peak*(100-POLICY["drawdown"]):
        a.risk = "Drawdown limit reached"
    if a.risk:
        event(c,a,"Exposure blocked",a.risk)


def room(a,bars,s,field,equity,pending):
    value = a.positions.get(s,0)*bars[s][field]+pending[s]
    sector = sum(a.positions.get(k,0)*bars[k][field]+pending[k]
                 for k in UNIVERSE if UNIVERSE[k]==UNIVERSE[s])
    company_left = equity*POLICY["issuer"]//100-value
    sector_left = equity*POLICY["sector"]//100-sector
    return min(company_left,sector_left),("Issuer" if company_left<=sector_left else "Sector")+" limit"


def veto(a,mandate,when,buy):
    if a.halt or not a.matched:
        return a.halt or "Unreconciled ledger"
    if not a.fresh:
        return "Stale prices"
    if not mandate or not mandate.effective<=when<=mandate.expires:
        return "Approval inactive or expired"
    if mandate.policy!=POLICY or a.policy!=POLICY:
        return "Policy changed"
    if buy and a.risk:
        return a.risk
    return ""


def propose(c,a,mandate,bars,review):
    pending = Counter()
    reserved = 0
    for order in queued(c,a):
        reserved += order.reserved
        pending[order.symbol] += order.reserved
    for p in review["proposals"]:
        s = p["symbol"]
        existing = a.positions.get(s,0)
        ref = bars[s]["close"]
        if p["action"]=="NO_TRADE":
            event(c,a,"No trade",s+" · "+p["reason"])
            continue
        target = 0 if p["action"]=="Exit" else a.equity*p["weight"]//(100*ref)
        if p["action"]!="Exit" and target==0 and existing:
            event(c,a,"No trade",s+" · Explicit exit required")
            continue
        delta = target-existing
        if delta==0:
            event(c,a,"No trade",s+" · No whole-share change")
            continue
        buy = delta>0
        qty = abs(delta)
        due = a.step+1
        reason = veto(a,mandate,due,buy)
        if p["action"] not in ("Exit","Target") or p["expires"]!=due or bars[s]["as_of"]!=a.step:
            reason = "Invalid or expired proposal"
        if p["weight"]>POLICY["issuer"] or p["weight"]<0:
            reason = "Issuer limit"
        if not buy and qty>existing:
            reason = "Insufficient shares"
        if buy and not reason:
            limit,label = room(a,bars,s,"close",a.equity,pending)
            price,_,_ = quote(ref,qty,True)
            qty = min(qty,limit//price)
            if qty<=0:
                reason = label
        qty = max(0,qty)
        cost = quote(ref,qty,True)[2] if buy and qty else 0
        if buy and not reason and cost>a.cash-reserved:
            reason = "Insufficient unreserved cash including fees"
        if not mandate:
            event(c,a,"Rejected",s+" · "+reason)
            continue
        data = dict(p,reference=ref,requested=abs(delta),reserve=cost)
        uid = query(c,"""INSERT INTO paper_orders(account,approval,version,signal,due,symbol,
            proposal,side,qty,reserved,locked,status,reason)
            VALUES(:a,:approval,:v,:step,:due,:s,:p,:side,:q,0,0,'Proposed',:reason)
            RETURNING id""",a=a.id,approval=mandate.id,v=VERSION,step=a.step,due=due,s=s,
            p=json.dumps(data),side="Buy" if buy else "Sell",q=qty,reason=p["reason"]).scalar_one()
        event(c,a,"Proposed",p["reason"],uid)
        status = "Rejected" if reason else "Queued"
        note = reason or f"Checks passed for {day(due)} open"
        query(c,"""UPDATE paper_orders SET status=:status,reason=:reason,reserved=:cash,locked=:shares
                 WHERE id=:id""",status=status,reason=note,cash=0 if reason else cost,
                 shares=0 if buy or reason else qty,id=uid)
        event(c,a,status,note,uid)
        if buy and not reason:
            reserved += cost
            pending[s] += cost


def execute(c,a,mandate,bars,missed):
    orders = queued(c,a)
    blocked_cash = sum(o.reserved for o in orders)
    for order in orders:
        if order.due>a.step:
            continue
        blocked_cash -= order.reserved
        symbol = order.symbol
        buy = order.side=="Buy"
        bar = bars[symbol]
        if missed or order.due!=a.step or order.proposal["expires"]!=a.step:
            finish(c,a,order,"Expired","Missed execution window")
            continue
        reason = veto(a,mandate,a.step,buy)
        if not mandate or order.approval!=mandate.id or order.version!=VERSION:
            reason = "Approval changed"
        if not bar["open"] or bar["as_of"]!=a.step:
            reason = "Stale opening price"
        if reason:
            finish(c,a,order,"Rejected",reason)
            continue
        ref = bar["open"]
        qty = min(order.qty,bar["volume"]//100)
        limit_reason = "Volume limit"
        if buy:
            available = min(a.cash-blocked_cash,order.reserved)
            limit,label = room(a,bars,symbol,"open",mark(a,bars,"open"),Counter())
            if symbol not in a.positions and len(a.positions)>=POLICY["holdings"]:
                qty,limit_reason = 0,"Holdings limit"
            while qty>0:
                price,fees,total = quote(ref,qty,True)
                if total>available:
                    limit_reason = "Opening price exceeds reserved cash"
                elif price*qty+fees>limit:
                    limit_reason = label
                else:
                    break
                qty -= 1
        elif qty>a.positions.get(symbol,0) or qty>order.locked:
            qty,limit_reason = 0,"Insufficient reserved shares"
        if qty<=0:
            finish(c,a,order,"Rejected",limit_reason)
            continue
        ledger.settle(c,a,order,qty,ref)
        if qty==order.qty:
            finish(c,a,order,"Filled","Matched at next open with costs")
        else:
            finish(c,a,order,"Partial",limit_reason+" · remainder cancelled")


def advance(c,uid,step,scenario,*,automatic=False,paired=None):
    from packages.core.ops.pipeline import Cycle,alert,pause
    a = account(c,uid)
    if paired is None:
        standalone(c,uid)
    if step<=a.step:
        previous = query(c,"SELECT scenario FROM paper_sessions WHERE account=:a AND step=:t",
                         a=uid,t=step).scalar()
        if previous!=scenario:
            raise ValueError("Session already processed with different inputs")
        return
    if step!=a.step+1 or scenario not in market.SCENARIOS:
        raise ValueError("Invalid next session")
    cycle=paired or Cycle(c,a,step,automatic)
    if not reconcile(c,a):
        alert(c,a.id,"stop","Critical",a.halt)
        pause(c,a.id,"Ledger mismatch")
        store(c,a)
        return
    mandate = approval(c,a)
    bars = paired.bars if paired else market.session(c,uid,step,scenario)
    a.step = step
    a.fresh = all(b["as_of"]==step and b["open"] and b["close"] for b in bars.values())
    cycle.stage("Ingest and validate")
    if a.fresh:
        losses(c,a,mark(a,bars,"open"))
    else:
        event(c,a,"Stale prices","No execution or new proposals")
    execute(c,a,mandate,bars,scenario=="Missed open")
    cycle.stage("Settle prior orders")
    value = mark(a,bars,"close")
    if a.fresh:
        losses(c,a,value)
    a.equity = value
    a.peak = max(a.peak,value)
    cycle.inspect(a,bars,mandate)
    try:
        outage = scenario=="Research outage" and (not paired or paired.hybrid)
        review = market.review(step,bars,a.positions,outage)
        cycle.overlay(review,a,scenario)
    except Exception:
        if paired:
            raise
        review = dict(status="Research unavailable",proposals=[],roles={})
    if review["status"]=="Research unavailable":
        event(c,a,"Research unavailable","Monitoring and reconciliation continue")
    # Save this open inside the transaction before replay verifies each fill.
    # An incomplete or unreconciled session never releases new intents.
    query(c,"""INSERT INTO paper_sessions(account,step,day,scenario,evidence,review,equity,cash,matched)
        VALUES(:a,:t,:day,:scenario,:packet,:review,:nav,:cash,false)""",
        a=uid,t=step,day=day(step),scenario=scenario,packet=json.dumps(bars),
        review=json.dumps(review),nav=value,cash=a.cash)
    if reconcile(c,a) and review["proposals"]:
        propose(c,a,mandate,bars,review)
        reconcile(c,a)
    if a.matched:
        query(c,"UPDATE paper_sessions SET matched=true WHERE account=:a AND step=:t",
              a=uid,t=step)
    store(c,a)
    cycle.finish(a,scenario,review)


def control(c,uid,action,reason,order_id=None):
    a = account(c,uid)
    standalone(c,uid)
    if action=="halt":
        a.halt = "Emergency stop"
        cancel_all(c,a,"Emergency stop")
    elif action=="revoke":
        query(c,"""UPDATE paper_approvals SET revoked=clock_timestamp()
                  WHERE account=:a AND revoked IS NULL""",a=uid)
        cancel_all(c,a,"Approval revoked")
    elif action=="cancel":
        order = next((o for o in queued(c,a) if o.id==order_id),None)
        if not order:
            raise ValueError("Order is no longer queued")
        finish(c,a,order,"Cancelled",reason)
    elif action=="restore":
        balances = ledger.replay(c,a)
        if not a.halt or balances is None:
            raise ValueError("Restore requires a halt and an intact ledger")
        a.cash,a.positions = balances
        bars = query(c,"SELECT evidence FROM paper_sessions WHERE account=:a AND step=:t",
                     a=uid,t=a.step).scalar()
        a.equity = mark(a,bars,"close") if bars else a.cash
        a.halt = "Restored balances · resume required"
    elif action=="resume":
        if not a.fresh or not ledger.matches(c,a) or a.policy!=POLICY:
            raise ValueError("Resolve stale prices, policy changes or ledger differences first")
        if not (a.halt or a.risk):
            raise ValueError("No stop to resolve")
        if a.risk:
            a.peak = a.equity
        a.halt = a.risk = ""
    elif action!="reconcile":
        raise ValueError("Unsupported action")
    reconcile(c,a)
    event(c,a,action.capitalize(),reason)
    from packages.core.ops.pipeline import pause,alert
    if a.halt or action=="revoke":
        pause(c,a.id,a.halt or "Approval revoked")
    if a.halt:
        alert(c,a.id,"stop","Critical",a.halt)
    store(c,a)
