"""Daily order matching in integer paise. No provider or broker integration."""
from dataclasses import dataclass
from decimal import Decimal,ROUND_HALF_UP
from collections import Counter
from math import sqrt
from .schema import SYMBOLS

RATES = {"Zero":0,"Standard":1,"Double":2,"Stress":3}


def rounded(x):
    return int(Decimal(str(x)).quantize(Decimal(1),rounding=ROUND_HALF_UP))


def money(x):
    return rounded(float(x)*100)


def charges(value,buy,fees,multiplier):
    def bp(rate):
        return rounded(value*rate/10000)
    broker = money(fees.fixed)+bp(fees.brokerage)
    if fees.cap:
        broker = min(broker,money(fees.cap))
    parts = {"Brokerage":broker,"Trade tax":bp(fees.buy_tax if buy else fees.sell_tax),
             "Exchange":bp(fees.exchange),"Regulator":bp(fees.regulator),
             "Stamp":bp(fees.stamp) if buy else 0,"Depository":0 if buy else money(fees.depository)}
    parts["GST"] = rounded(sum(parts[k] for k in set(fees.taxable))*fees.gst/100)
    return {k:v*multiplier for k,v in parts.items()}


@dataclass
class Lot:
    qty:int
    basis:int
    since:int
    peak:int
    dividends:int=0


@dataclass
class Order:
    asset:int
    delta:int
    reason:str
    signal:int
    limit:int=0


class Ledger:
    def __init__(self,cfg,scenario,days):
        self.cfg,self.days = cfg,days
        self.cash = cfg.capital*100
        self.multiplier = RATES[scenario]
        self.book = {}
        self.costs = Counter()
        self.log = []
        self.trades = []
        self.turnover = 0
        self.dividends = 0
        self.used = Counter()
        self.processed = set()

    def adjust(self,t,i,ratio,dividend):
        lot = self.book.get(i)
        if not lot:
            return
        if ratio>1:
            lot.qty *= ratio
            lot.peak = rounded(lot.peak/ratio)
        credit = dividend*lot.qty
        lot.dividends += credit
        self.cash += credit
        self.dividends += credit
        if credit or ratio>1:
            self.log.append(dict(day=self.days[t],symbol=SYMBOLS[i],status="Action",side="Credit",
                            qty=lot.qty,ratio=ratio,credit=credit,
                            reason=f"Split x{ratio}, dividend {credit/100:.2f}",cash=self.cash))

    def fill(self,t,order,reference,capacity,volatility,allowance=None):
        i = order.asset
        intent = (order.signal,i,order.reason)
        if intent in self.processed:
            return
        self.processed.add(intent)
        if t<=order.signal:
            raise ValueError("Orders cannot execute on the signal session")
        buy = order.delta>0
        fees = self.cfg.fees
        lot = self.book.get(i)
        limit = int(capacity*fees.participation/100)
        remaining = max(0,limit-self.used[t,i])
        want = abs(order.delta)
        qty = min(want,remaining)
        if not buy:
            qty = min(qty,lot.qty if lot else 0)
        entry = dict(day=self.days[t],signal=self.days[order.signal],symbol=SYMBOLS[i],
                     side="Buy" if buy else "Sell",requested=want,reason=order.reason,
                     qty=0,status="Rejected",cash=self.cash,limit=order.limit)
        self.log.append(entry)
        if not reference or reference<=0:
            entry.update(status="Expired",detail="Missing price or limit not reached")
            return
        if not qty:
            entry.update(detail="Volume or holdings exhausted")
            return
        if buy and not lot and len(self.book)>=self.cfg.max_holdings:
            entry.update(detail="Holdings limit")
            return
        sign = 1 if buy else -1
        spread = rounded(reference*fees.spread*self.multiplier/20000)
        def quote(q):
            impact = (1+volatility/100+sqrt(q/max(capacity,1))) if fees.dynamic else 1
            slip = rounded(reference*fees.slippage*impact*self.multiplier/10000)
            price = reference+sign*(spread+slip)
            if order.limit:
                price = min(price,order.limit) if buy else max(price,order.limit)
            value = q*price
            tax = charges(value,buy,fees,self.multiplier)
            return price,value,tax,sign*value+sum(tax.values())

        price,value,tax,debit = quote(qty)
        if buy and (debit>self.cash or (allowance is not None and value>allowance)):
            # Price impact depends on quantity. Solve against the rounded final charge.
            lo,hi = 0,qty
            while lo<hi:
                mid = (lo+hi+1)//2
                _,v,_,cost = quote(mid)
                if cost<=self.cash and (allowance is None or v<=allowance):
                    lo = mid
                else:
                    hi = mid-1
            qty = lo
        if not qty:
            entry.update(detail="Cash or exposure limit")
            return
        price,value,tax,debit = quote(qty)
        if price<=0 or debit>self.cash:
            entry.update(detail="Unaffordable fill")
            return
        self.cash -= debit
        self.used[t,i] += qty
        self.turnover += value
        self.costs.update(tax)
        friction = abs(price-reference)*qty
        self.costs["Spread"] += min(friction,spread*qty)
        self.costs["Slippage"] += max(0,friction-spread*qty)
        entry.update(status="Filled" if qty==want else "Partial",price=price,qty=qty,
                     fees=sum(tax.values()),charges=tax,impact=friction,reference=reference,cash=self.cash)
        if buy:
            if lot:
                lot.qty += qty
                lot.basis += debit
            else:
                self.book[i] = Lot(qty,debit,t,price)
        else:
            basis = rounded(lot.basis*qty/lot.qty)
            income = rounded(lot.dividends*qty/lot.qty)
            pnl = -debit-basis+income
            entry.update(pnl=pnl,held=t-lot.since)
            self.trades.append((pnl,t-lot.since))
            lot.qty -= qty
            lot.basis -= basis
            lot.dividends -= income
            if not lot.qty:
                del self.book[i]
        assert self.cash>=0
