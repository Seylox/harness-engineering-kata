from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ReceiveCommand:
    sku: str
    qty: int
    unit_cost: float


@dataclass(frozen=True)
class SellCommand:
    customer: str
    sku: str
    qty: int


@dataclass(frozen=True)
class CancelCommand:
    order_id: str


@dataclass(frozen=True)
class CountCommand:
    sku: str


@dataclass(frozen=True)
class DumpCommand:
    pass


@dataclass(frozen=True)
class ReserveCommand:
    customer: str
    sku: str
    qty: int
    minutes: int


@dataclass(frozen=True)
class ConfirmCommand:
    reservation_id: str


@dataclass(frozen=True)
class ReleaseCommand:
    reservation_id: str


@dataclass(frozen=True)
class InvalidCommand:
    line: str


Command = (
    ReceiveCommand
    | SellCommand
    | CancelCommand
    | CountCommand
    | DumpCommand
    | ReserveCommand
    | ConfirmCommand
    | ReleaseCommand
    | InvalidCommand
)


def parse_command(line: str) -> Command:
    parts = [part.strip() for part in line.split(";")]
    parser = _PARSERS.get(parts[0])
    if parser is None:
        return InvalidCommand(line=line)
    return parser(parts, line)


def _parse_recv(parts: list[str], line: str) -> Command:
    if len(parts) != _RECV_PARTS:
        return InvalidCommand(line=line)
    qty = _parse_int(parts[_RECV_QTY_INDEX])
    unit_cost = _parse_float(parts[_RECV_COST_INDEX])
    if qty is None or unit_cost is None:
        return InvalidCommand(line=line)
    return ReceiveCommand(sku=parts[1], qty=qty, unit_cost=unit_cost)


def _parse_sell(parts: list[str], line: str) -> Command:
    if len(parts) != _SELL_PARTS:
        return InvalidCommand(line=line)
    qty = _parse_int(parts[_SELL_QTY_INDEX])
    if qty is None:
        return InvalidCommand(line=line)
    return SellCommand(customer=parts[1], sku=parts[2], qty=qty)


def _parse_cancel(parts: list[str], line: str) -> Command:
    if len(parts) != _CANCEL_PARTS:
        return InvalidCommand(line=line)
    return CancelCommand(order_id=parts[1])


def _parse_count(parts: list[str], line: str) -> Command:
    if len(parts) != _COUNT_PARTS:
        return InvalidCommand(line=line)
    return CountCommand(sku=parts[1])


def _parse_dump(parts: list[str], line: str) -> Command:
    return DumpCommand() if len(parts) == _DUMP_PARTS else InvalidCommand(line=line)


def _parse_reserve(parts: list[str], line: str) -> Command:
    if len(parts) != _RESERVE_PARTS:
        return InvalidCommand(line=line)
    qty = _parse_int(parts[_RESERVE_QTY_INDEX])
    minutes = _parse_int(parts[_RESERVE_MINUTES_INDEX])
    if qty is None or minutes is None:
        return InvalidCommand(line=line)
    return ReserveCommand(customer=parts[1], sku=parts[2], qty=qty, minutes=minutes)


def _parse_confirm(parts: list[str], line: str) -> Command:
    if len(parts) != _CONFIRM_PARTS:
        return InvalidCommand(line=line)
    return ConfirmCommand(reservation_id=parts[1])


def _parse_release(parts: list[str], line: str) -> Command:
    if len(parts) != _RELEASE_PARTS:
        return InvalidCommand(line=line)
    return ReleaseCommand(reservation_id=parts[1])


def _parse_int(value: str) -> int | None:
    try:
        return int(value)
    except ValueError:
        return None


def _parse_float(value: str) -> float | None:
    try:
        return float(value)
    except ValueError:
        return None


_RECV_PARTS = 4
_SELL_PARTS = 4
_CANCEL_PARTS = 2
_COUNT_PARTS = 2
_DUMP_PARTS = 1
_RESERVE_PARTS = 5
_CONFIRM_PARTS = 2
_RELEASE_PARTS = 2
_RECV_QTY_INDEX = 2
_RECV_COST_INDEX = 3
_SELL_QTY_INDEX = 3
_RESERVE_QTY_INDEX = 3
_RESERVE_MINUTES_INDEX = 4
_PARSERS = {
    "RECV": _parse_recv,
    "SELL": _parse_sell,
    "CANCEL": _parse_cancel,
    "COUNT": _parse_count,
    "DUMP": _parse_dump,
    "RESERVE": _parse_reserve,
    "CONFIRM": _parse_confirm,
    "RELEASE": _parse_release,
}
