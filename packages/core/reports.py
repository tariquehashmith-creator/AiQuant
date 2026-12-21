import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

from packages.core.db import query

PARSER = Path("workers/parse_report.py").resolve()


def parse_pdf(raw, page=None, *, include_text=False):
    command = [sys.executable, "-I", str(PARSER)]
    if include_text:
        command.append("--text")
    if page:
        command.append(str(page))
    env = {k:v for k,v in os.environ.items() if k.upper() in {
        "PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LANG","SYSTEMDRIVE"}}
    with tempfile.TemporaryDirectory() as scratch:
        try:
            proc = subprocess.run(command,input=raw,env=env,cwd=scratch,capture_output=True,timeout=90)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Extraction timed out. Try a shorter statement.") from exc
    if proc.returncode:
        raise ValueError("Cannot read this PDF. Use an unencrypted statement of up to 100 pages.")
    if page:
        return proc.stdout
    return json.loads(proc.stdout)


def save(c, raw, info, parsed, synthetic=False):
    checksum = hashlib.sha256(raw).hexdigest()
    query(c,"INSERT INTO snapshots VALUES(:h,:b) ON CONFLICT DO NOTHING",h=checksum,b=raw)
    uid = query(c, """INSERT INTO reports(id,instrument,source,available_at,rights,external_ok,
        synthetic,extraction,reviewed_at) VALUES(:id,:symbol,:h,:available,:rights,:share,:sample,:data,
        CASE WHEN :sample THEN clock_timestamp() END)
        ON CONFLICT DO NOTHING RETURNING id""",id=uuid4(),symbol=info["instrument"],h=checksum,
        available=info["available_at"],rights=info["rights"],share=info["external_ok"],
        sample=synthetic,data=json.dumps(parsed)).scalar()
    if uid:
        return uid
    prior = query(c,"""SELECT * FROM reports WHERE instrument=:s AND source=:h AND synthetic=:demo""",
                  s=info["instrument"],h=checksum,demo=synthetic).one()
    if (prior.available_at,prior.rights,prior.external_ok)!=(info["available_at"],info["rights"],info["external_ok"]):
        raise ValueError("Duplicate report with different metadata. Existing permissions preserved.")
    return prior.id
