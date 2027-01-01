from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("DIMWEIGHT_DATA", ROOT / "data"))
DB_PATH = Path(os.environ.get("DIMWEIGHT_DB", DATA / "dimweight.db"))
WEB = Path(__file__).resolve().parent / "web"

# Domestic dimensional weight divisor used by the major US carriers.
DIM_DIVISOR = 139
# Carriers allow a small measurement tolerance before a reweigh is chargeable.
WEIGHT_TOLERANCE_LB = 0.5

RULES = {
    "dim_weight": "Billed weight exceeds the dimensional weight of the box",
    "duplicate_invoice": "The same tracking number is billed more than once",
    "address_correction": "Address correction charged with no correction on record",
    "residential_surcharge": "Residential surcharge on a commercial address",
    "late_delivery": "Delivered after the service commitment (money-back guarantee)",
    "unknown_accessorial": "Charge code that is not in the contract",
    "service_upgrade": "Billed for a faster service than the one purchased",
}

# Charge codes a typical negotiated contract includes.
CONTRACT_CODES = {
    "TRANSPORT", "FUEL", "RESIDENTIAL", "DELIVERY_AREA", "ADDITIONAL_HANDLING",
    "ADDRESS_CORRECTION", "PEAK", "RESIDENTIAL_SURCHARGE", "DAS", "AHS",
}
