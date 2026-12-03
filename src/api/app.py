"""HTTP API. Thin by design: validate, call the service layer, record the run, return JSON."""
import json
import logging
import os
import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from src.api.schemas import BatchRequest, PriceRequest, YieldRequest
from src.core.solver import ConvergenceError
from src.services import pricing_service as svc
from src.storage.db import Database

log = logging.getLogger("yubi.api")
ROOT = Path(__file__).resolve().parents[2]            # project root (the folder that contains src/)
WEB_DIR = ROOT / "src" / "web"
SAMPLE_FILE = ROOT / "data" / "sample_bonds.json"


def create_app(db_path: str = "") -> FastAPI:
    db_path = db_path or os.environ.get("YUBI_DB_PATH", "data/runs.db")
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    app = FastAPI(title="Bond Pricing Engine", version="1.0.0")
    db = Database(db_path)

    @app.middleware("http")
    async def access_log(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        log.info("%s %s -> %s in %.1f ms", request.method, request.url.path, response.status_code,
                 (time.perf_counter() - start) * 1000)
        return response

    @app.exception_handler(ValueError)
    async def value_error_handler(_, exc: ValueError):
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ConvergenceError)
    async def convergence_handler(_, exc: ConvergenceError):
        return JSONResponse(status_code=422, content={"detail": f"solver failed: {exc}"})

    def timed_run(endpoint, engine, count, request_body, fn):
        start = time.perf_counter()
        result = fn()
        db.record_run(endpoint, engine, count, (time.perf_counter() - start) * 1000, request_body, result)
        return result

    @app.get("/api/health")
    def health():
        return {"status": "ok", "stored_runs": db.count_runs()}

    @app.post("/api/price")
    def price(req: PriceRequest):
        return timed_run("/api/price", "reference", 1, req.model_dump(mode="json"),
                         lambda: svc.price_one(req.bond.to_bond(), req.settlement, req.yield_rate))

    @app.post("/api/yield")
    def solve_yield(req: YieldRequest):
        return timed_run("/api/yield", "reference", 1, req.model_dump(mode="json"),
                         lambda: svc.solve_one(req.bond.to_bond(), req.settlement, req.clean_price))

    @app.post("/api/risk")
    def risk(req: PriceRequest):
        return timed_run("/api/risk", "reference", 1, req.model_dump(mode="json"),
                         lambda: svc.risk_one(req.bond.to_bond(), req.settlement, req.yield_rate))

    @app.post("/api/batch/price")
    def batch_price(req: BatchRequest):
        items = [(i.bond.to_bond(), i.settlement, i.yield_rate) for i in req.items]
        summary = {"engine": req.engine, "count": len(items)}
        results = timed_run("/api/batch/price", req.engine, len(items), summary,
                            lambda: {"results": svc.price_many(items, req.engine)})
        return {**summary, **results}

    @app.get("/api/runs")
    def runs(limit: int = Query(20, ge=1, le=200)):
        return {"runs": db.list_runs(limit)}

    @app.get("/api/sample")
    def sample():
        """The same sample bonds the command-line evaluation uses, so the UI can load them."""
        if not SAMPLE_FILE.exists():
            raise HTTPException(status_code=404, detail="sample file not found")
        return json.loads(SAMPLE_FILE.read_text(encoding="utf-8"))

    # Must be registered LAST: a mount at "/" matches everything that no route above matched.
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
    return app