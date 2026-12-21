"""Run the Windows demo with a loopback-only PostgreSQL cluster."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess as sp
import sys
import tempfile
import time
from urllib.request import urlopen

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
BIN = ROOT / ".local/node_modules/@embedded-postgres/windows-x64/native/bin"
PY = sys.executable


def wait_for(url, services):
    for _ in range(90):
        if any(p.poll() is not None for p in services):
            raise SystemExit("A service failed to start")
        try:
            with urlopen(url, timeout=2) as response:
                if response.status == 200 and json.load(response) == {"mode": "paper"}:
                    return
                raise SystemExit("Unexpected service at " + url)
        except ValueError:
            raise SystemExit("Unexpected health response at " + url)
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("Timed out waiting for " + url)


def main(smoke, web_port, build=Path("apps/web/.next")):
    api_port = 8011 if smoke else 8000
    if not 1024 <= web_port <= 65535 or web_port in (8000, 8011, 55432, 55433):
        raise SystemExit("Choose a web port between 1024 and 65535 excluding service ports.")
    for port in (web_port, api_port, 55433 if smoke else 55432):
        hint = " Try --port 3010." if port == web_port else " Check for another running instance."
        # Windows may allow a specific bind alongside a wildcard listener.
        with socket.socket() as client:
            client.settimeout(1)
            if client.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit(f"Cannot start AI Quant Labs. Port {port} is in use." + hint)
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Cannot start AI Quant Labs. Port {port} is unavailable." + hint)
    dashboard = f"http://127.0.0.1:{web_port}"
    if not (BIN / "initdb.exe").exists():
        raise SystemExit("Stage PostgreSQL first. See README.md")
    if not (build/"BUILD_ID").is_file() and not smoke:
        print("Preparing the dashboard from local packages...", flush=True)
        sp.run(["npm.cmd","run","build","--prefix","apps/web"],check=True,
               env=dict({k:v for k,v in os.environ.items() if not k.upper().startswith("AIQ_")},
                        NEXT_TELEMETRY_DISABLED="1",npm_config_offline="true"))
    if not (build/"standalone/server.js").is_file():
        raise SystemExit("Build the web app first. See README.md")
    if not smoke and not Path(".env").exists():
        sp.run([PY, "setup.py"], check=True)
    with tempfile.TemporaryDirectory(dir=".local") as temp:
        pg = Path(temp if smoke else ".local") / "demo-db"
        config = dotenv_values(".env") if not smoke else {}
        db_key = secrets.token_hex(24) if smoke else config["POSTGRES_PASSWORD"]
        password = secrets.token_hex(18)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), b"demo", 600000)
        port = 55433 if smoke else 55432
        os.environ.update(
            DATABASE_URL=f"postgresql+psycopg://quant:{db_key}@127.0.0.1:{port}/quant",
            OPERATOR_HASH="64656d6f:"+digest.hex() if smoke else config["OPERATOR_HASH"],
            NEXT_TELEMETRY_DISABLED="1", MODE="paper", MODEL="fake")
        if not (pg / "PG_VERSION").exists():
            secret = Path(temp)/"pw"
            secret.write_text(db_key)
            sp.run([BIN/"initdb.exe", "-D", pg, "-U", "quant", "-E", "UTF8",
                    "--locale=C", "--auth=scram-sha-256", "--pwfile", secret], check=True)
            secret.unlink()
        if smoke:
            os.environ["RESEARCH_ENABLED"] = "false"
            os.environ.update(AIQUANT_BACKUP_DIR=str(Path(temp).resolve()/"recovery"),
                              AIQUANT_RECOVERY_KEY_FILE=str(Path(temp).resolve()/"recovery.key"),
                              AIQUANT_REVIEW_DIR=str(Path(temp).resolve()/"synthetic-review"))
        else:
            for name in ("AIQUANT_BACKUP_DIR","AIQUANT_RECOVERY_KEY_FILE"):
                if config.get(name):
                    os.environ[name]=config[name]
        ctl = [BIN/"pg_ctl.exe", "-D", pg]
        services = []
        sp.run(ctl+["-l", pg/"server.log", "-o", f"-p {port} -h 127.0.0.1", "start"],check=True)
        try:
            with psycopg.connect(host="127.0.0.1", port=port, user="quant", password=db_key,
                                 dbname="postgres", autocommit=True) as conn:
                if not conn.execute("SELECT 1 FROM pg_database WHERE datname='quant'").fetchone():
                    conn.execute("CREATE DATABASE quant")
            sp.run([PY,"-m","alembic","upgrade","head"],check=True)
            if smoke:
                sys.path.insert(0,str(ROOT))
                from packages.core.real.store import bootstrap_fixture
                bootstrap_fixture(os.environ["DATABASE_URL"])
                sp.run([PY,"-m","pytest","tests","-q","--tb=short"],check=True)
            api_origin = f"http://127.0.0.1:{api_port}"
            services.append(sp.Popen([PY,"-m","uvicorn","apps.api.main:app","--no-access-log","--port",str(api_port)]))
            wait_for(api_origin+"/health",services)
            for worker in ["worker","scheduler"]:
                services.append(sp.Popen([PY,"-m","workers.main",worker]))
            web_env = {k:v for k,v in os.environ.items() if not k.upper().startswith("AIQ_") and k not in ("DATABASE_URL","OPERATOR_HASH","POSTGRES_PASSWORD","RESEARCH_API_KEY","OPENAI_API_KEY")}
            web_env["QUANT_API_ORIGIN"] = api_origin
            # Isolate the running package from subsequent Next.js build cleanups.
            runtime = Path(temp)/"web"
            shutil.copytree(build/"standalone",runtime)
            shutil.copytree(build/"static",runtime/".next/static",dirs_exist_ok=True)
            services.append(sp.Popen(["node","server.js"],cwd=runtime,
                                     env=dict(web_env, HOSTNAME="127.0.0.1", PORT=str(web_port))))
            wait_for(dashboard + "/api/health",services)
            if smoke:
                sp.run(["node","node_modules/@playwright/test/cli.js","test"], cwd="apps/web",
                       env=dict(web_env, DEMO_PASSWORD=password, DEMO_URL=dashboard),check=True)
            else:
                print(f"Open {dashboard} - Ctrl+C to stop",flush=True)
                while all(p.poll() is None for p in services):
                    time.sleep(1)
                raise SystemExit("A service stopped unexpectedly")
        except KeyboardInterrupt:
            pass
        finally:
            for p in services:
                if p.poll() is None:
                    p.terminate()
            for p in services:
                p.wait()
            sp.run(ctl+["stop","-m","fast"],check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="use disposable data and run tests")
    parser.add_argument("--port", type=int, help="Dashboard port (3001, or 3011 for tests)")
    args = parser.parse_args()
    main(args.smoke, args.port if args.port is not None else (3011 if args.smoke else 3001))
