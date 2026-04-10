from time import time
from typing import Callable
from src.warehouse.operations import available_stock, close_reservation, next_order_id, restock_order, ship_order
from src.warehouse.state import ACTIVE, CONFIRMED, EXPIRED, RELEASED, Reservation, WarehouseState

SECONDS_PER_MINUTE = 60
SHIPPED = "SHIPPED"
BACKORDER = "BACKORDER"
CANCELLED = "CANCELLED"


class WarehouseDeskApp:
    def __init__(self, clock: Callable[[], float] = time):
        self._clock = clock
        self._state = WarehouseState()
    def seed_data(self):
        self._state = WarehouseState(
            stock={"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4},
            reserved={"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0},
            price={"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0},
            cash_balance=300.0,
        )
    def run_demo_day(self):
        for command in ["RESERVE;alice;PEN-BLACK;5;10", "COUNT;PEN-BLACK", "CONFIRM;R1", "DUMP"]:
            self.process_line(command)
        self.print_end_of_day_report()
    def process_line(self, line: str):
        self._expire_reservations()
        parts = [part.strip() for part in line.split(";")]
        {"RECV": self._receive, "SELL": self._sell, "CANCEL": self._cancel, "COUNT": self._count,
         "DUMP": self._dump, "RESERVE": self._reserve, "CONFIRM": self._confirm,
         "RELEASE": self._release_command}.get(parts[0], self._unknown)(parts)
    def get_available_stock(self, sku: str) -> int:
        return available_stock(self._state, sku)
    def get_reservation_status(self, reservation_id: str) -> str | None:
        reservation = self._state.reservations.get(reservation_id)
        return None if reservation is None else reservation.status
    def get_order_status(self, order_id: str) -> str | None:
        return self._state.order_status.get(order_id)
    def get_cash_balance(self) -> float:
        return self._state.cash_balance
    def get_event_log(self) -> list[str]:
        return list(self._state.event_log)
    def print_end_of_day_report(self):
        shipped = sum(1 for status in self._state.order_status.values() if status == SHIPPED)
        backorder = sum(1 for status in self._state.order_status.values() if status == BACKORDER)
        cancelled = sum(1 for status in self._state.order_status.values() if status.startswith(CANCELLED))
        low_stock = [sku for sku, qty in self._state.stock.items() if qty < 5]
        print(f"\n==== end of day ====\norders shipped: {shipped}\norders backordered: {backorder}")
        print(f"orders cancelled: {cancelled}\ncash balance: {self._state.cash_balance:.2f}")
        print(f"low stock skus: {low_stock}\n\nevents:")
        for event in self._state.event_log:
            print(f" - {event}")
    def _receive(self, parts: list[str]):
        sku, qty, unit_cost = parts[1], int(parts[2]), float(parts[3])
        self._state.stock[sku] = self._state.stock.get(sku, 0) + qty
        self._state.cash_balance -= qty * unit_cost
        self._state.event_log.append(f"received {qty} of {sku} at {unit_cost}")
    def _sell(self, parts: list[str]):
        customer, sku, qty = parts[1], parts[2], int(parts[3])
        order_id = self._next_order_id()
        self._state.order_sku[order_id], self._state.order_qty[order_id] = sku, qty
        if self.get_available_stock(sku) < qty:
            self._state.order_status[order_id] = BACKORDER
            self._state.event_log.append(f"order {order_id} backordered for {customer} sku={sku} qty={qty}")
            return
        ship_order(self._state, order_id, customer, sku, qty)
    def _cancel(self, parts: list[str]):
        order_id = parts[1]
        status = self._state.order_status.get(order_id)
        if status is None:
            self._state.event_log.append(f"cannot cancel {order_id} because it does not exist")
        elif status == BACKORDER:
            self._state.order_status[order_id] = CANCELLED
            self._state.event_log.append(f"cancelled backorder {order_id}")
        elif status == SHIPPED:
            restock_order(self._state, order_id)
        else:
            self._state.event_log.append(f"order {order_id} could not be cancelled from state {status}")
    def _count(self, parts: list[str]):
        sku = parts[1]
        on_hand = self._state.stock.get(sku, 0)
        reserved = self._state.reserved.get(sku, 0)
        self._state.event_log.append(f"count {sku} onHand={on_hand} reserved={reserved} available={on_hand - reserved}")
    def _dump(self, _parts: list[str]):
        print("---- dump ----")
        print(f"stock={self._state.stock}")
        print(f"reserved={self._state.reserved}")
        print(f"orders={self._state.order_status}")
        print(f"reservations={ {key: value.status for key, value in self._state.reservations.items()} }")
        print(f"cashBalance={self._state.cash_balance}")
    def _reserve(self, parts: list[str]):
        customer, sku, qty, minutes = parts[1], parts[2], int(parts[3]), int(parts[4])
        if self.get_available_stock(sku) < qty:
            self._state.event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            return
        reservation_id = f"R{self._state.next_reservation_number}"
        self._state.next_reservation_number += 1
        self._change_reserved(sku, qty)
        expires_at = self._clock() + minutes * SECONDS_PER_MINUTE
        self._state.reservations[reservation_id] = Reservation(reservation_id, customer, sku, qty, expires_at)
        self._state.event_log.append(f"reserved {qty} of {sku} for {customer} id={reservation_id}")
    def _confirm(self, parts: list[str]):
        reservation = self._active_reservation(parts[1])
        if reservation is None:
            return
        self._change_reserved(reservation.sku, -reservation.qty)
        reservation.status = CONFIRMED
        ship_order(self._state, self._next_order_id(), reservation.customer, reservation.sku, reservation.qty)
        self._state.event_log.append(f"reservation {reservation.reservation_id} confirmed")
    def _release_command(self, parts: list[str]):
        reservation = self._active_reservation(parts[1])
        if reservation is None:
            return
        close_reservation(self._state, reservation, RELEASED, "released")
    def _unknown(self, parts: list[str]):
        self._state.event_log.append(f"unknown command: {';'.join(parts)}")
    def _expire_reservations(self):
        for reservation in self._state.reservations.values():
            if reservation.status == ACTIVE and reservation.expires_at <= self._clock():
                close_reservation(self._state, reservation, EXPIRED, "expired")
    def _active_reservation(self, reservation_id: str) -> Reservation | None:
        reservation = self._state.reservations.get(reservation_id)
        if reservation is None:
            self._state.event_log.append(f"reservation {reservation_id} does not exist")
        elif reservation.status != ACTIVE:
            self._state.event_log.append(f"reservation {reservation_id} is not active")
        else:
            return reservation
        return None
    def _change_reserved(self, sku: str, delta: int):
        self._state.reserved[sku] = self._state.reserved.get(sku, 0) + delta
    def _next_order_id(self) -> str:
        return next_order_id(self._state)
