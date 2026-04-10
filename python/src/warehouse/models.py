from dataclasses import dataclass, field
from enum import StrEnum


class CommandName(StrEnum):
    RECV = "RECV"
    SELL = "SELL"
    CANCEL = "CANCEL"
    COUNT = "COUNT"
    DUMP = "DUMP"
    RESERVE = "RESERVE"
    CONFIRM = "CONFIRM"
    RELEASE = "RELEASE"


class OrderStatus(StrEnum):
    BACKORDER = "BACKORDER"
    CANCELLED = "CANCELLED"
    CANCELLED_AFTER_SHIP = "CANCELLED_AFTER_SHIP"
    SHIPPED = "SHIPPED"


class ReservationStatus(StrEnum):
    ACTIVE = "ACTIVE"
    CONFIRMED = "CONFIRMED"
    EXPIRED = "EXPIRED"
    RELEASED = "RELEASED"


DEFAULT_STOCK = {"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4}
DEFAULT_RESERVED = {"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0}
DEFAULT_PRICE = {"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0}
DEFAULT_CASH_BALANCE = 300.0
ORDER_PREFIX = "O"
RESERVATION_PREFIX = "R"
SECONDS_PER_MINUTE = 60
LOW_STOCK_THRESHOLD = 5
REPORT_SEPARATOR = "==== end of day ===="
INVALID_RESERVATION_ACTION = {"confirm": "confirmed", "release": "released"}
COMMAND_PARSERS = {
    CommandName.RECV: (str, int, float),
    CommandName.SELL: (str, str, int),
    CommandName.CANCEL: (str,),
    CommandName.COUNT: (str,),
    CommandName.DUMP: (),
    CommandName.RESERVE: (str, str, int, int),
    CommandName.CONFIRM: (str,),
    CommandName.RELEASE: (str,),
}


class InvalidCommandError(Exception):
    pass


@dataclass
class InventoryState:
    stock: dict[str, int] = field(default_factory=dict)
    reserved: dict[str, int] = field(default_factory=dict)
    price: dict[str, float] = field(default_factory=dict)
    cash_balance: float = 0.0

    def receive(self, sku: str, qty: int, unit_cost: float):
        self.stock[sku] = self.stock.get(sku, 0) + qty
        self.cash_balance -= qty * unit_cost

    def available_qty(self, sku: str):
        return self.stock.get(sku, 0) - self.reserved.get(sku, 0)

    def reserve(self, sku: str, qty: int):
        self.reserved[sku] = self.reserved.get(sku, 0) + qty

    def release_reservation(self, sku: str, qty: int):
        self.reserved[sku] -= qty

    def ship(self, sku: str, qty: int):
        self.stock[sku] = self.stock.get(sku, 0) - qty
        total = self.price.get(sku, 0.0) * qty
        self.cash_balance += total
        return total

    def restock_cancelled_order(self, sku: str, qty: int):
        self.stock[sku] = self.stock.get(sku, 0) + qty
        self.cash_balance -= self.price.get(sku, 0.0) * qty

    def low_stock_skus(self):
        return [sku for sku, qty in self.stock.items() if qty < LOW_STOCK_THRESHOLD]


@dataclass
class OrderState:
    status: dict[str, str] = field(default_factory=dict)
    sku: dict[str, str] = field(default_factory=dict)
    qty: dict[str, int] = field(default_factory=dict)
    next_number: int = 1001

    def create(self, sku: str, qty: int):
        order_id = f"{ORDER_PREFIX}{self.next_number}"
        self.next_number += 1
        self.sku[order_id] = sku
        self.qty[order_id] = qty
        return order_id

    def mark(self, order_id: str, status: OrderStatus):
        self.status[order_id] = status.value


@dataclass
class Reservation:
    customer: str
    sku: str
    qty: int
    expires_at: float
    status: ReservationStatus = ReservationStatus.ACTIVE
    order_id: str | None = None


@dataclass
class ReservationState:
    records: dict[str, Reservation] = field(default_factory=dict)
    next_number: int = 2001

    def create(self, customer: str, sku: str, qty: int, expires_at: float):
        reservation_id = f"{RESERVATION_PREFIX}{self.next_number}"
        self.next_number += 1
        self.records[reservation_id] = Reservation(customer, sku, qty, expires_at)
        return reservation_id

    def get(self, reservation_id: str):
        return self.records.get(reservation_id)

    def active_expired_ids(self, now: float):
        return [
            reservation_id
            for reservation_id, reservation in self.records.items()
            if reservation.status == ReservationStatus.ACTIVE and reservation.expires_at <= now
        ]


@dataclass
class ParsedCommand:
    name: CommandName
    args: tuple[object, ...]


@dataclass
class CountSnapshot:
    sku: str
    on_hand: int
    reserved: int

    @property
    def available(self):
        return self.on_hand - self.reserved


@dataclass
class EndOfDaySnapshot:
    shipped: int
    backorder: int
    cancelled: int
    cash_balance: float
    low_stock_skus: list[str]
    events: list[str]


@dataclass
class OrderSnapshot:
    sku: str
    qty: int
    status: str


@dataclass
class ReservationSnapshot:
    customer: str
    sku: str
    qty: int
    status: str
    expires_at: float
    order_id: str | None


@dataclass
class WarehouseSnapshot:
    stock: dict[str, int]
    reserved: dict[str, int]
    price: dict[str, float]
    cash_balance: float
    next_order_number: int
    orders: dict[str, OrderSnapshot]
    reservations: dict[str, ReservationSnapshot]
