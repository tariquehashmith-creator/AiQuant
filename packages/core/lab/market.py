"""Independent fictional market. Each file contains only its authorized prefix."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from dataclasses import dataclass
import duckdb
import numpy as np
import pandas as pd

from packages.core.screen import GROUPS,FACTORS
from .schema import SYMBOLS

VERSION = "lab-v1"
SECTORS = ("Energy","Technology","Industrials","Consumer","Healthcare")
YEAR = 252
DEV, VALID, FINAL = 5*YEAR,8*YEAR,10*YEAR
N = len(SYMBOLS)


@dataclass
class Market:
    days: list
    data: dict
    checksum: str


def generate(years):
    # Stable random streams per year and company. No full-period scaling.
    calendar = [day for y in range(2016,2016+years) for day in pd.bdate_range(f"{y}-01-01",periods=YEAR)]
    n = len(calendar)
    t = np.arange(n)
    rng = np.random.default_rng(501)
    factors = rng.standard_normal((n,6))
    phase = np.choose(t//126%4,[0.0009,-0.00025,0,0.00055])
    market = phase+0.007*factors[:,0]
    market[np.isin(t,[530,910,1422,1860,2177])] -= 0.105
    frames = []
    for i in range(N):
        z = np.random.default_rng(600+i).standard_normal((n,5))
        change = market + factors[:,i%5+1]*0.003 + z[:,0]*(0.008+i%9*0.0013)+0.00008
        fair = (150+i*15)*np.exp(np.cumsum(change))
        split = np.where((t==600+i*9) & (i%4==0),2,1)
        units = np.cumprod(split)
        opening = np.r_[150+i*15,fair[:-1]]*np.exp(z[:,1]*0.005)/units
        close = fair/units
        high = np.maximum(opening,close)*(1+abs(z[:,2])*0.006)
        low = np.minimum(opening,close)/(1+abs(z[:,3])*0.006)
        volume = np.maximum(100,(650000+i*16000)*np.exp(z[:,4]*0.45)*units)
        volume[(t%431<5)&(i%3==0)] *= 0.01
        volume[(t%265==0)&(i%10==0)] = 0
        # Period end, public release 20 sessions later, then one session to review.
        q = (t-21)//63
        annual = (q+1)%4==0
        quality = 0.5+0.45*np.sin(q*0.29+i*0.8)
        prior = (500+i*30)*1e7*(1.018**q)
        revenue = prior*(0.9+quality*0.43)
        profit = revenue*(0.025+quality*0.2)
        equity = prior*0.7
        frames.append(pd.DataFrame(dict(t=t,day=calendar,asset=i,opening=opening.round(2),
            high=high.round(2),low=low.round(2),close=close.round(2),volume=volume.astype(int),
            split=split,dividend=np.where((t%252==175)&(i%3==0),1.25,0),
            period=q*63,published=q*63+20,reviewed=q*63+21,annual=annual,
            prior=prior.round(),revenue=revenue.round(),profit=profit.round(),equity=equity.round(),
            debt=(equity*(1.85-1.8*quality)).round(),cfo=(profit*(0.25+quality*1.1)).round())))
    return pd.concat(frames,ignore_index=True)


def features(raw):
    d = raw.copy()
    def rolling(x,n,method="mean"):
        return getattr(pd.DataFrame(x).rolling(n),method)().to_numpy()
    units = d["split"].cumprod(axis=0)
    p = d["close"]*units
    prev = np.vstack((p[0],p[:-1]))
    rets = p/prev-1
    def ret(n):
        return pd.DataFrame(p).pct_change(n,fill_method=None).to_numpy()*100
    def ema(x,n):
        return pd.DataFrame(x).ewm(span=n,adjust=False,min_periods=n).mean().to_numpy()
    def lag(x):
        return np.vstack((np.full(N,np.nan),x[:-1]))
    d["Close"] = d["close"]
    for n in (20,50,200):
        d[f"SMA{n}"] = rolling(p,n)/units
    fast,slow = ema(p,12),ema(p,26)
    d.update(EMA12=fast/units,EMA26=slow/units,MACD=(fast-slow)/units,Signal=ema(fast-slow,9)/units)
    gain = rolling(np.maximum(p-prev,0),14)
    loss = rolling(np.maximum(prev-p,0),14)
    d["RSI14"] = 100*gain/np.maximum(gain+loss,1e-10)
    sd = rolling(p,20,"std")/units
    d["Bollinger upper"] = d["SMA20"]+2*sd
    d["Bollinger lower"] = d["SMA20"]-2*sd
    h,l = d["high"]*units,d["low"]*units
    d["High20"] = lag(rolling(h,20,"max"))/units
    d["Low20"] = lag(rolling(l,20,"min"))/units
    d["ATR14"] = rolling(np.maximum(h,prev)-np.minimum(l,prev),14)/units
    for n in (20,60,120,252):
        d[f"Return{n}"] = ret(n)
    d["Volume"] = d["volume"]
    d["Avg volume20"] = rolling(d["Volume"],20)
    d["Relative volume"] = d["Volume"]/d["Avg volume20"]
    turnover = d["Volume"]*d["Close"]/1e7
    d["Turnover Cr"] = rolling(turnover,20)
    d["Volatility"] = rolling(rets,20,"std")*np.sqrt(252)*100
    d["Growth"] = 100*(d["revenue"]/d["prior"]-1)
    d["Profit margin"] = 100*d["profit"]/d["revenue"]
    d["Cash conversion"] = 100*d["cfo"]/d["profit"]
    d["Debt equity"] = d["debt"]/d["equity"]
    index = np.cumprod(1+rets.mean(axis=1))
    trend = pd.Series(index).pct_change(60).to_numpy()
    d["Regime"] = np.repeat(np.where(trend>0.04,1,np.where(trend<-.04,-1,0))[:,None],N,axis=1)
    d["index"] = index
    d["eligible"] = ((d["Turnover Cr"]>=5)&(np.arange(len(p))[:,None]>=120)
                     &(d["reviewed"]<=np.arange(len(p))[:,None])&(d["volume"]>0))
    # M4 Balanced profile, vectorized over all trailing 121-session paths.
    draw = np.full_like(p,np.nan)
    for start in range(120,len(p),128):
        block = np.lib.stride_tricks.sliding_window_view(p[start-120:start+128],121,axis=0)
        draw[start:start+len(block)] = 100*(1-block/np.maximum.accumulate(block,axis=2)).max(axis=2)
    arrays = iter([d["Growth"],100*d["cfo"]/d["revenue"],d["Debt equity"],d["Profit margin"],
        d["Cash conversion"],d["Return20"],d["Return60"],d["Return120"],d["Volatility"],
        rolling(rets,60,"std")*np.sqrt(252)*100,draw,d["Turnover Cr"],rolling(turnover,60),
        rolling((d["Volume"]>0).astype(float),60)*100])
    count = d["eligible"].sum(axis=1)[:,None]
    for factor,group in zip(FACTORS,GROUPS):
        parts = []
        for lo,hi in group.values():
            x = next(arrays).round(6)
            rank = pd.DataFrame(np.where(d["eligible"],x,np.nan)).rank(axis=1,ascending=lo<hi).to_numpy()
            peer = np.where(count>1,100*(rank-1)/np.maximum(1,count-1),50)
            parts.append(((peer+np.clip(100*(x-lo)/(hi-lo),0,100))/2).round(3))
        d[factor] = np.mean(parts,axis=0).round(2)
    d["M4 score"] = sum(d[k]*w for k,w in zip(FACTORS,(.35,.30,.20,.15))).round(2)
    d["M4 rank"] = pd.DataFrame(d["M4 score"]).rank(axis=1,ascending=False,method="first").to_numpy()
    # Offline committee proxy, never historical model output. 1 favourable, 0 watch, -1 reject.
    d["Committee"] = np.where(d["Cash conversion"]<80,-1,
        ((d["M4 score"]>=75)&(d["Fundamentals"]>=70)&(draw<=15)).astype(int))
    return d


@lru_cache(maxsize=3)
def load_market(end):
    if end not in (DEV,VALID,FINAL):
        raise ValueError("Unknown data partition")
    source = generate(end//YEAR)
    with TemporaryDirectory(prefix="aq-lab-") as folder, duckdb.connect() as db:
        path = str(Path(folder)/"history.parquet")
        db.register("bars",source)
        db.table("bars").write_parquet(path,compression="zstd")
        df = db.execute("SELECT * FROM read_parquet(?) WHERE t < ? ORDER BY t,asset",[path,end]).df()
    checksum = sha256(pd.util.hash_pandas_object(df,index=False).values.tobytes()).hexdigest()
    days = pd.to_datetime(df["day"].iloc[::N]).dt.strftime("%Y-%m-%d").tolist()
    raw = {k:df[k].to_numpy().reshape(end,N) for k in df if k not in ("day","asset","t")}
    return Market(days,features(raw),checksum)
