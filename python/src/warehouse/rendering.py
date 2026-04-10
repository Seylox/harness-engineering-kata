from src.warehouse.models import EndOfDaySnapshot, REPORT_SEPARATOR, WarehouseSnapshot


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
