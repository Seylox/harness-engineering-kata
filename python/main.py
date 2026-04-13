import argparse

from src.warehouse.warehouse_desk_app import WarehouseDeskApp


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the warehouse desk app")
    parser.add_argument(
        "--command",
        action="append",
        default=[],
        help="Process a single command; may be passed multiple times",
    )
    parser.add_argument(
        "--commands-file",
        help="Read commands from a file, one command per line",
    )
    return parser


def load_commands(command_args: list[str], commands_file: str | None) -> list[str]:
    commands = list(command_args)
    if commands_file is None:
        return commands
    with open(commands_file, encoding="utf-8") as handle:
        file_commands = [line.strip() for line in handle if line.strip() and not line.startswith("#")]
    commands.extend(file_commands)
    return commands


def build_app() -> WarehouseDeskApp:
    app = WarehouseDeskApp()
    app.seed_data()
    return app


def run_commands(commands: list[str]) -> None:
    app = build_app()
    for command in commands:
        app.process_line(command)
    app.print_end_of_day_report()


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    commands = load_commands(args.command, args.commands_file)
    if commands:
        run_commands(commands)
        return
    build_app().run_demo_day()


if __name__ == "__main__":
    main()
