"""How a result is written, as a table or as JSON, and how an error is printed.

An error is a panel for a person at a terminal, and whole lines for a log or a pipe.
"""

import io
import json

import pytest
from pydantic import BaseModel
from rich.console import Console
from rich.table import Table

from python_canary_cli_typer.output import OutputFormat, emit, print_error

LONG_PATH = "/var/lib/tool/a/deliberately/long/path/to/some/config/file.yaml" * 2


def _console(*, terminal: bool) -> tuple[Console, io.StringIO]:
    """Return a console writing to a buffer, as a terminal or not, 60 columns wide."""
    buffer = io.StringIO()
    console = Console(file=buffer, force_terminal=terminal, width=60, color_system=None)
    return console, buffer


class Pair(BaseModel):
    """A result to emit."""

    key: str
    value: int


PAIRS = [Pair(key="a", value=1), Pair(key="b", value=2)]


def _pairs_table(pairs: list[Pair]) -> Table:
    """The table builder a command would pass to `emit`."""
    table = Table("Key", "Value")
    for pair in pairs:
        table.add_row(pair.key, str(pair.value))
    return table


def _keys_only(pairs: list[Pair]) -> list[str]:
    """An `as_data` for a result the default cannot convert."""
    return [pair.key for pair in pairs]


def test_a_table_goes_to_the_console_and_nothing_else_to_stdout(
    capsys: pytest.CaptureFixture[str],
) -> None:
    console, buffer = _console(terminal=False)
    emit(PAIRS, OutputFormat.table, _pairs_table, console=console)
    assert "Key" in buffer.getvalue()
    assert not capsys.readouterr().out


def test_json_is_written_to_stdout_never_through_the_console(
    capsys: pytest.CaptureFixture[str],
) -> None:
    console, buffer = _console(terminal=True)
    emit(PAIRS, OutputFormat.json, _pairs_table, console=console)
    assert json.loads(capsys.readouterr().out) == [
        {"key": "a", "value": 1},
        {"key": "b", "value": 2},
    ]
    assert not buffer.getvalue()


def test_as_data_shapes_the_json(capsys: pytest.CaptureFixture[str]) -> None:
    emit(PAIRS, OutputFormat.json, _pairs_table, as_data=_keys_only)
    assert capsys.readouterr().out == '["a", "b"]\n'


def test_at_a_terminal_an_error_is_a_panel_with_its_hint() -> None:
    console, buffer = _console(terminal=True)
    print_error("nothing accepts connections on port 1", "check the port", console=console)
    lines = buffer.getvalue().splitlines()
    assert "Error" in lines[0]
    assert "nothing accepts connections on port 1" in lines[1]
    assert "Hint: check the port" in lines[2]
    assert len({len(line) for line in lines}) == 1, "a panel's lines are all one width"


def test_elsewhere_an_error_is_plain_lines_never_wrapped() -> None:
    console, buffer = _console(terminal=False)
    print_error(f"{LONG_PATH} is not readable", "check its permissions", console=console)
    assert buffer.getvalue() == f"Error: {LONG_PATH} is not readable\nHint: check its permissions\n"


def test_an_error_needs_no_hint() -> None:
    console, buffer = _console(terminal=False)
    print_error("config.yaml is not valid", console=console)
    assert buffer.getvalue() == "Error: config.yaml is not valid\n"
