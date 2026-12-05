"""The wiring vocabulary: wires and descriptions; signals are declared per type."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

from qgis_sdk.ui.components import Component, TreeTarget

__all__ = ["Wire", "WiringDescription", "shown"]

T = TypeVar("T", bound=Callable[..., Any])


@dataclass(frozen=True, slots=True)
class Wire:
    """One connection a method asked for.

    ``target`` is a component prototype declared on the surface class, a
    tree target (``tree.<kind>("<id>")``), or a stream id for a
    subscription.

    Attributes:
        kind: What the wire is: an event, a request or a stream.
        target: The handler it calls.
        signal: The widget signal it listens to, if any.
        request: The request it describes, if any.
    """

    kind: str  # "on" | "subscribe"
    target: str | Component | TreeTarget
    signal: str | None = None
    request: Mapping[str, object] = field(default_factory=dict)

    @property
    def shown(self) -> str:
        """How the target reads in a message: the name, or the attribute."""
        return shown(self.target)


@dataclass(frozen=True, slots=True)
class WiringDescription:
    """The UI and stream connections declared on a surface handler.

    Attributes:
        handler: What the surface wires its signals to.
        wires: One description per wire.
    """

    handler: str
    wires: tuple[Wire, ...]


def shown(target: str | Component | TreeTarget) -> str:
    """How a wire target reads in a message: the name, kind and id, or the attribute.

    Args:
        target: The node name, component or tree target to render.
    """
    if isinstance(target, str):
        return repr(target)
    if isinstance(target, TreeTarget):
        return target.shown
    return target._name or f"<unnamed {type(target).__name__}>"
