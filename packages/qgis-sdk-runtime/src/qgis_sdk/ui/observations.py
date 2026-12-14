"""Scope-owned observations: a native signal and a periodic tick (issue #242).

``ResourceScope.on_close`` and ``@on`` already own cleanup for what a surface
declares, but a plugin that observes a *native* host object - a layer, the
canvas, a QAction the host owns - still hand-rolls its teardown. Two helpers
replace that: :func:`connect` attaches one native signal to one callback and
:func:`every` starts one periodic tick, each under an explicit scope that
disconnects or stops it on close. Both refuse a closed scope by name
(``QgisSdkScopeClosedError``), survive a scope that closes in the middle of
their own setup, and clean up idempotently: a repeat close, an early
``stop()`` or a sender that Qt already deleted never raise.

Ownership is the scope's alone (decision-15/21): a retained handle can stop
early but cannot restart, and nothing here runs after the scope closes.
Application-specific gating around a callback, synchronising an in-flight
callback with teardown, and deciding when a session finalises stay with the
author, explicitly - these helpers only own the connection.

:func:`connect` is duck-typed, so a QGIS-free test drives it with a fake
signal. :func:`every` needs a Qt event loop and reaches it by name - the same
edge :mod:`qgis_sdk.ui.components` uses for the native catalogue, resolved
when it is called and never by an import statement, so this module stays
importable without QGIS. Without Qt it refuses by name
(``QgisSdkUnsupportedCapabilityError``).
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

from qgis_sdk.core.scope import ResourceScope
from qgis_sdk.models import (
    QgisSdkScopeClosedError,
    QgisSdkUiError,
    QgisSdkUnsupportedCapabilityError,
)

from .wiring._connect import _adapt

__all__ = ["PeriodicTimer", "SignalConnection", "connect", "every"]

__stability__ = "stable"

#: The module :func:`every` loads for its timer, by name rather than by an
#: import statement so the pure layer table above keeps holding (the edge the
#: catalogue test keeps visible).
_NATIVE_BACKEND = "qgis_sdk.adapters.qgis.observations"


def _load_native() -> Any:
    """Import the native timer backend, refusing by name when Qt is absent."""
    try:
        return importlib.import_module(_NATIVE_BACKEND)
    except ImportError as error:
        raise QgisSdkUnsupportedCapabilityError(
            "observations", "Qt is not available in this runtime"
        ) from error


def _start_backend(interval_ms: int, callback: Callable[[], None]) -> Any:
    """Create and start the native timer behind :func:`every`.

    Tests replace this seam to drive :func:`every` without Qt.

    Args:
        interval_ms: The validated tick interval.
        callback: What to call on every tick, with no arguments.
    """
    return _load_native().start_periodic(interval_ms, callback)


class SignalConnection:
    """One live connection :func:`connect` made; disconnecting is idempotent.

    Args:
        signal: The signal the slot was connected to.
        slot: The adapted callable that was connected.
    """

    def __init__(self, signal: Any, slot: Callable[..., Any]) -> None:
        self._signal = signal
        self._slot = slot
        self._connected = True

    def disconnect(self) -> None:
        """Detach the slot; a second call and a deleted sender stay quiet."""
        if not self._connected:
            return
        self._connected = False
        try:
            self._signal.disconnect(self._slot)
        except (TypeError, RuntimeError):  # already gone with the sender
            pass


class PeriodicTimer:
    """One live tick :func:`every` started; stopping is final and idempotent.

    Satisfies :class:`qgis_sdk.core.loops.NamedLoop` (``name``, ``running``,
    ``stop``), so an author may register it with a loop registry the way a
    named pump does (decision-69).

    Args:
        name: What a registry or a log line calls this tick.
        interval_ms: The interval it was started with.
        backend: The native timer behind it, stopped through ``stop()``.
    """

    def __init__(self, name: str, interval_ms: int, backend: Any) -> None:
        self._name = name
        self._interval_ms = interval_ms
        self._backend = backend
        self._running = True

    @property
    def name(self) -> str:
        """What this tick is called."""
        return self._name

    @property
    def interval_ms(self) -> int:
        """The interval the tick was started with, in milliseconds."""
        return self._interval_ms

    @property
    def running(self) -> bool:
        """Whether the tick is still live."""
        return self._running

    def stop(self) -> None:
        """Stop the tick; a second call and a deleted timer stay quiet."""
        if not self._running:
            return
        self._running = False
        try:
            self._backend.stop()
        except (TypeError, RuntimeError):  # already gone with the owner
            pass


def _register(scope: ResourceScope, cleanup: Callable[[], None]) -> None:
    """Own ``cleanup`` for the scope, undoing the attach if it closed meanwhile.

    The scope may close while the helper is still setting up - a fake signal
    that closes it, a host that tears down - so a refused registration runs
    the cleanup itself and leaves nothing live.
    """
    try:
        scope.on_close(cleanup)
    except QgisSdkScopeClosedError:
        cleanup()
        raise


def _validate_interval(interval_ms: object) -> int:
    """Return the interval, or refuse it before anything starts."""
    if not isinstance(interval_ms, int) or interval_ms <= 0:
        raise QgisSdkUiError(
            f"every() needs a positive interval in milliseconds, got {interval_ms!r}"
        )
    return interval_ms


def _start_owned(
    scope: ResourceScope,
    interval_ms: int,
    callback: Callable[[], None],
    name: str,
) -> PeriodicTimer:
    """Validate, start and bind the tick to the scope (issue #242)."""
    scope.ensure_open()
    _validate_interval(interval_ms)
    backend = _start_backend(interval_ms, callback)
    timer = PeriodicTimer(name, interval_ms, backend)
    _register(scope, timer.stop)
    return timer


def connect(
    scope: ResourceScope, signal: Any, slot: Callable[..., Any]
) -> SignalConnection:
    """Connect ``slot`` to a native ``signal`` for ``scope``'s lifetime.

    The slot receives whatever the signal emits, adapted the way ``@on``
    wires a widget: no parameter receives nothing. Closing ``scope``
    disconnects it; so does ``connection.disconnect()`` early, and the
    second call - like a sender Qt already deleted - never raises.

    Args:
        scope: The scope that owns the connection; a closed one refuses.
        signal: Any object with ``connect``/``disconnect`` - a native Qt
            signal or a test's fake.
        slot: The callback to attach.

    Returns:
        The live connection, for an early disconnect before the scope closes.

    Raises:
        QgisSdkScopeClosedError: The scope is already closed.
        QgisSdkUiError: The signal refused the slot - nothing was attached
            and nothing was registered.
    """
    scope.ensure_open()
    listener = _adapt(slot)
    signal.connect(listener)
    connection = SignalConnection(signal, listener)
    _register(scope, connection.disconnect)
    return connection


def every(
    scope: ResourceScope,
    interval_ms: int,
    callback: Callable[[], None],
    *,
    name: str = "observations.every",
) -> PeriodicTimer:
    """Call ``callback`` every ``interval_ms`` for ``scope``'s lifetime.

    The timer ticks on the event loop of the thread that starts it - the
    GUI thread under QGIS - and closing ``scope`` stops it, as does an
    early ``timer.stop()``; the second stop never raises. Start it from
    the thread whose loop should tick, while the scope is open.

    Args:
        scope: The scope that owns the timer; a closed one refuses.
        interval_ms: Tick interval in milliseconds, a positive integer.
        callback: What to call on every tick, with no arguments.
        name: What a registry or a log line calls this tick.

    Returns:
        The live timer, for an early stop before the scope closes.

    Raises:
        QgisSdkScopeClosedError: The scope is already closed.
        QgisSdkUiError: ``interval_ms`` is not a positive integer.
        QgisSdkUnsupportedCapabilityError: no Qt event loop to tick on,
            named ``observations``.
    """
    return _start_owned(scope, interval_ms, callback, name)
