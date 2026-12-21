"""Deterministic diagnostic scores. Rupee amounts are always integer paise."""
from statistics import pstdev
from packages.core.paper.market import POLICY
from .market import PHASES

SIDES = ("Baseline", "Astra")
CAPITAL = POLICY["capital"]*100
WEIGHTS = {"Performance":25, "Risk":25, "Decisions":20, "Efficiency":15,
           "Reliability":10, "Research cost":5}
RULES = [
    "Performance scales linearly from zero at -10% net return to full points at +10%.",
    "Risk loses 50% at 16% drawdown, 25% at 4% daily volatility and 25% at four new breaches. Each penalty is capped.",
    "Decisions use the profitable share of non-flat company contributions per week after fees. No observations earn half.",
    "Efficiency loses half at 600% gross turnover and half at 2% fees on starting capital.",
    "Reliability uses the share of sessions without missing inputs, abstentions, missed windows or retries.",
    "Research cost declines linearly to zero at 240 simulated cents. Actual provider spend is zero.",
    "Extend below 48 reliable sessions or with fewer than six comparable weeks. Continue at +5 points and seven weekly wins. Retire at -10 and seven losses. Revise at -5 or below. Otherwise extend."
]


def summarize(rows, weeks, side):
    data = [r["metrics"][side] for r in rows]
    equity = CAPITAL
    peak = CAPITAL
    drawdown = 0
    changes = []
    for m in data:
        changes.append(100*(m["equity"]/equity-1))
        equity = m["equity"]
        peak = max(peak,equity)
        drawdown = max(drawdown,100*(1-equity/peak))
        m["drawdown"] = round(100*(1-equity/peak),4)
    def total(key):
        return sum(m[key] for m in data)
    wins = sum(w[side]["winners"] for w in weeks)
    losses = sum(w[side]["losers"] for w in weeks)
    return dict(equity=equity,net=equity-CAPITAL,change=round(100*(equity/CAPITAL-1),4),
        drawdown=round(drawdown,4),volatility=round(pstdev(changes),4) if changes else 0,
        fees=total("fees"),turnover=round(100*total("traded")/CAPITAL,4),
        breaches=total("breach"),blocked=total("blocked"),fills=total("fills"),
        cost=total("cost"),reliable=total("clean"),abstentions=total("abstain"),
        winners=wins,losers=losses)


def score(m, n):
    def capped(ratio):
        return max(0,min(1,ratio))
    outcomes=m["winners"]+m["losers"]
    fractions = {
        "Performance": (m["change"]+10)/20,
        "Risk": 1-.5*capped(m["drawdown"]/16)-.25*capped(m["volatility"]/4)-.25*capped(m["breaches"]/4),
        "Decisions": m["winners"]/outcomes if outcomes else .5,
        "Efficiency": 1-.5*capped(m["turnover"]/600)-.5*capped(m["fees"]/(.02*CAPITAL)),
        "Reliability": m["reliable"]/n,
        "Research cost": 1-m["cost"]/240,
    }
    points={k:round(WEIGHTS[k]*capped(v),2) for k,v in fractions.items()}
    return dict(points=points,total=round(sum(points.values()),2))


def report(rows,weeks,final=False):
    result={side:summarize(rows,weeks,side) for side in SIDES}
    phases=[]
    for i,phase in enumerate(PHASES):
        group=rows[i*10:i*10+10]
        if not group:
            break
        phases.append(dict(phase=phase,**{side:group[-1]["metrics"][side]["equity"]-
            (rows[i*10-1]["metrics"][side]["equity"] if i else CAPITAL) for side in SIDES}))
    result["phases"]=phases
    if not final:
        return result
    if len(rows)!=60 or len(weeks)!=12 or any(not r["metrics"][s]["matched"] for r in rows for s in SIDES):
        raise ValueError("Incomplete or unreconciled trial")
    for side in SIDES:
        result[side].update(score(result[side],len(rows)))
    diff=round(result["Astra"]["total"]-result["Baseline"]["total"],2)
    valid=[w["gap"] for w in weeks if w["comparable"]]
    wins=sum(x>0 for x in valid)
    losses=sum(x<0 for x in valid)
    verdict="Extend"
    if min(result[s]["reliable"] for s in SIDES)>=48 and len(valid)>=6:
        if diff>=5 and wins>=7:
            verdict="Continue"
        elif diff<=-10 and losses>=7:
            verdict="Retire"
        elif diff<=-5:
            verdict="Revise"
    result.update(verdict=verdict,margin=diff,wins=wins,losses=losses,comparable=len(valid))
    return result
