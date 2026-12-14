"""A ticking timer and a deleted sender against the real Qt (issue #242).

Skips unless the Qt bindings are importable. The pure half proves the scope
rules against fakes; this half proves what only Qt can show: a ``QTimer``
that really ticks on the GUI thread and falls silent when the scope closes,
a native sender Qt deletes under a live connection without the cleanup
crashing, and a real signal's arguments reaching the callback the way ``@on``
adapts them.
"""

from __future__ import annotations

import time
from typing import Any

import pytest
from native_support import pump, settle

pytestmark = pytest.mark.qt

try:
    from qgis.PyQt.QtCore import (
        QEventLoop,
        QObject,
        QTimer,
        pyqtSignal,
    )
except ImportError as error:  # pragma: no cover - depends on the host
    pytest.skip(f"native observations need Qt: {error}", allow_module_level=True)

from qgis_sdk.core import ResourceScope
from qgis_sdk.ui import connect, every


class Sender(QObject):
    """A native object a test deletes while a connection still holds it."""

    pinged = pyqtSignal(str)
    paired = pyqtSignal(int, str)


def _flush_deferred_delete(destroyed: list[bool]) -> None:
    """Let a ``deleteLater`` land: a nested loop is what processes it.

    ``processEvents`` alone skips DeferredDelete - control has to return to
    an event loop, the way ``deleteLater`` documents - so a short nested loop
    runs until the ``destroyed`` signal arrives. The enum name for a deferred
    delete differs between PyQt5 and PyQt6; quitting the loop does not.
    """
    end = time.monotonic() + 5.0
    while not destroyed and time.monotonic() < end:
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec()
    assert destroyed, "the sender was never destroyed"


def test_every_ticks_on_the_gui_thread_and_stops_with_the_scope(
    qt_app: Any,
) -> None:
    scope, ticks = ResourceScope(), []
    timer = every(scope, 10, lambda: ticks.append(1), name="tick")
    pump(qt_app, lambda: len(ticks) >= 3)
    assert timer.running

    scope.close()
    scope.close()  # a repeated close stays quiet
    timer.stop()  # stopping what the scope stopped stays quiet
    frozen = len(ticks)
    settle(qt_app, 0.1)
    assert len(ticks) == frozen
    assert not timer.running


def test_a_deleted_sender_never_crashes_the_cleanup(qt_app: Any) -> None:
    scope, seen, destroyed = ResourceScope(), [], []
    source = Sender()
    source.destroyed.connect(lambda *_: destroyed.append(True))
    connection = connect(scope, source.pinged, seen.append)
    source.pinged.emit("live")
    assert seen == ["live"]

    source.deleteLater()
    _flush_deferred_delete(destroyed)
    scope.close()  # the sender is already gone; the cleanup stays quiet
    connection.disconnect()


def test_native_signal_arguments_reach_the_callback(qt_app: Any) -> None:
    scope, source = ResourceScope(), Sender()
    pairs: list[tuple[int, str]] = []
    quiet: list[bool] = []
    connect(scope, source.paired, lambda number, text: pairs.append((number, text)))
    connect(scope, source.paired, lambda: quiet.append(True))
    source.paired.emit(7, "seven")
    assert pairs == [(7, "seven")]
    assert quiet == [True]
    scope.close()
