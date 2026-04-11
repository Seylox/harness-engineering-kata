from __future__ import annotations

from .models import EndOfDayReport, WarehouseSnapshot


def render_dump(snapshot: WarehouseSnapshot) -> list[str]:
    return [
        "---- dump ----",
        f"stock={snapshot.stock}",
        f"reserved={snapshot.reserved}",
        f"orders={snapshot.orders}",
        f"reservations={snapshot.reservations}",
        f"cashBalance={snapshot.cash_balance}",
    ]


def render_end_of_day_report(report: EndOfDayReport) -> list[str]:
    lines = [
        "",
        "==== end of day ====",
        f"orders shipped: {report.shipped}",
        f"orders backordered: {report.backorder}",
        f"orders cancelled: {report.cancelled}",
        f"cash balance: {report.cash_balance:.2f}",
        f"low stock skus: {report.low_stock}",
        "",
        "events:",
    ]
    return lines + [f" - {event}" for event in report.events]
