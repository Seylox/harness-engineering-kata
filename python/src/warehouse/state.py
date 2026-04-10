from dataclasses import dataclass, field


ACTIVE = "ACTIVE"
RELEASED = "RELEASED"
EXPIRED = "EXPIRED"
CONFIRMED = "CONFIRMED"


@dataclass
class Reservation:
    reservation_id: str
    customer: str
    sku: str
    qty: int
    expires_at: float
    status: str = ACTIVE


@dataclass
class WarehouseState:
    stock: dict[str, int] = field(default_factory=dict)
    reserved: dict[str, int] = field(default_factory=dict)
    price: dict[str, float] = field(default_factory=dict)
    order_status: dict[str, str] = field(default_factory=dict)
    order_sku: dict[str, str] = field(default_factory=dict)
    order_qty: dict[str, int] = field(default_factory=dict)
    reservations: dict[str, Reservation] = field(default_factory=dict)
    event_log: list[str] = field(default_factory=list)
    cash_balance: float = 0.0
    next_order_number: int = 1001
    next_reservation_number: int = 1
