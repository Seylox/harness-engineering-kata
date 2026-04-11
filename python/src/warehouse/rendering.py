from __future__ import annotations

from warehouse.snapshots import WarehouseSnapshot


class WarehouseRenderer:
    def render_dump(self, snapshot: WarehouseSnapshot) -> str:
        return "\n".join(
            [
                "---- dump ----",
                f"stock={snapshot.stock}",
                f"reserved={snapshot.reserved}",
                f"orders={self._order_statuses(snapshot)}",
                f"cashBalance={snapshot.cash_balance}",
            ]
        )

    def render_end_of_day_report(self, snapshot: WarehouseSnapshot) -> str:
        lines = [
            "",
            "==== end of day ====",
            f"orders shipped: {self._count_orders(snapshot, 'SHIPPED')}",
            f"orders backordered: {self._count_orders(snapshot, 'BACKORDER')}",
            f"orders cancelled: {self._count_cancelled(snapshot)}",
            f"cash balance: {snapshot.cash_balance:.2f}",
            f"low stock skus: {self._low_stock(snapshot)}",
            "",
            "events:",
        ]
        return "\n".join([*lines, *self._events(snapshot)])

    def _order_statuses(self, snapshot: WarehouseSnapshot) -> dict[str, str]:
        return {order_id: order.status for order_id, order in snapshot.orders.items()}

    def _count_orders(self, snapshot: WarehouseSnapshot, status: str) -> int:
        return sum(1 for order in snapshot.orders.values() if order.status == status)

    def _count_cancelled(self, snapshot: WarehouseSnapshot) -> int:
        return sum(1 for order in snapshot.orders.values() if order.status.startswith("CANCELLED"))

    def _low_stock(self, snapshot: WarehouseSnapshot) -> list[str]:
        return [sku for sku, qty in snapshot.stock.items() if qty < 5]

    def _events(self, snapshot: WarehouseSnapshot) -> list[str]:
        return [f" - {event}" for event in snapshot.event_log]
