"""Decision evidence, realized metrics and clearly separate intervention estimates."""
from packages.core.db import query
from packages.core.ops import learning
from packages.core.lab.jobs import encode
from .scoring import SIDES


def metrics(c,a,cycle,prior_risk,retried):
    value, fees, fills=query(c,"""SELECT coalesce(sum(abs(securities)),0),
        coalesce(sum(fees),0),count(*) FROM paper_postings WHERE account=:a AND step=:t""",
        a=a.id,t=a.step).one()
    blocked=query(c,"""SELECT count(*) FROM paper_orders WHERE account=:a AND status='Rejected'
        AND (signal=:t OR due=:t)""",a=a.id,t=a.step).scalar()
    abstain=cycle.review["status"] in ("Budget hold","Research unavailable","Stale evidence","Missed session")
    sectors={}
    for symbol,qty in a.positions.items():
        bar=cycle.bars[symbol]
        sectors[bar["sector"]]=sectors.get(bar["sector"],0)+qty*bar["close"]
    return dict(equity=a.equity,cash=a.cash,fees=int(fees),traded=int(value),fills=fills,
        exposure=round(100*(1-a.cash/a.equity),3),sectors=sectors,positions=a.positions,
        risk=a.risk,breach=bool(a.risk and not prior_risk),matched=a.matched,blocked=blocked,
        cost=cycle.cost,status=cycle.review["status"],abstain=abstain,clean=not abstain and not retried,
        decisions=cycle.review.get("decisions",[]))


def history(c,uid):
    rows=[dict(r) for r in query(c,"""SELECT step,day,phase,scenario,recorded,metrics
        FROM trial_sessions WHERE trial=:id ORDER BY step""",id=uid).mappings()]
    weeks=query(c,"SELECT summary FROM trial_reviews WHERE trial=:id ORDER BY step",id=uid).scalars().all()
    return rows,weeks


def weekly(c,uid,pair):
    step=pair["Astra"].step
    summary=dict(week=(step+1)//5)
    for side,a in pair.items():
        learning.weekly(c,a,side=="Astra")
        summary[side]=query(c,"SELECT findings FROM ops_reviews WHERE account=:a AND step=:t",
                            a=a.id,t=step).scalar_one()
    summary["gap"]=summary["Astra"]["net"]-summary["Baseline"]["net"]
    days=query(c,"""SELECT metrics FROM trial_sessions WHERE trial=:id
        AND step BETWEEN :lo AND :hi""",id=uid,lo=step-4,hi=step).scalars().all()
    summary["comparable"]=len(days)==5 and all(m[s]["clean"] for m in days for s in SIDES)
    summary["blocked"]={s:sum(m[s]["blocked"] for m in days) for s in SIDES}
    query(c,"INSERT INTO trial_reviews VALUES(:id,:t,:s)",id=uid,t=step,s=encode(summary))


def interventions(c,uid):
    # Compare unconstrained target quantities over the rest of the review week.
    # Use the next open, never the signal close, as the hypothetical entry.
    results=[]
    for row in query(c,"""SELECT s.step,s.metrics->'Astra' AS m,
            n.snapshot AS opening,f.snapshot AS closing,n.scenario AS scenario
        FROM trial_sessions s
        LEFT JOIN trial_sessions n ON n.trial=s.trial AND n.step=s.step+1
        LEFT JOIN trial_sessions f ON f.trial=s.trial AND f.step=s.step+4
        WHERE s.trial=:id AND s.step%5=0 ORDER BY s.step""",id=uid):
        for d in row.m["decisions"]:
            symbol=d["symbol"]
            estimate=None
            if row.opening and row.closing and row.scenario!="Missed open" and row.opening[symbol]["open"]:
                start=row.opening[symbol]["open"]
                end=row.closing[symbol]["close"]
                original=row.m["equity"]*d["original"]//(100*start)
                revised=(row.m["positions"].get(symbol,0) if d["verdict"]=="Hold"
                         else row.m["equity"]*d["weight"]//(100*start))
                estimate=(revised-original)*(end-start)
            results.append(dict(step=row.step,estimate=estimate,**d))
    return results


def candidates(c,account):
    result=[]
    for row in query(c,learning.COLUMNS+" WHERE r.account=:a ORDER BY r.step",a=account).mappings():
        item={k:row[k] for k in ("id","step","hypothesis","decision","strategy","development","validation_id")}
        item["gate"]=learning.evaluate(row)
        for key in ("dev","base","validation","benchmark"):
            detail=row[key] or {}
            item[key]=dict(score=detail.get("score"),drawdown=detail.get("stats",{}).get("Drawdown %"))
        result.append(item)
    return sorted(result,key=lambda r:(r["gate"]=="Reviewable",
        r["validation"]["score"] if r["validation"]["score"] is not None else -1000),reverse=True)
