"""Discover a stream's event contract from a generator's yields (decision-87)."""

from __future__ import annotations

import ast
import builtins
import inspect
import textwrap
from typing import Any

from qgis_sdk.declarations._contract import STREAM_EVENT_KINDS, QgisSdkDeclarationError


def declare_discovered_stream(function: Any, declared: Any) -> bool:
    """Attach discovered stream metadata to a generator ``@action``.

    Inference is authoring sugar over the same declared contract an
    explicit ``@stream(events=...)`` spells: the event kinds and payload
    types are read statically off the yields, never by running the
    function (decision-87).

    Args:
        function: The decorated function.
        declared: The action metadata already derived for it.

    Returns:
        True when the function is a generator and now carries stream
        metadata; False when it stays an ordinary action.
    """
    if not (
        inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function)
    ):
        return False
    events = infer_stream_events(function, declared.id)
    from qgis_sdk.declarations._plugin import _StreamMetadata

    function.__qgis_sdk_stream__ = _StreamMetadata(declared.id, declared.title, events)
    return True


def infer_stream_events(function: Any, id: str) -> dict[str, Any]:
    """The event kinds and payload types read statically off the yields.

    Args:
        function: The generator or async generator to read.
        id: The stream id, used in refusals.

    Returns:
        Each event kind mapped to the payload class it is yielded with.

    Raises:
        QgisSdkDeclarationError: The source cannot be read, a yield's
            contract cannot be inferred, one kind is yielded with two
            payload types, or a payload the wire refuses.
    """
    events = _collected_events(function, id)
    _refuse_unsupported_payloads(events, id)
    return events


def _collected_events(function: Any, id: str) -> dict[str, Any]:
    events: dict[str, Any] = {}
    for node in _yield_nodes(function, id):
        kind, payload = _yielded_contract(node, function, id)
        known = events.get(kind)
        if known is not None and known is not payload:
            raise QgisSdkDeclarationError(
                f"{id}: kind {kind!r} is yielded with two payload types "
                f"({known.__name__} and {payload.__name__})"
            )
        events[kind] = payload
    return events


def _yield_nodes(function: Any, id: str) -> list[Any]:
    tree = _yield_tree(function, id)
    nodes = [
        node for node in ast.walk(tree) if isinstance(node, (ast.Yield, ast.YieldFrom))
    ]
    if not nodes:
        raise QgisSdkDeclarationError(
            f"{id}: no yield to infer the stream contract from"
        )
    return nodes


def _yield_tree(function: Any, id: str) -> ast.AST:
    try:
        source = textwrap.dedent(inspect.getsource(function))
    except (OSError, TypeError) as error:
        raise QgisSdkDeclarationError(
            f"{id}: cannot read the source to infer the stream contract"
        ) from error
    try:
        return ast.parse(source)
    except SyntaxError as error:
        raise QgisSdkDeclarationError(
            f"{id}: cannot parse the source to infer the stream contract"
        ) from error


def _yielded_contract(node: Any, function: Any, id: str) -> tuple[str, type]:
    if isinstance(node, ast.YieldFrom):
        raise QgisSdkDeclarationError(
            f"{id}: yield from cannot be inferred; yield the payload itself"
        )
    if node.value is None:
        raise QgisSdkDeclarationError(f"{id}: a bare yield carries no payload to infer")
    if isinstance(node.value, ast.Dict):
        return _mapping_contract(node.value, function, id)
    return "data", _payload_type(node.value, function, id)


def _mapping_contract(expression: ast.Dict, function: Any, id: str) -> tuple[str, type]:
    pairs = {
        key.value: value
        for key, value in zip(expression.keys, expression.values)
        if isinstance(key, ast.Constant) and isinstance(key.value, str)
    }
    if "kind" not in pairs and "payload" not in pairs:
        raise QgisSdkDeclarationError(
            f"{id}: cannot infer the stream contract from this yield "
            "mapping; name 'kind' or 'payload'"
        )
    kind = "data"
    if "kind" in pairs:
        kind_node = pairs["kind"]
        if not (
            isinstance(kind_node, ast.Constant) and isinstance(kind_node.value, str)
        ):
            raise QgisSdkDeclarationError(
                f"{id}: a yield's kind must be a string literal"
            )
        kind = kind_node.value
        if kind not in STREAM_EVENT_KINDS:
            raise QgisSdkDeclarationError(
                f"{id}: {kind!r} is not a stream event kind; "
                f"use one of {', '.join(STREAM_EVENT_KINDS)}"
            )
    if "payload" not in pairs:
        raise QgisSdkDeclarationError(f"{id}: a kinded yield needs a payload to infer")
    return kind, _payload_type(pairs["payload"], function, id)


def _payload_type(expression: ast.expr, function: Any, id: str) -> type:
    if isinstance(expression, ast.Call) and isinstance(expression.func, ast.Name):
        payload = _resolve_name(expression.func.id, function)
        if isinstance(payload, type):
            return payload
    if isinstance(expression, ast.Constant) and type(expression.value) in (
        str,
        int,
        float,
        bool,
    ):
        return type(expression.value)
    raise QgisSdkDeclarationError(
        f"{id}: cannot infer the stream contract from this yield; yield a "
        "payload constructor or a {'kind': ..., 'payload': ...} mapping"
    )


def _resolve_name(name: str, function: Any) -> Any:
    scope = getattr(function, "__globals__", None) or {}
    if name in scope:
        return scope[name]
    return getattr(builtins, name, None)


def _refuse_unsupported_payloads(events: dict[str, Any], id: str) -> None:
    from qgis_sdk.declarations._schemas import _schema

    for kind, payload in events.items():
        _schema(payload, f"stream {id}.events.{kind}", result=True)
