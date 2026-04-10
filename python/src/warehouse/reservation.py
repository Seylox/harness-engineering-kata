from dataclasses import dataclass
from datetime import datetime


@dataclass
class Reservation:
    customer: str
    sku: str
    qty: int
    expires_at: datetime
    status: str = "ACTIVE"
