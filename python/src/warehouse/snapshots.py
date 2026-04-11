from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OrderSnapshot:
    customer: str
    sku: str
    qty: int
    status: str


@dataclass(frozen=True)
class ReservationSnapshot:
    customer: str
    sku: str
    qty: int
    status: str
    expires_at: datetime


@dataclass(frozen=True)
class WarehouseSnapshot:
    stock: dict[str, int]
    reserved: dict[str, int]
    prices: dict[str, float]
    orders: dict[str, OrderSnapshot]
    reservations: dict[str, ReservationSnapshot]
    cash_balance: float
    event_log: list[str]
    next_order_number: int
    next_reservation_number: int
