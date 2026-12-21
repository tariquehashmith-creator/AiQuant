"""Post each simulated settlement once, in paise, in the portfolio transaction."""
from collections import Counter

from packages.core.db import query
from .market import quote


def fund(c, a):
    query(c, """INSERT INTO paper_postings(account,step,shares,price,cash,securities,fees,capital)
        VALUES(:a,-1,0,0,:amount,0,0,:offset)""", a=a.id,amount=a.cash,offset=-a.cash)


def settle(c, a, order, qty, reference):
    buy = order.side=="Buy"
    price,fees,_ = quote(reference,qty,buy)
    shares = qty if buy else -qty
    value = price*shares
    change = -value-fees
    remaining = a.positions.get(order.symbol,0)+shares
    if qty<=0 or qty>order.qty or remaining<0 or a.cash+change<0:
        raise ArithmeticError("Invalid settlement")
    query(c, """INSERT INTO paper_postings(account,step,intent,symbol,shares,price,cash,securities,fees,capital)
        VALUES(:a,:step,:intent,:s,:q,:p,:delta,:value,:fees,0)""", a=a.id,step=a.step,
        intent=order.id,s=order.symbol,q=shares,p=price,delta=change,value=value,fees=fees)
    a.cash += change
    if remaining:
        a.positions[order.symbol] = remaining
    else:
        a.positions.pop(order.symbol,None)


def replay(c, a):
    cash = 0
    positions = Counter()
    funded = False
    for p in query(c, """SELECT p.*,o.account AS owner,o.status,o.qty,o.side,o.due,
            o.symbol AS expected,s.evidence->p.symbol AS bar
            FROM paper_postings p LEFT JOIN paper_orders o ON p.intent=o.id
            LEFT JOIN paper_sessions s ON s.account=p.account AND s.step=p.step
            WHERE p.account=:a ORDER BY p.id""",a=a.id):
        if p.intent is None:
            if funded or p.cash!=a.policy["capital"]*100:
                return None
            funded = True
        else:
            if (p.owner!=a.id or p.symbol!=p.expected or p.step!=p.due or p.step>a.step
                    or (p.shares>0)!=(p.side=="Buy") or abs(p.shares)>p.qty
                    or p.status!=("Filled" if abs(p.shares)==p.qty else "Partial")):
                return None
            if not p.bar or not p.bar.get("open") or p.bar.get("as_of")!=p.step:
                return None
            price,fees,_ = quote(p.bar["open"],abs(p.shares),p.shares>0)
            if (price,fees)!=(p.price,p.fees) or abs(p.shares)>p.bar["volume"]//100:
                return None
            positions[p.symbol] += p.shares
            if positions[p.symbol]<0:
                return None
        cash += p.cash
        if cash<0 or not funded:
            return None
    missing = query(c, """SELECT 1 FROM paper_orders o WHERE o.account=:a
        AND o.status IN ('Filled','Partial')
        AND NOT EXISTS(SELECT 1 FROM paper_postings p WHERE p.account=o.account AND p.intent=o.id)
        LIMIT 1""",a=a.id).scalar()
    if missing or not funded:
        return None
    return cash,dict(+positions)


def matches(c, a):
    if replay(c,a)!=(a.cash,a.positions):
        return False
    if a.step>=0:
        marks = query(c,"SELECT evidence FROM paper_sessions WHERE account=:a AND step=:t",
                      a=a.id,t=a.step).scalar()
        if not marks or any(s not in marks for s in a.positions):
            return False
        if a.equity!=a.cash+sum(q*marks[s]["close"] for s,q in a.positions.items()):
            return False
    locked = Counter()
    cash = 0
    for o in query(c,"SELECT * FROM paper_orders WHERE account=:a AND status='Queued'",a=a.id):
        if o.side=="Buy":
            if o.locked or o.reserved!=o.proposal["reserve"]:
                return False
            cash += o.reserved
        else:
            if o.reserved or o.locked!=o.qty:
                return False
            locked[o.symbol] += o.locked
    return cash<=a.cash and all(n<=a.positions.get(s,0) for s,n in locked.items())
