"""Conservative standalone XBRL and source-checked financial statement extracts."""
from datetime import date
from decimal import Decimal
import re
from xml.etree import ElementTree as ET

from packages.core.reports import parse_pdf
from workers.parse_report import normalize
from .market import UNIVERSE,instant

TAGS={
    "revenue":"RevenueFromOperations", "profit":"ProfitLoss", "assets":"Assets",
    "liabilities":"Liabilities", "equity":"Equity", "cash":"CashAndCashEquivalents",
    "debt":"Borrowings", "cfo":"CashFlowsFromUsedInOperatingActivities",
    "capex":"PurchaseOfPropertyPlantAndEquipment", "ebit":"ProfitBeforeInterestAndTax",
    "interest":"FinanceCosts", "currentAssets":"CurrentAssets","currentLiabilities":"CurrentLiabilities",
    "eps":"BasicEarningsLossPerShare","deposits":"Deposits","ebitda":"EBITDA",
    "advances":"Advances","nii":"NetInterestIncome","earningAssets":"AverageEarningAssets",
    "grossNpa":"GrossNonPerformingAssets","netNpa":"NetNonPerformingAssets",
    "netAdvances":"NetAdvances","capital":"RegulatoryCapital","rwa":"RiskWeightedAssets"}
EXTRA=("prior","priorProfit","priorDeposits","priorEPS","price","shares","startRevenue","years","averageEquity")
UNITS={"INR":1,"lakh":100000,"crore":10000000,"million":1000000,"count":1,"INR/share":1}
NUMBER=re.compile(r"(?<![\d,.])(?:\([\d,]+(?:\.\d+)?\)|[-−]?[\d,]+(?:\.\d+)?)(?![\d,.])")


def pdf_facts(raw,mapping):
    source=parse_pdf(raw,include_text=True)
    facts={}
    # A human selects a row, numeric column and units. Never infer a period from a column position.
    for line in mapping.strip().splitlines():
        try:
            key,page,pattern,index,unit=(x.strip() for x in line.split("|"))
            if key not in (*TAGS,*EXTRA) or key in facts or not pattern or int(page)<1 or int(index)<1:
                raise ValueError()
            if (key in ("eps","priorEPS"))!=(unit=="INR/share") or (key in ("shares","years"))!=(unit=="count"):
                raise ValueError()
            lines=source["pages"][int(page)-1].splitlines()
            candidates=[s for s in lines if s.lower().strip().startswith(pattern.lower())]
            if len(candidates)!=1:
                raise ValueError()
            excerpt=candidates[0].strip()
            number=NUMBER.findall(excerpt[len(pattern):])[int(index)-1]
            value=normalize(number)*UNITS[unit]
            facts[key]=dict(value=str(value),raw=number,unit=unit,page=int(page),excerpt=excerpt[:400],
                            ref=f"Page {page} · {pattern} · column {index}")
        except (IndexError,ValueError,KeyError) as exc:
            raise ValueError("Check the PDF field, unique row prefix, page, numeric column and unit") from exc
    if not facts:
        # Recognise simple M3-style financial highlights where the unit is explicit.
        from workers.parse_report import LABELS
        units=set(re.findall(r"(?:INR|Rs\.?|₹)\s*(?:in\s*)?(crore|lakh|rupee)s?\b",
                             "\n".join(source["pages"]),re.I))
        if len(units)==1:
            unit=units.pop().lower()
            unit="INR" if unit=="rupee" else unit
            for key,label in LABELS.items():
                hits=[(i,s) for i,text in enumerate(source["pages"],1) for s in text.splitlines()
                      if re.fullmatch(re.escape(label)+r"\s*:?\s+([-−(),.0-9]+)",s.strip(),re.I)]
                if len(hits)==1:
                    page,s=hits[0]
                    n=NUMBER.findall(s)[-1]
                    facts[key]=dict(value=str(normalize(n)*UNITS[unit]),raw=n,unit=unit,
                        page=page,excerpt=s,ref=f"Page {page} · {label}")
    if not facts:
        raise ValueError("Map the statement rows to source pages before submitting")
    return facts,source["issues"],source["scanned"]


def xbrl(raw,period,basis,frequency):
    if len(raw)>4_000_000:
        raise ValueError("Limit XBRL files to 4 MB")
    text=raw.decode("utf-8-sig")
    if "\0" in text or re.search(r"<!\s*(DOCTYPE|ENTITY)",text,re.I):
        raise ValueError("External references and entity definitions are unsupported")
    try:
        root=ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError("Expected an XBRL XML instance") from exc
    if root.tag.split("}")[-1]!="xbrl" or len(root)>40000:
        raise ValueError("Expected a bounded XBRL instance")
    contexts={}
    for node in root.findall("{*}context"):
        name=node.get("id")
        if not name or name in contexts:
            raise ValueError("Invalid context identifier")
        end=node.findtext("{*}period/{*}endDate") or node.findtext("{*}period/{*}instant")
        start=node.findtext("{*}period/{*}startDate")
        if end!=period:
            continue
        if start:
            duration=(date.fromisoformat(end)-date.fromisoformat(start)).days
            if not ((350<=duration<=380) if frequency=="Annual" else (80<=duration<=100)):
                continue
        dimensions=[(x.text or "").lower() for x in node.findall(".//{*}explicitMember")]
        if dimensions and (len(dimensions)!=1 or basis.lower() not in dimensions[0]):
            continue
        if node.find(".//{*}typedMember") is not None:
            continue
        issuer=node.findtext("{*}entity/{*}identifier")
        if not issuer:
            raise ValueError("Missing reporting entity")
        contexts[name]=(issuer,bool(start),dimensions)
    units={u.get("id"):[(m.text or "").split(":")[-1].upper() for m in u.findall(".//{*}measure")]
           for u in root.findall("{*}unit")}
    tags={v:k for k,v in TAGS.items()}
    flows={"revenue","profit","cfo","capex","ebit","interest","eps","nii","ebitda"}
    facts,issues,entities={},[],set()
    for node in root:
        tag=node.tag.split("}")[-1]
        key=tags.get(tag)
        ctx=node.get("contextRef")
        if not key or ctx not in contexts or not node.text:
            continue
        issuer,flow,dims=contexts[ctx]
        if flow!=(key in flows):
            continue
        entities.add(issuer)
        if (units.get(node.get("unitRef"))!=(["INR","SHARES"] if key=="eps" else ["INR"])
                or node.get("scale") or node.get("sign")):
            issues.append("Unsupported XBRL unit or scaling for "+key)
            continue
        amount=normalize(node.text)
        if key in facts and amount!=Decimal(facts[key]["value"]):
            issues.append("Conflicting contexts for "+key)
        facts[key]=dict(value=str(amount),raw=node.text.strip(),unit="INR/share" if key=="eps" else "INR",
                        ref=tag+" · "+ctx,entity=issuer,dimensions=dims)
    if len(entities)!=1 or not facts:
        raise ValueError("Require one identifiable entity and matching period, basis and supported INR facts")
    return facts,issues,[]


def calculate(facts,annual=True,bank=False):
    numbers={k:Decimal(v["value"]) for k,v in facts.items()}
    issues=[]
    cards={}
    def add(label,refs,value,unit,formula):
        cards[label]=dict(value=format(value,".4f"),unit=unit,refs=refs,formula=formula)
    for a,b,label in [("revenue","prior","Revenue growth"),("profit","priorProfit","Profit growth"),
        ("eps","priorEPS","EPS growth"),("deposits","priorDeposits","Deposit growth")]:
        if a in numbers and numbers.get(b,0)>0:
            add(label,[a,b],100*(numbers[a]/numbers[b]-1),"%",f"100 × ({a} / {b} − 1)")
    ratios=[("profit","revenue","Net margin",100),("ebit","revenue","Operating margin",100),
            ("debt","equity","Debt to equity",1),("currentAssets","currentLiabilities","Current ratio",1),
            ("ebit","interest","Interest coverage",1),("cfo","profit","Cash conversion",1)]
    if annual:
        ratios.extend([("profit","averageEquity","ROE",100),("price","eps","P/E",1)])
    if bank:
        ratios=[("grossNpa","advances","Gross NPA",100),("netNpa","netAdvances","Net NPA",100),
                ("capital","rwa","Capital adequacy",100)]
        if annual:
            ratios.extend([("nii","earningAssets","NIM",100),("profit","averageEquity","ROE",100)])
    for a,b,label,m in ratios:
        if a in numbers and numbers.get(b,0)>0:
            add(label,[a,b],m*numbers[a]/numbers[b],"%" if m==100 else "×",f"{m} × {a} / {b}")
    def has(*keys):
        return all(k in numbers for k in keys)
    v=numbers
    if has("assets","liabilities","equity") and v["assets"]!=v["liabilities"]+v["equity"]:
        issues.append("Balance sheet does not reconcile")
    if v.get("capex",0)<0:
        issues.append("Capital expenditure must be a positive outflow magnitude")
    if has("cfo","capex"):
        add("Free cash flow",["cfo","capex"],v["cfo"]-v["capex"],"INR","cfo − capex")
    if annual and not bank and has("ebit","assets","currentLiabilities") and v["assets"]>v["currentLiabilities"]:
        add("ROCE",["ebit","assets","currentLiabilities"],100*v["ebit"]/(v["assets"]-v["currentLiabilities"]),"%","100 × EBIT / (assets − current liabilities)")
    if has("price","shares") and v["price"]>0 and v["shares"]>0:
        cap=v["price"]*v["shares"]
        if v.get("equity",0)>0:
            add("P/B",["price","shares","equity"],cap/v["equity"],"×","price × shares / equity")
        if annual and has("debt","cash") and v.get("ebitda",0)>0:
            add("EV/EBITDA",["price","shares","debt","cash","ebitda"],(cap+v["debt"]-v["cash"])/v["ebitda"],"×","(market cap + debt − cash) / EBITDA")
        if annual and v.get("priorEPS",0)>0 and v.get("eps",0)>v["priorEPS"]:
            add("Trailing PEG",["price","eps","priorEPS"],v["price"]/v["eps"]/(100*(v["eps"]/v["priorEPS"]-1)),"×","P/E / trailing EPS growth in percent")
    if annual and v.get("startRevenue",0)>0 and v.get("revenue",0)>0 and 1<=v.get("years",0)<=20:
        add("Revenue CAGR",["startRevenue","revenue","years"],100*((v["revenue"]/v["startRevenue"])**(1/v["years"])-1),"%","100 × ((revenue / startRevenue)^(1 / years) − 1)")
    flags=[]
    if has("profit","cfo") and v["profit"]>v["cfo"]:
        flags.append("Reported profit exceeds operating cash flow")
    if has("debt","equity") and v["debt"]>v["equity"]:
        flags.append("Debt exceeds equity")
    if v.get("equity",1)<=0:
        flags.append("Non-positive equity")
    return cards,issues,flags


def extract(raw,symbol,period,basis,frequency,available,mapping=""):
    if symbol not in UNIVERSE or basis not in ("Standalone","Consolidated") or frequency not in ("Annual","Quarterly"):
        raise ValueError("Check statement identity")
    ts=instant(available)
    if date.fromisoformat(period)>ts.date():
        raise ValueError("Publication precedes statement period")
    is_pdf=raw.startswith(b"%PDF-")
    facts,issues,scanned=pdf_facts(raw,mapping) if is_pdf else xbrl(raw,period,basis,frequency)
    cards,errors,flags=calculate(facts,frequency=="Annual",UNIVERSE[symbol][1]=="Banks")
    issues.extend(errors)
    return dict(symbol=symbol,period=period,basis=basis,frequency=frequency,available=ts.isoformat(),
        format="PDF" if is_pdf else "XBRL",facts=facts,metrics={} if issues else cards,
        issues=issues,flags=flags,scanned=scanned)
