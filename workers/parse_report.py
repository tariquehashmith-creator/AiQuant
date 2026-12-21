"""Bounded PDF reader. Runs in a fresh interpreter without app or database settings."""
import io
import json
import re
import sys
from datetime import date
from decimal import Decimal

import pdfplumber
import pypdfium2 as pdfium

LABELS = {
    "revenue":"Revenue", "prior":"Prior year revenue", "profit":"Net profit",
    "cfo":"Operating cash flow", "capex":"Capital expenditure", "debt":"Total debt",
    "equity":"Total equity", "assets":"Total assets", "liabilities":"Total liabilities",
    "cash":"Cash and equivalents",
}
UNITS = {"rupee":1, "lakh":100000, "crore":10000000}


def render(raw, number, scale):
    with pdfium.PdfDocument(raw) as doc:
        page = doc[number-1]
        width, height = page.get_size()
        if max(width,height) > 2400 or width*height*scale**2 > 10000000:
            raise ValueError("Oversized page")
        out = io.BytesIO()
        page.render(scale=scale).to_pil().save(out,format="PNG")
        return out.getvalue()


def normalize(text):
    compact = text.strip().replace("−","-")
    if compact.startswith("(") and compact.endswith(")"):
        compact = "-" + compact[1:-1]
    if not re.fullmatch(r"-?(?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,6})?",compact):
        raise ValueError("Invalid amount")
    if len(compact)>24:
        raise ValueError("Amount too long")
    return Decimal(compact.replace(",",""))


def extract(raw,include_text=False):
    source_pages=[]
    facts, issues, metadata = {}, set(), {}
    ocr, scanned = None, []
    with pdfplumber.open(io.BytesIO(raw)) as pdf:
        if not 1 <= len(pdf.pages) <= 100:
            raise ValueError("Expected 1–100 pages")
        for i,page in enumerate(pdf.pages,1):
            text = page.extract_text() or ""
            if not text.strip():
                if len(scanned) >= 6:
                    issues.add("Scan limit exceeded. Upload a shorter financial statement.")
                    break
                scanned.append(i)
                if ocr is None:
                    from rapidocr_onnxruntime import RapidOCR
                    ocr = RapidOCR()
                result, _ = ocr(render(raw,i,2))
                text = "\n".join(item[1] for item in (result or []))
            if include_text:
                if sum(map(len,source_pages))+len(text)>2000000:
                    raise ValueError("Oversized statement")
                source_pages.append(text)
                continue
            table = None
            for line in text.splitlines():
                line = " ".join(line.split())
                for key, pattern in (
                    ("period",r"Period ended\s*:?\s*(\d{4}-\d{2}-\d{2})"),
                    ("kind",r"(Annual|Quarterly) results"),
                    ("basis",r"(Consolidated|Standalone)"),
                    ("unit",r"(?:INR|Rs\.?|₹)\s*(?:in\s*)?(crore|lakh|rupee)s?"),
                    ("instrument",r"Instrument\s*:\s*([A-Za-z0-9_.&-]+)"),
                ):
                    match = re.fullmatch(pattern,line,re.I)
                    if match:
                        value = match[1].upper() if key=="instrument" else match[1].lower()
                        if key in metadata and metadata[key]!=value:
                            issues.add("Conflicting " + key)
                        metadata[key]=value
                if line.lower() in ("financial highlights","balance sheet","cash flow statement","income statement"):
                    table = line
                for key,label in LABELS.items():
                    match = re.fullmatch(re.escape(label)+r"\s*:?\s+([-−(),.0-9]+)", line, re.I)
                    if not match:
                        continue
                    if key in facts:
                        issues.add("Ambiguous repeated row for " + label)
                        continue
                    if not table:
                        issues.add("Unidentified table on page " + str(i))
                    facts[key]=dict(label=label,raw=match[1],page=i,table=table,excerpt=line)
    if include_text:
        return dict(pages=source_pages,scanned=scanned,issues=sorted(issues))
    for key in ("period","basis","unit","kind"):
        if key not in metadata:
            issues.add("Missing " + key)
    if "period" in metadata:
        try:
            date.fromisoformat(metadata["period"])
        except ValueError:
            issues.add("Invalid fiscal period")
    values = {}
    for key,fact in facts.items():
        if "unit" not in metadata or "Conflicting unit" in issues:
            continue
        try:
            amount = normalize(fact["raw"])*UNITS[metadata["unit"]]
            if amount != amount.quantize(Decimal(".01")):
                raise ValueError()
            values[key]=amount
            fact["inr"]=format(amount,".2f")
        except ValueError:
            issues.add("Invalid amount for " + fact["label"])
    if len(values)!=len(LABELS):
        issues.add("Incomplete financial statement")
    else:
        if values["assets"] != values["liabilities"] + values["equity"]:
            issues.add("Assets do not equal liabilities plus equity")
        if values["debt"]<0 or values["debt"]>values["liabilities"]:
            issues.add("Debt inconsistent with liabilities")
        if values["prior"]<=0 or values["equity"]<=0 or values["capex"]<0:
            issues.add("Unsupported denominator or expenditure sign")
    return dict(metadata, currency="INR", facts=facts, issues=sorted(issues), scanned=scanned,pages=len(pdf.pages))


if __name__ == "__main__":
    data = sys.stdin.buffer.read(8000001)
    if not data.startswith(b"%PDF-") or len(data)>8000000:
        raise ValueError("Invalid PDF")
    if sys.argv[1:]==["--text"]:
        print(json.dumps(extract(data,True)))
    elif len(sys.argv)>1:
        sys.stdout.buffer.write(render(data,int(sys.argv[1]),1.5))
    else:
        print(json.dumps(extract(data)))
