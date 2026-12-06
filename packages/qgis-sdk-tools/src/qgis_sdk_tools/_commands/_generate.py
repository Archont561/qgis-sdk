"""``qgis-sdk generate algorithms``."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer
from qgis_sdk._published import REQUIRED, published
from qgis_sdk.models import Catalogue
from qgis_sdk.processing.codegen import render_wrappers

from qgis_sdk_tools._commands._app import generate_app
from qgis_sdk_tools.cli import CliRuntime
from qgis_sdk_tools.devtools import (
    QgisSdkQgisNotFoundError,
    find_qgis_install,
)
from qgis_sdk_tools.processing import (
    GeneratedFiles,
    QgisSdkProcessingGenerateError,
    read_host_catalogue,
    write_files,
)

_PathArg = Annotated[
    Path,
    typer.Argument(
        help="The `algorithms` package directory to write or check "
        "(its `__init__.py` and `_<n>` chunks)."
    ),
]
_ProviderOpt = Annotated[
    list[str] | None,
    typer.Option(
        "--provider",
        help="Provider id to emit wrappers for (repeatable); default: every "
        "provider in the catalogue.",
    ),
]
_CatalogueOpt = Annotated[
    Path | None,
    typer.Option(
        help="Catalogue JSON a reader already wrote; skips the QGIS subprocess."
    ),
]
_CheckOpt = Annotated[
    bool, typer.Option(help="Fail when any file differs from a fresh generation.")
]
_PrefixOpt = Annotated[
    Path | None, typer.Option(help="QGIS install prefix to read the registry from.")
]


@dataclass(frozen=True, slots=True)
class _AlgorithmsOptions:
    """The resolved ``generate algorithms`` knobs, as one record."""

    path: Path
    provider: list[str] | None
    catalogue: Path | None
    check: bool
    qgis_prefix: Path | None


def _read_catalogue(
    runtime: CliRuntime, options: _AlgorithmsOptions, root: Path
) -> Catalogue:
    """Read a catalogue JSON, or the live registry from the project's QGIS."""
    if options.catalogue is not None:
        return Catalogue.from_json(
            runtime.resolve(options.catalogue).read_text(encoding="utf-8")
        )
    install = find_qgis_install(runtime.env, prefix=options.qgis_prefix, project=root)
    typer.echo(
        f"reading the Processing registry of {install.prefix} ({install.source})",
        file=runtime.err,
    )
    return read_host_catalogue(
        install,
        runtime.env,
        runtime.run_process,
        cwd=root,
        providers=options.provider,
    )


def _check(package: Path, files: dict[Path, str]) -> list[str]:
    """Messages for every missing, changed or stale file in the package."""
    messages: list[str] = []
    for path, content in files.items():
        if not path.exists():
            messages.append(
                f"{path} does not exist; run `qgis-sdk generate algorithms`"
            )
        elif path.read_text(encoding="utf-8") != content:
            messages.append(
                f"{path} is out of date; run `qgis-sdk generate algorithms` and "
                "commit the result"
            )
    if package.is_dir():
        for stale in sorted(package.glob("*.py")):
            if stale not in files:
                messages.append(
                    f"{stale} no fresh generation writes; run "
                    "`qgis-sdk generate algorithms` and commit the result"
                )
    return messages


def _emit(
    runtime: CliRuntime, package: Path, files: dict[Path, str], check: bool
) -> None:
    """Check or write the rendered package and report what happened."""
    if check:
        messages = _check(package, files)
        for message in messages:
            typer.echo(message, file=runtime.err)
        if messages:
            raise typer.Exit(code=1)
        typer.echo(f"{len(files)} generated files are up to date")
        return
    changed = write_files(GeneratedFiles(files))
    for path in changed:
        typer.echo(f"wrote {path}")
    typer.echo(f"{len(changed)} of {len(files)} files changed")


def _generate_algorithms(runtime: CliRuntime, options: _AlgorithmsOptions) -> None:
    """Read the registry and emit the wrappers package, translating errors."""
    root = runtime.resolve(Path())
    try:
        catalogue = _read_catalogue(runtime, options, root)
        if options.provider:
            known = {provider.id for provider in catalogue.providers}
            missing = [p for p in options.provider if p not in known]
            if missing:
                raise QgisSdkProcessingGenerateError(
                    f"the catalogue has no provider {', '.join(missing)}; it holds "
                    f"{', '.join(sorted(known)) or 'none'}"
                )
        package = runtime.resolve(options.path)
        files = {
            package / name: text
            for name, text in render_wrappers(
                catalogue, providers=options.provider
            ).items()
        }
        _emit(runtime, package, files, options.check)
    except (QgisSdkQgisNotFoundError, QgisSdkProcessingGenerateError) as error:
        typer.echo(str(error), file=runtime.err)
        raise typer.Exit(code=2) from error


_CC_SPECS_generate_algorithms_1 = (
    ("ctx", typer.Context, REQUIRED, "positional"),
    ("path", _PathArg, REQUIRED, "positional"),
    ("provider", _ProviderOpt, None, "positional"),
    ("catalogue", _CatalogueOpt, None, "positional"),
    ("check", _CheckOpt, False, "positional"),
    ("qgis_prefix", _PrefixOpt, None, "positional"),
)


@generate_app.command("algorithms")
@published(_CC_SPECS_generate_algorithms_1, returns=type(None))
def generate_algorithms(_published_values):
    """Write the host's algorithms as Schema-typed wrappers (decision-87).

    Each wrapper is a ``def <provider>_<name>(ctx, input) -> output`` over
    ``ctx.processing.run``, with the input and output as Schema classes; the
    package is checked in and drift-checked like the bridge manifest.
    """
    options = _AlgorithmsOptions(
        _published_values.path,
        _published_values.provider,
        _published_values.catalogue,
        _published_values.check,
        _published_values.qgis_prefix,
    )
    _generate_algorithms(_published_values.ctx.obj, options)
