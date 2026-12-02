"""The exit codes, and the one exception a command raises to fail.

A command never picks an exit code itself. It raises `CliError` with a message, a hint when the
fix is knowable, and an exit code if not `FAILURE`; `cli.main` logs the cause at debug, prints the
message and hint through `print_error`, and returns the code:

    except OSError as exc:
        msg = f"could not read {path}: {exc}"
        raise CliError(msg, hint="check the path and its permissions") from exc

| Code | Name | Meaning |
|---|---|---|
| 0 | `OK` | success, including a bare invocation that prints help |
| 1 | `FAILURE` | runtime failure: network down, file missing, bad response; stdout is empty |
| 2 | `USAGE` | usage error: unknown flag, bad argument, invalid setting |
| 3 | `PARTIAL` | partial failure: stdout holds the part that succeeded, stderr says what did not |

typer raises usage errors itself while parsing; `USAGE` is for one found later, such as a setting
that fails validation (`config.SettingsError`).
"""

OK = 0
FAILURE = 1
USAGE = 2
PARTIAL = 3


class CliError(Exception):
    """A failure a command reports to the person running it, and the code the process exits with.

    `message` says what failed, naming the value or path involved; `hint` says what to try.
    """

    def __init__(self, message: str, *, hint: str | None = None, exit_code: int = FAILURE) -> None:
        """Record the message, the hint and the exit code.

        Args:
            message: What failed, naming the value or path involved.
            hint: What to try, if the fix is knowable.
            exit_code: The code the process exits with.
        """
        super().__init__(message)
        self.message = message
        self.hint = hint
        self.exit_code = exit_code
