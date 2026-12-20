"""Point-in-time screens over canonical weekday fixtures. No model calls."""
from datetime import date
from statistics import mean
from math import isfinite
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field, model_validator

FACTORS = ("Fundamentals", "Momentum", "Stability", "Liquidity")
PRESETS = {"Balanced": (35,30,20,15), "Conservative": (45,15,25,15), "Aggressive": (20,50,15,15)}
# Zero and full score anchors. Inverted ranges reward lower risk.
GROUPS = (
    {"Growth %": (-10,30), "CFO margin %": (-5,25), "Debt / equity": (2,0),
     "Profit margin %": (0,25), "Cash conversion %": (0,120)},
    {"Short return %": (-10,10), "Medium return %": (-20,25), "Long return %": (-30,45)},
    {"Short volatility %": (45,5), "Medium volatility %": (45,5), "Drawdown %": (40,0)},
    {"Short turnover Cr": (0,25), "Medium turnover Cr": (0,25), "Traded days %": (80,100)},
)
ANCHORS = {k:v for g in GROUPS for k,v in g.items()}


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True)
    name: str = Field(min_length=1,max_length=40)
    weights: tuple[int,int,int,int]
    windows: tuple[int,int,int] = (20,60,120)
    minimum: int = Field(121, ge=3, le=520)
    turnover: float = Field(5, ge=0, le=1e6)
    max_age: int = Field(180, ge=1, le=730)
    threshold: float = Field(75, ge=0, le=100)
    blend: int = Field(50, ge=0, le=100)
    role_budget: int = Field(6, ge=0, le=6)
    anchors: dict[str,tuple[float,float]] = Field(default_factory=lambda: ANCHORS.copy())

    @model_validator(mode="after")
    def valid(self):
        a,b,c = self.windows
        if not 2<=a<b<c<self.minimum:
            raise ValueError("Use increasing windows shorter than the minimum history")
        if min(self.weights)<0 or sum(self.weights)!=100:
            raise ValueError("Weights must be nonnegative and total 100")
        if self.anchors.keys()!=ANCHORS.keys() or any(
            (hi-lo)*(ANCHORS[key][1]-ANCHORS[key][0])<=0 or max(abs(hi),abs(lo))>1e9
            for key,(lo,hi) in self.anchors.items()):
            raise ValueError("Invalid benchmark range or direction")
        return self


def inspect(company, sessions, profile):
    day = sessions[-1]
    reasons = []
    if not company["active"]:
        reasons.append("Inactive listing")
    actions = [x for x in company["actions"] if x["day"]<=day]
    if any(x["kind"] not in ("split","dividend") or
           (x["kind"]=="split" and (not x["value"] or x["value"]<=0)) for x in actions):
        reasons.append("Unresolved corporate action")
    reports = [r for r in company["reports"] if r["published"]<=day and r["period"]<=day]
    report = max(reports,key=lambda r:(r["period"],r["published"]),default=None)
    if report and report["reviewed"] and report["reviewed"]>day:
        report = dict(report,reviewed=None)
    if not report or not report["reviewed"]:
        reasons.append("Missing reviewed statement")
    elif report["unit"]!="INR":
        reasons.append("Conflicting units")
    elif (date.fromisoformat(day)-date.fromisoformat(report["published"])).days>profile.max_age:
        reasons.append("Stale statement")
    elif any(not isinstance(report.get(k), (int,float)) or not isfinite(report[k])
             for k in ("prior","revenue","profit","equity","debt","cfo")) or min(
                 report["prior"],report["revenue"],report["equity"],report["profit"])<=0:
        reasons.append("Missing figures or invalid denominator")

    history = sessions[-profile.minimum:]
    bars = company["bars"]
    if len(history)<profile.minimum:
        reasons.append("Insufficient history")
    if not bars.get(day) or not bars[day][3]:
        reasons.append("Missing latest close")
    if any(not bars.get(d) or len(bars[d])!=5 or
           not all(isinstance(x,(int,float)) and isfinite(x) for x in bars[d])
           or bars[d][3]<=0 or bars[d][4]<0 for d in history):
        reasons.append("Incomplete price history")
    row = {k:company[k] for k in ("symbol","name","sector")}
    row.update(reasons=reasons, report=report, actions=actions, metrics={}, scores={},
               rank=None, score=None, grade="Excluded", shortlisted=False)
    if reasons:
        return row
    a,b,c = profile.windows
    raw = np.array([bars[d][3] for d in history],dtype=float)
    volume = np.array([bars[d][4] for d in history],dtype=float)
    prices = raw.copy()
    for event in actions:
        if event["kind"]=="split":
            prices[np.array(history)<event["day"]] /= event["value"]
    traded = raw*volume/1e7
    if traded[-a:].mean()<profile.turnover:
        reasons.append("Insufficient turnover")
    returns = np.diff(prices)/prices[:-1]
    path = prices[-c-1:]
    row.update(close=float(raw[-1]), series=path.round(4).tolist(), start=history[-c-1],
               turnover=round(float(traded[-a:].mean()),4))
    if reasons:
        return row
    r = report
    values = [
        100*(r["revenue"]/r["prior"]-1),100*r["cfo"]/r["revenue"],r["debt"]/r["equity"],
        100*r["profit"]/r["revenue"],100*r["cfo"]/r["profit"],
        *(100*(prices[-1]/prices[-n-1]-1) for n in (a,b,c)),
        *(100*np.std(returns[-n:],ddof=1)*np.sqrt(252) for n in (a,b)),
        100*max(1-path/np.maximum.accumulate(path)),traded[-a:].mean(),traded[-b:].mean(),
        100*np.mean(volume[-b:]>0),
    ]
    row["metrics"] = {k:round(float(v),6) for k,v in zip(ANCHORS,values,strict=True)}
    if r.get("shares") and r["shares"]>0:
        row["pe"] = round(row["close"]*r["shares"]/r["profit"],2)
    return row


def validate_snapshot(dataset, day, profile):
    sessions = [d for d in dataset["sessions"] if d<=day]
    if not sessions or sessions[-1]!=day:
        raise ValueError("Missing cutoff session")
    return [inspect(company,sessions,profile) for company in dataset["companies"]]


def rank_rows(rows, profile):
    valid = [row for row in rows if not row["reasons"]]
    if not valid:
        return rows
    values = pd.DataFrame([row["metrics"] for row in valid])
    for key,(lo,hi) in profile.anchors.items():
        ranks = values[key].rank(ascending=lo<hi,method="average")
        for row,rank in zip(valid,ranks,strict=True):
            absolute = max(0,min(100,100*(row["metrics"][key]-lo)/(hi-lo)))
            peer = 100*(rank-1)/(len(valid)-1) if len(valid)>1 else 50
            mixed = (profile.blend*absolute+(100-profile.blend)*peer)/100
            row.setdefault("parts",{})[key] = [round(x,3) for x in (absolute,peer,mixed)]
    for row in valid:
        peers = [other["metrics"]["Short return %"] for other in valid
                 if other["sector"]==row["sector"] and other!=row]
        if peers:
            row["sector_return"] = round(mean(peers),3)
        scores = [round(mean(row["parts"][k][2] for k in group),2) for group in GROUPS]
        row["scores"] = dict(zip(FACTORS,scores))
        score = round(sum(x*w for x,w in zip(scores,profile.weights))/100,2)
        row["score"] = score
        row["grade"] = next(label for floor,label in (
            (85,"Excellent"),(75,"Strong"),(60,"Moderate"),(40,"Weak"),(0,"Poor")) if score>=floor)
    valid.sort(key=lambda r:(-r["score"],r["symbol"]))
    for rank,row in enumerate(valid,1):
        row.update(rank=rank)
    return valid+[r for r in rows if r["reasons"]]


def shortlist(rows, profile):
    for row in rows:
        row["shortlisted"] = bool(row["rank"] and row["rank"]<=5 and row["score"]>=profile.threshold)
    return rows


def screen(dataset, day, profile):
    return shortlist(rank_rows(validate_snapshot(dataset,day,profile),profile),profile)
