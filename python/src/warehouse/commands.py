from dataclasses import dataclass


class CommandError(ValueError):
    pass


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
class DumpCommand:
    pass


def parse_command(line: str):
    parts = [part.strip() for part in line.split(";")]
    command = parts[0] if parts else ""
    expected_sizes = {
        "RECV": 4,
        "SELL": 4,
        "CANCEL": 2,
        "COUNT": 2,
        "DUMP": 1,
        "RESERVE": 5,
        "CONFIRM": 2,
        "RELEASE": 2,
    }

    if command not in expected_sizes:
        raise CommandError(f"unknown command: {line}")
    if len(parts) != expected_sizes[command]:
        raise CommandError(f"invalid command: {line}")

    if command == "RECV":
        return ReceiveCommand(parts[1], _parse_int(parts[2], line), _parse_float(parts[3], line))
    if command == "SELL":
        return SellCommand(parts[1], parts[2], _parse_int(parts[3], line))
    if command == "CANCEL":
        return CancelCommand(parts[1])
    if command == "COUNT":
        return CountCommand(parts[1])
    if command == "RESERVE":
        return ReserveCommand(parts[1], parts[2], _parse_int(parts[3], line), _parse_int(parts[4], line))
    if command == "CONFIRM":
        return ConfirmCommand(parts[1])
    if command == "RELEASE":
        return ReleaseCommand(parts[1])
    return DumpCommand()


def _parse_int(value: str, line: str) -> int:
    try:
        return int(value)
    except ValueError as error:
        raise CommandError(f"invalid command: {line}") from error


def _parse_float(value: str, line: str) -> float:
    try:
        return float(value)
    except ValueError as error:
        raise CommandError(f"invalid command: {line}") from error
