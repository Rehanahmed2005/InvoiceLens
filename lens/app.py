import json
import os
from contextlib import AsyncExitStack, asynccontextmanager
from typing import Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .agent import Agent
from .investigate import configured, investigate
from .orders import read_orders
from .extract import MAX_BYTES, DocumentError, preview
from .store import ROOT, Store

load_dotenv(ROOT / ".env")
SAMPLES = ROOT / "samples"
FILES = [SAMPLES / f"INV-{n}.pdf" for n in range(1048, 1038, -1)]
EXAMPLES = ["INV-1038.pdf", "INV-1037.png"]
CASES = {"INV-1051.pdf": "Missing order number", "INV-1050.pdf": "Different product name",
         "INV-1049.pdf": "Possible second bill"}


class Decision(BaseModel):
    action: Literal["approve", "reject"]
    note: str = Field(min_length=3, max_length=500)
    confirmation: str | None = Field(default=None, max_length=32)


def create_app(database=None, seed=True, purchase_orders=None, *, desk=False, erp=None):
    store = Store(database or os.environ.get("DATABASE_URL", "postgresql:///invoicelens"))
    if desk:
        from .desk import Desk, routes
        desk = Desk(store, erp)
        seed, purchase_orders = False, []
    agent = Agent(store)
    active = set()

    @asynccontextmanager
    async def lifespan(app):
        if purchase_orders is None:
            extra = ROOT / ".local/orders.json"
            files = [SAMPLES / "orders.json"] + ([extra] if extra.exists() else [])
            store.setup(read_orders(*files))
        else:
            store.setup(purchase_orders)
        if seed:
            for path in reversed(FILES):
                await agent.ingest(path.read_bytes(), path.name)
        async with AsyncExitStack() as stack:
            if desk:
                await stack.enter_async_context(desk.lifespan())
            yield

    app = FastAPI(title="InvoiceLens", lifespan=lifespan)
    app.state.agent = agent
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        path = request.url.path
        if desk and path.startswith("/api/") and path not in ("/api/desk", "/api/workspace") and not path.startswith("/api/desk/"):
            return JSONResponse({"detail": "The sample ledger runs separately."}, 404)
        if request.method != "GET":
            origin = request.headers.get("origin")
            if origin and origin != f"{request.url.scheme}://{request.url.netloc}":
                return JSONResponse({"detail": "Use the local application."}, 403)
            if desk and request.headers.get("x-invoicelens-action") != "desk":
                return JSONResponse({"detail": "Use the batch desk."}, 403)
            size = request.headers.get("content-length", "0")
            if desk and (not size.isdigit() or int(size) > 4 * MAX_BYTES or "transfer-encoding" in request.headers):
                return JSONResponse({"detail": "Choose a batch under 32 MB."}, 413)
            if not desk and (not size.isdigit() or int(size) > MAX_BYTES + 65536):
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
            desk=bool(desk),
            gemini=configured(), database="SQLite" if store.sqlite else "PostgreSQL",
            samples=EXAMPLES, cases=CASES,
            results=json.loads(report.read_text())["summary"] if report.exists() else None)

    @app.get("/api/report")
    def report():
        return FileResponse(ROOT / "evaluation/results.json", filename="invoicelens-results.json")

    @app.get("/api/agent-report")
    def agent_report():
        return FileResponse(ROOT / "evaluation/agent-results.json", filename="agent-results.json")

    @app.post("/api/invoices")
    async def upload(file: UploadFile = File(), mode: Literal["local", "gemini"] = Form("local"),
                     investigate_first: bool = Form(False)):
        if mode == "gemini" and not configured():
            raise HTTPException(409, "Check the server key and free-tier confirmation first.")
        return await agent.ingest(await file.read(MAX_BYTES + 1), file.filename or "invoice", mode,
                                  investigate=investigate_first)

    @app.post("/api/samples/{name}")
    async def sample(name: str):
        if name not in EXAMPLES and name not in CASES:
            raise HTTPException(404, "No such sample")
        path = SAMPLES / name
        return await agent.ingest(path.read_bytes(), path.name, investigate=name in CASES)

    @app.get("/api/invoices/{invoice_id}/preview")
    def show_page(invoice_id: str, page: int = 1):
        record = store.source(invoice_id)
        if not record:
            raise HTTPException(404, "No such invoice")
        content, count = preview(bytes(record["source"]), record["mime"], page)
        return Response(content, media_type="image/jpeg", headers={"X-Page-Count": str(count)})

    @app.post("/api/invoices/{invoice_id}/decision")
    async def decide(invoice_id: str, decision: Decision):
        if invoice_id in active:
            raise HTTPException(409, "Wait for the investigation to finish.")
        if len(decision.note.strip()) < 3:
            raise HTTPException(422, "Enter a reason for this decision.")
        return await agent.review(invoice_id, decision.action == "approve", decision.note.strip(),
                                  decision.confirmation)

    @app.post("/api/invoices/{invoice_id}/investigate")
    async def investigate_invoice(invoice_id: str, request: Request):
        if request.headers.get("x-invoicelens-action") != "investigate" or not configured():
            raise HTTPException(409, "Enable the free-tier configuration and explicitly start an investigation.")
        item = store.invoice(invoice_id)
        if not item:
            raise HTTPException(404, "Invoice not found.")
        if item["status"] != "review" or invoice_id in active:
            raise HTTPException(409, "Only an idle invoice awaiting review can be investigated.")
        active.add(invoice_id)

        async def stream():
            try:
                async for event in investigate(agent, item):
                    yield json.dumps(event) + "\n"
            finally:
                active.discard(invoice_id)

        return StreamingResponse(stream(), media_type="application/x-ndjson",
                                 headers={"X-Accel-Buffering": "no"})

    @app.post("/api/invoices/{invoice_id}/send")
    async def submit(invoice_id: str):
        return await agent.submit(invoice_id)

    if desk:
        routes(app, desk)
    if (ROOT / "dist").exists():
        app.mount("/", StaticFiles(directory=ROOT / "dist", html=True))
    return app


app = create_app()
