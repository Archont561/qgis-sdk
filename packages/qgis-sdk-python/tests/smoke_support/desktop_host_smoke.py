"""Offscreen QGIS host harness: placement, ``ctx.ui.show``, events, a stream.

This helper starts a real QGIS application, runs one plugin through the full
Desktop host - toolbar/menu/shortcut placement on a real main window, a
surface opened through ``ctx.ui.show``, a tree ``ctx.ui`` built windowed as
an ephemeral window, an ``@event`` round-trip and a discovered generator
stream - and prints a machine-readable report. It is opt-in: the pytest
smoke test needs a real QGIS installation.

The report helpers are pure, so the QGIS-free suite can test them; the
end-to-end run is opt-in through the test suite (TASK-171 AC6/AC8).
"""

from __future__ import annotations

import os
import platform
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from qgis_sdk import QgisSdkPlugin, menu, shortcut, toolbar
from qgis_sdk.core import PluginContext
from qgis_sdk.declarations import Schema
from qgis_sdk.declarations._plugin import action, event, on
from qgis_sdk.ui import Dialog

from smoke_support.desktop_lifecycle_smoke import (
    SOURCE_ROOTS,
    headless_environment,
    qgis_python_path,
)


class _CcState:
    """A mutable record shared by the phases of one long function."""

    def __init__(_cc_self, **values):
        _cc_self.__dict__.update(values)


class _CcReturn:
    """An early return travelling out of a phase."""

    def __init__(_cc_self, value):
        _cc_self.value = value


PING_VALUES: list[int] = []


@event
class Ping(Schema):
    """The event one action subscribes to (decision-87's contract base)."""

    value: int


class Greeting(Dialog):
    """The surface ``ctx.ui.show`` opens on the real host."""

    title = "Greeting"

    def build(_b_self, ctx) -> object:
        from qgis.PyQt.QtWidgets import QLabel

        return QLabel("hello")


@menu("Plugins/Host qualification")
@toolbar(text="Host")
@shortcut("Ctrl+Alt+H")
@action(id="greet", title="Greet")
def greet(ctx: PluginContext, value: int) -> int:
    return value


@on(Ping)
@action(id="listen", title="Listen")
def listen(ctx: PluginContext, event: Ping) -> None:
    PING_VALUES.append(event.value)


@action(id="watch", title="Watch")
def watch(ctx: PluginContext):
    yield 42


APP = QgisSdkPlugin(
    id="qualification.host",
    title="Host qualification",
    actions=[greet, listen, watch],
)
APP.surface(Greeting)


class IfaceStub:
    """A minimal iface: real Qt widgets, records where a proof needs them."""

    def __init__(_i_self) -> None:
        from qgis.PyQt.QtWidgets import QMainWindow

        _i_self._window = QMainWindow()
        _i_self.toolbar_icons = 0
        _i_self.menu_entries: list[str] = []
        _i_self.shortcuts = 0

    def mainWindow(_i_self) -> object:
        return _i_self._window

    def addToolBarIcon(_i_self, action) -> None:
        _i_self._window.addToolBar("Host qualification").addAction(action)
        _i_self.toolbar_icons += 1

    def addPluginToMenu(_i_self, name: str, action) -> None:
        _i_self._window.menuBar().addMenu(name).addAction(action)
        _i_self.menu_entries.append(name)

    def registerMainWindowAction(_i_self, action, keys: str) -> None:
        _i_self._window.addAction(action)
        _i_self.shortcuts += 1

    def addDockWidget(_i_self, area, dock) -> None:
        _i_self._window.addDockWidget(area, dock)

    def __getattr__(_i_self, name: str):
        """Removal hooks and the rest of a real iface: a recorded no-op."""

        def _absent(*_args, **_kwargs) -> None:
            return None

        return _absent


def _host_options(factory) -> object:
    from qgis_sdk.adapters.desktop import DesktopHostOptions

    return DesktopHostOptions(
        context_factory=factory,
        title="Host qualification",
        view_id="qualification.host.main",
        placement=None,
        grants=(),
        assets=Path("assets"),
        package_directory=Path(),
    )


def _context_factory(scope, notifications) -> object:
    def factory(iface: object | None):
        del iface
        return _s_context_class()(notifications, scope)

    return factory


def _s_context_class():
    from qgis_sdk.core import PluginContext

    return PluginContext


def _run_host(_s) -> _CcReturn:
    """Boot QGIS, host the plugin and prove the five host stages."""
    _s.iface = IfaceStub()
    from qgis_sdk.adapters.desktop import DesktopHost

    _s.host = DesktopHost(
        _s.app, _s.iface, _host_options(_context_factory(_s.scope, _s.notifications))
    )
    _s.host.initGui()
    _s.plugin_started = _s.host.runtime.state.value == "running"
    _s.placed_names = tuple(
        entry.objectName() for entry in _s.host.desktop_bindings.placed
    )
    _s.surface_opened = _prove_surface(_s)
    _s.node_shown = _prove_built_node(_s)
    _s.host.context.emit(_s.Ping(value=42))
    _s.event_seen = _s.pings == [42]
    _s.stream_data = _prove_stream(_s)
    _s.host.unload()
    _s.host.unload()
    _s.plugin_unloaded = _s.host.runtime.state.value == "stopped"
    return _CcReturn(None)


def _prove_surface(_s) -> bool:
    """Open the declared Dialog through ``ctx.ui.show`` on the real host."""
    _s.host.context.ui.show(_s.Greeting)
    record = _s.host.surfaces.dialogs[-1]
    opened = bool(record.widget.isVisible())
    record.widget.close()
    return opened


def _prove_built_node(_s) -> bool:
    """Window a tree ``ctx.ui`` assembled, against the real host (decision-87)."""
    ctx = _s.host.context
    export = ctx.ui.button("export", text="Export")
    cancel = ctx.ui.button("cancel", text="Cancel")
    ctx.ui.show(ctx.ui.row(export, cancel))
    record = _s.host.surfaces.dialogs[-1]
    shown = bool(record.widget.isVisible())
    mounted = export.mounted and cancel.mounted
    record.widget.close()
    return shown and mounted


def _prove_stream(_s) -> str | None:
    """The discovered stream lists in describe and its body yields data."""
    streams = _s.app.describe().streams
    if not streams or streams[0].handler != "watch":
        return None
    first = next(_s.watch(_s.host.context))
    return "data" if first == 42 else None


@dataclass(frozen=True)
class HostReport:
    """What one offscreen host run observed."""

    platform: str
    python_version: str
    qgis_version: str | None
    qt_version: str | None
    qgis_initialised: bool
    plugin_started: bool
    placed_names: tuple[str, ...]
    toolbar_icons: int
    menu_entries: int
    shortcuts: int
    surface_opened: bool
    node_shown: bool
    event_seen: bool
    stream_data: str | None
    plugin_unloaded: bool
    qgis_exited: bool
    error: str | None = None

    @property
    def passed(self) -> bool:
        """Return whether every host stage succeeded."""
        return all(
            (
                self.qgis_initialised,
                self.plugin_started,
                len(self.placed_names) >= 1,
                self.toolbar_icons >= 1,
                self.menu_entries >= 1,
                self.shortcuts >= 1,
                self.surface_opened,
                self.node_shown,
                self.event_seen,
                self.stream_data == "data",
                self.plugin_unloaded,
                self.qgis_exited,
            )
        )

    @classmethod
    def unavailable(cls, error: str | None = None) -> HostReport:
        """Return the report for a host where nothing could run."""
        return cls(
            platform=platform.platform(),
            python_version=platform.python_version(),
            qgis_version=None,
            qt_version=None,
            qgis_initialised=False,
            plugin_started=False,
            placed_names=(),
            toolbar_icons=0,
            menu_entries=0,
            shortcuts=0,
            surface_opened=False,
            node_shown=False,
            event_seen=False,
            stream_data=None,
            plugin_unloaded=False,
            qgis_exited=False,
            error=error,
        )

    def to_dict(self) -> dict[str, object]:
        """Return the report as a JSON-serialisable mapping."""
        payload = asdict(self)
        payload["placed_names"] = list(self.placed_names)
        payload["passed"] = self.passed
        return payload


def run_smoke(prefix: Path | None = None) -> HostReport:
    """Start QGIS, host the plugin and report what the five stages proved."""
    prefix = prefix or Path(sys.prefix)
    for key, value in headless_environment(prefix, os.environ).items():
        os.environ[key] = value
    sys.path.insert(0, str(qgis_python_path(prefix)))
    for root in reversed(SOURCE_ROOTS):
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))

    failed = HostReport.unavailable()
    try:
        return _run_host_smoke(prefix)
    except Exception as error:  # noqa: BLE001 - report broken environments
        return replace(failed, error=f"{type(error).__name__}: {error}")


def _run_host_smoke(prefix: Path) -> HostReport:
    """Run the host proofs inside a real headless QgsApplication."""
    _s = _CcState(prefix=prefix)
    for _p in (
        _boot_qgis,
        _start_qgis,
        _declare_and_scope,
        _run_host_phase,
        _finish_report,
    ):
        _r = _p(_s)
        if isinstance(_r, _CcReturn):
            return _r.value
    return None


def _boot_qgis(_s) -> None:
    from PyQt6.QtCore import QT_VERSION_STR

    _s.QT_VERSION_STR = QT_VERSION_STR
    from qgis.core import Qgis, QgsApplication

    _s.Qgis = Qgis
    _s.QgsApplication = QgsApplication
    _s.QgsApplication.setPrefixPath(str(_s.prefix), True)


def _start_qgis(_s) -> None:
    _s.application = _s.QgsApplication([b"qgis-sdk-host-smoke"], True)
    _s.application.initQgis()
    _s.qgis_initialised = True


def _declare_and_scope(_s) -> None:
    from qgis_sdk.core import ResourceScope

    _s.scope = ResourceScope()
    _s.notifications = _Notifications()
    _s.app = APP
    _s.watch = watch
    _s.Ping = Ping
    _s.Greeting = Greeting
    _s.pings = PING_VALUES


class _Notifications:
    """The notification service a context needs; the report records none."""

    def info(self, message: str) -> None:
        del message


def _run_host_phase(_s) -> None:
    try:
        _run_host(_s)
    finally:
        _s.application.exitQgis()
        _s.qgis_exited = True


def _finish_report(_s) -> _CcReturn:
    return _CcReturn(
        HostReport(
            platform=platform.platform(),
            python_version=platform.python_version(),
            qgis_version=_s.Qgis.QGIS_VERSION,
            qt_version=_s.QT_VERSION_STR,
            qgis_initialised=_s.qgis_initialised,
            plugin_started=_s.plugin_started,
            placed_names=_s.placed_names,
            toolbar_icons=_s.iface.toolbar_icons,
            menu_entries=len(_s.iface.menu_entries),
            shortcuts=_s.iface.shortcuts,
            surface_opened=_s.surface_opened,
            node_shown=_s.node_shown,
            event_seen=_s.event_seen,
            stream_data=_s.stream_data,
            plugin_unloaded=_s.plugin_unloaded,
            qgis_exited=_s.qgis_exited,
        )
    )
