"""Durable paper sessions. The paper account lock precedes plan and run locks."""
from datetime import datetime, timedelta
from time import perf_counter
from zoneinfo import ZoneInfo
import logging
import time

from packages.core.db import engine,query
from packages.core.lab.jobs import encode
from packages.core.paper import engine as paper, market, ledger
from .learning import weekly

IST=ZoneInfo("Asia/Kolkata")
HYBRID="committee-v1"


def alert(c,uid,code,severity,message):
    query(c,"""INSERT INTO ops_alerts(account,code,severity,message)
        VALUES(:a,:code,:level,:msg) ON CONFLICT(code) WHERE resolved IS NULL DO UPDATE SET
        updated=clock_timestamp(),occurrences=ops_alerts.occurrences+1,message=excluded.message,
        severity=excluded.severity,acknowledged=CASE WHEN ops_alerts.message=excluded.message
        THEN ops_alerts.acknowledged ELSE NULL END""",a=uid,code=f"{uid}/{code}",level=severity,msg=message)


def next_due(now,mode,minutes,at):
    if mode=="Manual":
        return None
    if mode=="Accelerated":
        return now+timedelta(minutes=minutes)
    local=now.astimezone(IST)
    due=datetime.combine(local.date(),at,IST)
    while due<=local or due.weekday()>=5:
        due+=timedelta(days=1)
    return due


def pause(c,uid,reason):
    query(c,"UPDATE ops_plans SET running=false,due=NULL,changed=now() WHERE account=:a",a=uid)
    query(c,"""UPDATE ops_runs SET status='paused',error=:msg WHERE account=:a AND status='queued'""",
          msg=reason,a=uid)


def configure(c,uid,mode,minutes,at,hybrid,learning,approval,now=None):
    now=now or datetime.now(IST)
    a=paper.account(c,uid)
    paper.standalone(c,uid)
    auth=paper.approval(c,a)
    if (not auth or auth.id!=approval or auth.expires<=a.step or auth.policy!=market.POLICY
        or a.policy!=auth.policy or a.halt or not a.fresh or not ledger.matches(c,a)):
        raise ValueError("Review approval, price freshness, stop and ledger before starting")
    if mode not in ("Manual","Scheduled","Accelerated") or not 1<=minutes<=1440 or at.tzinfo:
        raise ValueError("Choose a valid local schedule")
    pause(c,uid,"Schedule replaced")
    due=next_due(now,mode,minutes,at)
    query(c,"""INSERT INTO ops_plans(account,approval,mode,minutes,at_time,hybrid,learning,running,due)
        VALUES(:a,:approval,:mode,:minutes,:at,:hybrid,:learning,:running,:due)
        ON CONFLICT(account) DO UPDATE SET approval=:approval,mode=:mode,minutes=:minutes,
        at_time=:at,hybrid=:hybrid,learning=:learning,running=:running,due=:due,changed=now()""",
        a=uid,approval=approval,mode=mode,minutes=minutes,at=at,hybrid=hybrid,learning=learning,
        running=mode!="Manual",due=due)
    paper.event(c,a,"Automation",f"Operator selected {mode} · {minutes} min / {at} IST · "
                f"{HYBRID if hybrid else 'baseline'} · weekly experiments {learning} · approval {approval}")


def schedule_due(now=None):
    now=now or datetime.now(IST)
    with engine.begin() as c:
        # The scheduler never calls the simulation. A worker rechecks permission at claim time.
        query(c,"""INSERT INTO ops_runs(account,step,mode,due,retry)
            SELECT p.account,a.step+1,p.mode,p.due,p.due FROM ops_plans p
            JOIN paper_accounts a ON a.id=p.account WHERE p.running AND p.due<=:now
            ON CONFLICT(account,step) DO UPDATE SET status='queued',due=excluded.due,
            retry=excluded.retry,mode=excluded.mode,attempts=0,error=NULL
            WHERE ops_runs.status IN ('paused','failed')""",now=now)
        for table in ("lab_runs","screen_runs","jobs"):
            query(c,f"""INSERT INTO ops_alerts(code,severity,message)
                SELECT :src||id::text,'High',:src||left(id::text,8)||' failed. Inspect job history.'
                FROM {table} j WHERE status='failed' AND NOT EXISTS(
                  SELECT 1 FROM ops_alerts WHERE code=:src||j.id::text)
                ON CONFLICT DO NOTHING""",src=table+"/")


def usage(c):
    return query(c,"""SELECT s.*,coalesce((SELECT sum(cost) FROM ops_runs
        WHERE completed>=date_trunc('day',now(),'Asia/Kolkata')),0) AS today,
        coalesce((SELECT sum(cost) FROM ops_runs
        WHERE completed>=date_trunc('month',now(),'Asia/Kolkata')),0) AS month
        FROM ops_settings s""").mappings().one()


def committee(screen,review,positions):
    """An overlay may only veto, reduce, or explicitly exit. Never add an instrument."""
    evidence={item["symbol"]:item for item in screen}
    decisions=[]
    proposals=[]
    for raw in review["proposals"]:
        p=dict(raw)
        s=p["symbol"]
        row=evidence[s]
        verdict="Accept"
        why="Momentum and liquidity checks passed"
        if p["action"]=="Exit":
            why="Left the approved selection"
        elif row["momentum"]<=0 or row["volume"]<10000:
            verdict="Hold"
            why="Weak momentum or thin opening liquidity"
            p.update(action="NO_TRADE",weight=0)
            if s in positions and row["momentum"]<=-5:
                p.update(action="Exit")
                verdict="Exit"
                why="Existing holding lost at least 5% over the trailing window"
        elif row["momentum"]<4 or row["sector_rank"]>2:
            verdict="Reduce"
            p["weight"]=raw["weight"]//2
            why="Moderate momentum or sector concentration"
        p["reason"]+=" · "+why
        decisions.append(dict(symbol=s,verdict=verdict,weight=p["weight"],original=raw["weight"],
                              reason=why,evidence=p["evidence"]))
        proposals.append(p)
    review.update(proposals=proposals,decisions=decisions,committee=HYBRID)
    review["roles"]["Challenger"]="Check momentum, liquidity and overlapping sector exposure."
    review["roles"]["CIO"]="Hold weak signals and cap reduced targets at half the proposed weight."


class Cycle:
    def __init__(self,c,a,step,automatic):
        self.c,self.uid,self.step=c,a.id,step
        self.clock=perf_counter()
        self.stages=[]
        self.screen=[]
        self.cost=0
        self.plan=query(c,"SELECT * FROM ops_plans WHERE account=:a FOR UPDATE",a=a.id).first()
        if automatic!=bool(self.plan and self.plan.running):
            raise ValueError("Pause automation before manually advancing this portfolio")
        self.run=query(c,"""INSERT INTO ops_runs(account,step,mode,due,retry,attempts)
            VALUES(:a,:t,'Manual',now(),now(),1)
            ON CONFLICT(account,step) DO UPDATE SET mode=:mode,attempts=ops_runs.attempts+1
            RETURNING id""",a=a.id,t=step,mode=self.plan.mode if automatic else "Manual").scalar_one()

    def stage(self,name):
        now=perf_counter()
        self.stages.append(dict(name=name,ms=round(1000*(now-self.clock),2)))
        self.clock=now

    def inspect(self,a,bars,auth):
        if self.plan and (not auth or auth.id!=self.plan.approval or auth.expires<a.step):
            self.plan=None
        if a.fresh:
            ranks={}
            for s in sorted(bars,key=lambda s:(-bars[s]["momentum"],s)):
                row=bars[s]
                sector=row["sector"]
                ranks[sector]=ranks.get(sector,0)+1
                self.screen.append(dict(symbol=s,rank=len(self.screen)+1,sector_rank=ranks[sector],**row))
        self.stage("Screen")

    def overlay(self,review,a,scenario):
        if scenario=="Missed open" and self.plan and self.plan.running:
            review.update(proposals=[],status="Missed session")
        if self.plan and self.plan.hybrid and review["proposals"] and not a.halt:
            # Serialize reservations across accounts. Simulated cents only.
            query(self.c,"SELECT pg_advisory_xact_lock(70701)")
            b=usage(self.c)
            charge=2*len(review["proposals"])
            if b["today"]+charge>b["daily"] or b["month"]+charge>b["monthly"]:
                alert(self.c,a.id,"budget","High","Simulated budget exhausted. Committee abstained.")
                review.update(proposals=[],status="Budget hold")
            else:
                committee(self.screen,review,a.positions)
                self.cost=charge
                if b["today"]+charge>=b["daily"]*.8 or b["month"]+charge>=b["monthly"]*.8:
                    alert(self.c,a.id,"budget-warning","Warning","Simulated spend reached 80% of a limit.")
        self.stage("Research")

    def finish(self,a,scenario,review):
        c=self.c
        self.stage("Risk and orders")
        previous=query(c,"SELECT equity FROM paper_sessions WHERE account=:a AND step=:t",
                       a=a.id,t=a.step-1).scalar() or a.policy["capital"]*100
        counts={r.status:r.n for r in query(c,"""SELECT status,count(*) AS n FROM paper_orders
            WHERE account=:a AND (signal=:s OR due=:s) GROUP BY status""",a=a.id,s=a.step)}
        summary=dict(day=str(market.day(a.step)),equity=a.equity,change=a.equity-previous,
                     orders=counts,review=review["status"],scenario=scenario,matched=a.matched,
                     approval=self.plan.approval if self.plan else None)
        query(c,"""UPDATE ops_runs SET summary=:s,screen=:screen,cost=:cost,completed=clock_timestamp()
             WHERE id=:id""",s=encode(summary),screen=encode(self.screen),cost=self.cost,id=self.run)
        for condition,code,level,message in [
            (not a.fresh,"stale","High","Stale data. No new signals."),
            (a.risk,"risk","High",a.risk),
            (a.halt,"stop","Critical",a.halt),
            (review["status"]=="Research unavailable","research","High","Research outage. Monitoring continues."),
            (scenario=="Missed open","missed","High","Missed window. Previous intents expired."),
            (any(x["verdict"]=="Accept" for x in review.get("decisions",[])),
             "signals","Opportunity","New committee candidates available in the decision journal.")]:
            if condition:
                alert(c,a.id,code,level,message)
        if a.matched:
            try:
                with c.begin_nested():
                    weekly(c,a,bool(self.plan and self.plan.learning and not a.halt))
            except Exception as exc:
                alert(c,a.id,"weekly","High","Weekly review failed · "+type(exc).__name__)
        self.stage("Reconcile and review")
        query(c,"UPDATE ops_runs SET status='complete',stages=:stages,error=NULL WHERE id=:id",
              stages=encode(self.stages),id=self.run)
        query(c,"INSERT INTO ops_backups(run) VALUES(:r)",r=self.run)


def process(now=None):
    now=now or datetime.now(IST)
    with engine.begin() as c:
        # Lock the account first, matching manual control and emergency stop lock order.
        row=query(c,"""SELECT a.id FROM ops_runs r JOIN paper_accounts a ON r.account=a.id
            JOIN ops_plans p ON a.id=p.account WHERE r.status='queued' AND r.retry<=:now
            AND p.running ORDER BY r.retry LIMIT 1 FOR UPDATE OF a SKIP LOCKED""",now=now).first()
        if not row:
            return False
        uid=row.id
        a=paper.account(c,uid)
        p=query(c,"SELECT * FROM ops_plans WHERE account=:a FOR UPDATE",a=uid).first()
        r=query(c,"""SELECT * FROM ops_runs WHERE account=:a AND status='queued'
                 ORDER BY step LIMIT 1 FOR UPDATE""",a=uid).first()
        if not r or not p.running:
            return False
        auth=paper.approval(c,a)
        if (not auth or auth.id!=p.approval or auth.expires<r.step or a.halt
            or a.policy!=market.POLICY or auth.policy!=a.policy or r.step!=a.step+1):
            pause(c,uid,"Review mandate or stop")
            alert(c,uid,"suspended","High","Automation paused. Check mandate, session and stop state.")
            return True
        missed=p.mode=="Scheduled" and now>=next_due(r.due,p.mode,p.minutes,p.at_time)
        try:
            with c.begin_nested():
                paper.advance(c,uid,r.step,"Missed open" if missed else "Normal",automatic=True)
                updated=paper.account(c,uid)
                if updated.halt or not updated.matched or not updated.fresh or updated.step>=auth.expires:
                    pause(c,uid,"Review required")
                    alert(c,uid,"suspended","Critical" if updated.halt else "High",
                          updated.halt or "Session approval ended or prices are stale. Review before restarting.")
                else:
                    due=next_due(r.due if p.mode=="Scheduled" else now,p.mode,p.minutes,p.at_time)
                    query(c,"UPDATE ops_plans SET due=:d WHERE account=:a",d=due,a=uid)
        except Exception as exc:
            failed=r.attempts>=2
            query(c,"""UPDATE ops_runs SET status=:status,attempts=attempts+1,retry=:retry,error=:error
                     WHERE id=:id""",status="failed" if failed else "queued",id=r.id,
                  retry=now+timedelta(seconds=15*2**r.attempts),error=type(exc).__name__)
            alert(c,uid,"failure","High",f"Session {r.step+1} failed. "+("Review required." if failed else "Retry scheduled."))
            if failed:
                pause(c,uid,"Retries exhausted")
        return True


def run_loop(fn,delay=2):
    failures=0
    while True:
        try:
            worked=fn()
            failures=0
            if not worked:
                time.sleep(delay)
        except Exception as exc:
            failures=min(failures+1,6)
            logging.warning("Operations unavailable (%s)",type(exc).__name__)
            time.sleep(2**failures)
