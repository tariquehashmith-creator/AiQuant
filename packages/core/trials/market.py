"""One reveal per transaction. Only the coordinator can see the market recipe."""
import random
from packages.core.paper.market import UNIVERSE, day
from packages.core.db import query

PHASES = ("Bull", "Sideways", "Bear", "High volatility", "Crash & recovery", "Mixed")
EVENTS = {2: "Thin volume", 7: "Gap up", 16: "Research outage", 23: "Stale prices",
          32: "Thin volume", 42: "Market drop", 52: "Missed open"}
LENGTH = 60


def snapshot(seed, step, previous, scenario):
    if not 0 <= step < LENGTH or bool(previous) != bool(step):
        raise ValueError("Invalid forward window")
    rng = random.Random(f"paired-v1/{seed}/{step}")
    phase = step // 10
    drift, noise = [(65, 120), (0, 95), (-65, 125), (rng.randint(-210, 210), 300),
                    (145 if step > 41 else -30, 180), (rng.randint(-90, 95), 160)][phase]
    sectors = {k: rng.randint(-45, 45) for k in sorted(set(UNIVERSE.values()))}
    bars = {}
    for i, (symbol, sector) in enumerate(UNIVERSE.items()):
        start = 15000 + 1000*i
        prior = previous[symbol]["close"] if step else start
        # Synthetic prehistory is independent of the sixty future observations.
        history = random.Random(f"warm/{seed}/{symbol}")
        past = start
        for _ in range(60-step):
            past = max(100, past*10000//(10000+history.randint(-200, 200)))
        gap = 1200 if scenario == "Gap up" else rng.randint(-35, 35)
        opening = prior*(10000+gap)//10000
        move = drift + sectors[sector] + rng.randint(-noise, noise)
        if scenario == "Market drop":
            move = -1200
        fresh = scenario != "Stale prices"
        close = max(100, opening*(10000+move)//10000) if fresh else prior
        volume = 100 if scenario == "Thin volume" else rng.randint(500000, 1500000)
        bars[symbol] = dict(open=opening if fresh else None, close=close, sector=sector,
            volume=volume if fresh else 0, as_of=step if fresh else previous[symbol]["as_of"],
            momentum=round(100*(close/past-1), 6) if fresh else None)
    return bars


def replay(c, trial, seed):
    previous = {}
    count = 0
    for row in query(c,"SELECT * FROM trial_sessions WHERE trial=:id ORDER BY step", id=trial):
        if (row.step != count or row.day != day(count) or row.phase != PHASES[count//10]
                or row.snapshot != snapshot(seed, count, previous, row.scenario)):
            raise ValueError("Forward snapshot mismatch")
        previous = row.snapshot
        count += 1
    return count
