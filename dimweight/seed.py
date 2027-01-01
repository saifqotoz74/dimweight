"""Demo: one shipper, three carrier invoices, with planted invoice errors."""
from __future__ import annotations

import random
from datetime import date, timedelta

from .db import j, now


def seed(conn) -> dict:
    rng = random.Random(9)
    today = date.today()
    carriers = ["FedEx", "UPS"]
    services = [("FedEx Ground", "FedEx Ground"), ("FedEx 2Day", "FedEx 2Day"), ("UPS Ground", "UPS Ground")]
    rows = 0
    for carrier in carriers:
        invoice = f"{carrier[:3].upper()}-{today.year}-{rng.randint(1000, 9999)}"
        for i in range(60):
            ship_date = today - timedelta(days=rng.randint(3, 40))
            length, width, height = rng.choice([(10, 8, 6), (14, 10, 8), (18, 14, 12)])
            dim_lb = round(length * width * height / 139, 2)
            actual = round(dim_lb * rng.uniform(0.4, 0.95), 2)
            billed = round(max(dim_lb, actual) + (rng.uniform(1.5, 4.0) if rng.random() < 0.25 else 0), 2)
            transport = round(rng.uniform(9, 34), 2)
            fuel = round(transport * rng.uniform(0.14, 0.22), 2)
            charges = [{"code": "TRANSPORT", "amount": transport}, {"code": "FUEL", "amount": fuel}]
            address_type = "commercial" if rng.random() < 0.7 else "residential"
            if address_type == "commercial" and rng.random() < 0.12:
                charges.append({"code": "RESIDENTIAL_SURCHARGE", "amount": round(rng.uniform(5.5, 7.5), 2)})
            corrected = 0
            if rng.random() < 0.1:
                charges.append({"code": "ADDRESS_CORRECTION", "amount": round(rng.uniform(12, 20), 2)})
                corrected = 1 if rng.random() < 0.5 else 0
            if rng.random() < 0.06:
                charges.append({"code": "PEAK", "amount": round(rng.uniform(2, 5), 2)})
            if rng.random() < 0.04:
                charges.append({"code": "OVERSIZE_2", "amount": round(rng.uniform(15, 30), 2)})
            promised = ship_date + timedelta(days=2)
            delivered = promised + (timedelta(days=1) if rng.random() < 0.12 else timedelta(0))
            purchased, billed_service = rng.choice(services)
            if rng.random() < 0.05:
                billed_service = "FedEx 2Day" if purchased == "FedEx Ground" else purchased
            total = round(sum(c["amount"] for c in charges), 2)
            conn.execute(
                """INSERT OR IGNORE INTO shipments (carrier, invoice_number, invoice_date, tracking, service_purchased,
                   service_billed, ship_date, zone, billed_weight, actual_weight, length, width, height, address_type,
                   address_corrected, promised_date, delivered_at, charges, total_charge, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (carrier, invoice, today.isoformat(), f"{carrier[:2].upper()}{rng.randint(10**11, 10**12 - 1)}",
                 purchased, billed_service, ship_date.isoformat(), str(rng.randint(2, 8)), billed, actual,
                 length, width, height, address_type, corrected, promised.isoformat(), delivered.isoformat(),
                 j(charges), total, now()),
            )
            rows += 1
        # A duplicated line: the same tracking billed twice.
        dup = conn.execute("SELECT * FROM shipments WHERE carrier=? ORDER BY id LIMIT 1", (carrier,)).fetchone()
        if dup:
            conn.execute(
                """INSERT OR IGNORE INTO shipments (carrier, invoice_number, invoice_date, tracking, service_purchased,
                   service_billed, ship_date, zone, billed_weight, actual_weight, length, width, height, address_type,
                   address_corrected, promised_date, delivered_at, charges, total_charge, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (carrier, invoice + "-B", today.isoformat(), dup["tracking"], dup["service_purchased"], dup["service_billed"],
                 dup["ship_date"], dup["zone"], dup["billed_weight"], dup["actual_weight"], dup["length"], dup["width"],
                 dup["height"], dup["address_type"], dup["address_corrected"], dup["promised_date"], dup["delivered_at"],
                 dup["charges"], dup["total_charge"], now()),
            )
            rows += 1
    conn.commit()
    return {"shipments": rows, "carriers": carriers}
