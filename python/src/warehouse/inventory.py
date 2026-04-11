from __future__ import annotations

from dataclasses import dataclass, field


ZERO_PRICE = float()


@dataclass
class Inventory:
    stock_by_sku: dict[str, int] = field(default_factory=dict)
    reserved_by_sku: dict[str, int] = field(default_factory=dict)
    price_by_sku: dict[str, float] = field(default_factory=dict)

    def available_quantity(self, sku: str) -> int:
        on_hand = self.stock_by_sku.get(sku, 0)
        reserved = self.reserved_by_sku.get(sku, 0)
        return on_hand - reserved

    def receive(self, sku: str, qty: int) -> None:
        self.stock_by_sku[sku] = self.stock_by_sku.get(sku, 0) + qty
        self.reserved_by_sku.setdefault(sku, 0)

    def ship(self, sku: str, qty: int) -> None:
        self.stock_by_sku[sku] = self.stock_by_sku.get(sku, 0) - qty

    def restock(self, sku: str, qty: int) -> None:
        self.stock_by_sku[sku] = self.stock_by_sku.get(sku, 0) + qty

    def reserve(self, sku: str, qty: int) -> bool:
        if self.available_quantity(sku) < qty:
            return False
        self.reserved_by_sku[sku] = self.reserved_by_sku.get(sku, 0) + qty
        return True

    def release(self, sku: str, qty: int) -> None:
        self.reserved_by_sku[sku] = self.reserved_by_sku.get(sku, 0) - qty

    def unit_price(self, sku: str) -> float:
        return self.price_by_sku.get(sku, ZERO_PRICE)
