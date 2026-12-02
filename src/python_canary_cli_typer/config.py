"""The tool's identity and its resolved configuration.

Every setting resolves in one order: command-line flag, then environment variable, then the YAML
config file (`config_file.py`), then the field default. pydantic-settings does the merge;
`load_settings` passes only the flags actually given. Every caller passes the global flags whole,
as one `GlobalOptions`, so a global option added there reaches every command with no edit to any
of them. Why it is built this way: .claude/skills/python-cli-typer/reference/configuration.md.

Each field reads `TDF_CLI_<FIELD>`, so `output` is
`TDF_CLI_OUTPUT`. To add a setting, follow "Recipe: add a
setting" in the python-cli-typer skill; the wiring tests at the end of `tests/test_config.py` fail,
naming the missed step, until it is done. A credential follows "Recipe: add a secret setting"
instead: typed `SecretStr`, never a flag, and masked everywhere it is shown. A setting too
structured for a flag, such as a mapping of models, follows "Recipe: add a file-only setting" and is
named in `FILE_ONLY_FIELDS`. Every field is also read from the config file under its own name, with
no further edit.

No `.env` file is read, so a stray file in the working directory cannot change a test's outcome.
To opt in, add `env_file=".env"` to `model_config` and return `dotenv_settings` after
`env_settings` from `settings_customise_sources`.
"""

import dataclasses
import functools
from pathlib import Path
from typing import TypedDict, get_args

from pydantic import Field, SecretStr, ValidationError
from pydantic_core import ErrorDetails
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

from .config_file import ConfigFileError, ConfigFileSource, default_config_path
from .errors import USAGE, CliError
from .output import OutputFormat

PROG_NAME = "tdf-cli"
DIST_NAME = "python-canary-cli-typer"
ENV_PREFIX = "TDF_CLI_"
# Settings too structured for a flag, such as a mapping of models: set in the config file only.
# Like a secret, each takes no flag, no `_Overrides` key and no `load_settings` keyword.
FILE_ONLY_FIELDS: tuple[str, ...] = ()


class SettingsError(CliError):
    """A setting failed validation, or the config file could not be read. The message says where.

    A usage error, exit 2: the caller set the value, by flag, variable or file.
    """

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        """Record the message and hint; the exit code is always `USAGE`.

        Args:
            message: What failed, naming the value or file involved.
            hint: What to try, if the fix is knowable.
        """
        super().__init__(message, hint=hint, exit_code=USAGE)


class _Overrides(TypedDict, total=False):
    """The flags actually given. A key is present only when its flag was."""

    verbose: bool
    config: Path
    output: OutputFormat


class Settings(BaseSettings):
    """Every setting this tool reads, validated once at the boundary."""

    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, frozen=True, extra="forbid")

    verbose: bool = False
    config: Path = Field(default_factory=functools.partial(default_config_path, PROG_NAME))
    output: OutputFormat = OutputFormat.table

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Read flags, then the environment, then the config file; skip `.env` and secrets dirs.

        Args:
            settings_cls: The settings class the sources are for.
            init_settings: The source of the flags passed to the constructor.
            env_settings: The source of the environment variables.
            dotenv_settings: Unused: no `.env` file is read.
            file_secret_settings: Unused: no secrets directory is read.

        Returns:
            The sources in priority order: flags, environment, config file.
        """
        del dotenv_settings, file_secret_settings
        config_file = ConfigFileSource(settings_cls, default=default_config_path(PROG_NAME))
        return init_settings, env_settings, config_file


def secret_fields() -> list[str]:
    """Return the settings typed `SecretStr`, which take no flag and are masked wherever shown.

    Returns:
        The field names, in declaration order.
    """
    names: list[str] = []
    for name, info in Settings.model_fields.items():
        if info.annotation is SecretStr or SecretStr in get_args(info.annotation):
            names.append(name)
    return names


def env_var(field: str) -> str:
    """Return the environment variable that sets `field`, e.g. `output` -> `<PREFIX>_OUTPUT`.

    Args:
        field: The name of a setting.

    Returns:
        The variable's name: the prefix, then the field name in upper case.
    """
    return f"{ENV_PREFIX}{field.upper()}"


def _describe(error: ErrorDetails, file_only: tuple[str, ...]) -> str:
    """Render one validation error as `field=value (--flag, VAR or the config file): reason`.

    A secret's value is masked, and it is offered no flag, since it has none. A setting named in
    `file_only` (the caller passes `FILE_ONLY_FIELDS`) names the key inside it that failed, such as
    `profiles.home.path`.

    Args:
        error: One entry of a `ValidationError`'s `errors()`.
        file_only: The names of the settings that can be set in the config file only.

    Returns:
        One line naming the field, the rejected value, where it can be set and the reason.
    """
    field = str(error["loc"][0]) if error["loc"] else "settings"
    if field in file_only:
        where = ".".join(str(part) for part in error["loc"])
        return f"{where}={error['input']!r} (the config file): {error['msg']}"
    if field in secret_fields():
        return f"{field}='**********' ({env_var(field)} or the config file): {error['msg']}"
    flag = f"--{field.replace('_', '-')}"
    sources = f"{flag}, {env_var(field)} or the config file"
    return f"{field}={error['input']!r} ({sources}): {error['msg']}"


@dataclasses.dataclass(frozen=True)
class GlobalOptions:
    """The global flags as given on the command line; `None` means not given.

    The app callback builds it and stores it on the context; each command passes it, whole, to
    `load_settings`. A global option is a field here, never a `load_settings` keyword.
    """

    verbose: bool | None = None
    config: Path | None = None


def _global_overrides(options: GlobalOptions) -> _Overrides:
    """Return the global flags that were given, as overrides.

    Apart from `load_settings`, which adds the command's own flags, so neither function grows past
    the complexity limit as settings are added.

    Returns:
        A mapping holding only the global flags that were not `None`.
    """
    given: _Overrides = {}
    verbose = options.verbose
    if verbose is not None:
        given["verbose"] = verbose
    config = options.config
    if config is not None:
        given["config"] = config
    return given


def load_settings(
    options: GlobalOptions,
    *,
    output: OutputFormat | None = None,
) -> Settings:
    """Resolve settings from the given flags, then the environment, the config file and the defaults.

    `options` is required, so a command cannot drop the global flags by omission: pass
    `global_options(ctx)`, or `GlobalOptions()` where there is no command line. A keyword or field
    left as `None` was not given and does not override anything.

    Args:
        options: The global flags as given on the command line.
        output: The command's own `--output` flag, or `None` when not given.

    Returns:
        The validated, frozen settings.

    Raises:
        SettingsError: When a value fails validation or the config file cannot be read.
    """
    given = _global_overrides(options)
    if output is not None:
        given["output"] = output
    try:
        return Settings(**given)
    except ValidationError as exc:
        problems = "; ".join(_describe(error, FILE_ONLY_FIELDS) for error in exc.errors())
        msg = f"invalid configuration: {problems}"
        raise SettingsError(msg) from exc
    except ConfigFileError as exc:
        msg = f"invalid configuration: {exc}"
        raise SettingsError(msg) from exc


if __name__ == "__main__":
    load_settings(GlobalOptions())
