"""Small, complete CSV snapshots for local end-of-day research."""
import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from packages.core.db import query

IST = ZoneInfo("Asia/Kolkata")
COLUMNS = "kind,id,symbol,event_at,available_at,end,close,volume,value".split(",")
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.&-]{0,63}")
NUMBER = re.compile(r"[0-9]{1,12}(?:\.[0-9]{1,4})?")


def instant(value):
    ts = datetime.fromisoformat(value)
    if ts.tzinfo is None:
        raise ValueError("Timezone required")
    return ts.astimezone(timezone.utc)


def day(ts):
    return ts.astimezone(IST).date().isoformat()


def check(row, now):
    kind = row["kind"]
    fields = {
        "session": (), "holiday": (), "member": ("id", "symbol", "end"),
        "delist": ("id",), "bar": ("id", "symbol", "close", "volume"),
        "split": ("id", "value"), "dividend": ("id", "value"), "filing": ("id", "value"),
    }
    if kind not in fields:
        raise ValueError("Unknown record type")
    for key in ("id", "symbol", "end", "close", "volume", "value"):
        if key not in fields[kind] and row[key]:
            raise ValueError("Unexpected " + key)
        if key in fields[kind] and key != "end" and not TOKEN.fullmatch(row[key]):
            raise ValueError("Invalid " + key)
    event, public = instant(row["event_at"]), instant(row["available_at"])
    if public > now:
        raise ValueError("Not public yet")
    if kind in ("bar", "filing") and public < event:
        raise ValueError("Availability precedes event")
    if row["end"]:
        end = date.fromisoformat(row["end"])
        if end.isoformat() != row["end"] or end <= date.fromisoformat(day(event)):
            raise ValueError("Invalid membership interval")
    if kind in ("bar", "split", "dividend"):
        amount = row["close"] or row["value"]
        if not NUMBER.fullmatch(amount) or Decimal(amount) <= 0:
            raise ValueError("Invalid amount")
    if kind == "bar":
        if not re.fullmatch(r"[0-9]{1,16}", row["volume"]):
            raise ValueError("Invalid volume")
        if public - event > timedelta(hours=24):
            raise ValueError("Stale close published over 24 hours late")
    row.update(event_at=event, available_at=public, day=day(event))


def active(rows, instrument, session):
    if any(r["kind"] == "delist" and r["id"] == instrument and r["day"] <= session for r in rows):
        return None
    return next((r for r in rows if r["kind"] == "member" and r["id"] == instrument
                 and r["day"] <= session < (r["end"] or "9999-12-31")), None)


def parse(raw, now):
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    if next(reader, None) != COLUMNS:
        raise ValueError("Use the exact sample CSV header")
    rows, issues, seen = [], {}, {}
    for line, values in enumerate(reader, 2):
        if line > 2001:
            raise ValueError("Maximum 2000 records")
        try:
            if len(values) != len(COLUMNS):
                raise ValueError("Wrong column count")
            row = dict(zip(COLUMNS, values), line=line)
            check(row, now)
            kind = row["kind"]
            key = ("calendar" if kind in ("session","holiday") else kind, row["id"], row["day"])
            if kind == "filing":
                key = (kind, row["id"], row["event_at"], row["available_at"])
            if key in seen:
                if any(row[k] != seen[key][k] for k in COLUMNS):
                    issues[seen[key]["line"]] = "Conflicting records"
                    raise ValueError("Conflicting records")
                raise ValueError("Duplicate")
            seen[key] = row
            rows.append(row)
        except OverflowError:
            issues[line] = "Timestamp out of range"
        except ValueError as exc:
            issues[line] = str(exc) if not str(exc).startswith("Invalid isoformat") else "Invalid timestamp"
    rows = [r for r in rows if r["line"] not in issues]
    members = [r for r in rows if r["kind"] == "member"]
    for index, m in enumerate(members):
        for other in members[:index]:
            if m["id"] != other["id"] and m["symbol"] != other["symbol"]:
                continue
            if max(m["day"], other["day"]) < min(m["end"] or "9999", other["end"] or "9999"):
                issues[m["line"]] = issues[other["line"]] = "Overlapping membership"
    rows = [r for r in rows if r["line"] not in issues]
    sessions = {r["day"]:r for r in rows if r["kind"] == "session"}
    ids = {r["id"] for r in rows if r["kind"] == "member"}
    if not sessions or not ids or len(sessions)*len(ids) > 5000:
        raise ValueError("Require valid sessions and memberships, at most 5000 coverage cells")
    for r in rows:
        if r["id"] and r["id"] not in ids:
            issues[r["line"]] = "Unknown instrument"
        elif r["kind"] in ("bar", "split", "dividend"):
            m = active(rows, r["id"], r["day"])
            session = sessions.get(r["day"])
            if not session:
                issues[r["line"]] = "Outside trading calendar"
            elif not m or (r["symbol"] and r["symbol"] != m["symbol"]):
                issues[r["line"]] = "Inactive instrument or incorrect symbol"
            elif r["kind"] == "bar" and r["event_at"] != session["event_at"]:
                issues[r["line"]] = "Close time differs from session"
    return [r for r in rows if r["line"] not in issues], issues


def store(c, raw, provider):
    rows, issues = parse(raw, datetime.now(timezone.utc))
    checksum = hashlib.sha256(raw).hexdigest()
    query(c, "INSERT INTO snapshots VALUES(:s,:raw) ON CONFLICT DO NOTHING", s=checksum, raw=raw)
    uid = uuid4()
    meta = json.dumps(provider)
    created = query(c, """INSERT INTO market_imports(id,source,provider) VALUES(:id,:s,:p)
        ON CONFLICT DO NOTHING RETURNING id""", id=uid,s=checksum,p=meta).scalar()
    if not created:
        return query(c, """SELECT id FROM market_imports WHERE source=:s AND provider=CAST(:p AS jsonb)""",
                     s=checksum,p=meta).scalar_one()
    for row in rows:
        query(c, """INSERT INTO market_events VALUES(:uid,:line,:kind,:instrument,:event,:available,:data)""",
              uid=uid,line=row["line"],kind=row["kind"],instrument=row["id"],
              event=row.pop("event_at"),available=row.pop("available_at"),data=json.dumps(row))
    for line, reason in issues.items():
        query(c, "INSERT INTO market_issues VALUES(:uid,:line,:reason)",uid=uid,line=line,reason=reason)
    return uid


def coverage(c, uid, cutoff, historical):
    entry = query(c, "SELECT * FROM market_imports WHERE id=:uid",uid=uid).mappings().first()
    if not entry:
        return None
    if not historical and entry["ingested_at"] > cutoff:
        raise ValueError("Dataset had not been ingested at this cutoff")
    records = query(c, """SELECT payload,event_at,available_at FROM market_events
        WHERE dataset=:uid AND available_at<=:cut AND event_at<=:cut
        ORDER BY available_at,line""",uid=uid,cut=cutoff)
    rows = [dict(r.payload,event_at=r.event_at,available_at=r.available_at) for r in records]
    members = [r for r in rows if r["kind"] in ("member","delist")]
    sessions = sorted(r["day"] for r in rows if r["kind"] == "session")
    bars = {(r["id"],r["day"]):r for r in rows if r["kind"] == "bar"}
    actions = [r for r in rows if r["kind"] in ("split","dividend")]
    filings = {(r["id"],r["event_at"]):r for r in rows if r["kind"] == "filing"}
    cells = []
    for instrument in sorted({m["id"] for m in members}):
        splits = [a for a in actions if a["kind"] == "split" and a["id"] == instrument]
        for session in sessions:
            member = active(members, instrument, session)
            if not member:
                continue
            bar = bars.get((instrument, session))
            adjusted = None
            if bar:
                adjusted = Decimal(bar["close"])
                for split in splits:
                    if session < split["day"]:
                        adjusted /= Decimal(split["value"])
            cells.append(dict(id=instrument, symbol=member["symbol"], day=session,
                              raw=bar["close"] if bar else None, volume=bar["volume"] if bar else None,
                              adjusted=format(adjusted,".4f") if bar else None,
                              status="Accepted" if bar else "Missing"))
    issues = query(c,"SELECT line,reason FROM market_issues WHERE dataset=:uid ORDER BY line",uid=uid)
    return dict(entry, cells=cells, actions=actions, filings=list(filings.values()), members=members,
                holidays=[r["day"] for r in rows if r["kind"] == "holiday"],
                issues=[dict(r) for r in issues.mappings()], cutoff=cutoff, historical=historical)
