"""The scope-owned observation helpers without Qt (issue #242).

``connect`` runs against a fake signal - the contract a native Qt signal
satisfies - so the scope rules are proved on a plain runner, and ``every``
runs against a fake backend behind its by-name edge. What only a real runtime
can show - a ticking ``QTimer``, a sender Qt deleted - lives in
``test_observations_native.py``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from qgis_sdk.core import ResourceScope
from qgis_sdk.models import (
    QgisSdkScopeClosedError,
    QgisSdkUiError,
    QgisSdkUnsupportedCapabilityError,
)
from qgis_sdk.ui import observations
from qgis_sdk.ui.observations import connect, every


class FakeSignal:
    """What a native signal guarantees: ``connect``, ``disconnect``, ``emit``."""

    def __init__(self) -> None:
        self.slots: list[Callable[..., Any]] = []
        self.connect_error: BaseException | None = None
        self.disconnect_error: BaseException | None = None
        self.on_connect: Callable[[], None] | None = None

    def connect(self, slot: Callable[..., Any]) -> None:
        if self.on_connect is not None:
            self.on_connect()  # a scope that closes mid-setup
        if self.connect_error is not None:
            raise self.connect_error
        self.slots.append(slot)

    def disconnect(self, slot: Callable[..., Any]) -> None:
        if self.disconnect_error is not None:
            raise self.disconnect_error
        if slot not in self.slots:
            raise TypeError("not connected")
        self.slots.remove(slot)

    def emit(self, *args: Any) -> None:
        for slot in list(self.slots):
            slot(*args)


class FakeBackend:
    """The native timer's contract: a ``stop()`` that may be called twice."""

    def __init__(self) -> None:
        self.stops = 0

    def stop(self) -> None:
        self.stops += 1


def _fake_start(
    recorded: list[tuple[int, Callable[[], None]]],
    backend: FakeBackend,
    close_scope: ResourceScope | None = None,
) -> Callable[[int, Callable[[], None]], FakeBackend]:
    def start(interval_ms: int, callback: Callable[[], None]) -> FakeBackend:
        recorded.append((interval_ms, callback))
        if close_scope is not None:
            close_scope.close()
        return backend

    return start


def test_connect_lives_with_the_scope() -> None:
    scope, signal, seen = ResourceScope(), FakeSignal(), []
    connection = connect(scope, signal, lambda value: seen.append(value))
    signal.emit("one")
    scope.close()
    signal.emit("two")
    assert seen == ["one"]
    connection.disconnect()  # after the scope: quiet


def test_connect_refuses_a_closed_scope_by_name() -> None:
    scope, signal = ResourceScope(), FakeSignal()
    scope.close()
    with pytest.raises(QgisSdkScopeClosedError):
        connect(scope, signal, lambda: None)
    assert signal.slots == []
    assert scope._callbacks == []


def test_connect_leaves_nothing_when_the_signal_refuses() -> None:
    scope, signal = ResourceScope(), FakeSignal()
    signal.connect_error = RuntimeError("no such signal")
    with pytest.raises(RuntimeError, match="no such signal"):
        connect(scope, signal, lambda: None)
    assert signal.slots == []
    assert scope._callbacks == []
    scope.close()  # an untouched scope still closes cleanly


def test_connect_cleans_up_when_the_scope_closes_mid_setup() -> None:
    scope, signal = ResourceScope(), FakeSignal()
    signal.on_connect = scope.close
    with pytest.raises(QgisSdkScopeClosedError):
        connect(scope, signal, lambda: None)
    assert signal.slots == []


def test_disconnect_is_idempotent_and_survives_a_dead_sender() -> None:
    scope, signal = ResourceScope(), FakeSignal()
    connection = connect(scope, signal, lambda: None)
    connection.disconnect()
    connection.disconnect()  # a second call stays quiet
    scope.close()
    scope.close()  # a repeated close stays quiet

    dead = connect(ResourceScope(), signal, lambda: None)
    signal.disconnect_error = RuntimeError("already gone")
    dead.disconnect()  # a sender Qt deleted never raises
    dead.disconnect()


def test_connect_drops_the_arguments_a_callback_does_not_take() -> None:
    scope, signal, calls = ResourceScope(), FakeSignal(), []
    connect(scope, signal, lambda: calls.append("called"))
    signal.emit("value", 1)
    assert calls == ["called"]


def test_every_refuses_a_closed_scope_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope = ResourceScope()
    scope.close()
    recorded: list[tuple[int, Callable[[], None]]] = []
    monkeypatch.setattr(
        observations, "_start_backend", _fake_start(recorded, FakeBackend())
    )
    with pytest.raises(QgisSdkScopeClosedError):
        every(scope, 50, lambda: None)
    assert recorded == []


def test_every_stops_with_the_scope_and_stays_stopped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope, backend, recorded = ResourceScope(), FakeBackend(), []
    monkeypatch.setattr(observations, "_start_backend", _fake_start(recorded, backend))
    timer = every(scope, 50, lambda: None, name="refresh")
    assert timer.running
    assert timer.name == "refresh"
    assert timer.interval_ms == 50
    assert recorded[0][0] == 50
    assert callable(recorded[0][1])
    scope.close()
    scope.close()  # a repeated close stays quiet
    timer.stop()  # stopping what the scope stopped stays quiet
    assert not timer.running
    assert backend.stops == 1


def test_every_leaves_no_live_timer_when_the_scope_closes_mid_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope, backend, recorded = ResourceScope(), FakeBackend(), []
    monkeypatch.setattr(
        observations,
        "_start_backend",
        _fake_start(recorded, backend, close_scope=scope),
    )
    with pytest.raises(QgisSdkScopeClosedError):
        every(scope, 50, lambda: None)
    assert backend.stops == 1
    assert scope._callbacks == []


def test_every_refuses_a_bad_interval_before_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope, recorded = ResourceScope(), []
    monkeypatch.setattr(
        observations, "_start_backend", _fake_start(recorded, FakeBackend())
    )
    for bad in (0, -5, "10"):
        with pytest.raises(QgisSdkUiError):
            every(scope, bad, lambda: None)  # type: ignore[arg-type]
    assert recorded == []


def test_stop_survives_a_backend_already_gone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class GoneBackend:
        def stop(self) -> None:
            raise RuntimeError("already gone")

    monkeypatch.setattr(
        observations,
        "_start_backend",
        lambda interval_ms, callback: GoneBackend(),
    )
    timer = every(ResourceScope(), 50, lambda: None)
    timer.stop()  # the native timer is already gone; the stop stays quiet
    timer.stop()  # and a second call never reaches the backend


def test_every_leaves_nothing_when_the_backend_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scope = ResourceScope()

    def explode(interval_ms: int, callback: Callable[[], None]) -> Any:
        raise RuntimeError("the event loop refused the timer")

    monkeypatch.setattr(observations, "_start_backend", explode)
    with pytest.raises(RuntimeError, match="refused the timer"):
        every(scope, 50, lambda: None)
    assert scope._callbacks == []
    scope.close()


def test_every_refuses_by_name_without_qt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(observations, "_NATIVE_BACKEND", "qgis_sdk.no.such.backend")
    with pytest.raises(QgisSdkUnsupportedCapabilityError) as raised:
        every(ResourceScope(), 50, lambda: None)
    assert raised.value.capability == "observations"


def test_every_refuses_by_name_without_an_event_loop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    qt_core = pytest.importorskip("qgis.PyQt.QtCore")
    monkeypatch.setattr(
        qt_core.QCoreApplication, "instance", staticmethod(lambda: None)
    )
    with pytest.raises(QgisSdkUnsupportedCapabilityError) as raised:
        every(ResourceScope(), 50, lambda: None)
    assert raised.value.capability == "observations"
