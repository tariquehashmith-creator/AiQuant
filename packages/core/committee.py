"""Offline LangGraph review. No tools, model client, trading or database access."""
import asyncio
from datetime import date, timedelta
from typing import Annotated, Literal, TypedDict
from operator import or_
from time import perf_counter
from langgraph.graph import StateGraph, START, END
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field

VERSION = "scripted-v1"
ROLES = ("Fundamental analyst","Technical analyst","Valuation analyst",
         "Market intelligence","Challenger","CIO")
HOLD = "Hold for review"


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    view: Literal["Favourable","Watchlist","Reject","Skipped"]
    text: str = Field(min_length=1)
    refs: list[str]


class State(TypedDict):
    evidence: dict
    findings: Annotated[dict,or_]


def scripted(index, evidence, findings):
    def result(view,text,*refs):
        return dict(view=view,text=text,refs=list(refs))

    if index == 0:
        score = evidence["Fundamentals"]
        return result("Favourable" if score>=70 else "Watchlist" if score>=45 else "Reject",
                      "Earnings quality and balance sheet strength drive the standalone assessment.",
                      "Fundamentals","Growth %","CFO margin %","Debt / equity")
    if index == 1:
        if abs(evidence["Short return %"])<5 and evidence["Short volatility %"]<25:
            return result("Skipped","No significant short-term movement.","Short return %","Short volatility %")
        return result("Favourable" if evidence["Short return %"]>0 and evidence["Long return %"]>0 else "Watchlist",
                      "Check whether short and long trends both support the thesis.",
                      "Short return %","Long return %")
    if index == 2:
        if "P/E" not in evidence:
            return result("Skipped","No share count available.")
        return result("Watchlist" if evidence["P/E"]>30 else "Favourable",
                      "A multiple above 30 flags valuation sensitivity in this simulation.","P/E")
    if index == 3:
        if "Peer return %" not in evidence:
            return result("Skipped","No eligible sector peers.")
        return result("Watchlist" if evidence["Peer return %"]<0 else "Favourable",
                      "Negative mean peer performance signals a sector headwind.","Peer return %")
    if index == 4:
        if evidence["Cash conversion %"]<80:
            return result("Reject","Cash flow covers less than 80% of profit.","Cash conversion %")
        if evidence["Drawdown %"]>15 or evidence["Debt / equity"]>1:
            return result("Watchlist","Drawdown or leverage challenges the thesis.","Drawdown %","Debt / equity")
        return result("Watchlist","Even positive scores can conceal drawdowns. Past resilience is uncertain.",
                      "Drawdown %","Cash conversion %")
    votes = [findings[r]["view"] for r in ROLES[:5]]
    if "Reject" in votes:
        return result("Reject","Earnings quality or cash conversion failed review.",
                      "Fundamentals","Cash conversion %")
    if votes.count("Watchlist")>1 or evidence["Score"]<75 or evidence["Drawdown %"]>15:
        return result("Watchlist","Recheck the ranking and dissent before further evaluation.",
                      "Score","Drawdown %")
    return result("Favourable","The ranking and supporting reviews justify further strategy evaluation.",
                  "Score","Fundamentals","Drawdown %")


def node(index):
    def run(state):
        evidence = state["evidence"]
        raw = scripted(index,evidence,state["findings"])
        item = Finding.model_validate(raw)
        if item.view=="Skipped" and index not in (1,2,3):
            raise ValueError("Core role skipped")
        if (not item.refs and item.view!="Skipped") or any(
                k not in evidence or evidence[k] is None for k in item.refs):
            raise ValueError("Unresolved evidence")
        return {"findings":{ROLES[index]:item.model_dump()}}
    return run


def compile_graph():
    graph = StateGraph(State)
    for i,role in enumerate(ROLES):
        graph.add_node(role,node(i))
    graph.add_edge(START,ROLES[0])
    for role in ROLES[1:4]:
        graph.add_edge(ROLES[0],role)
    graph.add_edge(list(ROLES[1:4]),ROLES[4])
    graph.add_edge(ROLES[4],ROLES[5])
    graph.add_edge(ROLES[5],END)
    app = graph.compile()
    app.step_timeout = 5
    return app


GRAPH = compile_graph()


async def evaluate(evidence):
    async with asyncio.timeout(10):
        return await GRAPH.ainvoke({"evidence":evidence,"findings":{}})


def review(row, day, budget=6):
    started = perf_counter()
    expires = date.fromisoformat(day)+timedelta(days=1)
    while expires.weekday()>=5:
        expires += timedelta(days=1)
    base = dict(expires=expires.isoformat(),cost=0,model=VERSION,
                uncertainty="Synthetic history and scripted judgements. Recheck next session.")

    def hold(reason):
        return dict(base,decision=HOLD,reason=reason,roles=[],baseline=None,disagreement=False)

    if row["reasons"]:
        return hold(", ".join(row["reasons"]))
    if not row.get("report") or row["report"].get("unit")!="INR" or not row["report"].get("reviewed"):
        return hold("Missing or conflicting financial evidence")
    if budget<len(ROLES):
        return hold("Simulated role budget exhausted")
    evidence = {**row["metrics"],**row["scores"],"Score":row["score"]}
    if "pe" in row:
        evidence["P/E"] = row["pe"]
    if "sector_return" in row:
        evidence["Peer return %"] = row["sector_return"]
    try:
        with tracing_context(enabled=False):
            findings = asyncio.run(evaluate(evidence))["findings"]
        elapsed = perf_counter()-started
        if elapsed>10:
            return hold("Committee timeout")
        roles = [dict(role=k,**findings[k]) for k in ROLES]
        for item in roles:
            item["refs"] = {key:evidence[key] for key in item["refs"]}
        baseline = roles[0]["view"]
        return dict(base,roles=roles,elapsed_ms=round(1000*elapsed,2),
                    baseline=baseline, decision=roles[-1]["view"],reason=roles[-1]["text"],
                    disagreement=any(r["view"] not in ("Skipped",baseline) for r in roles))
    except TimeoutError:
        return hold("Committee timeout")
    except (KeyError,TypeError,ValueError):
        return hold("Invalid output or missing evidence")
