"""Resolve the placement metadata of an application's listed actions.

The resolver turns the menu, toolbar and shortcut bindings a listed action
carries into the renderable entries the Desktop host turns into QAction\'s
when the plugin starts (decision-87). Decoration itself never touches Qt.
"""

from __future__ import annotations

import inspect
import sys
from typing import Any

from qgis_sdk.declarations import (
    QgisSdkAction,
    QgisSdkDeclarationError,
    ToolbarPlacement,
    bindings_of,
)
from qgis_sdk.declarations._plugin import event_parameter


def resolve_placed_actions(entries: Any) -> tuple[QgisSdkAction, ...]:
    """Build the renderable entry per listed action that carries placement.

    The resolver walks only the application's explicit entries; decoration
    itself never touches Qt, so a placed action costs nothing until the host
    renders it (decision-87).

    Args:
        entries: The application's ``(id, title, function, events)`` entries.

    Returns:
        One ``QgisSdkAction`` per placed action, in declaration order.
    """
    placed: list[QgisSdkAction] = []
    for id, title, function, _events in entries:
        entry = _placed_entry(id, title, function)
        if entry is not None:
            placed.append(entry)
    return tuple(placed)


def _placed_entry(id: str, title: str, function: Any) -> QgisSdkAction | None:
    """The renderable entry for one listed action, or ``None`` if unplaced."""
    from qgis_sdk.bindings import MenuBinding, ShortcutBinding, ToolbarBinding

    bindings = bindings_of(function)
    if not bindings:
        return None
    menus: list[str] = []
    toolbars: list[ToolbarPlacement] = []
    shortcuts: list[str] = []
    for binding in bindings:
        if isinstance(binding, MenuBinding):
            menus.append(binding.path)
        elif isinstance(binding, ToolbarBinding):
            toolbars.append(ToolbarPlacement(icon=binding.icon, text=binding.text))
        elif isinstance(binding, ShortcutBinding):
            shortcuts.append(binding.keys)
    return QgisSdkAction(
        id=id,
        title=title,
        menus=tuple(menus),
        toolbars=tuple(toolbars),
        shortcuts=tuple(shortcuts),
    )


def refuse_required_event_with_placement(entries: Any) -> None:
    """Refuse a placed action whose event parameter has no default.

    A placement click dispatches the action's payload-less trigger, so the
    parameter arrives as ``None``: an action with placement declares its
    event parameter optional (``event: T | None = None``), while an action
    without placement keeps it required (decision-87).

    Args:
        entries: The application's ``(id, title, function, events)`` entries.

    Raises:
        QgisSdkDeclarationError: A listed action carries placement and a
            required event parameter.
    """
    for id, _title, function, events in entries:
        if events is not None:  # a stream: no placement, no trigger rule
            continue
        if not bindings_of(function):
            continue
        name = event_parameter(function)
        if name is None:
            continue  # bare: there is no event parameter to make optional
        parameter = inspect.signature(function).parameters.get(name)
        if parameter is None or parameter.default is inspect.Parameter.empty:
            raise QgisSdkDeclarationError(
                f"{id}: with placement the event parameter must be optional "
                "(event: T | None = None); a placement click carries no "
                "payload (decision-87)"
            )


def refuse_stray_placement(module_name: str | None, entries: Any) -> None:
    """Refuse placement metadata the application will never render.

    Only the declaring module's own top-level names are examined, and only
    those already defined when the constructor runs: every place must stack
    on an action the constructor lists (decision-87).

    Args:
        module_name: The declaring module's name, or ``None``.
        entries: The application's ``(id, title, function, events)`` entries.

    Raises:
        QgisSdkDeclarationError: A top-level function or class carries
            placement and is not among the listed actions.
    """
    if module_name is None:
        return
    module = sys.modules.get(module_name)
    if module is None:
        return
    listed = {entry[2] for entry in entries}
    for name, value in vars(module).items():
        _refuse_if_stray(name, value, module_name, listed)


def _refuse_if_stray(name: str, value: Any, module_name: str, listed: set[Any]) -> None:
    """Refuse one top-level name that carries placement without a list.

    Args:
        name: The name the declaration is bound to in the module.
        value: The declaration itself.
        module_name: The declaring module's name.
        listed: The functions the constructor listed.

    Raises:
        QgisSdkDeclarationError: The declaration carries placement and is
            not among the listed actions.
    """
    if not bindings_of(value):
        return
    if getattr(value, "__module__", None) != module_name:
        return
    if inspect.isfunction(value) and (
        value in listed or hasattr(value, "__qgis_sdk_app_action__")
    ):
        # Listed here, or listed by another application of this module.
        return
    raise QgisSdkDeclarationError(
        f"{name}: placement metadata sits on a declaration this "
        "application does not list; stack it on an action in actions= "
        "(decision-87)"
    )
