"""Shared output plumbing for every subcommand: the output formats and the two consoles.

Data goes to `out` (stdout); anything decorative or human-facing goes to `err` (stderr). The
format changes only when the caller asks, never because stdout is a pipe. `emit` is the one place
that chooses between the formats: a command passes its result and a function that builds its
table, and never branches on the format itself.

Why two consoles, and why the format never changes on its own: .claude/skills/python-cli-typer/reference/output.md.
"""

import json
import sys
from collections.abc import Callable
from enum import StrEnum

from pydantic_core import to_jsonable_python
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.text import Text

out = Console()  # data only — stdout
err = Console(stderr=True)  # progress, status, human-facing errors


class OutputFormat(StrEnum):
    """How to render a command result."""

    table = "table"
    json = "json"


def emit[T](
    result: T,
    fmt: OutputFormat,
    build_table: Callable[[T], RenderableType],
    *,
    as_data: Callable[[T], object] = to_jsonable_python,
    console: Console = out,
) -> None:
    """Write a command's result to stdout: what `build_table` returns, or one JSON document.

    `build_table` is the command's own `build_<name>_table`, passed by name. `as_data` turns the
    result into JSON-compatible data; the default takes a pydantic model, a list of them, a
    dataclass or plain values, so only another type passes its own, as `summary.py` passes
    `pl.DataFrame.to_dicts`.

    Every format but `table` is for a machine, and is written with `sys.stdout.write` rather than
    through rich, so no console setting can break it. A new machine format, `yaml` say, is a
    member of `OutputFormat` and one branch here, over the same `data`.

    Args:
        result: What the command produced.
        fmt: The format to write it in.
        build_table: Turns `result` into a rich renderable for the table format.
        as_data: Turns `result` into JSON-compatible data for the other formats.
        console: The console the table is printed to.
    """
    if fmt is OutputFormat.table:
        console.print(build_table(result))
        return
    data = as_data(result)
    sys.stdout.write(f"{json.dumps(data)}\n")


def error_panel(message: str, hint: str | None = None) -> Panel:
    """Return an error as typer draws its own: a red panel titled Error, the hint below.

    Args:
        message: What failed.
        hint: What to try, shown below the message when given.

    Returns:
        A rich panel holding the message and hint.
    """
    text = Text(message)
    if hint:
        text.append("\n")
        text.append("Hint: ", style="bold yellow")
        text.append(hint)
    return Panel(text, title="Error", title_align="left", border_style="red")


def print_error(message: str, hint: str | None = None, console: Console = err) -> None:
    """Print an error for a person: a panel at a terminal, plain lines anywhere else.

    A log or a pipe gets `Error: ...` on one line, never wrapped, so a path in it can be
    copied and a test can match it. The hint says what to try, so give one whenever the fix is
    knowable: the path to check, the flag to pass, the variable to set.

    Args:
        message: What failed.
        hint: What to try, shown after the message when given.
        console: The console to print to, stderr by default.
    """
    if console.is_terminal:
        console.print(error_panel(message, hint))
        return
    console.file.write(f"Error: {message}\n")
    if hint:
        console.file.write(f"Hint: {hint}\n")
