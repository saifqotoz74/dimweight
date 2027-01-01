"""Recompute each invoice line and price what it overcharged.

Where a rate card is not available the audit works from the shipment's own
numbers (dims, weight, service, timestamps) and labels the recovery as an
estimate rather than pretending to a rate-card precision it does not have.
"""
from __future__ import annotations

from .config import CONTRACT_CODES, DIM_DIVISOR, WEIGHT_TOLERANCE_LB
from .db import j, now


def _dim_weight(ship: dict) -> float | None:
    if not all(ship.get(k) for k in ("length", "width", "height")):
        return None
    return round((ship["length"] * ship["width"] * ship["height"]) / DIM_DIVISOR, 2)


def audit_shipment(conn, shipment_id: int) -> list[dict]:
    row = conn.execute("SELECT * FROM shipments WHERE id=?", (shipment_id,)).fetchone()
    if not row:
        raise ValueError("shipment not found")
    s = dict(row)
    charges = s.get("charges") or []
    if isinstance(charges, str):
        import json
        charges = json.loads(charges)
    total = float(s["total_charge"] or 0)
    findings: list[dict] = []

    dim = _dim_weight(s)
    billable = max(dim or 0, float(s["actual_weight"] or 0))
    if dim and s["billed_weight"] and float(s["billed_weight"]) > billable + WEIGHT_TOLERANCE_LB:
        # Estimate the transport share attributable to the excess weight.
        transport = sum(float(c.get("amount", 0)) for c in charges if c.get("code") in {"TRANSPORT", "FUEL"}) or total
        excess = float(s["billed_weight"]) - billable
        share = excess / float(s["billed_weight"])
        findings.append({
            "rule": "dim_weight",
            "severity": "high",
            "amount": round(transport * share, 2),
            "confidence": "estimate",
            "detail": (
                f"Billed at {s['billed_weight']:.2f} lb but the carton measures {s['length']}x{s['width']}x{s['height']} in "
                f"({dim:.2f} lb dimensional at divisor {DIM_DIVISOR}) and the actual weight is {s['actual_weight']:.2f} lb. "
                f"Excess {excess:.2f} lb, about {share:.1%} of the transportation charge."
            ),
        })

    if not s["address_corrected"]:
        ac = [c for c in charges if c.get("code") in {"ADDRESS_CORRECTION"}]
        if ac:
            amount = sum(float(c.get("amount", 0)) for c in ac)
            findings.append({
                "rule": "address_correction",
                "severity": "high",
                "amount": round(amount, 2),
                "confidence": "firm",
                "detail": "Address correction charged, but the shipment record shows no corrected address or correction notice.",
            })

    if (s["address_type"] or "").lower().startswith("commercial"):
        res = [c for c in charges if c.get("code") in {"RESIDENTIAL", "RESIDENTIAL_SURCHARGE"}]
        if res:
            amount = sum(float(c.get("amount", 0)) for c in res)
            findings.append({
                "rule": "residential_surcharge",
                "severity": "medium",
                "amount": round(amount, 2),
                "confidence": "firm",
                "detail": "Residential surcharge billed on a shipment recorded as a commercial address.",
            })

    if s["promised_date"] and s["delivered_at"]:
        if str(s["delivered_at"])[:10] > str(s["promised_date"])[:10]:
            findings.append({
                "rule": "late_delivery",
                "severity": "high",
                "amount": round(total, 2),
                "confidence": "firm",
                "detail": (
                    f"Committed {s['promised_date']}, delivered {str(s['delivered_at'])[:10]}. "
                    f"Under the carrier's service guarantee the transportation charge is refundable; "
                    f"the shipment's total charge is shown as the claim value."
                ),
            })

    if s["service_purchased"] and s["service_billed"] and s["service_purchased"].lower() != s["service_billed"].lower():
        findings.append({
            "rule": "service_upgrade",
            "severity": "high",
            "amount": round(total, 2),
            "confidence": "estimate",
            "detail": f"Purchased {s['service_purchased']} but billed for {s['service_billed']}.",
        })

    unknown = [c for c in charges if c.get("code") and c["code"] not in CONTRACT_CODES]
    if unknown:
        amount = sum(float(c.get("amount", 0)) for c in unknown)
        findings.append({
            "rule": "unknown_accessorial",
            "severity": "medium",
            "amount": round(amount, 2),
            "confidence": "firm",
            "detail": "Charge codes not in the contract: " + ", ".join(f"{c['code']} ${float(c.get('amount', 0)):,.2f}" for c in unknown),
        })

    conn.execute("DELETE FROM findings WHERE shipment_id=?", (shipment_id,))
    for f in findings:
        conn.execute(
            """INSERT INTO findings (shipment_id, rule, severity, amount, confidence, detail, status, created_at)
               VALUES (?,?,?,?,?,?, 'open', ?)""",
            (shipment_id, f["rule"], f["severity"], f["amount"], f["confidence"], f["detail"], now()),
        )
    conn.commit()
    return findings


def audit_duplicates(conn) -> int:
    """The same tracking number billed on more than one invoice line."""
    rows = conn.execute(
        """SELECT tracking, carrier, COUNT(*) n, SUM(total_charge) total FROM shipments
           GROUP BY carrier, tracking HAVING n > 1"""
    ).fetchall()
    made = 0
    for r in rows:
        lines = conn.execute("SELECT * FROM shipments WHERE carrier=? AND tracking=? ORDER BY total_charge DESC",
                             (r["carrier"], r["tracking"])).fetchall()
        # Keep the highest charge as the real one; the rest are duplicates.
        for extra in lines[1:]:
            exists = conn.execute("SELECT id FROM findings WHERE shipment_id=? AND rule='duplicate_invoice'",
                                  (extra["id"],)).fetchone()
            if exists:
                continue
            conn.execute(
                """INSERT INTO findings (shipment_id, rule, severity, amount, confidence, detail, status, created_at)
                   VALUES (?, 'duplicate_invoice', 'high', ?, 'firm', ?, 'open', ?)""",
                (extra["id"], round(float(extra["total_charge"]), 2),
                 f"Tracking {extra['tracking']} appears on {len(lines)} invoice lines for {r['carrier']}.", now()),
            )
            made += 1
    conn.commit()
    return made


def run_all(conn) -> dict:
    ids = [r["id"] for r in conn.execute("SELECT id FROM shipments")]
    for sid in ids:
        audit_shipment(conn, sid)
    dupes = audit_duplicates(conn)
    total = conn.execute("SELECT ROUND(COALESCE(SUM(amount),0),2) a FROM findings").fetchone()["a"]
    return {"shipments": len(ids), "duplicates": dupes, "findings": conn.execute("SELECT COUNT(*) c FROM findings").fetchone()["c"],
            "exposure": total}


def summary(conn) -> dict:
    rows = [dict(r) for r in conn.execute(
        """SELECT f.*, s.carrier, s.tracking, s.service_billed, s.invoice_number, s.total_charge
           FROM findings f JOIN shipments s ON s.id=f.shipment_id ORDER BY f.amount DESC""")]
    by_rule: dict[str, dict] = {}
    for r in rows:
        b = by_rule.setdefault(r["rule"], {"rule": r["rule"], "count": 0, "amount": 0.0, "firm": 0})
        b["count"] += 1
        b["amount"] = round(b["amount"] + r["amount"], 2)
        if r["confidence"] == "firm":
            b["firm"] = round(b["firm"] + r["amount"], 2)
    by_carrier: dict[str, dict] = {}
    for r in rows:
        b = by_carrier.setdefault(r["carrier"], {"carrier": r["carrier"], "count": 0, "amount": 0.0})
        b["count"] += 1
        b["amount"] = round(b["amount"] + r["amount"], 2)
    claims = conn.execute(
        """SELECT COUNT(*) n, ROUND(COALESCE(SUM(recovered),0),2) recovered,
                  SUM(CASE WHEN status='filed' THEN 1 ELSE 0 END) filed
           FROM claims""").fetchone()
    return {
        "totals": {
            "findings": len(rows),
            "exposure": round(sum(r["amount"] for r in rows), 2),
            "firm": round(sum(r["amount"] for r in rows if r["confidence"] == "firm"), 2),
            "shipments": conn.execute("SELECT COUNT(*) c FROM shipments").fetchone()["c"],
            "invoiced": conn.execute("SELECT ROUND(COALESCE(SUM(total_charge),0),2) t FROM shipments").fetchone()["t"],
            "claims": claims["n"], "filed": claims["filed"] or 0, "recovered": claims["recovered"] or 0.0,
        },
        "findings": rows,
        "by_rule": sorted(by_rule.values(), key=lambda x: -x["amount"]),
        "by_carrier": sorted(by_carrier.values(), key=lambda x: -x["amount"]),
    }


def import_csv(conn, text: str) -> dict:
    import csv, io
    reader = csv.DictReader(io.StringIO(text))
    made = 0
    for row in reader:
        charges = []
        for code_field, amount_field in (("code1", "amount1"), ("code2", "amount2"), ("code3", "amount3")):
            if row.get(code_field):
                charges.append({"code": row[code_field].strip().upper(), "amount": float(row.get(amount_field) or 0)})
        conn.execute(
            """INSERT OR IGNORE INTO shipments (carrier, invoice_number, invoice_date, tracking, service_purchased,
               service_billed, ship_date, zone, billed_weight, actual_weight, length, width, height, address_type,
               address_corrected, promised_date, delivered_at, charges, total_charge, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (row["carrier"], row.get("invoice_number", ""), row.get("invoice_date", ""), row["tracking"],
             row.get("service_purchased", ""), row.get("service_billed", ""), row.get("ship_date", ""), row.get("zone", ""),
             float(row.get("billed_weight") or 0), float(row.get("actual_weight") or 0),
             float(row.get("length") or 0), float(row.get("width") or 0), float(row.get("height") or 0),
             row.get("address_type", ""), 1 if str(row.get("address_corrected", "")).lower() in {"1","true","yes"} else 0,
             row.get("promised_date", ""), row.get("delivered_at", ""), j(charges), float(row.get("total_charge") or 0), now()),
        )
        made += 1
    conn.commit()
    return {"shipments": made}
