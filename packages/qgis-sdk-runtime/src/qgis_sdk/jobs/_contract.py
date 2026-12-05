"""The shape a ``@job`` body must have (decision-87).

The body takes ``(ctx, input: SomeSchema) -> SomeResult``: one injected
``WorkerContext``, then exactly one Schema contract whose fields are what
``delay`` submits. Everything here refuses the shapes that are not that.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from qgis_sdk.core import JobContext, WorkerContext
from qgis_sdk.declarations import (
    QgisSdkDeclarationError,
    Schema,
    resolve_hints,
    resolved_schema_fields,
    type_name,
)


def refuse_job_shape(function: Callable[..., Any], path: str) -> None:
    """A job is a plain def; generators and coroutines are refused."""
    if inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function):
        raise QgisSdkDeclarationError(
            f"{path}: a job is a function or coroutine function, not a generator"
        )
    if inspect.iscoroutinefunction(function):
        raise QgisSdkDeclarationError(
            f"{path}: a job body runs on a worker, which runs no event loop, so "
            "`async def` is refused since 0.9.0. Make it a plain `def`: blocking "
            "work is already off the driving thread, and anything the GUI must "
            "do belongs in a success/failure subscriber, which runs there"
        )


def _require_worker_context(
    parameters: list[inspect.Parameter], hints: dict[str, Any], path: str
) -> None:
    """Refuse anything but an injected ``WorkerContext`` in first position."""
    first = parameters[0] if parameters else None
    annotation = hints.get(first.name) if first is not None else None
    if annotation is JobContext:
        raise QgisSdkDeclarationError(
            f"{path}: the runtime injects a WorkerContext, not a JobContext, "
            "since 0.9.0 - a job body runs on a worker and the project, "
            "algorithms, iface and view services stay on the driving thread. "
            "Annotate it `ctx: WorkerContext` and move anything that needs those "
            "services out of the body"
        )
    context_first = (
        first is not None
        and first.kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.POSITIONAL_ONLY)
        and annotation is WorkerContext
    )
    if not context_first:
        raise QgisSdkDeclarationError(
            f"{path}: first parameter must be the WorkerContext the runtime injects "
            "(annotate it `ctx: WorkerContext`)"
        )


def _schema_input_parameters(
    parameters: list[inspect.Parameter], hints: dict[str, Any], path: str
) -> tuple[list[inspect.Parameter], dict[str, Any], type]:
    """Read the one Schema input as the field parameters describe submits."""
    inputs = parameters[1:]
    if len(inputs) == 1 and inputs[0].kind in (
        inspect.Parameter.VAR_POSITIONAL,
        inspect.Parameter.VAR_KEYWORD,
        inspect.Parameter.POSITIONAL_ONLY,
    ):
        raise QgisSdkDeclarationError(
            f"{path}: variadic and positional-only inputs are unsupported; "
            "a job takes one Schema input"
        )
    if len(inputs) != 1:
        raise QgisSdkDeclarationError(
            f"{path}: a job takes one Schema input after the context "
            f"(annotate it `input: SomeSchema`), not {len(inputs)} parameters"
        )
    input_type = hints.get(inputs[0].name)
    if not (inspect.isclass(input_type) and issubclass(input_type, Schema)):
        raise QgisSdkDeclarationError(
            f"{path}: the input must be a Schema subclass (decision-87), "
            f"not {type_name(input_type) if input_type is not None else 'an unannotated parameter'}"
        )
    fields = resolved_schema_fields(input_type, path)
    return _field_parameters(fields, input_type), dict(fields), input_type


def _field_parameters(fields: dict[str, Any], input_type: type) -> list:
    """One keyword-only parameter per contract field, defaults included."""
    return [
        inspect.Parameter(
            name,
            inspect.Parameter.KEYWORD_ONLY,
            annotation=annotation,
            default=(
                inspect.Parameter.empty
                if not any(name in vars(base) for base in input_type.__mro__)
                else None
            ),
        )
        for name, annotation in fields.items()
    ]


def job_inputs(
    function: Callable[..., Any], path: str
) -> tuple[list[inspect.Parameter], dict[str, Any], type]:
    """Validate ctx plus the one Schema input; return its field inputs and hints.

    The body takes ``(ctx, input: SomeSchema) -> SomeResult`` - the shape
    shared with algorithms (decision-87). The submitted fields are the
    Schema's fields, so describe and ``check_arguments`` read the contract
    class rather than the signature's keyword list.
    """
    parameters = list(inspect.signature(function).parameters.values())
    hints = resolve_hints(function, path)
    _require_worker_context(parameters, hints, path)
    return _schema_input_parameters(parameters, hints, path)


def declared_result(hints: dict[str, Any], path: str) -> Any:
    """The result a job has to declare, refused when it has none.

    Like an algorithm's output, it may be a Schema contract or any other
    declared type the wire already carries (decision-87).
    """
    result_type = hints.get("return", inspect.Signature.empty)
    if result_type is inspect.Signature.empty:
        raise QgisSdkDeclarationError(f"{path}: a job must declare its result")
    return result_type
