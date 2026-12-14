"""The native timer behind :func:`qgis_sdk.ui.observations.every`.

The pure layer reaches this module by name when ``every`` is called - never
by an import statement - so ``qgis_sdk.ui`` stays importable without QGIS and
this file is the only place the pair needs Qt. A missing Qt refuses by name
from the pure side; a Qt with no event loop refuses by name from here.
"""

from __future__ import annotations

from collections.abc import Callable

from qgis.PyQt.QtCore import QCoreApplication, QTimer

from qgis_sdk.models import QgisSdkUnsupportedCapabilityError

__all__ = ["start_periodic"]


def start_periodic(interval_ms: int, callback: Callable[[], None]) -> QTimer:
    """Start a ``QTimer`` on this thread's event loop; the caller owns it.

    Call it from the thread whose loop should tick - the GUI thread under a
    plugin - because a timer only fires on a thread that runs an event loop.

    Args:
        interval_ms: The tick interval, already validated by the caller.
        callback: What to call on every tick, with no arguments.

    Returns:
        The started timer, stopped through ``stop()`` by whoever owns it.

    Raises:
        QgisSdkUnsupportedCapabilityError: No Qt application is running, so
            nothing would ever tick; named ``observations``.
    """
    if QCoreApplication.instance() is None:
        raise QgisSdkUnsupportedCapabilityError(
            "observations", "no Qt event loop is running in this runtime"
        )
    timer = QTimer()
    timer.setInterval(interval_ms)
    timer.timeout.connect(callback)
    timer.start()
    return timer
