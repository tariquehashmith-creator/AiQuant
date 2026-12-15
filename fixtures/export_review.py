"""Export the five synthetic statements and a manual verification worksheet."""
import csv
import json
from pathlib import Path

from fixtures.reports import CASES, LABELS, make_pdf


def main():
    folder=Path(".local/review")
    folder.mkdir(exist_ok=True,parents=True)
    expected=json.loads(Path("fixtures/expected-inr.json").read_text())
    # Keep an operator's completed sheet intact on repeat export.
    with (folder/"review.csv").open("x",encoding="utf-8-sig",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(["PDF","Page","Label","Expected INR","Verified","Reviewer notes"])
        for case,labels in zip(CASES,expected,strict=True):
            filename=f"{case[0]}-{case[1]}.pdf"
            (folder/filename).write_bytes(make_pdf(case))
            for i,(label,expected_inr) in enumerate(zip(LABELS,labels,strict=True)):
                writer.writerow([filename,1+i//5,label,expected_inr,"",""])
    print(folder.resolve())


if __name__=="__main__":
    main()
