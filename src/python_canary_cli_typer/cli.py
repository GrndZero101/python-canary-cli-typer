"""Single entry point: the app, its global options, and every subcommand.

    tdf-cli about
    tdf-cli -v about --output json
    TDF_CLI_OUTPUT=json tdf-cli about
    tdf-cli weather cleve

`about` is a placeholder. Add a command by writing it in its own module as a plain function and
registering it here by reference, beside `about` — "Recipe: add a command" in the
python-cli-typer skill. Shell completion is emitted rather than installed:

    _TDF_CLI_COMPLETE=source_zsh tdf-cli > "${ZDOTDIR:-$HOME}/completions/_tdf-cli"

Why `add_completion=False`: .claude/skills/python-cli-typer/reference/completion.md.
Why the script is never `cli`: .claude/skills/python-cli-typer/reference/typer.md.
"""

import sys

import typer
from loguru import logger
from typer.completion import completion_init

from .about import about_command
from .config import PROG_NAME, GlobalOptions, load_settings
from .errors import CliError
from .logging_setup import configure_logging
from .options import ConfigOption, VerboseOption, VersionOption
from .output import print_error
from .typer_entrypoint import run_app
from .weather import weather

app = typer.Typer(add_completion=False, no_args_is_help=True)
app.command("about")(about_command)
app.command("weather")(weather)


@app.callback()
def configure(
    ctx: typer.Context,
    *,
    verbose: VerboseOption = None,
    config: ConfigOption = None,
    # Acted on by its eager callback before this body runs, so it is never read here.
    version: VersionOption = False,  # ruff: ignore[unused-function-parameter]
) -> None:
    """Global options go before the command name."""
    options = GlobalOptions(verbose=verbose, config=config)
    settings = load_settings(options)
    configure_logging(verbose=settings.verbose)
    ctx.obj = options


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns an exit code; never calls sys.exit itself.

    A command fails by raising `CliError` (`errors.py`); this is the one place that reports it.

    Args:
        argv: The arguments after the program name, or `None` to read `sys.argv`.

    Returns:
        The process exit code: 0 on success, or the failing `CliError`'s code.
    """
    # With add_completion=False typer never registers its shells, so `source_<shell>` would answer
    # "Shell <shell> not supported" for every shell. Registering them is idempotent.
    completion_init()
    # Until the callback reconfigures it, loguru's default sink would print every debug line.
    configure_logging()
    try:
        return run_app(app, argv, prog_name=PROG_NAME)
    except CliError as exc:
        # The traceback, and the cause it was raised from, are shown with -v.
        logger.opt(exception=exc).debug("{} failed", PROG_NAME)
        print_error(exc.message, hint=exc.hint)
        return exc.exit_code


if __name__ == "__main__":
    sys.exit(main())
