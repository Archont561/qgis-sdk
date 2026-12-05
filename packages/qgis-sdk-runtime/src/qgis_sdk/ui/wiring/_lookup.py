"""The lookups a surface wiring pass runs: components, trees, Qt widgets."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from qgis_sdk.models import QgisSdkUiError
from qgis_sdk.ui.components import Component, Container


def _find_tree(component: Any) -> Any:
    """The first ``UITree`` at or under ``component``, or ``None``."""
    from qgis_sdk.ui.components import UITree

    if isinstance(component, UITree):
        return component
    for child in getattr(component, "children", lambda: ())():
        found = _find_tree(child)
        if found is not None:
            return found
    return None


def find_in_component(component: Component, name: str) -> Any:
    """The searches a component defers to its own children.

    A container owns a lookup of its own and a form owns one per field; both
    raise when the name is not theirs, which is not an error here - the caller
    is walking candidates until one answers.
    """
    if isinstance(component, Container):
        found = _lookup(component.find, name)
        if found is not None:
            return found
    finder = getattr(component, "field", None)  # a Form
    return _lookup(finder, name) if callable(finder) else None


def _lookup(searcher: Callable[[str], Any], name: str) -> Any:
    """Run one deferred search, answering ``None`` when it does not know ``name``."""
    try:
        return searcher(name)
    except QgisSdkUiError:
        return None


def find_widget(widget: Any, name: str) -> Any:
    if widget is None:
        return None
    if callable(getattr(widget, "objectName", None)) and widget.objectName() == name:
        return widget
    finder = getattr(widget, "findChild", None)
    if not callable(finder):
        return _find_fake(widget, name)
    # ``findChild`` wants a type: the QObject base every widget carries,
    # taken from the widget itself so this module never imports Qt.
    base = next((c for c in type(widget).__mro__ if c.__name__ == "QObject"), None)
    if base is None:  # pragma: no cover - a fake tree exposing findChild
        return _find_fake(widget, name)
    return finder(base, name)


def _find_fake(widget: Any, name: str) -> Any:
    for child in getattr(widget, "children", lambda: ())():
        if getattr(child, "objectName", lambda: None)() == name:
            return child
        found = _find_fake(child, name)
        if found is not None:
            return found
    return None
