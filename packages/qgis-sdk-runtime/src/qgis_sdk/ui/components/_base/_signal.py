"""A component's default signal: payload-typed, attached through the decorator."""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import Any, Generic, TypeVar

from qgis_sdk.declarations import WIRES_ATTRIBUTE
from qgis_sdk.models import QgisSdkUiError

__all__ = ["Signal"]

_PayloadT = TypeVar("_PayloadT")


class Signal(Generic[_PayloadT]):
    """One named signal a component emits natively, carrying a typed payload.

    ``component.clicked`` / ``component.changed`` hand back the signal; the
    decorator form attaches a handler:

    - a handler whose first parameter is ``self`` is a class-var binding:
      the wire is marked and the surface's wire pass connects each opened
      copy (decision-87, the element decorator's declared root);
    - any other handler subscribes to this instance immediately, which is
      the runtime-handle root (``btn = ...; @btn.clicked``).

    ``subscribe`` is the plain form: it returns the unsubscribe.

    Args:
        owner: The component the signal belongs to.
        name: The signal's name (``clicked``, ``changed``...).
        payload_type: The class each listener is handed.
    """

    def __init__(self, owner: Any, name: str, payload_type: type[_PayloadT]) -> None:
        self._owner = owner
        self.name = name
        self.payload_type = payload_type

    def __call__(self, handler: Callable[..., Any]) -> Callable[..., Any]:
        """Attach ``handler``; a method shape marks, a plain one subscribes.

        Args:
            handler: The function to attach: a method shape (``self`` first)
                marks the declared wire and is returned; a plain function is
                subscribed here and the ``unsubscribe`` is returned, the
                contract ``.changed``/``.clicked`` always had.

        Returns:
            The handler when marking, the unsubscribe when subscribing.
        """
        if not callable(handler):
            raise QgisSdkUiError(
                f"{self.name} decorates a function or a bound method, "
                f"not {type(handler).__name__}"
            )
        if _takes_self(handler):
            self._mark(handler)
            return handler
        return self.subscribe(handler)

    def subscribe(self, handler: Callable[..., Any]) -> Callable[[], None]:
        """Subscribe ``handler`` to this signal; returns the unsubscribe.

        A handler that takes the payload receives it; one that takes no
        arguments is called without it. Listeners live on the owner under
        the signal's name, so a component with several signals keeps them
        apart and a copied owner keeps its own.

        Args:
            handler: What each emission is handed to.
        """
        listener = _with_payload(handler)
        listeners = self._store()
        listeners.append(listener)

        def unsubscribe() -> None:
            if listener in listeners:
                listeners.remove(listener)

        return unsubscribe

    def emit(self, payload: _PayloadT) -> None:
        """Hand ``payload`` to every listener of this signal.

        Args:
            payload: What each listener is called with.
        """
        for listener in tuple(self._store()):
            listener(payload)

    def _store(self) -> list[Callable[[Any], None]]:
        """The owner's listener list for this signal's name."""
        owner_store = self._owner.__dict__.setdefault("_signal_listeners", {})
        return owner_store.setdefault(self.name, [])

    def _mark(self, handler: Callable[..., Any]) -> None:
        """Record the declared wire on ``handler`` for the surface's wire pass."""
        from qgis_sdk.declarations import attach_describe
        from qgis_sdk.ui.components._tree import _check_payload_annotation
        from qgis_sdk.ui.wiring._types import Wire

        owner_name = (
            self._owner.name
            if getattr(self._owner, "named", False)
            else type(self._owner).__name__
        )
        _check_payload_annotation(
            handler, self.payload_type, f"{owner_name}.{self.name}"
        )
        attach_describe(handler)
        wires = list(getattr(handler, WIRES_ATTRIBUTE, ()))
        wires.append(Wire("on", self._owner, self.name))
        setattr(handler, WIRES_ATTRIBUTE, tuple(wires))


def _takes_self(handler: Callable[..., Any]) -> bool:
    """Whether ``handler`` is a method shape: its first parameter is ``self``."""
    try:
        parameters = list(inspect.signature(handler).parameters.values())
    except (TypeError, ValueError):
        return False
    return bool(parameters) and parameters[0].name == "self"


def _positional_parameters(
    handler: Callable[..., Any],
) -> list[inspect.Parameter] | None:
    """The positional parameters of ``handler``, or None when unreadable."""
    try:
        return [
            parameter
            for parameter in inspect.signature(handler).parameters.values()
            if parameter.kind
            in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD)
            or parameter.kind is parameter.VAR_POSITIONAL
        ]
    except (TypeError, ValueError):
        return None


def _with_payload(handler: Callable[..., Any]) -> Callable[[Any], None]:
    """Wrap ``handler`` so an emission always hands it the payload or nothing.

    A handler that already takes exactly one argument is stored as-is: an
    object handler (the form's field relay) must stay a deepcopy target so
    each opened window's copy keeps reporting to its own form.
    """
    parameters = _positional_parameters(handler)
    if parameters is None:
        return handler  # type: ignore[return-value]
    if len(parameters) == 1 and parameters[0].kind in (
        inspect.Parameter.POSITIONAL_ONLY,
        inspect.Parameter.POSITIONAL_OR_KEYWORD,
    ):
        return handler  # type: ignore[return-value]
    if parameters:

        def with_payload(payload: Any) -> Any:
            return handler(payload)

        return with_payload

    def without_payload(_payload: Any) -> Any:
        return handler()

    return without_payload
