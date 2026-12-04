"""Resolve the placement metadata of an application's listed actions.

The resolver turns the menu, toolbar and shortcut bindings a listed action
carries into the renderable entries the Desktop host turns into QAction\'s
when the plugin starts (decision-87). Decoration itself never touches Qt.
"""

from __future__ import annotations

from typing import Any

from qgis_sdk.declarations import (
    QgisSdkAction,
    ToolbarPlacement,
    bindings_of,
)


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
