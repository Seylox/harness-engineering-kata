from datetime import datetime, timedelta


class WarehouseDeskApp:
    def __init__(self):
        self._stock: dict[str, int] = {}
        self._reserved: dict[str, int] = {}
        self._price: dict[str, float] = {}
        self._order_status: dict[str, str] = {}
        self._order_sku: dict[str, str] = {}
        self._order_qty: dict[str, int] = {}
        self._reservations: dict[str, dict[str, object]] = {}
        self._event_log: list[str] = []
        self._cash_balance: float = 0.0
        self._next_order_number: int = 1001
        self._next_reservation_number: int = 2001
        self._last_reservation_id: str | None = None
        self._now_provider = datetime.now

    def seed_data(self):
        self._stock = {"PEN-BLACK": 40, "PEN-BLUE": 25, "NOTE-A5": 15, "STAPLER": 4}
        self._reserved = {"PEN-BLACK": 0, "PEN-BLUE": 0, "NOTE-A5": 0, "STAPLER": 0}
        self._price = {"PEN-BLACK": 1.5, "PEN-BLUE": 1.6, "NOTE-A5": 4.0, "STAPLER": 12.0}
        self._cash_balance = 300.0
        self._next_order_number = 1001
        self._next_reservation_number = 2001
        self._last_reservation_id = None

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
        parts = line.split(";")
        cmd = parts[0]

        if cmd == "RECV":
            self._receive_stock(parts)
            return

        if cmd == "SELL":
            self._sell_stock(parts)
            return

        if cmd == "RESERVE":
            self._reserve_stock(parts)
            return

        if cmd == "CONFIRM":
            self._confirm_reservation(parts[1])
            return

        if cmd == "RELEASE":
            self._release_reservation(parts[1], "RELEASED")
            return

        if cmd == "CANCEL":
            self._cancel_order(parts[1])
            return

        if cmd == "COUNT":
            self._count_stock(parts[1])
            return

        if cmd == "DUMP":
            self._dump_state()
            return

        self._event_log.append(f"unknown command: {line}")

    def _receive_stock(self, parts: list[str]):
        sku, qty, unit_cost = parts[1], int(parts[2].strip()), float(parts[3].strip())
        self._stock[sku] = self._stock.get(sku, 0) + qty
        self._cash_balance -= qty * unit_cost
        self._event_log.append(f"received {qty} of {sku} at {unit_cost}")

    def _sell_stock(self, parts: list[str]):
        customer, sku, qty = parts[1], parts[2], int(parts[3].strip())
        order_id = self._next_order_id()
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

    def _reserve_stock(self, parts: list[str]):
        customer, sku = parts[1], parts[2]
        qty, minutes = int(parts[3].strip()), int(parts[4].strip())
        if self._available_stock(sku) < qty:
            self._event_log.append(f"reservation rejected for {customer} sku={sku} qty={qty}")
            self._last_reservation_id = None
            return

        reservation_id = self._next_reservation_id()
        self._reserved[sku] = self._reserved.get(sku, 0) + qty
        self._reservations[reservation_id] = {
            "customer": customer,
            "sku": sku,
            "qty": qty,
            "expires_at": self._now_provider() + timedelta(minutes=minutes),
            "status": "ACTIVE",
        }
        self._last_reservation_id = reservation_id
        self._event_log.append(
            f"reservation {reservation_id} created for {customer} sku={sku} qty={qty}"
        )

    def _confirm_reservation(self, reservation_id: str):
        reservation = self._active_reservation(reservation_id, "confirmed")
        if reservation is None:
            return

        sku = str(reservation["sku"])
        qty = int(reservation["qty"])
        customer = str(reservation["customer"])
        self._release_reserved_stock(sku, qty)
        self._stock[sku] = self._stock.get(sku, 0) - qty
        reservation["status"] = "CONFIRMED"
        order_id = self._next_order_id()
        self._order_sku[order_id] = sku
        self._order_qty[order_id] = qty
        self._order_status[order_id] = "SHIPPED"
        self._cash_balance += self._price.get(sku, 0.0) * qty
        self._event_log.append(
            f"reservation {reservation_id} confirmed as order {order_id} for {customer}"
        )

    def _release_reservation(self, reservation_id: str, status: str):
        reservation = self._active_reservation(reservation_id, "released")
        if reservation is None:
            return

        sku = str(reservation["sku"])
        qty = int(reservation["qty"])
        self._release_reserved_stock(sku, qty)
        reservation["status"] = status
        self._event_log.append(f"reservation {reservation_id} {status.lower()}")

    def _cancel_order(self, order_id: str):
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

    def _count_stock(self, sku: str):
        on_hand = self._stock.get(sku, 0)
        reserved = self._reserved.get(sku, 0)
        available = on_hand - reserved
        self._event_log.append(f"count {sku} onHand={on_hand} reserved={reserved} available={available}")

    def _dump_state(self):
        print("---- dump ----")
        print(f"stock={self._stock}")
        print(f"reserved={self._reserved}")
        print(f"orders={self._order_status}")
        print(f"cashBalance={self._cash_balance}")

    def _next_order_id(self) -> str:
        order_id = f"O{self._next_order_number}"
        self._next_order_number += 1
        return order_id

    def _next_reservation_id(self) -> str:
        reservation_id = f"R{self._next_reservation_number}"
        self._next_reservation_number += 1
        return reservation_id

    def _available_stock(self, sku: str) -> int:
        return self._stock.get(sku, 0) - self._reserved.get(sku, 0)

    def _active_reservation(self, reservation_id: str, action: str) -> dict[str, object] | None:
        reservation = self._reservations.get(reservation_id)
        if reservation is None or reservation["status"] != "ACTIVE":
            self._event_log.append(f"reservation {reservation_id} cannot be {action}")
            return None
        return reservation

    def _release_reserved_stock(self, sku: str, qty: int):
        self._reserved[sku] = self._reserved.get(sku, 0) - qty

    def _expire_reservations(self):
        now = self._now_provider()
        for reservation_id, reservation in self._reservations.items():
            if reservation["status"] != "ACTIVE":
                continue
            if reservation["expires_at"] > now:
                continue
            sku = str(reservation["sku"])
            qty = int(reservation["qty"])
            self._release_reserved_stock(sku, qty)
            reservation["status"] = "EXPIRED"
            self._event_log.append(f"reservation {reservation_id} expired")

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
