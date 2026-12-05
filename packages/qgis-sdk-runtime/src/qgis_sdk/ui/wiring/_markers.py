"""The decorator: ``@subscribe``; element wiring is the signal properties."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, TypeVar

from qgis_sdk.declarations import WIRES_ATTRIBUTE, attach_describe
from qgis_sdk.models import QgisSdkUiError

from ._types import Wire

T = TypeVar("T", bound=Callable[..., Any])


def _mark(method: T, wire: Wire) -> T:
    if not inspect.isfunction(method):
        raise QgisSdkUiError(f"@{wire.kind} marks an instance method")
    attach_describe(method)
    wires = list(getattr(method, WIRES_ATTRIBUTE, ()))
    wires.append(wire)
    setattr(method, WIRES_ATTRIBUTE, tuple(wires))
    return method


def subscribe(stream: str, /, **request: object) -> Callable[[T], T]:
    """Mark a method to receive every event of the plugin's ``stream``.

    The method takes the :class:`~qgis_sdk.ui.streams.StreamEvent`. The
    subscription opens after ``build()`` with ``request`` as the stream's
    arguments and ends with the view's scope.

    Args:
        stream: The stream id to listen to.
        **request: The arguments the stream is opened with.
    """
    if not isinstance(stream, str) or not stream:
        raise QgisSdkUiError("@subscribe needs the id of a stream")

    def decorate(method: T) -> T:
        return _mark(method, Wire("subscribe", stream, None, dict(request)))

    return decorate
