"""Standalone operator exports from the same comparison used by the dashboard."""
import csv
from io import BytesIO,StringIO
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import A4
from .scoring import SIDES, WEIGHTS
from textwrap import wrap


def csv_bytes(data):
    buf=StringIO()
    writer=csv.writer(buf)
    fields=["equity","cash","fees","traded","fills","exposure","drawdown","risk","blocked",
            "matched","status","cost","clean"]
    writer.writerow(["trial","mode","session","day","phase","scenario","portfolio",
        "equity_paise","cash_paise","fees_paise","traded_paise","fills","exposure_pct","drawdown_pct",
        "risk","blocked","matched","review","simulated_cents","reliable"])
    t=data["trial"]
    for row in data["days"]:
        for side in SIDES:
            m=row["metrics"][side]
            writer.writerow([t["id"],t["config"]["mode"],row["step"]+1,row["day"],row["phase"],
                             row["scenario"],side,*[m[k] for k in fields]])
    return buf.getvalue().encode("utf-8-sig")


def pdf(data):
    out=BytesIO()
    doc=Canvas(out,pagesize=A4)
    t,r=data["trial"],data["report"]
    doc.setTitle("AI Quant Labs | Synthetic trial evaluation")
    def start(title):
        doc.setFillColorRGB(.04,.15,.19)
        doc.rect(0,750,596,92,fill=1,stroke=0)
        doc.setFillColorRGB(.4,.9,.8)
        doc.setFont("Helvetica-Bold",10)
        doc.drawString(36,807,"AI QUANT LABS   /   SYNTHETIC ONLY     +     "+t["config"]["mode"].upper())
        doc.setFillColorRGB(1,1,1)
        doc.setFont("Helvetica-Bold",19)
        doc.drawString(36,775,title)
        doc.setFillColorRGB(.09,.18,.25)
        doc.setFont("Helvetica",9)
        doc.drawString(36,27,f"Trial {t['id']}     |     Actual provider spend $0     |     Page {doc.getPageNumber()}")
        return 720
    def line(y,label,left="",right="",bold=False):
        if y<48:
            doc.showPage()
            y=start("Trial evaluation   /   continued")
        doc.setFont("Helvetica-Bold" if bold else "Helvetica",10)
        doc.drawString(36,y,str(label))
        doc.drawRightString(408,y,str(left))
        doc.drawRightString(555,y,str(right))
        return y-19
    y=start("Forward trial   /   "+r["verdict"])
    y=line(y,t["name"][:48],"Baseline","Astra",True)
    for k,weight in WEIGHTS.items():
        y=line(y,f"{k}  /  {weight}",*[r[s]["points"][k] for s in SIDES])
    for k,label in [("total","Score out of 100"),("change","Net return (%)"),("drawdown","Maximum drawdown (%)"),
                    ("volatility","Daily volatility (%)"),("turnover","Gross turnover (%)"),("cost","Simulated cents"),
                    ("reliable","Reliable sessions"),("blocked","Rejected orders")]:
        y=line(y,label,*[r[s][k] for s in SIDES],bold=k=="total")
    for k in ("equity","net","fees"):
        y=line(y,k.title()+" (INR)",*[f"{r[s][k]/100:,.2f}" for s in SIDES])
    y=line(y-10,"Net change by phase (INR)","Baseline","Astra",True)
    for p in r["phases"]:
        y=line(y,p["phase"],*[f"{p[s]/100:,.2f}" for s in SIDES])
    y=line(y-8,f"Astra won {r['wins']} of {r['comparable']} comparable weeks. Score difference {r['margin']:+.2f}.")
    y=line(y,"Operator decision   /   "+(t["decision"] or "Pending"),bold=True)
    for text in wrap(t["rationale"] or "Simulation evidence only. No live trading permission.",96):
        y=line(y,text)
    doc.showPage()
    y=start("Weekly evidence and scoring rules")
    y=line(y,"Weekly net change (INR)","Baseline","Astra",True)
    for week in data["weeks"]:
        label=f"Week {week['week']}"+("" if week["comparable"] else "   /   Interrupted")
        y=line(y,label,*[f"{week[s]['net']/100:,.2f}" for s in SIDES])
    y=line(y-10,"Frozen scoring rules",bold=True)
    for rule in t["config"]["mandate"]["rules"]:
        for part in wrap(rule,98):
            y=line(y,part)
    moves=sorted([d for d in data["interventions"] if d["estimate"] is not None and d["verdict"]!="Accept"],
                 key=lambda d:d["estimate"])
    y=line(y-10,"Intervention estimates before fees and execution limits (INR)",bold=True)
    if moves:
        for d in (moves[-1],moves[0]):
            y=line(y,f"Session {d['step']+1}   /   {d['symbol']}   /   {d['verdict']}",right=f"{d['estimate']/100:+,.2f}")
    y=line(y,"Estimates compare targets from the next open to the fifth close. See Trial Center for evidence.")
    doc.showPage()
    y=start("Observed paths   /   60 synthetic sessions")
    config=t["config"]
    y=line(y,f"Seed {config['seed']}   /   {config['mandate']['paper']['version']}   /   {config['mandate']['committee']}")
    y=line(y,"Baseline in blue   /   Astra in green. Each point represents one simulated close.")
    for key,label in (("equity","Portfolio equity (INR)"),("drawdown","Drawdown from peak (%)")):
        y=line(y-10,label,bold=True)
        series=[[day["metrics"][s][key]/(100 if key=="equity" else -1)
                 for day in data["days"]] for s in SIDES]
        low=min(min(v) for v in series)
        high=max(max(v) for v in series)
        if low==high:
            low-=1
            high+=1
        doc.setFont("Helvetica",8)
        for i in range(5):
            doc.setStrokeColorRGB(.8,.85,.87)
            doc.line(95,y-40*i,550,y-40*i)
            doc.drawRightString(88,y-40*i-3,f"{high-i*(high-low)/4:,.2f}")
        for n in (1,10,20,30,40,50,60):
            doc.drawCentredString(95+455*(n-1)/59,y-173,str(n))
        for values,color in zip(series,[(.19,.32,.78),(.02,.46,.36)]):
            path=doc.beginPath()
            for i,value in enumerate(values):
                point=path.lineTo if i else path.moveTo
                point(95+455*i/59,y-160*(high-value)/(high-low))
            doc.setStrokeColorRGB(*color)
            doc.setLineWidth(1.5)
            doc.drawPath(path)
        y-=200
    y=line(y,"Research at export   /   highest-ranked studies",bold=True)
    for item in data["candidates"][:4]:
        y=line(y,f"Week {(item['step']+1)//5}   /   {item['hypothesis']}",right=item["decision"] or item["gate"])
    y=line(y,"Shortlisting has no effect on a frozen portfolio. Review validation evidence in the Research Lab.")
    doc.save()
    return out.getvalue()
