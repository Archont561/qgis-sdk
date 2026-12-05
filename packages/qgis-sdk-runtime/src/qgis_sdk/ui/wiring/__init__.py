"""``@subscribe`` and the signal wires: connect a surface's methods after ``build()``.

Element wiring is decorator-only on the roots that exist (decision-87): a
declared component by its class-var binding (``@export.clicked``), a widget
inside a Designer tree by kind and id (``@tree.button("run").clicked``), and
a runtime handle the same way as the binding. ``@subscribe("progress")``
marks a stream subscription. Each attaches a record and ``describe()`` to
the method without wrapping it, so a test calls it directly with a fake
context. Once the host (or :func:`qgis_sdk.testing.build_surface`) has the
built tree, :func:`wire_surface` reads the records, resolves each target,
connects the method, and registers the disconnects with the view's scope,
so a closed window hears nothing more.
"""

from __future__ import annotations

import inspect as _inspect

from qgis_sdk.declarations import (
    WIRES_ATTRIBUTE,
)
from qgis_sdk.declarations import (
    register_predicate_describer as _register_predicate_describer,
)

from ._connect import wire_surface, wires_of
from ._markers import subscribe
from ._types import Wire, WiringDescription

__all__ = [
    "WIRES_ATTRIBUTE",
    "Wire",
    "WiringDescription",
    "subscribe",
    "wire_surface",
    "wires_of",
]


def _describe_wiring(method) -> WiringDescription:
    return WiringDescription(method.__name__, tuple(getattr(method, WIRES_ATTRIBUTE)))


_register_predicate_describer(
    lambda value: _inspect.isfunction(value) and WIRES_ATTRIBUTE in vars(value),
    _describe_wiring,
)
