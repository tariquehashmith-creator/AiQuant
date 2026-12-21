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
    with engine.begin() as c:
        if not query(c,"SELECT pg_try_advisory_xact_lock(70101)").scalar():
            return
        scheduled_work()


def scheduled_work():
    from packages.core.ops.pipeline import schedule_due as schedule_paper
    schedule_paper()
    day = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    enqueue(f"daily-demo-{day}")
    schedule_due()
    pulse("scheduler")


def main(task):
    if task == "scheduler":
        scheduler = BlockingScheduler(timezone="Asia/Kolkata")
        scheduler.add_job(schedule, "interval", seconds=15, max_instances=1,
                          next_run_time=datetime.now(ZoneInfo("Asia/Kolkata")))
        scheduler.start()
    elif task == "worker":
        from packages.core.lab.jobs import lab_loop
        from packages.core.ops.pipeline import process,run_loop
        from packages.core.ops.recovery import backup_one
        from packages.core.trials.orchestrator import process as trial_step
        from packages.core.real.automation import tick
        Thread(target=run_loop,args=(tick,60),name="real",daemon=True).start()
        Thread(target=run_loop,args=(trial_step,),name="trials",daemon=True).start()
        Thread(target=run_loop,args=(process,),name="paper",daemon=True).start()
        Thread(target=run_loop,args=(backup_one,5),name="recovery",daemon=True).start()
        for slot in range(2):
            Thread(target=lab_loop,name=f"lab-{slot}",daemon=True).start()
        def work():
            pulse("worker")
            demo = process_one()
            return process_screen() or demo
        run_loop(work,1)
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
