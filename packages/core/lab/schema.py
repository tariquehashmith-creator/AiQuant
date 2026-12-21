"""Data-only strategy vocabulary. Every user and generated draft uses these checks."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

SYMBOLS = [f"LAB{i:02d}" for i in range(1,51)]
FEATURES = ["Close","SMA20","SMA50","SMA200","EMA12","EMA26","MACD","Signal","RSI14",
            "Bollinger upper","Bollinger lower","ATR14","Return20","Return60","Return120","Return252",
            "Volume","Avg volume20","Relative volume","Turnover Cr","High20","Low20","Volatility",
            "Growth","Profit margin","Cash conversion","Debt equity","Fundamentals","Momentum",
            "Stability","Liquidity","M4 score","M4 rank","Regime","Committee"]
OPERATORS = [">",">=","<","<=","=","between","crosses above","crosses below"]
SIZING = ["Equal weight","Fixed amount","Score weighted","Inverse volatility","Risk per trade","Rank weighted","Custom"]
SCENARIOS = ("Standard","Zero","Double","Stress")
METHODS = ("Grid","Random","Bayesian","Genetic")
WEIGHTS = {"Risk-adjusted":25,"Drawdown":20,"Consistency":20,"Net return":15,"Stress":15,"Costs":5}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, str_strip_whitespace=True, strict=True)


class Rule(Strict):
    feature: str
    op: str
    value: float | str
    upper: float | None = None

    @model_validator(mode="after")
    def check(self):
        if self.feature not in FEATURES or self.op not in OPERATORS:
            raise ValueError("Unknown feature or comparison")
        if isinstance(self.value,str) and self.value not in FEATURES:
            raise ValueError("Choose a published feature or number")
        if self.op=="between" and (isinstance(self.value,str) or self.upper is None or self.value>self.upper):
            raise ValueError("Between requires ordered numeric bounds")
        return self


class Group(Strict):
    join: Literal["AND","OR"]="AND"
    rules: list["Rule | Group"] = Field(default_factory=list,max_length=12)

    def leaves(self,depth=0):
        if depth>3 or (depth and not self.rules):
            raise ValueError("Groups must be populated and at most four levels deep")
        for rule in self.rules:
            if isinstance(rule,Rule):
                yield rule
            else:
                yield from rule.leaves(depth+1)


class Fees(Strict):
    # Fictional rates in basis points except cash values and tax percentage.
    brokerage: float = Field(2,ge=0,le=500)
    fixed: float = Field(0,ge=0,le=1000)
    cap: float = Field(20,ge=0,le=10000)
    buy_tax: float = Field(10,ge=0,le=500)
    sell_tax: float = Field(10,ge=0,le=500)
    exchange: float = Field(0.3,ge=0,le=100)
    regulator: float = Field(0.01,ge=0,le=100)
    gst: float = Field(18,ge=0,le=100)
    taxable: list[Literal["Brokerage","Exchange","Regulator"]] = Field(
        default_factory=lambda:["Brokerage","Exchange","Regulator"],max_length=3)
    stamp: float = Field(1.5,ge=0,le=500)
    depository: float = Field(15,ge=0,le=1000)
    spread: float = Field(4,ge=0,le=500)
    slippage: float = Field(3,ge=0,le=500)
    dynamic: bool = True
    participation: float = Field(1,gt=0,le=100)


class Strategy(Strict):
    name: str = Field(min_length=1,max_length=64)
    hypothesis: str = Field(min_length=1,max_length=500)
    universe: list[str] = Field(default_factory=list,max_length=50)
    ranking: str = "Return60"
    descending: bool = True
    retain: bool = False
    entry: Group = Field(default_factory=Group)
    exit: Group = Field(default_factory=lambda:Group(join="OR"))
    rebalance: Literal["Daily","Weekly","Monthly"]="Weekly"
    max_holdings: int = Field(10,ge=1,le=50)
    capital: int = Field(1000000,ge=10000,le=100000000)
    issuer: float = Field(10,gt=0,le=100)
    sector: float = Field(25,gt=0,le=100)
    allocation: str = "Equal weight"
    amount: float = Field(100000,gt=0,le=100000000)
    risk: float = Field(0.5,gt=0,le=100)
    custom: dict[str,float] = Field(default_factory=dict,max_length=50)
    stop: float = Field(0,ge=0,lt=100)
    target: float = Field(0,ge=0,le=1000)
    trail: float = Field(0,ge=0,lt=100)
    atr_stop: float = Field(0,ge=0,le=30)
    max_days: int = Field(0,ge=0,le=2520)
    exit_rank: int = Field(0,ge=0,le=50)
    order: Literal["Market","Limit"]="Market"
    limit_pct: float = Field(0.5,ge=0,le=50)
    fees: Fees = Field(default_factory=Fees)
    scoring: dict[str,int] = Field(default_factory=lambda:WEIGHTS.copy())

    @model_validator(mode="after")
    def validate_rules(self):
        if self.ranking not in FEATURES or self.allocation not in SIZING:
            raise ValueError("Unknown ranking or allocation")
        if set(self.scoring)!=set(WEIGHTS) or sum(self.scoring.values())!=100 or min(self.scoring.values())<0:
            raise ValueError("Scoring weights must be nonnegative and total 100")
        if len(set(self.universe))!=len(self.universe) or (set(self.universe)|set(self.custom))-set(SYMBOLS):
            raise ValueError("Use unique LAB01 through LAB50 identifiers")
        if sum(self.custom.values())>100 or any(x<=0 for x in self.custom.values()):
            raise ValueError("Custom percentages must be positive and total at most 100")
        if self.allocation=="Custom" and (not self.custom or set(self.custom)-set(self.universe or SYMBOLS)):
            raise ValueError("Choose custom weights within the universe")
        if self.allocation=="Risk per trade" and not self.stop:
            raise ValueError("Risk sizing requires a fixed stop")
        if len(list(self.entry.leaves()))+len(list(self.exit.leaves()))>32:
            raise ValueError("Use at most 32 conditions")
        return self


def templates():
    def make(name,hypothesis,ranking,entry=(),leave=(),**opts):
        def group(join,rules):
            return Group(join=join,rules=[Rule(feature=k,op=op,value=v) for k,op,v in rules])
        return Strategy(name=name,hypothesis=hypothesis,ranking=ranking,
                        entry=group("AND",entry),exit=group("OR",leave),**opts)
    return [
        make("Momentum Baseline V1","Rank by trailing 60-session return at Friday close.","Return60"),
        make("Mean reversion","Test rebounds below the lower band.","Return20",
             [("Close","<","Bollinger lower")],[("Close",">=","SMA20")],descending=False,max_days=20,retain=True),
        make("Moving average crossover","Test sustained uptrends after a fast/slow cross.","Return60",
             [("SMA20","crosses above","SMA50")],[("SMA20","crosses below","SMA50")],rebalance="Daily",retain=True),
        make("RSI reversal","Test reversals after oversold closes.","RSI14",
             [("RSI14","<",30)],[("RSI14",">",60)],descending=False,max_days=30,retain=True),
        make("Breakout","Test new highs with unusually high volume.","Relative volume",
             [("Close",">","High20"),("Relative volume",">",1.2)],[("Close","<","Low20")],trail=10,retain=True),
        make("Fundamental quality","Test profitability and cash backing.","Fundamentals",
             [("Growth",">",10),("Debt equity","<",1),("Cash conversion",">",80)],rebalance="Monthly"),
        make("Multi-factor","Test the fixed Balanced factor blend.","M4 score",
             [("M4 score",">=",75)],[("M4 score","<",60)]),
        make("Low volatility","Rank eligible companies by lowest realized volatility.","Volatility",descending=False)
    ]
