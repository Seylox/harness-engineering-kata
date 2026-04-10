from src.warehouse.state import Reservation, WarehouseState


def available_stock(state: WarehouseState, sku: str) -> int:
    return state.stock.get(sku, 0) - state.reserved.get(sku, 0)


def change_reserved(state: WarehouseState, sku: str, delta: int):
    state.reserved[sku] = state.reserved.get(sku, 0) + delta


def next_order_id(state: WarehouseState) -> str:
    order_id = f"O{state.next_order_number}"
    state.next_order_number += 1
    return order_id


def ship_order(
    state: WarehouseState,
    order_id: str,
    customer: str,
    sku: str,
    qty: int,
):
    total = state.price.get(sku, 0.0) * qty
    state.stock[sku] = state.stock.get(sku, 0) - qty
    state.cash_balance += total
    state.order_status[order_id] = "SHIPPED"
    state.event_log.append(f"order {order_id} shipped to {customer} amount={total}")


def restock_order(state: WarehouseState, order_id: str):
    sku = state.order_sku[order_id]
    qty = state.order_qty.get(order_id, 0)
    state.stock[sku] = state.stock.get(sku, 0) + qty
    state.cash_balance -= state.price.get(sku, 0.0) * qty
    state.order_status[order_id] = "CANCELLED_AFTER_SHIP"
    state.event_log.append(f"cancelled shipped order {order_id} with restock")


def close_reservation(state: WarehouseState, reservation: Reservation, status: str, action: str):
    change_reserved(state, reservation.sku, -reservation.qty)
    reservation.status = status
    state.event_log.append(f"reservation {reservation.reservation_id} {action}")
