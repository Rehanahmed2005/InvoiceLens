import json
import os
from contextlib import asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from evaluation.fixtures import SCENARIOS, SUPPLIERS, case
from .agent import Agent
from .checks import Order
from .extract import MAX_BYTES, DocumentError, preview
from .store import ROOT, Store

load_dotenv(ROOT / ".env")
FILES = sorted((ROOT / "samples").glob("INV-*"), reverse=True)


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    note: str = Field(min_length=3, max_length=500)


def create_app(database=None, seed=True, purchase_orders=None):
    store = Store(database or os.environ.get("DATABASE_URL", "postgresql:///invoicelens"))
    agent = Agent(store)

    @asynccontextmanager
    async def lifespan(app):
        orders = purchase_orders if purchase_orders is not None else [
            Order(**case(i)[0]) for i in range(len(SUPPLIERS))]
        store.setup(orders)
        if seed:
            for path in reversed(FILES[:len(SCENARIOS)]):
                await agent.ingest(path.read_bytes(), path.name)
        yield

    app = FastAPI(title="InvoiceLens", lifespan=lifespan)
    app.state.agent = agent
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        if request.method != "GET":
            origin = request.headers.get("origin")
            if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
                return JSONResponse({"detail": "Use the local application."}, 403)
            size = request.headers.get("content-length", "0")
            if not size.isdigit() or int(size) > MAX_BYTES + 65536:
                return JSONResponse({"detail": "Choose a file up to 8 MB."}, 413)
        result = await call_next(request)
        result.headers["X-Content-Type-Options"] = "nosniff"
        result.headers["X-Frame-Options"] = "DENY"
        if request.url.path.startswith("/api/"):
            result.headers["Cache-Control"] = "no-store"
        return result

    @app.exception_handler(DocumentError)
    async def unreadable(request, err):
        return JSONResponse({"detail": str(err)}, 422)

    @app.get("/api/workspace")
    def workspace():
        report = ROOT / "evaluation/results.json"
        return store.workspace() | dict(
            gemini=bool(os.getenv("GEMINI_API_KEY")), database="SQLite" if store.sqlite else "PostgreSQL",
            samples=[path.name for path in FILES[len(SCENARIOS):]],
            results=json.loads(report.read_text())["summary"] if report.exists() else None)

    @app.get("/api/report")
    def report():
        return FileResponse(ROOT / "evaluation/results.json", filename="invoicelens-results.json")

    @app.post("/api/invoices")
    async def upload(file: UploadFile = File(), mode: Literal["local", "gemini"] = Form("local")):
        return await agent.ingest(await file.read(MAX_BYTES + 1), file.filename or "invoice", mode)

    @app.post("/api/samples/{name}")
    async def sample(name: str):
        if name not in {p.name for p in FILES}:
            raise HTTPException(404, "No such sample")
        path = ROOT / "samples" / name
        return await agent.ingest(path.read_bytes(), path.name)

    @app.get("/api/invoices/{invoice_id}/preview")
    def show_page(invoice_id: str, page: int = 1):
        record = store.source(invoice_id)
        if not record:
            raise HTTPException(404, "No such invoice")
        content, count = preview(bytes(record["source"]), record["mime"], page)
        return Response(content, media_type="image/jpeg", headers={"X-Page-Count": str(count)})

    @app.post("/api/invoices/{invoice_id}/decision")
    async def decide(invoice_id: str, decision: Decision):
        if len(decision.note.strip()) < 3:
            raise HTTPException(422, "Enter a reason for this decision.")
        return await agent.review(invoice_id, decision.action == "approve", decision.note.strip())

    @app.post("/api/invoices/{invoice_id}/send")
    async def submit(invoice_id: str):
        return await agent.submit(invoice_id)

    if (ROOT / "dist").exists():
        app.mount("/", StaticFiles(directory=ROOT / "dist", html=True))
    return app


app = create_app()
