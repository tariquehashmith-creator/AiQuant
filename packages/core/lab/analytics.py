"""Reproducible summaries of simulated equity paths, with explicit unavailable ratios."""
from collections import Counter
from math import sqrt
import numpy as np
import pandas as pd
from scipy.stats import linregress
from .market import YEAR,DEV,VALID,FINAL,load_market,SECTORS
from .schema import SCENARIOS,SYMBOLS,templates
from .simulation import simulate

WINDOWS = {"Development":(YEAR,DEV),"Walk-forward":(DEV,VALID),"Final":(VALID,FINAL)}


def ratio(a,b):
    return float(a/b) if abs(b)>1e-10 else None


def returns(run):
    initial = run.cfg.capital*100
    path = np.array([initial]+[r["nav"] for r in run.curve],dtype=float)
    return path,np.diff(path)/path[:-1]


def basic(run):
    path,r = returns(run)
    ledger = run.ledger
    annual = (path[-1]/path[0])**(YEAR/len(r))-1
    dd = 1-path/np.maximum.accumulate(path)
    return {"Net return %":100*(path[-1]/path[0]-1),"CAGR %":100*annual,
            "Drawdown %":100*dd.max(),"Sharpe":ratio(sqrt(YEAR)*r.mean(),r.std(ddof=1)),
            "Volatility %":100*r.std(ddof=1)*sqrt(YEAR),
            "Costs ₹":sum(ledger.costs.values())/100,"Trades":len(ledger.trades),
            "Turnover %":100*ledger.turnover/path.mean(),"Net profit ₹":(path[-1]-path[0])/100}


def monte_carlo(r,seed,count):
    rng = np.random.default_rng(seed)
    # Sample contiguous five-session blocks to retain short-range dependence.
    starts = rng.integers(0,len(r)-4,(count,(len(r)+4)//5,1))
    sampled = r[(starts+np.arange(5)).reshape(count,-1)[:,:len(r)]]
    sample = np.cumprod(1+sampled,axis=1)
    worst = (1-sample/np.maximum(1,np.maximum.accumulate(sample,axis=1))).max(axis=1)
    final = sample[:,-1]-1
    points = sorted(set([*range(0,len(r),max(1,len(r)//60)),len(r)-1]))
    band = np.percentile(sample[:,points]*100-100,[5,50,95],axis=0)
    return dict(paths=count,loss_pct=100*np.mean(final<0),dd95=100*np.percentile(worst,95),
                tail_pct=np.mean(final[final<=np.quantile(final,.05)])*100,
                band=[dict(session=i+1,low=a,median=b,high=c) for i,(a,b,c) in zip(points,band.T)])


def summarize(run,benchmark,baseline,seed,count):
    ledger = run.ledger
    path,r = returns(run)
    bp,b = returns(benchmark)
    ref,_ = returns(baseline)
    stats = basic(run)
    downside = np.sqrt(np.mean(np.minimum(0,r)**2))
    loss = np.quantile(r,.05)
    diff = r-b
    reg = linregress(b,r) if np.ptp(b)>1e-12 else None
    dd = 1-path/np.maximum.accumulate(path)
    recovery = streak = max_recovery = max_streak = 0
    for draw in dd:
        recovery = recovery+1 if draw>0 else 0
        max_recovery = max(recovery,max_recovery)
    trades = np.array([p/100 for p,_ in ledger.trades])
    for p in trades:
        streak = streak+1 if p<0 else 0
        max_streak = max(max_streak,streak)
    wins,losses = trades[trades>0],trades[trades<0]
    exposure = np.array([1-row["cash"]/row["nav"] for row in run.curve])
    stats.update({
        "Excess vs equal %":stats["Net return %"]-100*(bp[-1]/bp[0]-1),
        "Downside deviation %":100*sqrt(YEAR)*downside,
        "Daily VaR 95 %":-100*loss,"Daily CVaR 95 %":-100*r[r<=loss].mean(),
        "Longest underwater days":max_recovery,"Losing streak":max_streak,
        "Sortino":ratio(sqrt(YEAR)*r.mean(),downside),"Calmar":ratio(stats["CAGR %"],stats["Drawdown %"]),
        "Information ratio":ratio(sqrt(YEAR)*diff.mean(),diff.std(ddof=1)),
        "Alpha %":100*YEAR*reg.intercept if reg else None,"Beta":reg.slope if reg else None,
        "Wins":len(wins),"Losses":len(losses),"Win rate %":ratio(100*len(wins),len(trades)),
        "Average win ₹":wins.mean() if len(wins) else None,
        "Average loss ₹":losses.mean() if len(losses) else None,
        "Profit factor":ratio(wins.sum(),-losses.sum()),
        "Reward / risk":ratio(wins.mean(),-losses.mean()) if len(wins) and len(losses) else None,
        "Expectancy ₹":trades.mean() if len(trades) else None,
        "Best trade ₹":max(trades,default=None),"Worst trade ₹":min(trades,default=None),
        "Mean holding days":np.mean([h for _,h in ledger.trades]) if len(trades) else None,
        "Exposure %":100*exposure.mean(),"Cash allocated %":100*(1-exposure.mean()),
        "Peak sector %":100*max(max(row["sectors"])/row["nav"] for row in run.curve),
        "Peak company %":100*max(row["largest"]/row["nav"] for row in run.curve),
        "Dividends ₹":ledger.dividends/100,
        "Rejected":sum(row["status"]=="Rejected" for row in ledger.log),
        "Partial":sum(row["status"]=="Partial" for row in ledger.log),
        "Expired":sum(row["status"]=="Expired" for row in ledger.log)})
    dates = pd.to_datetime([x["day"] for x in run.curve])
    series = pd.Series(r,index=dates)
    def grouped(freq):
        return {str(k):100*(v-1) for k,v in (1+series).groupby(dates.to_period(freq)).prod().items()}
    rolling = series.rolling(63)
    sharpe = rolling.mean()*np.sqrt(YEAR)/rolling.std().replace(0,np.nan)
    curve = []
    for i,item in enumerate(run.curve,1):
        curve.append(dict(day=item["day"],equity=item["nav"]/100,free=item["cash"]/100,
                          holdings=item["holdings"],drawdown=-100*dd[i],equal=bp[i]/100,
                          momentum=ref[i]/100,cash=path[0]/100,sharpe=sharpe.iloc[i-1],
                          rolling=100*(path[i]/path[i-63]-1) if i>=63 else None))
    index = run.d["index"][run.start-1:run.end]
    benchmark_ret = np.diff(index)/index[:-1]
    regimes = np.array([x["regime"] for x in run.curve])
    masks = {label:regimes==i for i,label in enumerate(("Bear","Sideways","Bull"),-1)}
    masks["High volatility"] = pd.Series(benchmark_ret).rolling(20).std().to_numpy()>.019
    masks["Crash"] = benchmark_ret<-.07
    masks["Recovery"] = (pd.Series(masks["Crash"]).shift(1).rolling(20,min_periods=1).sum().to_numpy()>0)
    regime = [dict(name=k,days=int(mask.sum()),net=100*(np.prod(1+r[mask])-1) if mask.any() else None)
              for k,mask in masks.items()]
    sector = np.array([row["sectors"] for row in run.curve])/path[1:,None]
    sectors = [dict(name=name,value=100*v) for name,v in zip(SECTORS,sector.mean(axis=0))]
    sectors.append(dict(name="Cash",value=stats["Cash allocated %"]))
    hist,edges = np.histogram(trades,bins=16)
    holdings = [dict(symbol=SYMBOLS[i],qty=lot.qty,basis=lot.basis/100,
                     value=lot.qty*int(run.prices["close"][run.end-1,i])/100)
                for i,lot in ledger.book.items()]
    return dict(stats=stats,curve=curve,monthly=grouped("M"),annual=grouped("Y"),regimes=regime,
                sectors=sectors,positions=holdings,costs=[dict(name=k,value=v/100) for k,v in ledger.costs.items()],
                bins=[dict(pnl=int(edges[i]),count=int(v)) for i,v in enumerate(hist)],
                reasons=dict(Counter(x["reason"] for x in ledger.log if x["status"] in ("Filled","Partial"))),
                monte=monte_carlo(r,seed,count),orders=ledger.log)


def clip(x):
    return max(0,min(100,float(x)))


def score(cfg,stats,folds,stress):
    components = {"Risk-adjusted":clip((stats["Sharpe"] or 0)*30+40),
                  "Drawdown":clip(100-2.5*stats["Drawdown %"]),
                  "Net return":clip(50+2*stats["CAGR %"]),
                  "Costs":clip(100-1000*stats["Costs ₹"]/cfg.capital),
                  "Consistency":np.mean([s["Net return %"]>0 for s in folds])*100 if folds else None,
                  "Stress":min((clip(100-2*s["Drawdown %"]) for s in stress),default=None)}
    total = sum(cfg.scoring[k]*v for k,v in components.items() if v is not None)
    weight = sum(cfg.scoring[k] for k,v in components.items() if v is not None)
    return components,round(total/weight,2) if weight else None


def run_report(cfg,period,scenario,seed,paths,robust):
    start,end = WINDOWS[period]
    market = load_market(end)
    run = simulate(market,cfg,start,end,scenario)
    base = templates()[0].model_copy(update=dict(capital=cfg.capital,fees=cfg.fees,universe=cfg.universe))
    baseline = run if cfg==base else simulate(market,base,start,end,scenario)
    equal = base.model_copy(update=dict(max_holdings=50,ranking="M4 rank",descending=False))
    benchmark = simulate(market,equal,start,end,scenario)
    report = summarize(run,benchmark,baseline,seed,paths)
    scenarios = {scenario:report["stats"]}
    for kind in SCENARIOS:
        if kind!=scenario and (robust or kind in ("Standard","Zero","Double")):
            scenarios[kind] = basic(simulate(market,cfg,start,end,kind))
    folds,stress,sensitivity = [],[],[]
    if period=="Walk-forward":
        for i in range(start,end,YEAR):
            folds.append(dict(year=market.days[i][:4],**basic(simulate(market,cfg,i,i+YEAR,scenario))))
    if robust:
        for shock in ("Crash 10%","Crash 20%","Crash 30%","Gap","Dry liquidity","Missing","Delay"):
            stress.append(dict(name=shock,**basic(simulate(market,cfg,start,end,"Stress",shock))))
        if period!="Final":
            for size in sorted(set([max(1,cfg.max_holdings-2),cfg.max_holdings,min(50,cfg.max_holdings+2)])):
                for cap in sorted(set([max(.1,cfg.issuer-2),cfg.issuer,min(100,cfg.issuer+2)])):
                    variant = cfg.model_copy(update={"max_holdings":size,"issuer":cap})
                    value = basic(simulate(market,variant,start,end,scenario))["Net return %"]
                    sensitivity.append(dict(size=size,cap=cap,net=value))
    parts,total = score(cfg,report["stats"],folds,stress)
    warnings = []
    if report["stats"]["Trades"]<30:
        warnings.append("Fewer than 30 realized sales")
    if report["stats"]["Sharpe"] is None:
        warnings.append("Insufficient variance")
    if sensitivity and np.ptp([x["net"] for x in sensitivity])>20:
        warnings.append("Parameter sensitivity exceeds 20 percentage points")
    if folds and any(f["Trades"]==0 for f in folds):
        warnings.append("Inactive validation fold")
    return dict(report,folds=folds,stress=stress,sensitivity=sensitivity,components=parts,score=total,
                warnings=warnings,scenarios=scenarios,checksum=market.checksum,
                start=market.days[start],end=market.days[end-1],
                benchmarks={"Cash":0,"Equal weight":basic(benchmark)["Net return %"],
                            "Momentum V1":basic(baseline)["Net return %"]})
