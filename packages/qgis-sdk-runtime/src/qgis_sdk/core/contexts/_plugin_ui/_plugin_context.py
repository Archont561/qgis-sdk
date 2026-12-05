from __future__ import annotations

from typing import TYPE_CHECKING, Any

from qgis_sdk.core.contexts._base import Capability, Context, PluginServices
from qgis_sdk.core.host import Host
from qgis_sdk.core.scope import ResourceScope
from qgis_sdk.models import QgisSdkUiError
from qgis_sdk.services import (
    Algorithms,
    Canvas,
    Connections,
    DesktopAccess,
    Features,
    Files,
    Layers,
    Layouts,
    Log,
    Network,
    Notifications,
    Processing,
    Project,
    Rasters,
    Settings,
    Styles,
    Ui,
    Workers,
)

if TYPE_CHECKING:
    from qgis_sdk.jobs._jobs import Jobs


class PluginContext(Context):
    """Capabilities owned by one plugin runtime, not an invocation.

    Beside notifications and the owned scope it carries the curated services,
    exactly the Protocols the web-view host surface wraps (decision-27), plus
    ``processing``, the host-side registry ``PluginRuntime`` advertises the
    plugin's providers with (decision-42). A host that builds the bridge from
    this context (``HostServices.from_context``) hands both sides the same
    instances, so a Python handler and a page read one project. Each service is
    a :class:`Capability`: reading one the host did not provide fails by name
    (decision-39).

    Args:
        notifications: The sink the plugin's messages go to.
        scope: The scope that owns what the plugin opened.
        services: What the host provides, or ``None`` for a bare context.
    """

    __slots__ = (
        "_algorithms",
        "_canvas",
        "_connections",
        "_desktop",
        "_events",
        "_features",
        "_files",
        "_jobs",
        "_layers",
        "_layouts",
        "_log",
        "_network",
        "_processing",
        "_project",
        "_rasters",
        "_settings",
        "_styles",
        "_ui",
        "_workers",
        "host",
        "notifications",
        "scope",
    )

    _capability_names = (
        "desktop",
        "network",
        "layers",
        "rasters",
        "features",
        "canvas",
        "layouts",
        "connections",
        "project",
        "settings",
        "styles",
        "algorithms",
        "workers",
        "processing",
        "ui",
        "files",
        "log",
        "jobs",
    )

    notifications: Notifications
    scope: ResourceScope
    #: The host that built this context (``desktop``, ``server`` or ``app``),
    #: stated by the host rather than inferred (decision-52 point 4).
    host: Host
    desktop: Capability[DesktopAccess] = Capability()
    network: Capability[Network] = Capability()
    layers: Capability[Layers] = Capability()
    #: Raster bands, statistics, point samples and an explicit export (TASK-87):
    #: the half of a layer a page reads cell by cell rather than feature by
    #: feature. A host with no ``QgsRasterLayer`` refuses it by name.
    rasters: Capability[Rasters] = Capability()
    #: Layer data and the expressions that select it (decision-54 point 3): a
    #: layer is a description, a feature is data, and editing is an explicitly
    #: opened session rather than another method here.
    features: Capability[Features] = Capability()
    #: Print layouts and atlases (TASK-89): list them, load a template, export
    #: one as a job, iterate an atlas. The job forms submit the render to the
    #: host's worker backend, so an export is a task in the task bar; a host
    #: that cannot render layouts refuses the capability by name.
    layouts: Capability[Layouts] = Capability()
    #: Registered data-source connections and authentication configuration ids
    #: (TASK-92): browse the provider registry and open one of its tables. A
    #: host with no ``QgsProviderRegistry`` refuses the capability by name.
    connections: Capability[Connections] = Capability()
    project: Capability[Project] = Capability()
    settings: Capability[Settings] = Capability()
    styles: Capability[Styles] = Capability()
    algorithms: Capability[Algorithms] = Capability()
    #: The map the user is looking at (decision-54 point 3): read it, move it,
    #: theme it, capture from it. A host with no canvas - a QGIS Server, a bare
    #: ``QgsApplication`` - refuses this capability by name.
    canvas: Capability[Canvas] = Capability()
    workers: Capability[Workers] = Capability()
    #: The plugin's declared jobs (``jobs = {...}``), submitted with the
    #: plugin's lifetime; a view's context carries a view-scoped copy
    #: (decision-65 §3).
    jobs: Capability[Jobs] = Capability()
    processing: Capability[Processing] = Capability()
    ui: Capability[Ui] = Capability()
    files: Capability[Files] = Capability()
    #: Structured records under the plugin's tag (decision-63); the
    #: ``LogView`` component watches it.
    log: Capability[Log] = Capability()

    def __init__(
        self,
        notifications: Notifications,
        scope: ResourceScope,
        services: PluginServices | None = None,
    ) -> None:
        services = services if services is not None else PluginServices()
        self._assemble(
            notifications=notifications,
            scope=scope,
            host=services.host,
            _events=None,
            **{f"_{name}": getattr(services, name) for name in self._capability_names},
        )

    def emit(self, event: object) -> None:
        """Deliver an ``@event`` instance to every subscribed action.

        The runtime attaches the dispatcher when it starts and clears it
        again when the plugin unloads, so a bare context refuses to emit.

        Args:
            event: An instance of a declared ``@event`` class.

        Raises:
            QgisSdkUiError: The plugin is not running, or the instance is
                not a declared event.
        """
        dispatcher = self._events
        if dispatcher is None:
            raise QgisSdkUiError("ctx.emit dispatches only while the plugin runs")
        dispatcher(event)

    def with_services(self, **services: Any) -> PluginContext:
        """A new context over the same scope with ``services`` added, never swapped.

        The Desktop host uses it to add what only it can build once the
        runtime exists (``ui``); a capability the factory already provided
        is a ``ValueError``, so a host cannot quietly replace an author's
        choice.

        Args:
            services: The capabilities to add, by name.

        Returns:
            The new context; ``self`` is unchanged.
        """
        for name in services:
            if name not in self._capability_names:
                raise ValueError(f"PluginContext has no capability named {name!r}")
            if self.has(name):
                raise ValueError(f"PluginContext already provides {name!r}")
        current = {name: getattr(self, f"_{name}") for name in self._capability_names}
        current.update(services)
        new = PluginContext(
            self.notifications,
            self.scope,
            PluginServices(host=self.host, **current),
        )
        # The event dispatcher is not a capability: the copy keeps dispatching
        # to the same running plugin the original does.
        object.__setattr__(new, "_events", self._events)
        return new
