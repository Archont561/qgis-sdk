"""Buttons beyond the plain one: ``AcceptCancel``.

``AcceptCancel`` is the dialog's button row: ``accepted``/``cancelled``
listeners, ``accept()``/``cancel()`` to press them from a test. UI never
triggers actions directly (decision-87): a press reaches the bus through
a handler on the plain ``Button``'s ``clicked`` signal.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .components import Component


class AcceptCancel(Component):
    """The dialog's Accept/Cancel row; a native ``QDialogButtonBox``.

    ``accepted(listener)``/``cancelled(listener)`` subscribe, ``accept()``/
    ``cancel()`` press. What accepting means is the surface's business (the
    ``AcceptCancel`` mixin wires ``on_accept`` and closing); the component
    only reports the press. ``objectName`` is ``buttons/<name>`` with the two
    buttons at ``buttons/<name>/accept`` and ``buttons/<name>/cancel``.

    Args:
        name: The row's name in the surface.
        accept_text: The Accept button's caption.
        cancel_text: The Cancel button's caption.
        label: The text shown for it, or ``None`` for none.
    """

    prefix = "buttons"

    def __init__(
        self,
        name: str | None = "dialog_buttons",
        *,
        accept_text: str = "OK",
        cancel_text: str = "Cancel",
        label: str | None = None,
    ) -> None:
        super().__init__(name, label=label)
        self.accept_text = accept_text
        self.cancel_text = cancel_text
        self._accepted: list[Callable[[], None]] = []
        self._cancelled: list[Callable[[], None]] = []

    def accepted(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener()`` on Accept; returns the unsubscribe.

        Args:
            listener: What each Accept press is handed to.
        """
        return _subscribe(self._accepted, listener)

    def cancelled(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Call ``listener()`` on Cancel; returns the unsubscribe.

        Args:
            listener: What each Cancel press is handed to.
        """
        return _subscribe(self._cancelled, listener)

    def accept(self) -> None:
        """Press Accept."""
        for listener in tuple(self._accepted):
            listener()

    def cancel(self) -> None:
        """Press Cancel."""
        for listener in tuple(self._cancelled):
            listener()

    def dispose(self) -> None:
        super().dispose()
        self._accepted.clear()
        self._cancelled.clear()

    def snapshot(self) -> dict[str, Any]:
        node = super().snapshot()
        node["accept"] = self.accept_text
        node["cancel"] = self.cancel_text
        return node

    def _from_widget(self, value: object) -> None:
        if value == "accept":
            self.accept()
        elif value == "cancel":
            self.cancel()


def _subscribe(
    listeners: list[Callable[[], None]], listener: Callable[[], None]
) -> Callable[[], None]:
    listeners.append(listener)

    def unsubscribe() -> None:
        if listener in listeners:
            listeners.remove(listener)

    return unsubscribe


def _is_job_handle(value: object) -> bool:
    status = getattr(value, "status", None)
    return (
        status is not None and hasattr(status, "settled") and hasattr(value, "cancel")
    )
