from dataclasses import dataclass
from datetime import datetime
from enum import Enum


class OrderStatus(str, Enum):
    BACKORDER = "BACKORDER"
    SHIPPED = "SHIPPED"
    CANCELLED = "CANCELLED"
    CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP"


class ReservationStatus(str, Enum):
    ACTIVE = "ACTIVE"
    CONFIRMED = "CONFIRMED"
    RELEASED = "RELEASED"
    EXPIRED = "EXPIRED"


@dataclass(frozen=True)
class Order:
    order_id: str
    customer: str
    sku: str
    qty: int
    status: OrderStatus


@dataclass(frozen=True)
class Reservation:
    reservation_id: str
    customer: str
    sku: str
    qty: int
    expires_at: datetime
    status: ReservationStatus
    confirmed_order_id: str | None = None


@dataclass(frozen=True)
class CountSnapshot:
    sku: str
    on_hand: int
    reserved: int
    available: int


@dataclass(frozen=True)
class WarehouseSnapshot:
    stock: dict[str, int]
    reserved: dict[str, int]
    orders: dict[str, str]
    reservations: dict[str, str]
    cash_balance: float
    event_log: list[str]


@dataclass(frozen=True)
class EndOfDaySnapshot:
    shipped: int
    backorder: int
    cancelled: int
    cash_balance: float
    low_stock: list[str]
    event_log: list[str]
