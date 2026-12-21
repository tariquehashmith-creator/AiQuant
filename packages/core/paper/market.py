"""Deterministic forward fixture. No dependency on the laboratory holdout."""
from datetime import date, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import random

from packages.core.lab.schema import Fees
from packages.core.lab.ledger import charges, rounded

VERSION = "paper-momentum-60-v1"
SECTORS = ("Energy", "Technology", "Industrials", "Consumer", "Healthcare")
UNIVERSE = {f"P{i+1:02}": SECTORS[i % 5] for i in range(50)}
SCENARIOS = ("Normal", "Thin volume", "Gap up", "Market drop", "Stale prices",
             "Research outage", "Missed open")
FEES = Fees(dynamic=False)
POLICY = dict(version=VERSION, strategy="60-session momentum", universe=UNIVERSE,
              capital=1_000_000, currency="INR", holdings=10, issuer=10, sector=25,
              daily=2, drawdown=8, duration=60, actions=["Buy","Reduce","Exit"],
              schedule="Friday close", execution="Next simulated weekday open",
              dataset="paper-weekdays-v1", costs=FEES.model_dump())
POLICY["fingerprint"] = sha256(json.dumps(POLICY,sort_keys=True).encode()).hexdigest()


def day(step):
    # Step zero is a Friday. This calendar intentionally excludes weekends only.
    weeks, weekday = divmod(step+4, 5)
    return date(2027,1,4)+timedelta(days=7*weeks+weekday)


@lru_cache(maxsize=256)
def base(step):
    rng = random.Random(64192+step)
    return {symbol: rng.randint(-220,220) for symbol in UNIVERSE}


def session(c, account, step, scenario):
    """Only completed closes and the requested session's fixture enter this packet."""
    from packages.core.db import query
    old = {r.step:r.evidence for r in query(c, """
        SELECT step,evidence FROM paper_sessions WHERE account=:a AND step IN (:prev,:past)
        """, a=account, prev=step-1, past=step-60)}
    rng = random.Random(7300+step)
    packet = {}
    for i,symbol in enumerate(UNIVERSE):
        start = 15000+1000*i
        prior = old[step-1][symbol]["close"] if step else start
        opening = max(100,prior*(10000+rng.randint(-50,50))//10000)
        if scenario=="Gap up":
            opening = opening*120//100
        movement = -1200 if scenario=="Market drop" else base(step)[symbol]
        close = max(100,opening*(10000+movement)//10000)
        volume = 100 if scenario=="Thin volume" else rng.randint(500000,1500000)
        # Pre-trial history provides a fixed trailing window before session 60.
        past = old[step-60][symbol]["close"] if step>=60 else start
        if step<60:
            for n in range(-1,step-61,-1):
                past = max(100,past*10000//(10000+base(n)[symbol]))
        fresh = scenario!="Stale prices"
        packet[symbol] = dict(open=opening if fresh else None, close=close if fresh else prior,
            as_of=step if fresh else (old[step-1][symbol]["as_of"] if step else -1),
            volume=volume if fresh else 0, momentum=round(100*(close/past-1),6) if fresh else None,
            sector=UNIVERSE[symbol])
    return packet


def quote(reference, qty, buy):
    """One-sided spread and fixed slippage, with the M5 standard fee components."""
    impact = rounded(reference*FEES.spread/20000)+rounded(reference*FEES.slippage/10000)
    price = reference+impact if buy else reference-impact
    fees = sum(charges(qty*price,buy,FEES,1).values())
    return price, fees, qty*price+fees


def review(step, packet, positions, outage):
    if outage:
        return dict(status="Research unavailable", proposals=[], roles={})
    if any(v["as_of"]!=step or v["close"]<=0 or v["momentum"] is None for v in packet.values()):
        return dict(status="Stale evidence", proposals=[], roles={})
    if day(step).weekday()!=4:
        return dict(status="Monitoring", proposals=[], roles={})
    ranked = sorted(packet,key=lambda s:(-packet[s]["momentum"],s))
    chosen = ranked[:POLICY["holdings"]]
    proposals = []
    for symbol in list(sorted(set(positions)-set(chosen)))+chosen:
        rank = ranked.index(symbol)+1
        selected = symbol in chosen
        proposals.append(dict(symbol=symbol, action="Target" if selected else "Exit",
            weight=POLICY["issuer"] if selected else 0, expires=step+1,
            reason=f"Momentum rank {rank} of {len(ranked)} at {day(step)} close",
            evidence=f"{day(step)}/{symbol}"))
    return dict(status="Scripted review",proposals=proposals,roles={
        "Portfolio manager":f"Target {len(chosen)} leaders. Review {len(positions)} current holdings.",
        "Risk analyst":"Check sector concentration and idle cash before each purchase.",
        "Execution analyst":f"Whole shares at the {day(step+1)} open only.",
        "Compliance reviewer":"Synthetic evidence only. Check the operator mandate and stop state."})
