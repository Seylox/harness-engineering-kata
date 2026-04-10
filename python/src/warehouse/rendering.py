from .models import CountSnapshot, EndOfDaySnapshot, WarehouseSnapshot


def render_dump(snapshot: WarehouseSnapshot) -> str:
    lines = [
        "---- dump ----",
        f"stock={snapshot.stock}",
        f"reserved={snapshot.reserved}",
        f"orders={snapshot.orders}",
        f"reservations={snapshot.reservations}",
        f"cashBalance={snapshot.cash_balance}",
    ]
    return "\n".join(lines)


def render_count(snapshot: CountSnapshot) -> str:
    return (
        f"count {snapshot.sku} onHand={snapshot.on_hand} "
        f"reserved={snapshot.reserved} available={snapshot.available}"
    )


def render_end_of_day(snapshot: EndOfDaySnapshot) -> str:
    lines = [
        "",
        "==== end of day ====",
        f"orders shipped: {snapshot.shipped}",
        f"orders backordered: {snapshot.backorder}",
        f"orders cancelled: {snapshot.cancelled}",
        f"cash balance: {snapshot.cash_balance:.2f}",
        f"low stock skus: {snapshot.low_stock}",
        "",
        "events:",
    ]
    lines.extend(f" - {event}" for event in snapshot.event_log)
    return "\n".join(lines)
