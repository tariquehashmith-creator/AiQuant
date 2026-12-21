import sys
from threading import Thread
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from apscheduler.schedulers.blocking import BlockingScheduler
from packages.core.db import engine, query
from packages.core.demo import enqueue, process_one
from packages.core.screen_jobs import schedule_due, process_screen


def pulse(service):
    with engine.begin() as c:
        query(c, """INSERT INTO heartbeat(service) VALUES(:s)
            ON CONFLICT(service) DO UPDATE SET at=now()""", s=service)


def schedule():
    day = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    enqueue(f"daily-demo-{day}")
    schedule_due()
    pulse("scheduler")


def main(task):
    if task == "scheduler":
        with engine.connect() as lock:
            if not query(lock, "SELECT pg_try_advisory_lock(70101)").scalar():
                raise SystemExit("Scheduler already active")
            lock.commit()
            schedule()
            scheduler = BlockingScheduler(timezone="Asia/Kolkata")
            scheduler.add_job(schedule, "interval", seconds=15, max_instances=1)
            scheduler.start()
    elif task == "worker":
        from packages.core.lab.jobs import lab_loop
        for slot in range(2):
            Thread(target=lab_loop,name=f"lab-{slot}",daemon=True).start()
        while True:
            pulse("worker")
            demo = process_one()
            if not process_screen() and not demo:
                time.sleep(1)
    elif task == "seed":
        schedule()
    elif task == "check":
        with engine.connect() as c:
            if not query(c, """SELECT 1 FROM heartbeat WHERE service=:s
                AND at>now()-interval '45 seconds'""", s=sys.argv[2]).scalar():
                raise SystemExit(1)
    else:
        raise SystemExit("Expected scheduler, worker, seed or check")


if __name__ == "__main__":
    main(sys.argv[1])
