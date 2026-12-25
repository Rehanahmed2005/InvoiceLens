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
def database(lite, *, private=False):
    local = ROOT / ".local"
    if lite:
        yield "sqlite:///" + str(local / "demo.db")
        return
    if not private and os.getenv("DATABASE_URL"):
        yield os.environ["DATABASE_URL"]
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


@contextmanager
def workspace(args):
    if not args.desk:
        with database(args.lite) as url:
            yield create_app(url)
        return
    from .odoo import Odoo, CONFIG
    if not CONFIG.exists():
        raise SystemExit("Run ./erp --fresh first to initialise the independent Odoo sandbox.")
    import psycopg
    erp = Odoo()
    name = erp.config["db"]
    # Pin this desk to its own local application DB, separate from both Odoo and the old demo.
    with database(False, private=True) as url, psycopg.connect(url, autocommit=True) as conn:
        if not conn.execute("SELECT pg_try_advisory_lock(5018040)").fetchone()[0]:
            raise SystemExit("A batch worker is already running. Use the existing window.")
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone():
            conn.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))
        yield create_app(url.replace("/postgres?", f"/{name}?"), desk=True, erp=erp)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lite", action="store_true", help="Use the local SQLite demo database")
    parser.add_argument("--desk", action="store_true", help="Batch investigations with the isolated Odoo sandbox")
    parser.add_argument("--check", action="store_true", help="Smoke-test the assembled app and exit")
    parser.add_argument("--port", type=int, default=8040)
    args = parser.parse_args()
    if args.desk and args.lite:
        parser.error("--desk uses its own local PostgreSQL database")
    with workspace(args) as app:
        if args.check:
            from fastapi.testclient import TestClient
            with TestClient(app) as client:
                home = client.get("/")
                assert home.is_success and "InvoiceLens" in home.text
                state = client.get("/api/workspace").json()
                if args.desk:
                    assert state["desk"] and client.get("/api/desk").is_success
                    print("Batch desk ready on PostgreSQL.")
                    return
                assert len(state["invoices"]) >= 10
                assert len(state["orders"]) >= 12
                assert len(state["bills"]) >= 6
                print(f"InvoiceLens is ready. Found {len(state['invoices'])} invoices "
                      f"and {len(state['bills'])} bills using {state['database']}.")
        else:
            uvicorn.run(app, host="127.0.0.1", port=args.port, proxy_headers=False)


if __name__ == "__main__":
    main()
