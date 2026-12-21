"""Backtrader drives the session clock. A single ledger owns matching and accounting."""
from collections import Counter
from datetime import date
from functools import reduce
import operator
import numpy as np
import pandas as pd
import backtrader as bt

from .ledger import Ledger,Order,money,rounded
from .market import N,SECTORS
from .schema import Group,SYMBOLS

OPS = {">":operator.gt,">=":operator.ge,"<":operator.lt,"<=":operator.le,"=":operator.eq}


def conditions(group,d,empty):
    if not group.rules:
        return np.full_like(d["eligible"],empty)
    def evaluate(rule):
        if isinstance(rule,Group):
            return conditions(rule,d,empty)
        x = d[rule.feature]
        y = d[rule.value] if isinstance(rule.value,str) else rule.value
        if rule.op=="between":
            return (x>=y)&(x<=rule.upper)
        if rule.op in OPS:
            return OPS[rule.op](x,y)
        delta = (x-y)*(1 if rule.op=="crosses above" else -1)
        return (delta>0)&(np.vstack((np.full(N,np.nan),delta[:-1]))<=0)
    return reduce(np.logical_and if group.join=="AND" else np.logical_or,map(evaluate,group.rules))


def describe(group):
    return (" "+group.join+" ").join("("+describe(r)+")" if isinstance(r,Group) else
        f"{r.feature} {r.op} {r.value}"+(f" and {r.upper}" if r.op=="between" else "") for r in group.rules)


def weights(cfg,indices,d,t,nav):
    if not indices:
        return {}
    method = cfg.allocation
    if method=="Custom":
        return {i:cfg.custom.get(SYMBOLS[i],0)/100 for i in indices}
    if method in ("Fixed amount","Risk per trade"):
        fraction = cfg.amount*100/nav if method=="Fixed amount" else cfg.risk/cfg.stop
        return {i:fraction for i in indices}
    values = []
    for rank,i in enumerate(indices):
        if method=="Score weighted":
            values.append(d["M4 score"][t,i])
        elif method=="Inverse volatility":
            values.append(1/max(d["Volatility"][t,i],0.01))
        elif method=="Rank weighted":
            values.append(len(indices)-rank)
        else:
            values.append(1)
    return {i:v/(sum(values) or 1) for i,v in zip(indices,values)}


class Simulation:
    def __init__(self,m,cfg,start,end,scenario,shock=None):
        self.m,self.d,self.cfg = m,m.data,cfg
        self.start,self.end = start,end
        self.ledger = Ledger(cfg,scenario,m.days)
        self.entries = conditions(cfg.entry,self.d,True)
        self.exits = conditions(cfg.exit,self.d,False)
        self.allowed = np.array([s in (cfg.universe or SYMBOLS) and
            (cfg.allocation!="Custom" or s in cfg.custom) for s in SYMBOLS])
        self.curve,self.pending,self.delayed = [],[],[]
        self.shock = shock
        self.stage = start+(end-start)//2
        self.dates = [date.fromisoformat(day) for day in m.days]
        self.entry = describe(cfg.entry) or "Eligible"
        self.exit = describe(cfg.exit)
        self.prices = {key:np.floor(self.d[key]*100+.5).astype("int64")
                       for key in ("opening","close","high","low")}

    def plan(self,t,nav):
        cfg,d,book = self.cfg,self.d,self.ledger.book
        day = self.dates[t]
        rebalance = cfg.rebalance=="Daily" or (cfg.rebalance=="Weekly" and day.weekday()==4) or (
            cfg.rebalance=="Monthly" and t+1<len(self.dates) and self.dates[t+1].month!=day.month)
        pending = []
        if not rebalance and not book:
            return pending
        scores = d[cfg.ranking][t]
        active = self.allowed & d["eligible"][t] & np.isfinite(scores)
        order = np.argsort(-scores if cfg.descending else scores,kind="stable")
        ranked = [int(i) for i in order if active[i]]
        forced = {}
        for i,lot in book.items():
            if not active[i]:
                forced[i] = "Eligibility lost"
            elif self.exits[t,i]:
                forced[i] = self.exit
            elif cfg.max_days and t-lot.since+1>=cfg.max_days:
                forced[i] = "Holding period"
            elif cfg.exit_rank and ranked.index(i)>=cfg.exit_rank:
                forced[i] = "Rank exit"
        targets = {}
        if rebalance:
            keep = [i for i in ranked if cfg.retain and i in book and i not in forced]
            eligible = [i for i in ranked if self.entries[t,i] and not self.exits[t,i]
                        and i not in forced and i not in keep]
            selected = (keep+eligible)[:cfg.max_holdings]
            available,sector = nav,Counter()
            for i,w in weights(cfg,selected,d,t,nav).items():
                allocation = max(0,min(int(nav*w),int(nav*cfg.issuer/100),
                                       int(nav*cfg.sector/100)-sector[i%5],available))
                qty = allocation//int(self.prices["close"][t,i])
                targets[i] = qty
                used = qty*int(self.prices["close"][t,i])
                available -= used
                sector[i%5] += used
            for i in book:
                if i not in targets:
                    forced.setdefault(i,"Left selection")
        for i in dict.fromkeys([*forced,*targets]):
            delta = targets.get(i,0)-(book[i].qty if i in book else 0)
            if not delta:
                continue
            limit = 0
            if cfg.order=="Limit":
                limit = rounded(self.prices["close"][t,i]*(1+(-1 if delta>0 else 1)*cfg.limit_pct/100))
            reason = forced.get(i,"Resize" if i in book else f"{self.entry} · rank by {cfg.ranking}")
            pending.append(Order(i,delta,reason,t,limit))
        return pending

    def bracket(self,i,t,lot,opening,low,high,ratio):
        cfg = self.cfg
        basis = lot.basis/lot.qty
        stops = [(0,"")]
        if cfg.stop:
            stops.append((basis*(1-cfg.stop/100),"Stop loss"))
        if cfg.trail:
            stops.append((lot.peak*(1-cfg.trail/100),"Trailing stop"))
        if cfg.atr_stop:
            stops.append((basis-cfg.atr_stop*100*self.d["ATR14"][t-1,i]/ratio,"ATR stop"))
        stop,reason = max(stops)
        target = rounded(basis*(1+cfg.target/100)) if cfg.target else None
        if opening<=stop:
            return opening,reason
        if target and opening>=target:
            return opening,"Target"
        if low<=stop:  # Ambiguous intraday path: adverse barrier first.
            return rounded(stop),reason
        if target and high>=target:
            return target,"Target"
        return None

    def step(self,t):
        cfg,d,ledger = self.cfg,self.d,self.ledger
        book = ledger.book
        day = self.m.days[t]
        shock = self.shock if t==self.stage else None
        opening,low,high,close = (self.prices[k][t] for k in ("opening","low","high","close"))
        if shock=="Gap":
            opening = np.maximum(1,(opening*0.85).astype(int))
            low = np.minimum(low,opening)
        if shock=="Missing":
            opening = np.zeros(N,dtype=int)
        ratios = d["split"][t]
        for i in list(book):
            ledger.adjust(t,i,int(ratios[i]),money(d["dividend"][t,i]))
        nav = ledger.cash+sum(lot.qty*int(opening[i] or close[i]) for i,lot in book.items())
        actions = []
        if self.shock=="Delay":
            self.pending,self.delayed = self.delayed,self.pending
        # Standing exits at the open may supersede a scheduled order. Intraday
        # extremes cannot cancel or change an already executable open order.
        stopped = set()
        intraday = {}
        for i,lot in list(book.items()):
            if not opening[i]:
                continue
            barrier = self.bracket(i,t,lot,opening[i],low[i],high[i],ratios[i])
            if barrier:
                price,reason = barrier
                stop_order = Order(i,-lot.qty,reason,t-1)
                if price==opening[i]:
                    actions.append((False,stop_order,int(price)))
                    stopped.add(i)
                else:
                    intraday[i] = (True,stop_order,int(price))
        for order in self.pending:
            i = order.asset
            if i in stopped:
                continue
            ratio = int(np.prod(d["split"][order.signal+1:t+1,i]))
            order.delta *= ratio
            order.limit = rounded(order.limit/ratio)
            price = int(opening[i])
            later = False
            if order.limit and price:
                buy = order.delta>0
                if (buy and price>order.limit) or (not buy and price<order.limit):
                    later = True
                    price = order.limit if low[i]<=order.limit<=high[i] else 0
            if not later or i not in intraday:
                actions.append((later,order,price))
        actions.extend(intraday.values())
        # Open trades precede intraday fills. Never fund an open with later proceeds.
        for _,order,price in sorted(actions,key=lambda a:(a[0],a[1].delta>0)):
            i = order.asset
            if order.delta<0 and i not in book:
                continue
            cap = None
            if order.delta>0:
                held = {k:lot.qty*int(opening[k] or close[k]) for k,lot in book.items()}
                cap = min(int(nav*cfg.issuer/100)-held.get(i,0),
                          int(nav*cfg.sector/100)-sum(v for k,v in held.items() if k%5==i%5))
            capacity = int(d["volume"][t-1,i]*ratios[i])
            if self.shock=="Dry liquidity" and self.stage<=t<self.stage+20:
                capacity //= 100
            ledger.fill(t,order,price,capacity,float(d["Volatility"][t-1,i]),cap)
        sectors = [0]*len(SECTORS)
        for i,lot in book.items():
            lot.peak = max(lot.peak,int(high[i]))
            sectors[i%5] += int(close[i])*lot.qty
        nav = ledger.cash+sum(sectors)
        largest = max((int(close[i])*lot.qty for i,lot in book.items()),default=0)
        self.curve.append(dict(day=day,nav=nav,cash=ledger.cash,holdings=len(book),largest=largest,
                               sectors=sectors,regime=int(d["Regime"][t,0])))
        if t+1<self.end:
            self.pending = self.plan(t,nav)

    def reconcile(self):
        ledger = self.ledger
        cash = self.cfg.capital*100
        quantities = Counter()
        for trade in ledger.log:
            symbol = trade["symbol"]
            if trade["status"]=="Action":
                quantities[symbol] *= trade["ratio"]
                cash += trade["credit"]
            elif trade["status"] in ("Filled","Partial"):
                signed = trade["qty"] if trade["side"]=="Buy" else -trade["qty"]
                quantities[symbol] += signed
                cash -= signed*trade["price"]+sum(trade["charges"].values())
            if quantities[symbol]<0 or cash!=trade["cash"] or cash<0:
                raise ArithmeticError("Invalid settlement")
        actual = Counter({SYMBOLS[i]:lot.qty for i,lot in ledger.book.items()})
        nav = cash+sum(qty*int(self.prices["close"][self.end-1,SYMBOLS.index(s)])
                       for s,qty in quantities.items())
        if cash!=ledger.cash or quantities!=actual or nav!=self.curve[-1]["nav"]:
            raise ArithmeticError("Ledger mismatch")
        return self


class SessionStrategy(bt.Strategy):
    params = (("simulation",None),)

    def next(self):
        run = self.p.simulation
        run.step(run.start+len(self)-1)


def simulate(m,cfg,start,end,scenario="Standard",shock=None):
    if not 252<=start<end<=len(m.days):
        raise ValueError("Invalid simulation period")
    if shock and shock.startswith("Crash"):
        from .market import Market,features
        raw = dict(m.data)
        for key in ("opening","high","low","close"):
            raw[key] = raw[key].copy()
            raw[key][(start+end)//2:] *= 1-int(shock.split()[1][:-1])/100
        m = Market(m.days,features(raw),m.checksum)
    run = Simulation(m,cfg,start,end,scenario,shock)
    run.pending = run.plan(start-1,cfg.capital*100)
    frame = pd.DataFrame({"close":m.data["index"][start:end]},index=pd.to_datetime(m.days[start:end]))
    clock = bt.Cerebro(stdstats=False,quicknotify=True)
    clock.adddata(bt.feeds.PandasData(dataname=frame))
    clock.addstrategy(SessionStrategy,simulation=run)
    clock.run()
    if len(run.curve)!=end-start:
        raise ArithmeticError("Incomplete session clock")
    return run.reconcile()
