"""Trial row first, then both portfolios. One commit per paired market observation."""
from datetime import datetime, time, timedelta
from inspect import getsource
from types import SimpleNamespace
from uuid import uuid4
from sqlalchemy.exc import IntegrityError
from packages.core.db import engine, query
from packages.core.lab.jobs import encode, fingerprint
from packages.core.ops import pipeline as ops
from packages.core.paper import engine as paper, market, ledger
from . import market as fixture, comparison, scoring

SIDES = scoring.SIDES

# Pin executable rules as well as their public version labels across worker restarts.
RULESET = fingerprint([getsource(fn) for fn in (
    fixture.snapshot, market.review, market.quote, paper.propose, paper.execute, paper.losses,
    paper.veto, paper.room, ops.committee, ops.Cycle.inspect, ops.Cycle.overlay,
    comparison.metrics, comparison.weekly, scoring.summarize, scoring.score, scoring.report)])


def mandate():
    return dict(version="paired-v1",ruleset=RULESET,paper=market.POLICY,committee=ops.HYBRID,
        phases=list(fixture.PHASES),events={str(k):v for k,v in fixture.EVENTS.items()},
        scoring=scoring.WEIGHTS,rules=scoring.RULES,simulatedCents=2)


def event(c,t,kind,note,level=None):
    query(c,"INSERT INTO trial_events(trial,session,kind,note) VALUES(:id,:n,:k,:msg)",
          id=t.id,n=t.completed,k=kind,msg=note)
    if level:
        ops.alert(c,None,f"trial-{t.id}-{kind}",level,f"{t.name} · {kind} · {note}")


def get(c,uid,lock=True):
    row=query(c,"SELECT * FROM trials WHERE id=:id"+(" FOR UPDATE" if lock else ""),id=uid).first()
    if not row:
        raise ValueError("Unknown trial")
    return row


def due(config,now):
    return ops.next_due(now,config["mode"],config["minutes"],time.fromisoformat(config["at"]))


def activate(c,uid,name,mode,minutes,at,seed,expected,now=None):
    now=now or datetime.now(ops.IST)
    if (not name.strip() or mode not in ("Manual","Accelerated","Scheduled") or at.tzinfo
            or not 1<=minutes<=1440 or not 0<=seed<=2147483647 or expected!=fingerprint(mandate())):
        raise ValueError("Check schedule, seed and current trial mandate")
    config=dict(mode=mode,minutes=minutes,at=at.isoformat(),seed=seed,mandate=mandate())
    created=query(c,"""INSERT INTO trials(id,name,config,fingerprint,state,due)
        VALUES(:id,:name,:cfg,:hash,'Running',:due) ON CONFLICT DO NOTHING RETURNING id""",
        id=uid,name=name.strip(),cfg=encode(config),hash=fingerprint(config),due=due(config,now)).scalar()
    t=get(c,uid)
    if not created:
        if t.config!=config or t.name!=name.strip():
            raise ValueError("Trial identifier already used")
        return
    for side in SIDES:
        account=uuid4()
        paper.approve(c,account,side+" · "+t.name,market.POLICY["fingerprint"],-1)
        auth=paper.approval(c,paper.account(c,account))
        query(c,"INSERT INTO trial_portfolios VALUES(:id,:s,:a,:p)",
              id=uid,s=side,a=account,p=auth.id)
    event(c,t,"Activated",mode+" · Both frozen portfolios approved", "Information")


def accounts(c,uid):
    return query(c,"SELECT * FROM trial_portfolios WHERE trial=:id ORDER BY side",id=uid).all()


def verify(c,t,full=False,*,lock=True):
    if t.config["mandate"]!=mandate() or t.fingerprint!=fingerprint(t.config):
        raise ValueError("Frozen strategy, scoring rules or configuration changed")
    pair={}
    for p in accounts(c,t.id):
        a=paper.account(c,p.account,lock=lock)
        auth=paper.approval(c,a)
        if (not auth or auth.id!=p.approval or auth.policy!=market.POLICY or a.policy!=auth.policy
                or auth.effective!=0 or auth.expires!=fixture.LENGTH-1 or a.halt
                or a.step!=t.completed-1 or not a.matched or not ledger.matches(c,a)):
            raise ValueError(p.side+" approval, checkpoint or ledger mismatch")
        pair[p.side]=a
    if set(pair)!=set(SIDES):
        raise ValueError("Incomplete paired accounts")
    count=query(c,"""SELECT count(*) FROM trial_sessions s JOIN trial_portfolios p ON s.trial=p.trial
        JOIN paper_sessions b ON b.account=p.account AND b.step=s.step
        WHERE s.trial=:id AND b.day=s.day AND b.scenario=s.scenario AND b.matched
        AND b.evidence=s.snapshot AND (s.metrics->p.side->>'equity')::bigint=b.equity
        AND (s.metrics->p.side->>'cash')::bigint=b.cash""",id=t.id).scalar()
    if count!=2*t.completed:
        raise ValueError("Market, session time or valuation mismatch")
    if full and fixture.replay(c,t.id,t.config["seed"])!=t.completed:
        raise ValueError("Missing market observation")
    return pair


class PairedCycle(ops.Cycle):
    """Use M7 screening and simulated spend limits. Only the trial schedules work."""
    def __init__(self,c,a,side,bars,t):
        super().__init__(c,a,t.completed,False)
        self.bars=bars
        self.hybrid=side=="Astra"
        self.plan=SimpleNamespace(hybrid=self.hybrid,running=True,approval=paper.approval(c,a).id)
        query(c,"UPDATE ops_runs SET mode=:m WHERE id=:id",id=self.run,m="Trial "+t.config["mode"])

    def overlay(self,review,a,scenario):
        super().overlay(review,a,scenario)
        review["version"]=ops.HYBRID if self.hybrid else market.VERSION
        review["cutoff"]=str(market.day(a.step))+"T16:00:00+05:30"
        self.review=review

    def finish(self,a,scenario,review):
        if not a.matched or a.halt:
            raise ValueError("Ledger did not reconcile")
        self.stage("Reconcile")
        query(self.c,"""UPDATE ops_runs SET status='complete',completed=clock_timestamp(),
            stages=:stages,cost=:cost,summary=:s WHERE id=:id""",id=self.run,cost=self.cost,
            stages=encode(self.stages),s=encode(dict(equity=a.equity,status=review["status"])))


def step_pair(c,t,now):
    i=t.completed
    pair=verify(c,t)
    prev=query(c,"SELECT snapshot FROM trial_sessions WHERE trial=:id AND step=:s",id=t.id,s=i-1).scalar()
    scheduled=t.config["mode"]=="Scheduled"
    next_time=due(t.config,t.due if scheduled else now)
    missed=scheduled and now>=next_time
    scenario="Missed open" if missed else fixture.EVENTS.get(i+1,"Normal")
    bars=fixture.snapshot(t.config["seed"],i,prev,scenario)
    result={}
    for side in SIDES:
        a=pair[side]
        cycle=PairedCycle(c,a,side,bars,t)
        paper.advance(c,a.id,i,scenario,paired=cycle)
        updated=paper.account(c,a.id)
        if updated.step!=i or not updated.matched or updated.halt:
            raise ValueError(side+" failed to reconcile")
        result[side]=m=comparison.metrics(c,updated,cycle,a.risk,t.attempts>0)
        pair[side]=updated
        if m["breach"]:
            event(c,t,side+" restricted",f"Session {i+1} · {m['risk']}", "High")
        if m["abstain"]:
            event(c,t,side+" abstention",f"Session {i+1} · {m['status']}","Warning")
    query(c,"""INSERT INTO trial_sessions(trial,step,day,phase,scenario,snapshot,metrics)
        VALUES(:id,:s,:d,:p,:v,:bars,:metrics)""",id=t.id,s=i,d=market.day(i),
        p=fixture.PHASES[i//10],v=scenario,bars=encode(bars),metrics=encode(result))
    done=i+1==fixture.LENGTH
    query(c,"""UPDATE trials SET completed=completed+1,due=:due,attempts=0,retry=NULL,issue=''
        WHERE id=:id""",id=t.id,due=None if done else next_time)
    updated=get(c,t.id)
    if (i+1)%5==0:
        comparison.weekly(c,t.id,pair)
        event(c,updated,"Weekly review",f"Week {(i+1)//5} recorded. Research queued.","Opportunity")
    if done:
        verify(c,updated,full=True)
        evaluation=scoring.report(*comparison.history(c,t.id),final=True)
        query(c,"UPDATE trials SET state='Complete',evaluation=:e WHERE id=:id",
              e=encode(evaluation),id=t.id)
        event(c,updated,"Evaluation ready",evaluation["verdict"]+" · operator review required","Information")
    query(c,"INSERT INTO ops_backups DEFAULT VALUES")


def attempt(c,t,now):
    try:
        with c.begin_nested():
            step_pair(c,t,now)
    except Exception as exc:
        critical=isinstance(exc,(ValueError,ArithmeticError,IntegrityError))
        stop=critical or t.attempts>=2
        issue=str(exc) if type(exc) is ValueError else type(exc).__name__
        note=f"Session {t.completed+1} · {issue[:180]}"
        query(c,"""UPDATE trials SET attempts=attempts+1,state=:state,issue=:msg,
            retry=:retry WHERE id=:id""",id=t.id,state="Blocked" if stop else "Running",msg=note,
            retry=None if stop else now+timedelta(seconds=15*2**t.attempts))
        event(c,t,"Blocked" if stop else "Retry",note,"Critical" if stop else "Warning")


def process(now=None):
    now=now or datetime.now(ops.IST)
    with engine.begin() as c:
        t=query(c,"""SELECT * FROM trials WHERE state='Running' AND coalesce(retry,due)<=:now
            ORDER BY coalesce(retry,due),created LIMIT 1 FOR UPDATE SKIP LOCKED""",now=now).first()
        if not t:
            return False
        attempt(c,t,now)
        return True


def command(c,uid,action,expected,reason="",side=None,decision=None,now=None):
    now=now or datetime.now(ops.IST)
    t=get(c,uid)
    if action=="Advance" and expected<t.completed:
        return
    if expected!=t.completed and action not in ("Stop","Pause"):
        raise ValueError("Trial advanced. Review the latest session.")
    if t.state=="Complete":
        if action!="Decide" or t.decision or not reason.strip() or decision not in ("Continue","Extend","Revise","Retire"):
            raise ValueError("Choose a final verdict and document your reasoning")
        verify(c,t,full=True)
        if scoring.report(*comparison.history(c,uid),final=True)!=t.evaluation:
            raise ValueError("Evaluation mismatch")
        query(c,"UPDATE trials SET decision=:d,rationale=:r WHERE id=:id",id=uid,d=decision,r=reason)
        event(c,t,decision,reason)
    elif action=="Advance":
        if t.state!="Running" or t.config["mode"]!="Manual" or t.retry:
            raise ValueError("Manual step unavailable")
        attempt(c,t,now)
    elif action=="Stop":
        for p in accounts(c,uid):
            a=paper.account(c,p.account)
            paper.cancel_all(c,a,"Trial emergency stop")
        query(c,"UPDATE trials SET state='Stopped',due=NULL,retry=NULL WHERE id=:id",id=uid)
        event(c,t,"Emergency stop","Pending orders cancelled for both portfolios","Critical")
    elif action=="Pause" and t.state=="Running":
        query(c,"UPDATE trials SET state='Paused',due=NULL,retry=NULL WHERE id=:id",id=uid)
        event(c,t,"Paused","Operator paused trial")
    elif action=="Resume" and t.state in ("Paused","Blocked","Stopped") and reason.strip():
        verify(c,t,full=True)
        query(c,"""UPDATE trials SET state='Running',due=:due,attempts=0,retry=NULL,issue=''
            WHERE id=:id""",id=uid,due=due(t.config,now))
        event(c,t,"Resumed",reason)
    elif action=="Release" and side in SIDES and reason.strip():
        a=verify(c,t)[side]
        if not a.risk or not a.fresh:
            raise ValueError("Review restriction and current prices first")
        a.peak,a.risk=a.equity,""
        paper.store(c,a)
        paper.event(c,a,"Risk reviewed",reason)
        event(c,t,side+" risk reviewed",reason)
    else:
        raise ValueError("Review trial state and provide a reason")
