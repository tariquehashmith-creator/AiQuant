"""Weekly, offline research. Every experiment uses the M5 development or validation partition."""
from packages.core.db import query
from packages.core.lab import jobs
from packages.core.lab.schema import templates


def attribution(c,uid,week):
    """Position P&L = change in marked value + net trade cash, including fees."""
    first=week[0].step
    marks=query(c,"SELECT evidence FROM paper_sessions WHERE account=:a AND step=:t",
                a=uid,t=first-1).scalar() or {}
    changes={}
    for s,before,after,cash in query(c,"""SELECT symbol,
            coalesce(sum(shares) FILTER(WHERE step<:start),0),sum(shares),
            coalesce(sum(cash) FILTER(WHERE step>=:start),0)
            FROM paper_postings WHERE account=:a AND intent IS NOT NULL AND step<=:finish
            GROUP BY symbol""",a=uid,start=first,finish=week[-1].step):
        change=after*week[-1].evidence[s]["close"]-before*marks.get(s,{}).get("close",0)+cash
        if change:
            changes[s]=int(change)
    return changes

COLUMNS = """SELECT t.id,t.review,t.strategy,t.development,t.validation AS validation_id,
    t.hypothesis,t.decision,t.decided,r.step,d.status AS dev_status,v.status AS validation_status,
    b.status AS base_status,h.status AS reference_status,d.summary AS dev,v.summary AS validation,
    b.summary AS base,h.summary AS benchmark
    FROM ops_candidates t JOIN ops_reviews r ON t.review=r.id
    JOIN lab_runs d ON d.id=t.development JOIN lab_runs v ON v.id=t.validation
    JOIN lab_runs b ON b.id=t.baseline JOIN lab_runs h ON h.id=t.reference """


def weekly(c,a,enabled):
    if (a.step+1)%5:
        return
    week=query(c,"""SELECT s.*,r.cost FROM paper_sessions s LEFT JOIN ops_runs r
        ON s.account=r.account AND s.step=r.step WHERE s.account=:a AND s.step BETWEEN :lo AND :hi
        ORDER BY step""",a=a.id,lo=a.step-4,hi=a.step).all()
    orders=query(c,"""SELECT status,count(*) AS n FROM paper_orders WHERE account=:a
        AND signal BETWEEN :lo AND :hi GROUP BY status""",a=a.id,lo=a.step-4,hi=a.step).all()
    fees=query(c,"""SELECT coalesce(sum(fees),0) FROM paper_postings WHERE account=:a
        AND step BETWEEN :lo AND :hi""",a=a.id,lo=a.step-4,hi=a.step).scalar()
    start=query(c,"SELECT equity FROM paper_sessions WHERE account=:a AND step=:t",
                a=a.id,t=a.step-5).scalar() or a.policy["capital"]*100
    # Evaluate earlier abstentions only after the later close has arrived.
    skipped=[]
    for day in week[:-1]:
        for p in day.review.get("decisions",[]):
            if p["verdict"]!="Hold":
                continue
            sym=p["symbol"]
            skipped.append(dict(symbol=sym,day=str(day.day),
                change=round(100*(week[-1].evidence[sym]["close"]/day.evidence[sym]["close"]-1),2)))
    result=dict(start=start,end=a.equity,net=a.equity-start,fees=int(fees),
        outcomes={o.status:o.n for o in orders},simulated=sum(s.cost or 0 for s in week),
        missed=skipped,exceptions=[str(s.day)+" · "+s.scenario for s in week
            if s.scenario!="Normal" or not s.matched or s.review["status"]=="Research unavailable"])
    changes=attribution(c,a.id,week)
    if sum(changes.values())!=result["net"]:
        raise ArithmeticError("Weekly attribution does not reconcile")
    result.update(contributions=changes,winners=sum(v>0 for v in changes.values()),
                  losers=sum(v<0 for v in changes.values()))
    result["analysis"]=("Review drawdown and exit discipline." if result["net"]<0 else
        "Inspect execution drag and compare concentration.")+f" {len(skipped)} held signals have subsequent marks."
    review=query(c,"""INSERT INTO ops_reviews(account,step,findings) VALUES(:a,:t,:f)
        ON CONFLICT DO NOTHING RETURNING id""",a=a.id,t=a.step,f=jobs.encode(result)).scalar()
    if not enabled or not review:
        return
    base=templates()[0]
    losing=result["net"]<0
    if losing:
        limit=6 if result["losers"]>result["winners"] else 8
        hypothesis=f"Would a {limit}% trailing stop reduce downside?"
        variant={"trail":limit}
    elif skipped:
        hypothesis="Would filtering out non-positive momentum improve net performance?"
        from packages.core.lab.schema import Group,Rule
        variant={"entry":Group(rules=[Rule(feature="Return60",op=">",value=0)])}
    elif result["fees"]>result["net"]:
        hypothesis="Would monthly rebalancing reduce trading costs?"
        variant={"rebalance":"Monthly"}
    else:
        hypothesis="Would eight holdings improve net performance after costs?"
        variant={"max_holdings":8}
    candidate=base.model_copy(update=dict(hypothesis=hypothesis,name="Weekly momentum study",
        **variant))
    def experiment(cfg,period):
        strategy=jobs.save(c,cfg)
        uid=jobs.submit(c,jobs.RunOptions(strategy=strategy,period=period,robust=True))
        return strategy,uid
    _,b=experiment(base,"Development")
    _,h=experiment(base,"Walk-forward")
    sid,d=experiment(candidate,"Development")
    _,v=experiment(candidate,"Walk-forward")
    query(c,"""INSERT INTO ops_candidates(review,slot,hypothesis,strategy,baseline,development,validation,reference)
        VALUES(:r,1,:q,:s,:b,:d,:v,:h)""",r=review,q=hypothesis,s=sid,b=b,d=d,v=v,h=h)


def evaluate(row):
    statuses=[row[k] for k in ("dev_status","validation_status","base_status","reference_status")]
    if "failed" in statuses:
        return "Failed"
    if any(s!="complete" for s in statuses):
        return "Testing"
    for key,baseline in (("dev","base"),("validation","benchmark")):
        trial,ref=row[key],row[baseline]
        if (trial["warnings"] or trial["checksum"]!=ref["checksum"] or trial["score"] is None
            or ref["score"] is None or trial["score"]<ref["score"]
            or trial["stats"]["Drawdown %"]>ref["stats"]["Drawdown %"]):
            return "Regression"
    return "Reviewable"


def decide(c,uid,decision):
    row=query(c,COLUMNS+" WHERE t.id=:id FOR UPDATE OF t",id=uid).mappings().first()
    if not row or row["decision"] or (decision=="Shortlist" and evaluate(row)!="Reviewable"):
        raise ValueError("Only an undecided candidate passing both comparison tests can be shortlisted.")
    query(c,"UPDATE ops_candidates SET decision=:d,decided=now() WHERE id=:id",d=decision,id=uid)
