from __future__ import annotations

from pathlib import Path

from fastapi import Body, FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from . import claims, engine
from .config import RULES, WEB
from .db import connect, init, uj
from .seed import seed as seed_demo

app = FastAPI(title="Dimweight", version="0.1.0", docs_url="/api/docs")


def db():
    conn = connect()
    init(conn)
    return conn


@app.get("/api/overview")
def overview():
    conn = db()
    data = engine.summary(conn)
    return {**data, "rules": RULES}


@app.get("/api/findings")
def findings(rule: str | None = None, confidence: str | None = None):
    conn = db()
    data = engine.summary(conn)
    rows = data["findings"]
    if rule and rule != "all":
        rows = [r for r in rows if r["rule"] == rule]
    if confidence:
        rows = [r for r in rows if r["confidence"] == confidence]
    for r in rows:
        claim = conn.execute("SELECT id, status FROM claims WHERE finding_id=?", (r["id"],)).fetchone()
        r["claim_id"] = claim["id"] if claim else None
        r["claim_status"] = claim["status"] if claim else None
    return {"findings": rows, "rules": RULES}


@app.get("/api/claims")
def claims_list(status: str | None = None):
    conn = db()
    sql = """SELECT c.*, f.rule, f.confidence FROM claims c JOIN findings f ON f.id=c.finding_id"""
    params: list = []
    if status and status != "all":
        sql += " WHERE c.status = ?"
        params.append(status)
    sql += " ORDER BY c.created_at DESC"
    rows = [dict(r) for r in conn.execute(sql, params)]
    for r in rows:
        r.pop("body", None)
    return {"claims": rows}


@app.get("/api/claims/{claim_id}")
def claim_detail(claim_id: int):
    conn = db()
    row = conn.execute(
        """SELECT c.*, f.rule, f.confidence, f.detail, s.invoice_number, s.service_billed, s.ship_date
           FROM claims c JOIN findings f ON f.id=c.finding_id JOIN shipments s ON s.id=f.shipment_id
           WHERE c.id=?""", (claim_id,)).fetchone()
    if not row:
        raise HTTPException(404, "claim not found")
    return dict(row)


@app.post("/api/findings/{finding_id}/claim")
def make_claim(finding_id: int):
    conn = db()
    try:
        return claims.create(conn, finding_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/claims/{claim_id}/mark")
def mark_claim(claim_id: int, payload: dict = Body(...)):
    conn = db()
    try:
        return claims.mark(conn, claim_id, payload.get("action", "filed"), payload.get("recovered", 0))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/shipments")
def shipments(limit: int = 200):
    conn = db()
    rows = []
    for r in conn.execute("SELECT * FROM shipments ORDER BY ship_date DESC LIMIT ?", (limit,)):
        d = dict(r)
        d["charges"] = uj(d["charges"], [])
        rows.append(d)
    return {"shipments": rows}


@app.post("/api/run")
def run():
    conn = db()
    return engine.run_all(conn)


@app.post("/api/import")
async def upload(file: UploadFile):
    conn = db()
    text = (await file.read()).decode("utf-8", "ignore")
    try:
        result = engine.import_csv(conn, text)
    except (ValueError, KeyError) as exc:
        raise HTTPException(400, str(exc))
    engine.run_all(conn)
    return result


@app.post("/api/seed")
def seed():
    conn = db()
    result = seed_demo(conn)
    engine.run_all(conn)
    return result


@app.get("/api/events")
def events(limit: int = 100):
    conn = db()
    return {"events": [dict(r) for r in conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,))]}


@app.get("/")
def index():
    return FileResponse(Path(WEB) / "index.html")


app.mount("/static", StaticFiles(directory=str(WEB)), name="static")
