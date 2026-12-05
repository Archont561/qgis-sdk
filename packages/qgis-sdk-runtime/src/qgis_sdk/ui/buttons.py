"""Buttons beyond the plain one: ``AcceptCancel``.

``AcceptCancel`` is the dialog's button row: ``accepted``/``cancelled``
listeners, ``accept()``/``cancel()`` to press them from a test. UI never
triggers actions directly (decision-87): a press reaches the bus through
a handler on the plain ``Button``'s ``clicked`` signal.
"""

from __future__ import annotations

from typing import Any

from .components import Button, Component
from .components._base._signal import Signal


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

    @property
    def accepted(self) -> Signal[Any]:
        """The Accept signal: handlers attach here, each press carries ``Clicked``."""
        return Signal(self, "accepted", Button.Clicked)

    @property
    def cancelled(self) -> Signal[Any]:
        """The Cancel signal: handlers attach here, each press carries ``Clicked``."""
        return Signal(self, "cancelled", Button.Clicked)

    def accept(self) -> None:
        """Press Accept."""
        self.accepted.emit(Button.Clicked(name=self.name))

    def cancel(self) -> None:
        """Press Cancel."""
        self.cancelled.emit(Button.Clicked(name=self.name))

    def dispose(self) -> None:
        super().dispose()
        self.__dict__.pop("_signal_listeners", None)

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
