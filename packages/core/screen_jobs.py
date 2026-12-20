"""Each local stage commits its evidence and next wakeup in one transaction."""
from datetime import datetime, time, timedelta
import hashlib
import json
import logging
from uuid import uuid4
import zlib

from packages.core.db import engine,query
from packages.core.market import IST
from packages.core.screen import Profile,validate_snapshot,rank_rows,shortlist
from fixtures.universe import START,universe

STAGES = ("Snapshot","Validation","Ranking","Shortlist","Committee","Published")


def encode(data):
    return json.dumps(data,sort_keys=True,allow_nan=False,separators=(",",":"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def latest(now, at=time(15,30)):
    local = now.astimezone(IST)
    day = local.date() - timedelta(days=int(local.time()<at))
    while day.weekday()>=5:
        day -= timedelta(days=1)
    return day


def profile_by_id(c, uid):
    record = query(c,"SELECT settings FROM screen_profiles WHERE id=:p",p=uid).scalar()
    if not record:
        raise ValueError("Unknown profile")
    return Profile.model_validate(record)


def enqueue_screen(c,key,day,mode,profile_id,symbol=None,due=None):
    config = profile_by_id(c,profile_id).model_dump()
    uid = query(c,"""INSERT INTO screen_runs(id,request_key,session_day,mode,symbol,profile,config,due)
        VALUES(:id,:key,:day,:mode,:s,:p,:cfg,COALESCE(:due,now()))
        ON CONFLICT(request_key) DO NOTHING RETURNING id""",
        id=uuid4(),key=key,day=day,mode=mode,s=symbol,p=profile_id,cfg=encode(config),due=due).scalar()
    if uid:
        return uid
    old = query(c,"SELECT * FROM screen_runs WHERE request_key=:key",key=key).one()
    if mode!="scheduled" and (old.session_day,old.mode,old.profile,old.symbol)!=(day,mode,profile_id,symbol):
        raise ValueError("Request key already used for other inputs")
    return old.id


def schedule_due(now=None):
    now = now or datetime.now(IST)
    with engine.begin() as c:
        schedule = query(c,"SELECT * FROM screen_schedule FOR UPDATE").one()
        if not schedule.enabled:
            return
        end = latest(now,schedule.at_time)
        last = schedule.last_session
        if last and last>=end:
            return
        # First launch starts with one due session. Later ticks bound backlog work.
        day = last+timedelta(days=1) if last else end
        for _ in range(14):
            if day>end:
                break
            if day.weekday()<5 and day>=START:
                enqueue_screen(c,f"daily-{day}",day,"scheduled",schedule.profile,
                               due=datetime.combine(day,schedule.at_time,IST))
            last = day
            day += timedelta(days=1)
        query(c,"UPDATE screen_schedule SET last_session=:day",day=last)


def committee(c,job,rows):
    from packages.core.committee import VERSION,ROLES,review,HOLD

    decisions = {}
    for row in rows:
        if not (job.symbol==row["symbol"] if job.symbol else row["shortlisted"]):
            continue
        key = digest(encode(dict(source=job.source,day=str(job.session_day),row=row,
                                 model=VERSION,roles=ROLES,prompt="v1",schema=1,config=job.config)).encode())
        answer = query(c,"SELECT response FROM screen_cache WHERE key=:key",key=key).scalar()
        cached = answer is not None
        if not cached:
            answer = review(row,str(job.session_day),Profile.model_validate(job.config).role_budget)
            if answer["decision"]!=HOLD:
                query(c,"INSERT INTO screen_cache VALUES(:key,:answer) ON CONFLICT DO NOTHING",
                      key=key,answer=encode(answer))
        decisions[row["symbol"]] = dict(answer,cached=cached,hash=key)
    return decisions


def advance(c,job):
    day = str(job.session_day)
    profile = Profile.model_validate(job.config)
    result = job.result or {}
    source = job.source
    if job.stage==0:
        data = universe(job.session_day)
        if data["sessions"][-1]!=day:
            raise ValueError("No closing session")
        raw = zlib.compress(encode(data).encode())
        source = digest(raw)
        query(c,"INSERT INTO snapshots VALUES(:h,:raw) ON CONFLICT DO NOTHING",h=source,raw=raw)
        result.update(dataset=data["version"],bars=sum(len(x["bars"]) for x in data["companies"]),
                      sessions=len(data["sessions"]),decisions={})
    elif job.stage==1:
        raw = bytes(query(c,"SELECT raw_data FROM snapshots WHERE hash=:h",h=source).scalar_one())
        if digest(raw)!=source:
            raise ValueError("Snapshot mismatch")
        result["rows"] = validate_snapshot(json.loads(zlib.decompress(raw)),day,profile)
    elif job.stage==2:
        result["rows"] = rank_rows(result["rows"],profile)
    elif job.stage==3:
        shortlist(result["rows"],profile)
    elif job.stage==4:
        result["decisions"] = committee(c,job,result["rows"])
    query(c,"""UPDATE screen_runs SET result=:result,source=:source,stage=stage+1,
        status=CASE WHEN stage=4 THEN 'complete' ELSE 'queued' END,
        completed=CASE WHEN stage=4 THEN clock_timestamp() END,
        due=due+CASE WHEN mode='scheduled' THEN interval '5 min' ELSE interval '0' END,
        error=NULL WHERE id=:id""",id=job.id,source=source,result=encode(result))


def process_screen():
    with engine.begin() as c:
        job = query(c,"""SELECT * FROM screen_runs WHERE status='queued' AND due<=now()
            ORDER BY due,created LIMIT 1 FOR UPDATE SKIP LOCKED""").first()
        if not job:
            return False
        try:
            with c.begin_nested():
                advance(c,job)
        except Exception as exc:
            reason = STAGES[job.stage]+" failed ("+type(exc).__name__+")"
            logging.warning("Screen %s %s",job.id,reason)
            query(c,"""UPDATE screen_runs SET attempts=attempts+1,error=:reason,
                status=CASE WHEN attempts>=2 THEN 'failed' ELSE 'queued' END,
                due=now()+interval '3 seconds' WHERE id=:id""",id=job.id,reason=reason)
        return True
