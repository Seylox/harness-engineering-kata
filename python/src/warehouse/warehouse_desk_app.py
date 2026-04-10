from datetime import datetime, timedelta
from typing import Callable

from src.warehouse.reservation import Reservation


class WarehouseDeskApp:
    def __init__(self, clock: Callable[[], datetime] | None = None):
        self._clock = clock or datetime.now
        self._stock: dict[str, int] = {}
        self._reserved: dict[str, int] = {}
        self._price: dict[str, float] = {}
        self._order_status: dict[str, str] = {}
        self._order_sku: dict[str, str] = {}
        self._order_qty: dict[str, int] = {}
        self._reservations: dict[str, Reservation] = {}
        self._event_log: list[str] = []
        self._cash_balance: float = 0.0
        self._next_order_number: int = 1001
        self._next_reservation_number: int = 5001

    def seed_data(self):
        self._stock = {"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4}
        self._reserved = {"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0}
        self._price = {"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0}
        self._order_status = {}
        self._order_sku = {}
        self._order_qty = {}
        self._reservations = {}
        self._event_log = []
        self._cash_balance = 300.0
        self._next_order_number = 1001
        self._next_reservation_number = 5001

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
        self._expire_due_reservations()
        parts = line.split(";")
        cmd = parts[0]

        if cmd == "RECV":
            self._receive(parts)
            return

        if cmd == "SELL":
            self._sell(parts)
            return

        if cmd == "CANCEL":
            self._cancel(parts[1])
            return

        if cmd == "RESERVE":
            self._reserve(parts)
            return

        if cmd == "CONFIRM":
            self._confirm(parts[1])
            return

        if cmd == "RELEASE":
            self._release(parts[1], "RELEASED", "released")
            return

        if cmd == "COUNT":
            self._count(parts[1])
            return

        if cmd == "DUMP":
            self._dump()
            return

        self._event_log.append(f"unknown command: {line}")

    def stock_for(self, sku: str) -> int:
        return self._stock.get(sku, 0)

    def reserved_for(self, sku: str) -> int:
        return self._reserved.get(sku, 0)

    def reservation_status(self, reservation_id: str) -> str | None:
        reservation = self._reservations.get(reservation_id)
        return None if reservation is None else reservation.status

    def order_status(self, order_id: str) -> str | None:
        return self._order_status.get(order_id)

    def cash_balance(self) -> float:
        return self._cash_balance

    def event_log(self) -> list[str]:
        return list(self._event_log)

    def _receive(self, parts: list[str]):
        sku = parts[1]
        qty = int(parts[2].strip())
        unit_cost = float(parts[3].strip())
        self._stock[sku] = self._stock.get(sku, 0) + qty
        self._cash_balance -= qty * unit_cost
        self._event_log.append(f"received {qty} of {sku} at {unit_cost}")

    def _sell(self, parts: list[str]):
        customer, sku, qty = parts[1], parts[2], int(parts[3].strip())
        order_id = f"O{self._next_order_number}"
        self._next_order_number += 1
        self._order_sku[order_id] = sku
        self._order_qty[order_id] = qty
        if self._available_stock(sku) < qty:
            self._order_status[order_id] = "BACKORDER"
            self._event_log.append(f"order {order_id} backordered for {customer} sku={sku} qty={qty}")
            return
        self._stock[sku] = self._stock.get(sku, 0) - qty
        order_total = self._price.get(sku, 0.0) * qty
        self._cash_balance += order_total
        self._order_status[order_id] = "SHIPPED"
        self._event_log.append(f"order {order_id} shipped to {customer} amount={order_total}")

    def _cancel(self, order_id: str):
        status = self._order_status.get(order_id)
        if status is None:
            self._event_log.append(f"cannot cancel {order_id} because it does not exist")
            return
        if status == "BACKORDER":
            self._order_status[order_id] = "CANCELLED"
            self._event_log.append(f"cancelled backorder {order_id}")
            return
        if status == "SHIPPED":
            sku = self._order_sku[order_id]
            qty = self._order_qty.get(order_id, 0)
            self._stock[sku] = self._stock.get(sku, 0) + qty
            self._cash_balance -= self._price.get(sku, 0.0) * qty
            self._order_status[order_id] = "CANCELLED_AFTER_SHIP"
            self._event_log.append(f"cancelled shipped order {order_id} with restock")
            return
        self._event_log.append(f"order {order_id} could not be cancelled from state {status}")

    def _reserve(self, parts: list[str]):
        customer, sku, qty = parts[1], parts[2], int(parts[3].strip())
        minutes = int(parts[4].strip())
        if self._available_stock(sku) < qty:
            self._event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            return
        reservation_id = f"R{self._next_reservation_number}"
        self._next_reservation_number += 1
        expires_at = self._clock() + timedelta(minutes=minutes)
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        self._reservations[reservation_id] = Reservation(customer, sku, qty, expires_at)
        self._order_sku[reservation_id] = sku
        self._order_qty[reservation_id] = qty
        self._event_log.append(f"reservation {reservation_id} created for {customer} sku={sku} qty={qty}")

    def _confirm(self, reservation_id: str):
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            self._event_log.append(f"reservation {reservation_id} does not exist")
            return
        if reservation.status != "ACTIVE":
            self._event_log.append(
                f"reservation {reservation_id} cannot be confirmed from state {reservation.status}"
            )
            return
        self._reserved[reservation.sku] -= reservation.qty
        self._stock[reservation.sku] -= reservation.qty
        order_total = self._price.get(reservation.sku, 0.0) * reservation.qty
        self._cash_balance += order_total
        reservation.status = "SHIPPED"
        self._order_status[reservation_id] = "SHIPPED"
        self._event_log.append(f"reservation {reservation_id} confirmed and shipped amount={order_total}")

    def _release(self, reservation_id: str, new_status: str, action: str):
        reservation = self._reservations.get(reservation_id)
        if reservation is None:
            self._event_log.append(f"reservation {reservation_id} does not exist")
            return
        if reservation.status != "ACTIVE":
            self._event_log.append(
                f"reservation {reservation_id} could not be {action} from state {reservation.status}"
            )
            return
        self._reserved[reservation.sku] -= reservation.qty
        reservation.status = new_status
        self._event_log.append(f"reservation {reservation_id} {action}")

    def _expire_due_reservations(self):
        now = self._clock()
        for reservation_id, reservation in self._reservations.items():
            if reservation.status == "ACTIVE" and reservation.expires_at <= now:
                self._release(reservation_id, "EXPIRED", "expired")

    def _count(self, sku: str):
        on_hand = self._stock.get(sku, 0)
        reserved = self._reserved.get(sku, 0)
        available = on_hand - reserved
        self._event_log.append(f"count {sku} onHand={on_hand} reserved={reserved} available={available}")

    def _dump(self):
        print("---- dump ----")
        print(f"stock={self._stock}")
        print(f"reserved={self._reserved}")
        print(f"orders={self._order_status}")
        print(f"cashBalance={self._cash_balance}")

    def _available_stock(self, sku: str) -> int:
        return self._stock.get(sku, 0) - self._reserved.get(sku, 0)

    def print_end_of_day_report(self):
        shipped = sum(1 for s in self._order_status.values() if s == "SHIPPED")
        backorder = sum(1 for s in self._order_status.values() if s == "BACKORDER")
        cancelled = sum(1 for s in self._order_status.values() if s.startswith("CANCELLED"))
        low_stock = [sku for sku, qty in self._stock.items() if qty < 5]

        print()
        print("==== end of day ====")
        print(f"orders shipped: {shipped}")
        print(f"orders backordered: {backorder}")
        print(f"orders cancelled: {cancelled}")
        print(f"cash balance: {self._cash_balance:.2f}")
        print(f"low stock skus: {low_stock}")
        print()
        print("events:")
        for event in self._event_log:
            print(f" - {event}")
