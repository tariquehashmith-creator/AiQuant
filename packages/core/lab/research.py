"""Bounded, scripted research. Only development data can enter the objective."""
from itertools import product
import random
from typing import TypedDict
import optuna
import numpy as np
from langgraph.graph import StateGraph,START,END
from langsmith import tracing_context
from .analytics import basic
from .market import YEAR,DEV,load_market
from .schema import Strategy
from .simulation import simulate

optuna.logging.set_verbosity(optuna.logging.WARNING)
SPACE = {"max_holdings":[4,6,8,10,12,15],"stop":[0,4,6,8,10],
         "trail":[0,5,8,12,16],"max_days":[0,20,40,60,90]}


class Draft(TypedDict):
    base:dict
    params:dict
    question:str
    config:dict
    stats:dict
    evaluation:str


def researcher(state):
    base=state["base"]
    return {"question":f"Does changing concentration and exits improve risk-adjusted results for {base['name']}?"}


def developer(state):
    proposal = Strategy.model_validate({**state["base"],**state["params"]})
    return {"config":proposal.model_dump()}


def backtest(state):
    cfg = Strategy.model_validate(state["config"])
    run = simulate(load_market(DEV),cfg,YEAR,DEV)
    return {"stats":basic(run)}


def analyst(state):
    stats = state["stats"]
    if stats["Trades"]<30:
        text = "Sparse evidence. Inspect selection rules before validation."
    elif stats["Drawdown %"]>25:
        text = "Large drawdown. Test a tighter exposure limit."
    elif stats["Turnover %"]>3000:
        text = "High turnover. Compare a slower rebalance."
    else:
        text = "Compare the frozen variant on walk-forward folds."
    return {"evaluation":text}


def pipeline():
    graph=StateGraph(Draft)
    previous=START
    for fn in (researcher,developer,backtest,analyst):
        graph.add_node(fn.__name__,fn)
        graph.add_edge(previous,fn.__name__)
        previous=fn.__name__
    graph.add_edge(previous,END)
    return graph.compile()


FLOW=pipeline()


def experiments(cfg,method,count,seed,save,prepare=None):
    rng=random.Random(seed)
    space={k:list(v) for k,v in SPACE.items()}
    if cfg.allocation=="Risk per trade":
        space["stop"].remove(0)
    pool=[dict(zip(space,v)) for v in product(*space.values())]
    if method=="Grid":
        # Spread a bounded grid across each axis, rather than varying only its tail.
        pool=[pool[int(i)] for i in np.linspace(0,len(pool)-1,count)]
    else:
        rng.shuffle(pool)
    study=None
    if method=="Bayesian":
        study=optuna.create_study(direction="maximize",sampler=optuna.samplers.TPESampler(
            seed=seed,n_startup_trials=min(5,max(1,count//3))))
    seen=set()
    history=[]
    width=(count+4)//5
    for index in range(count):
        trial=None
        generation=index//width+1
        if study:
            trial=study.ask()
            params={k:trial.suggest_categorical(k,v) for k,v in space.items()}
        elif method=="Genetic" and index>=width and history:
            parents=sorted(history,key=lambda x:-x["objective"])[:max(2,width//2)]
            params={k:rng.choice(parents)["params"][k] for k in space}
            key=rng.choice(list(space))
            params[key]=rng.choice(space[key])
        else:
            params=pool[index]
        if tuple(params.values()) in seen:
            if trial:
                study.tell(trial,state=optuna.trial.TrialState.PRUNED)
                trial=None
            params=next(p for p in pool if tuple(p.values()) not in seen)
        seen.add(tuple(params.values()))
        draft={"base":cfg.model_dump(),"params":params}
        item=dict(index=index+1,generation=generation,params=params,status="running",
                  hypothesis=researcher(draft)["question"])
        # Persist the proposal before reading returns. On restart replay the
        # optimizer's observations in order without repeating settled trials.
        prior=prepare(item) if prepare else None
        if prior:
            if prior["params"]!=params or prior["hypothesis"]!=item["hypothesis"]:
                raise ValueError("Trial does not match the frozen proposal")
            if prior["status"]=="complete":
                history.append(prior)
                if trial:
                    study.tell(trial,prior["objective"])
                continue
            if prior["status"]=="failed":
                if trial:
                    study.tell(trial,state=optuna.trial.TrialState.FAIL)
                continue
        try:
            with tracing_context(enabled=False):
                result=FLOW.invoke(draft)
            stats=result["stats"]
            objective=(stats["Sharpe"] or 0)-stats["Drawdown %"]/100
            if stats["Trades"]<30:
                objective -= 10
            item.update(status="complete",objective=float(objective),stats=stats,
                        hypothesis=result["question"],assessment=result["evaluation"])
            history.append(item)
            if trial:
                study.tell(trial,objective)
        except Exception as exc:
            item.update(status="failed",assessment=type(exc).__name__)
            if trial:
                study.tell(trial,state=optuna.trial.TrialState.FAIL)
        save(item)
    return dict(attempted=count,successful=len(history),best=max(history,key=lambda x:x["objective"],default=None),
                checksum=load_market(DEV).checksum)
