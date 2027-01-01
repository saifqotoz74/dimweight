# Dimweight

**Parcel invoice audit for small and mid-size shippers.**

Carriers bill on their own measurements: a reweigh at the hub, a residential surcharge added at billing, an address correction nobody recorded, a duplicate line, a delivery that missed the service commitment. The invoice arrives as a total, gets paid, and the errors are gone. Industry audits report dimensional-weight errors on 20–30% of parcels and address-correction fees on 10–18%, and the audit firms that find them charge 25–50% of what they recover.

Dimweight recomputes each invoice line from the shipment's own record, separates what is provable from what is an estimate, and writes the claim.

![Recovery](docs/screenshots/overview.png)

## The evidence this is built on

**Documented, recurring pain:**
- r/smallbusiness, November 2025: a small business asking why UPS is charging "heavy surcharges every week" (64 points, 71 comments). https://www.reddit.com/r/smallbusiness/comments/1p68wjj/ups_is_charging_us_heavy_surcharges_every_week/
- r/UPS, December 2025: a shipper told $62,000 in adjustments are coming for shipments from June through December (51 points, 64 comments). https://www.reddit.com/r/UPS/comments/1puzbdp/62000_adjustments_said_to_come_my_way/
- r/smallbusiness: a 3PL customer reconciling a month line by line against the rate card, reporting that billing errors touch 5–10% of orders, including DIM weight on light items in oversized boxes. https://www.reddit.com/r/smallbusiness/comments/1v6mitx/those_of_you_using_a_3pl_do_you_audit_invoices/
- Published error rates with money attached: DIM weight overcharges on 20–30% of packages at $3–$15 each, address corrections on 10–18% at $12–$20 each. https://shipend.com/parcel-shipping-analysis

**Money already being spent:** parcel audit is a paid category with published pricing — contingency at 25–50% of recovery, or subscription (71lbs publishes contingency pricing; 2026 buyer guides put the range at 25–50%). https://71lbs.com/pricing/ · https://dispatch.ly/blog/parcel-audit-pricing · https://parceloptix.com/blog/parcel-audit-cost

**The recurrence is structural:** every invoice, every week, for every parcel. A missed DIM reweigh is not a one-off.

## What it does

1. **Imports the invoice lines** (carrier, invoice, tracking, service purchased and billed, dims, actual and billed weight, address type, promised and actual delivery, charge codes).
2. **Runs seven checks**, each attached to one line:
   - `dim_weight` — billed weight above the carton's dimensional weight at divisor 139 plus a 0.5 lb tolerance;
   - `duplicate_invoice` — the same tracking billed twice;
   - `address_correction` — charged with no correction on the record;
   - `residential_surcharge` — billed on a commercial address;
   - `late_delivery` — delivered after the service commitment, claimed under the money-back guarantee;
   - `unknown_accessorial` — charge codes that are not in the contract;
   - `service_upgrade` — billed for a faster service than was purchased.
3. **Separates firm from estimated money**: address, duplicate, accessorial and guarantee findings are provable from the invoice and shipment record; weight and service findings depend on the rate card and are labelled estimates.
4. **Writes the claim** for the carrier, with the record quoted and the requested action, and tracks filed, recovered and denied.

![Findings](docs/screenshots/findings.png)

## Run it

```bash
pip install -r requirements.txt
python3 -m dimweight seed     # 2 carriers, 122 invoice lines, errors planted
python3 -m dimweight serve    # http://127.0.0.1:8000
```

`python3 -m dimweight audit` prints the totals by rule. Tests: `python3 -m pytest -q` — 10 tests over the seven rules, duplicate detection, claim text and the API.

## What actually works

- The checks are computed from the shipment's own numbers: dimensional weight from the carton, the residential/commercial flag, the promised versus delivered date, the charge-code list.
- On the demo (122 lines, two carriers) it finds 70 findings and about **$968** recoverable, of which roughly $400 is provable from the record — a plausible 1–2% of the $60k-ish invoiced spend in the sample.
- Claims are generated from the finding, with the evidence list and the requested action, and their outcome is tracked.
- Totals reconcile to the stored rows (tested).

## What does not work, and the honest limits

- **No rate card.** Without the negotiated contract rates the audit cannot say "you were charged $12.40 and the contract says $9.80". It works from weight, dims, flags, timestamps and charge codes; the weight and service findings are therefore estimates. Loading a rate card is the next real step.
- **The money-back guarantee is policy-dependent.** FedEx suspended the guarantee for Ground and Home Delivery and reinstated it for named express services (effective February 2026), and UPS applies its own rules. The tool flags every late delivery as a guarantee candidate; whether the service qualifies is a config the operator must set.
- **Reweigh disputes need carrier evidence** (measured dims and weight from the hub). This tool shows the discrepancy, not the carrier's measurement.
- **Import is a CSV schema**, not a PDF/EDI invoice parser, and the demo data is synthetic.

## Who pays, and what for

- **Buyer:** the shipper — e-commerce and wholesale operations spending roughly $50k–$2M a year on parcel, where 1–3% recoverable is real money, and the 3PL or freight broker that manages it for several clients.
- **What they pay today:** 25–50% of recovery to a contingency auditor, or an undisclosed subscription. That is the number this has to beat.
- **Price:** flat per-invoice-volume subscription (the wedge against contingency is that the shipper keeps 100% of the recovery), with a per-audit option for 3PLs.
- **Why it can win:** the incumbents sell recovery as a service; the arithmetic is deterministic and the buyer can check every finding against their own invoice. The defensible asset is the contract rate card per shipper, which compounds across years.

## Why now

Carriers moved more of the bill to post-shipment adjustments — DIM reweighs, address corrections, surcharges — and small shippers have no one checking. At the same time the audit category has priced itself at 25–50% of recovery, which leaves room for a flat-fee tool.

## The hardest part

Getting the rate card and the carrier's measurement, not the arithmetic. A DIM dispute is only as good as the evidence of the carton as shipped, and a guarantee claim only as good as the service terms in force on the ship date. Both are data problems, and both decide whether the claim survives.

## What I would build next

1. Contract rate card import, so weight and service findings become firm instead of estimated.
2. PDF/EDI invoice parsing (the real input format).
3. Carrier measurement capture: dims and weight from the carrier's own reweigh record, attached to the claim.
4. Guarantee eligibility config per service and date, using the carrier's published policy.
5. Portfolio view for 3PLs: which clients, carriers and charge codes leak most.

## Layout

```
dimweight/
  engine.py    the seven checks, dimensional weight, duplicates, exposure
  claims.py    carrier claim text per finding
  seed.py      demo invoices with planted errors
  api.py       FastAPI app and routes
  web/         single-page UI (no build step)
tests/         10 tests across rules, duplicates, claims, API
```

## Licence

MIT. Demo data is synthetic.
