import json

import pytest

from dimweight import engine
from dimweight.claims import build_claim
from dimweight.db import connect, init, j
from dimweight.seed import seed


@pytest.fixture()
def conn():
    c = connect(); init(c); seed(c); engine.run_all(c); yield c; c.close()


def add(conn, **kw):
    base = dict(carrier="FedEx", invoice_number="F-1", tracking="T1", service_purchased="FedEx Ground",
                service_billed="FedEx Ground", ship_date="2026-12-01", zone="5", billed_weight=10.0,
                actual_weight=5.0, length=10, width=8, height=6, address_type="commercial",
                address_corrected=0, promised_date="2026-12-03", delivered_at="2026-12-03",
                charges=[{"code": "TRANSPORT", "amount": 20.0}], total_charge=20.0)
    base.update(kw)
    cur = conn.execute(
        """INSERT INTO shipments (carrier, invoice_number, tracking, service_purchased, service_billed, ship_date, zone,
           billed_weight, actual_weight, length, width, height, address_type, address_corrected, promised_date,
           delivered_at, charges, total_charge) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (base["carrier"], base["invoice_number"], base["tracking"], base["service_purchased"], base["service_billed"],
         base["ship_date"], base["zone"], base["billed_weight"], base["actual_weight"], base["length"], base["width"],
         base["height"], base["address_type"], base["address_corrected"], base["promised_date"], base["delivered_at"],
         j(base["charges"]), base["total_charge"]),
    )
    conn.commit()
    return cur.lastrowid


def test_dimensional_weight_overcharge_is_caught(conn):
    sid = add(conn, tracking="DIM-1", billed_weight=12.0, actual_weight=3.0, length=10, width=8, height=6)
    found = engine.audit_shipment(conn, sid)
    rules = {f["rule"] for f in found}
    assert "dim_weight" in rules
    dim = 10 * 8 * 6 / 139
    assert any("dimensional" in f["detail"] for f in found)


def test_no_finding_when_billed_weight_matches_dims(conn):
    sid = add(conn, tracking="DIM-2", billed_weight=3.5, actual_weight=3.0, length=10, width=8, height=6)
    assert not [f for f in engine.audit_shipment(conn, sid) if f["rule"] == "dim_weight"]


def test_address_correction_without_a_correction_is_firm(conn):
    sid = add(conn, tracking="AC-1", address_corrected=0,
              charges=[{"code": "TRANSPORT", "amount": 20.0}, {"code": "ADDRESS_CORRECTION", "amount": 15.0}],
              total_charge=35.0)
    found = [f for f in engine.audit_shipment(conn, sid) if f["rule"] == "address_correction"]
    assert found and found[0]["amount"] == 15.0 and found[0]["confidence"] == "firm"


def test_residential_surcharge_on_commercial_address(conn):
    sid = add(conn, tracking="RES-1", address_type="commercial",
              charges=[{"code": "TRANSPORT", "amount": 20.0}, {"code": "RESIDENTIAL_SURCHARGE", "amount": 6.0}],
              total_charge=26.0)
    found = [f for f in engine.audit_shipment(conn, sid) if f["rule"] == "residential_surcharge"]
    assert found and found[0]["amount"] == 6.0


def test_late_delivery_claims_the_transportation_charge(conn):
    sid = add(conn, tracking="LATE-1", promised_date="2026-12-03", delivered_at="2026-12-05")
    found = [f for f in engine.audit_shipment(conn, sid) if f["rule"] == "late_delivery"]
    assert found and found[0]["amount"] == 20.0


def test_duplicate_invoice_line(conn):
    sid = add(conn, tracking="DUP-1", invoice_number="F-9", total_charge=20.0)
    add(conn, tracking="DUP-1", invoice_number="F-9-B", total_charge=20.0)
    engine.audit_duplicates(conn)
    dupes = conn.execute("SELECT COUNT(*) c FROM findings WHERE rule='duplicate_invoice'").fetchone()["c"]
    assert dupes >= 1


def test_claim_text_names_the_issue_and_action(conn):
    sid = add(conn, tracking="CLAIM-1", promised_date="2026-12-03", delivered_at="2026-12-06")
    engine.audit_shipment(conn, sid)
    fid = conn.execute("SELECT id FROM findings WHERE shipment_id=? AND rule='late_delivery'", (sid,)).fetchone()["id"]
    claim = build_claim(conn, fid)
    assert "service guarantee claim" in claim["body"].lower()
    assert "money-back guarantee" in claim["body"].lower()
    assert claim["amount"] == 20.0


def test_summary_totals_match_rows(conn):
    data = engine.summary(conn)
    stored = conn.execute("SELECT ROUND(SUM(amount),2) a FROM findings").fetchone()["a"]
    assert data["totals"]["exposure"] == pytest.approx(stored)
