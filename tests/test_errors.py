"""`CliError` and its exit codes, and `main` reporting one."""

import pytest

from python_canary_cli_typer.cli import main
from python_canary_cli_typer.config import SettingsError, env_var
from python_canary_cli_typer.errors import FAILURE, PARTIAL, USAGE, CliError


def test_a_cli_error_is_a_runtime_failure_with_no_hint_by_default() -> None:
    error = CliError("could not read x.csv")
    assert (error.message, error.hint, error.exit_code) == ("could not read x.csv", None, FAILURE)


def test_a_cli_error_carries_its_hint_and_code() -> None:
    error = CliError("1 of 2 failed", hint="see stdout", exit_code=PARTIAL)
    assert (error.hint, error.exit_code) == ("see stdout", PARTIAL)


def test_a_settings_error_is_a_usage_error() -> None:
    assert SettingsError("invalid configuration").exit_code == USAGE


def test_main_prints_the_error_on_stderr_and_returns_its_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A `SettingsError` from the callback, before logging is configured, as one line on stderr."""
    monkeypatch.setenv(env_var("output"), "yaml")
    assert main(["about"]) == USAGE
    captured = capsys.readouterr()
    assert not captured.out
    assert captured.err.startswith("Error: invalid configuration: output='yaml' ")
    assert captured.err.count("\n") == 1, "the debug log of the cause leaked without -v"
