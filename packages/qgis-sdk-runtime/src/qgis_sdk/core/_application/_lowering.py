"""Class lowering: one declared function becomes one method of the app class."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any

from qgis_sdk.core.contexts import PluginContext
from qgis_sdk.declarations import (
    BINDING_ORDER_ATTRIBUTE,
    BINDINGS_ATTRIBUTE,
    WIRES_ATTRIBUTE,
    QgisSdkDeclarationError,
    resolve_hints,
)
from qgis_sdk.declarations._plugin import ON_ATTRIBUTE, action, stream
from qgis_sdk.declarations._triggers import TRIGGER_PROPERTY


def _lower_handler(function: Callable[..., Any]) -> Callable[..., Any]:
    def invoke(self, /, *args, **kwargs):
        return function(self.ctx, *args, **kwargs)

    return invoke


def _lower_stream(function: Callable[..., Any]) -> Callable[..., Any]:
    if inspect.isasyncgenfunction(function):

        def invoke(self, /, *args, **kwargs):
            return function(self.ctx, *args, **kwargs)

        return invoke

    def invoke(self, /, *args, **kwargs):
        yield from function(self.ctx, *args, **kwargs)

    return invoke


def _is_stream_body(function: Callable[..., Any]) -> bool:
    """Whether the function's body produces events by yielding them."""
    return inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function)


def _validate_handler_shape(
    function: Callable[..., Any], events: dict[str, Any] | None
) -> None:
    """The handler's name and callable kind must fit class lowering."""
    if function.__name__ in {
        "surfaces",
        "providers",
        "jobs",
        "ctx",
        "describe",
    } or (function.__name__.startswith("__")):
        raise QgisSdkDeclarationError("handler name is reserved by the lowered class")
    if (
        not inspect.isfunction(function)
        or inspect.iscoroutinefunction(function)
        or (events is None and _is_stream_body(function))
    ):
        raise QgisSdkDeclarationError(
            "application accepts only synchronous actions or streams"
        )
    if events is not None and not _is_stream_body(function):
        raise QgisSdkDeclarationError("application streams must be generators")


def _validate_handler_context(function: Callable[..., Any], id: str) -> None:
    """The first argument is a positional ``PluginContext`` and no input is self."""
    signature = inspect.signature(function)
    parameters = list(signature.parameters.values())
    hints = resolve_hints(function, f"action {id} ({function.__name__})")
    if not parameters or hints.get(parameters[0].name) is not PluginContext:
        raise QgisSdkDeclarationError("first argument must be PluginContext")
    if parameters[0].kind not in (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    ):
        raise QgisSdkDeclarationError("context must be positional")
    if any(parameter.name == "self" for parameter in parameters[1:]):
        raise QgisSdkDeclarationError("input name self is reserved by class lowering")


def validate_handler(
    function: Callable[..., Any], events: dict[str, Any] | None, id: str
) -> None:
    _validate_handler_shape(function, events)
    _validate_handler_context(function, id)


def _handler_signature(function: Callable[..., Any], id: str) -> inspect.Signature:
    """The lowered method's signature: ``self`` plus the resolved input hints."""
    signature = inspect.signature(function)
    parameters = list(signature.parameters.values())
    hints = resolve_hints(function, f"action {id} ({function.__name__})")
    return signature.replace(
        parameters=[inspect.Parameter("self", inspect.Parameter.POSITIONAL_OR_KEYWORD)]
        + [
            p.replace(annotation=hints.get(p.name, p.annotation))
            for p in parameters[1:]
        ],
        return_annotation=hints.get("return", signature.return_annotation),
    )


def _copy_declaration_attributes(
    function: Callable[..., Any], invoke: Callable[..., Any]
) -> None:
    """Bindings, their order, wires, event subscriptions and the trigger survive."""
    for attribute in (
        BINDINGS_ATTRIBUTE,
        BINDING_ORDER_ATTRIBUTE,
        WIRES_ATTRIBUTE,
        ON_ATTRIBUTE,
        TRIGGER_PROPERTY,
    ):
        if attribute in vars(function):
            setattr(invoke, attribute, vars(function)[attribute])


def lowered_handler(
    id: str,
    title: str,
    function: Callable[..., Any],
    events: dict[str, Any] | None,
) -> Callable[..., Any]:
    """One class method, declared as an action or a stream."""
    invoke = _lower_handler(function) if events is None else _lower_stream(function)
    invoke.__name__ = function.__name__
    signature = inspect.signature(function)
    parameters = list(signature.parameters.values())
    hints = resolve_hints(function, f"action {id} ({function.__name__})")
    invoke.__signature__ = _handler_signature(function, id)
    invoke.__annotations__ = {k: v for k, v in hints.items() if k != parameters[0].name}
    if events is None:
        action(id=id, title=title)(invoke)
    else:
        stream(id=id, title=title, events=events)(invoke)
    _copy_declaration_attributes(function, invoke)
    return invoke
