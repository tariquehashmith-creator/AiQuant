"""Synthetic weekday exchange. Extending the calendar never rewrites a past bar."""
from datetime import date, timedelta
import numpy as np
import pandas as pd

START = date(2024, 1, 1)
SECTORS = ("Energy", "Technology", "Industrials", "Consumer", "Healthcare")
NAMES = ("Amber", "Birch", "Cobalt", "Drift", "Ember", "Frost", "Grove", "Halo", "Iris", "Juniper")
SYMBOLS = tuple(f"SIM{i:02}" for i in range(1, 51))


def statement(i, period):
    # Synthetic trailing-year financials. Dates model both publication and review.
    quality = (50-i)/49
    if i in (3, 8, 23) and period.year >= 2026:
        quality = 0.15
    prior = (200+i*19+period.year-2024)*10_000_000
    revenue = round(prior*(0.91+0.43*quality))
    profit = round(revenue*(0.03+0.21*quality))
    cash = round(profit*(0.25+1.05*quality)) if i != 4 else -profit
    equity = int(prior*0.8)
    published = period+timedelta(days=30)
    return dict(period=period.isoformat(), published=published.isoformat(),
                reviewed=None if i == 46 else (published+timedelta(days=1)).isoformat(),
                unit="conflict" if i == 47 else "INR", prior=prior, revenue=revenue,
                profit=profit, cfo=cash, equity=equity, debt=round(equity*(2.1-2*quality)),
                shares=None if i % 7 == 0 else 10_000_000+i*1_000_000)


def universe(day):
    dates = pd.bdate_range(START, day)
    if dates.empty:
        raise ValueError("Outside simulation calendar")
    sessions = dates.strftime("%Y-%m-%d").tolist()
    periods = [p.date() for p in pd.date_range("2023-06-30", day, freq="QE")]
    companies = []
    t = np.arange(len(dates))
    for i, symbol in enumerate(SYMBOLS, 1):
        # Fixed-width draws preserve the exact same prefix at every cutoff.
        z = np.random.default_rng(4000+i).standard_normal((len(t), 4))
        regime = np.choose((t//80) % 3, [0.001, -0.001, 0.0])
        change = (0.0033-i*0.000095)+regime+z[:, 0]*(0.004+i*0.00045)
        split = 0 if i % 6 else 390
        ratio = np.where(t >= split, 2, 1) if split else np.ones(len(t))
        close = (65+i*4)*np.exp(np.cumsum(change))/ratio
        opening = close*np.exp(z[:, 1]*0.006)
        high = np.maximum(close, opening)*(1+abs(z[:, 2])*0.005)
        low = np.minimum(close, opening)/(1+abs(z[:, 2])*0.005)
        volume = np.maximum(0, (1_700_000-i*32_000)*(1+0.24*z[:, 3])*ratio).astype(int)
        if i == 44:
            volume[:] = 1000
        bars = np.column_stack((opening, high, low, close)).round(2).tolist()
        actions = []
        if split and len(t)>split:
            actions.append(dict(day=sessions[split], kind="split", value=2))
        if i % 4 == 0 and len(t)>450:
            actions.append(dict(day=sessions[450], kind="dividend", value=1.5))
        if i == 48:
            actions.append(dict(day=sessions[0], kind="unresolved", value=None))
        reports = [statement(i,p) for p in periods if p+timedelta(days=30)<=day
                   and (i!=45 or p.year<=2023)]
        history = {}
        for d, bar, v in zip(sessions[-520:], bars[-520:], volume[-520:].tolist(), strict=True):
            if i == 49 and (date.fromisoformat(d)-START).days % 28 == 4:
                continue
            history[d] = [*bar, v]
        companies.append(dict(symbol=symbol, name=NAMES[(i-1)//5]+" "+SECTORS[(i-1)%5],
                              sector=SECTORS[(i-1)%5], active=i!=50,
                              bars=history, actions=actions, reports=reports))
    return dict(version="weekday-v1", sessions=sessions[-520:], companies=companies)
