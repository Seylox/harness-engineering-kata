from dataclasses import dataclass, field
from enum import StrEnum
from time import time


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


class WarehouseConsoleRenderer:
    def render_dump(self, snapshot: WarehouseSnapshot):
        return (
            "---- dump ----\n"
            f"stock={snapshot.stock}\n"
            f"reserved={snapshot.reserved}\n"
            f"orders={self._order_statuses(snapshot)}\n"
            f"cashBalance={snapshot.cash_balance}\n"
        )

    def render_end_of_day(self, snapshot: EndOfDaySnapshot):
        lines = [
            "",
            REPORT_SEPARATOR,
            f"orders shipped: {snapshot.shipped}",
            f"orders backordered: {snapshot.backorder}",
            f"orders cancelled: {snapshot.cancelled}",
            f"cash balance: {snapshot.cash_balance:.2f}",
            f"low stock skus: {snapshot.low_stock_skus}",
            "",
            "events:",
        ]
        lines.extend(f" - {event}" for event in snapshot.events)
        return "\n".join(lines) + "\n"

    def _order_statuses(self, snapshot: WarehouseSnapshot):
        return {order_id: order.status for order_id, order in snapshot.orders.items()}


class WarehouseDeskApp:
    def __init__(self, clock=None, renderer=None):
        self._inventory = InventoryState()
        self._orders = OrderState()
        self._reservation_state = ReservationState()
        self._event_log: list[str] = []
        self._clock = clock or time
        self._renderer = renderer or WarehouseConsoleRenderer()
        self._handlers = {
            CommandName.RECV: self._handle_receive,
            CommandName.SELL: self._handle_sell,
            CommandName.CANCEL: self._handle_cancel,
            CommandName.COUNT: self._handle_count,
            CommandName.DUMP: self._handle_dump,
            CommandName.RESERVE: self._handle_reserve,
            CommandName.CONFIRM: self._handle_confirm,
            CommandName.RELEASE: self._handle_release,
        }

    @property
    def _stock(self):
        return self._inventory.stock

    @property
    def _reserved(self):
        return self._inventory.reserved

    @property
    def _price(self):
        return self._inventory.price

    @property
    def _cash_balance(self):
        return self._inventory.cash_balance

    @property
    def _order_status(self):
        return self._orders.status

    @property
    def _order_sku(self):
        return self._orders.sku

    @property
    def _order_qty(self):
        return self._orders.qty

    @property
    def _next_order_number(self):
        return self._orders.next_number

    @property
    def _reservations(self):
        return self._reservation_state.records

    def seed_data(self):
        self._inventory = InventoryState(
            stock=DEFAULT_STOCK.copy(),
            reserved=DEFAULT_RESERVED.copy(),
            price=DEFAULT_PRICE.copy(),
            cash_balance=DEFAULT_CASH_BALANCE,
        )
        self._orders = OrderState()
        self._reservation_state = ReservationState()
        self._event_log = []

    def run_demo_day(self):
        commands = [
            "RECV;NOTE-A5;5;2.20",
            "SELL;alice;PEN-BLACK;10",
            "SELL;bob;STAPLER;5",
            "CANCEL;O1002",
            "COUNT;STAPLER",
            "SELL;carol;STAPLER;2",
            "SELL;dan;NOTE-A5;14",
            "COUNT;NOTE-A5",
            "DUMP",
        ]
        for command in commands:
            self.process_line(command)
        self.print_end_of_day_report()

    def process_line(self, line: str):
        self._expire_reservations()
        command_name = self._parse_command_name(line)
        if command_name is None:
            self._event_log.append(f"unknown command: {line}")
            return
        try:
            command = self._parse_command(command_name, line)
        except InvalidCommandError:
            self._event_log.append(f"invalid command: {line}")
            return
        self._handlers[command.name](command)

    def _handle_receive(self, command: ParsedCommand):
        sku, qty, unit_cost = command.args
        self._inventory.receive(sku, qty, unit_cost)
        self._event_log.append(f"received {qty} of {sku} at {unit_cost}")

    def _handle_sell(self, command: ParsedCommand):
        customer, sku, qty = command.args
        order_id = self._orders.create(sku, qty)
        if self._inventory.available_qty(sku) < qty:
            self._orders.mark(order_id, OrderStatus.BACKORDER)
            self._event_log.append(f"order {order_id} backordered for {customer} sku={sku} qty={qty}")
            return
        total = self._ship_order(order_id)
        self._event_log.append(f"order {order_id} shipped to {customer} amount={total}")

    def _handle_cancel(self, command: ParsedCommand):
        order_id = command.args[0]
        status = self._order_status.get(order_id)
        if status is None:
            self._event_log.append(f"cannot cancel {order_id} because it does not exist")
            return
        if status == OrderStatus.BACKORDER:
            self._orders.mark(order_id, OrderStatus.CANCELLED)
            self._event_log.append(f"cancelled backorder {order_id}")
            return
        if status == OrderStatus.SHIPPED:
            self._restock_cancelled_order(order_id)
            self._orders.mark(order_id, OrderStatus.CANCELLED_AFTER_SHIP)
            self._event_log.append(f"cancelled shipped order {order_id} with restock")
            return
        self._event_log.append(f"order {order_id} could not be cancelled from state {status}")

    def _handle_count(self, command: ParsedCommand):
        snapshot = self._count_snapshot(command.args[0])
        self._event_log.append(
            "count "
            f"{snapshot.sku} onHand={snapshot.on_hand} reserved={snapshot.reserved} available={snapshot.available}"
        )

    def _handle_dump(self, _command: ParsedCommand):
        print(self._renderer.render_dump(self.snapshot()), end="")

    def _handle_reserve(self, command: ParsedCommand):
        customer, sku, qty, minutes = command.args
        if self._inventory.available_qty(sku) < qty:
            self._event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            return
        self._inventory.reserve(sku, qty)
        expires_at = self._clock() + (minutes * SECONDS_PER_MINUTE)
        reservation_id = self._reservation_state.create(customer, sku, qty, expires_at)
        self._event_log.append(f"reservation {reservation_id} created for {customer} sku={sku} qty={qty}")

    def _handle_confirm(self, command: ParsedCommand):
        reservation_id = command.args[0]
        reservation = self._get_active_reservation(reservation_id, "confirm")
        if reservation is None:
            return
        self._inventory.release_reservation(reservation.sku, reservation.qty)
        order_id = self._orders.create(reservation.sku, reservation.qty)
        total = self._ship_order(order_id)
        reservation.status = ReservationStatus.CONFIRMED
        reservation.order_id = order_id
        self._event_log.append(f"reservation {reservation_id} confirmed as order {order_id} amount={total}")

    def _handle_release(self, command: ParsedCommand):
        reservation_id = command.args[0]
        reservation = self._get_active_reservation(reservation_id, "release")
        if reservation is None:
            return
        self._complete_reservation(reservation_id, reservation, ReservationStatus.RELEASED, "released")

    def _parse_command_name(self, line: str):
        name = line.split(";")[0]
        try:
            return CommandName(name)
        except ValueError:
            return None

    def _parse_command(self, command_name: CommandName, line: str):
        raw_args = line.split(";")[1:]
        parsers = COMMAND_PARSERS[command_name]
        if len(raw_args) != len(parsers):
            raise InvalidCommandError
        parsed_args = []
        for raw_arg, parser in zip(raw_args, parsers):
            try:
                parsed_args.append(parser(raw_arg.strip()))
            except ValueError as error:
                raise InvalidCommandError from error
        return ParsedCommand(name=command_name, args=tuple(parsed_args))

    def _get_active_reservation(self, reservation_id: str, action: str):
        reservation = self._reservation_state.get(reservation_id)
        if reservation is None:
            self._event_log.append(f"cannot {action} {reservation_id} because it does not exist")
            return None
        if reservation.status != ReservationStatus.ACTIVE:
            action_label = INVALID_RESERVATION_ACTION[action]
            self._event_log.append(
                f"reservation {reservation_id} could not be {action_label} from state {reservation.status}"
            )
            return None
        return reservation

    def _expire_reservations(self):
        for reservation_id in self._reservation_state.active_expired_ids(self._clock()):
            reservation = self._reservations[reservation_id]
            self._complete_reservation(reservation_id, reservation, ReservationStatus.EXPIRED, "expired")

    def _complete_reservation(
        self,
        reservation_id: str,
        reservation: Reservation,
        status: ReservationStatus,
        action: str,
    ):
        self._inventory.release_reservation(reservation.sku, reservation.qty)
        reservation.status = status
        self._event_log.append(f"{action} reservation {reservation_id}")

    def _ship_order(self, order_id: str):
        sku = self._order_sku[order_id]
        qty = self._order_qty[order_id]
        total = self._inventory.ship(sku, qty)
        self._orders.mark(order_id, OrderStatus.SHIPPED)
        return total

    def _restock_cancelled_order(self, order_id: str):
        sku = self._order_sku[order_id]
        qty = self._order_qty.get(order_id, 0)
        self._inventory.restock_cancelled_order(sku, qty)

    def print_end_of_day_report(self):
        print(self._renderer.render_end_of_day(self.end_of_day_snapshot()), end="")

    def snapshot(self):
        return WarehouseSnapshot(
            stock=dict(self._stock),
            reserved=dict(self._reserved),
            price=dict(self._price),
            cash_balance=self._cash_balance,
            next_order_number=self._next_order_number,
            orders=self._order_snapshots(),
            reservations=self._reservation_snapshots(),
        )

    def events(self):
        return list(self._event_log)

    def count_snapshot(self, sku: str):
        self._expire_reservations()
        return self._count_snapshot(sku)

    def end_of_day_snapshot(self):
        self._expire_reservations()
        return self._end_of_day_snapshot()

    def _count_snapshot(self, sku: str):
        return CountSnapshot(
            sku=sku,
            on_hand=self._stock.get(sku, 0),
            reserved=self._reserved.get(sku, 0),
        )

    def _end_of_day_snapshot(self):
        return EndOfDaySnapshot(
            shipped=self._count_orders_with_status(OrderStatus.SHIPPED),
            backorder=self._count_orders_with_status(OrderStatus.BACKORDER),
            cancelled=self._count_cancelled_orders(),
            cash_balance=self._cash_balance,
            low_stock_skus=self._inventory.low_stock_skus(),
            events=list(self._event_log),
        )

    def _count_orders_with_status(self, expected_status: OrderStatus):
        return sum(1 for status in self._order_status.values() if status == expected_status)

    def _count_cancelled_orders(self):
        return sum(1 for status in self._order_status.values() if status.startswith(OrderStatus.CANCELLED))

    def _order_snapshots(self):
        return {
            order_id: OrderSnapshot(
                sku=self._order_sku[order_id],
                qty=self._order_qty[order_id],
                status=status,
            )
            for order_id, status in self._order_status.items()
        }

    def _reservation_snapshots(self):
        return {
            reservation_id: ReservationSnapshot(
                customer=reservation.customer,
                sku=reservation.sku,
                qty=reservation.qty,
                status=reservation.status,
                expires_at=reservation.expires_at,
                order_id=reservation.order_id,
            )
            for reservation_id, reservation in self._reservations.items()
        }
