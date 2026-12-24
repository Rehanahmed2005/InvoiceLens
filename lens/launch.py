"""Local launcher. The private cluster listens on a Unix socket inside its data directory."""
import argparse
import os
import shutil
import subprocess
from contextlib import contextmanager
from urllib.parse import urlencode

import uvicorn

from .app import create_app
from .store import ROOT


@contextmanager
def database(lite):
    local = ROOT / ".local"
    if lite:
        yield "sqlite:///" + str(local / "demo.db")
        return
    if url := os.getenv("DATABASE_URL"):
        yield url
        return
    if not all(shutil.which(binary) for binary in ("initdb", "pg_ctl")):
        raise SystemExit("Put PostgreSQL's bin directory on PATH, set DATABASE_URL, or run ./start --lite.")
    cluster = local / "postgres"
    if not (cluster / "PG_VERSION").exists():
        subprocess.run(["initdb", "-D", cluster, "-E", "UTF8", "--no-locale", "--auth-local=trust",
                        "--auth-host=reject", "-U", "invoicelens"], check=True)
    ctl = ["pg_ctl", "-D", cluster]
    started = subprocess.run(ctl + ["status"], capture_output=True).returncode != 0
    if started:
        subprocess.run(ctl + ["-l", local / "postgres.log", "-o",
                               "-c listen_addresses='' -c unix_socket_directories=. -p 55432",
                               "-w", "start"], check=True)
    try:
        yield "postgresql://invoicelens@/postgres?" + urlencode({"host": str(cluster), "port": "55432"})
    finally:
        if started:
            subprocess.run(ctl + ["-m", "fast", "-w", "stop"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lite", action="store_true", help="Use the local SQLite demo database")
    parser.add_argument("--check", action="store_true", help="Smoke-test the assembled app and exit")
    parser.add_argument("--port", type=int, default=8040)
    args = parser.parse_args()
    with database(args.lite) as url:
        app = create_app(url)
        if args.check:
            from fastapi.testclient import TestClient
            with TestClient(app) as client:
                home = client.get("/")
                assert home.is_success and "InvoiceLens" in home.text
                state = client.get("/api/workspace").json()
                assert len(state["invoices"]) >= 10
                assert len(state["orders"]) >= 12
                assert len(state["bills"]) >= 6
                print(f"InvoiceLens is ready. Found {len(state['invoices'])} invoices "
                      f"and {len(state['bills'])} bills using {state['database']}.")
        else:
            uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
