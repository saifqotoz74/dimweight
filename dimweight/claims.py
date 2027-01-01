"""Carrier dispute and guarantee claims, generated per finding."""
from __future__ import annotations

from .config import RULES
from .db import now


def build_claim(conn, finding_id: int) -> dict:
    row = conn.execute(
        """SELECT f.*, s.carrier, s.tracking, s.invoice_number, s.service_billed, s.ship_date, s.total_charge,
                  s.billed_weight, s.actual_weight, s.length, s.width, s.height, s.promised_date, s.delivered_at
           FROM findings f JOIN shipments s ON s.id=f.shipment_id WHERE f.id=?""", (finding_id,)).fetchone()
    if not row:
        raise ValueError("finding not found")
    f = dict(row)
    kind = "service guarantee claim" if f["rule"] == "late_delivery" else "invoice dispute"
    lines = [
        f"**{kind.title()} — {f['carrier']} tracking {f['tracking']}**",
        "",
        f"Invoice: {f['invoice_number'] or 'not recorded'}  ",
        f"Service: {f['service_billed'] or 'n/a'}  ",
        f"Shipped: {f['ship_date'] or 'n/a'}  ",
        f"Amount claimed: ${f['amount']:,.2f}",
        "",
        f"Issue: {RULES.get(f['rule'], f['rule'])}.",
        "",
        f["detail"],
        "",
    ]
    if f["rule"] == "dim_weight":
        lines.append(
            f"Requested action: reweigh the parcel and correct the billed weight from {f['billed_weight']:.2f} lb to the "
            f"dimensional weight of the carton as shipped."
        )
    elif f["rule"] == "late_delivery":
        lines.append("Requested action: refund the transportation charge under the money-back guarantee.")
    elif f["rule"] == "duplicate_invoice":
        lines.append("Requested action: void the duplicate line and credit the charge.")
    else:
        lines.append("Requested action: remove the charge or provide the supporting record.")
    lines += ["", "Attachments: invoice line, shipment record, dimension and weight evidence."]
    return {"finding_id": finding_id, "carrier": f["carrier"], "tracking": f["tracking"],
            "amount": round(float(f["amount"]), 2), "body": "\n".join(lines)}


def create(conn, finding_id: int, actor: str = "analyst") -> dict:
    existing = conn.execute("SELECT id FROM claims WHERE finding_id=?", (finding_id,)).fetchone()
    if existing:
        return {"id": existing["id"], "existing": True}
    built = build_claim(conn, finding_id)
    cur = conn.execute(
        "INSERT INTO claims (finding_id, carrier, tracking, amount, body, created_at) VALUES (?,?,?,?,?,?)",
        (finding_id, built["carrier"], built["tracking"], built["amount"], built["body"], now()),
    )
    conn.execute("INSERT INTO events (ts, actor, action, entity, detail) VALUES (?,?,?,?,?)",
                 (now(), actor, "claim.create", f"finding:{finding_id}", str(built["amount"])))
    conn.commit()
    return {"id": cur.lastrowid, "existing": False, **built}


def mark(conn, claim_id: int, action: str, recovered: float = 0.0, actor: str = "analyst") -> dict:
    if action not in {"filed", "recovered", "denied"}:
        raise ValueError("action must be filed, recovered or denied")
    row = conn.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
    if not row:
        raise ValueError("claim not found")
    if action == "filed":
        conn.execute("UPDATE claims SET status='filed', filed_at=? WHERE id=?", (now(), claim_id))
    else:
        conn.execute("UPDATE claims SET status=?, decided_at=?, recovered=? WHERE id=?",
                     (action, now(), round(float(recovered or 0), 2), claim_id))
        conn.execute("UPDATE findings SET status=? WHERE id=?", (action, row["finding_id"]))
    conn.execute("INSERT INTO events (ts, actor, action, entity, detail) VALUES (?,?,?,?,?)",
                 (now(), actor, f"claim.{action}", f"claim:{claim_id}", str(recovered)))
    conn.commit()
    return {"id": claim_id, "action": action}
