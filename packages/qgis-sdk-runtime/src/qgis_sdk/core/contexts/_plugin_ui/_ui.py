"""View and algorithm service contexts the plugin runtime shares."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from qgis_sdk.core.contexts._base import Capability, Context
from qgis_sdk.core.host import Host
from qgis_sdk.core.scope import ResourceScope
from qgis_sdk.services import (
    Algorithms,
    Canvas,
    DesktopAccess,
    Features,
    Files,
    Layers,
    Log,
    Network,
    Notifications,
    Processing,
    Project,
    Rasters,
    Settings,
    Styles,
    Ui,
    ViewControl,
)

if TYPE_CHECKING:
    from qgis_sdk.jobs._jobs import Jobs
    from qgis_sdk.ui.actions import ViewActions
    from qgis_sdk.ui.streams import ViewStreams


@dataclass(frozen=True, slots=True)
class UiServices:
    """What a host shares with one view's context, and which host it is.

    The plugin's own service objects, not view-owned copies: a surface handler
    reads the same project, layers and canvas a page does (decision-55).

    Attributes:
        host: Which host the view belongs to.
        network: HTTP, under the host's grants.
        actions: The view-scoped way into the plugin's actions.
        algorithms: Runs through the host's Processing.
        desktop: The interface object, when the host has one.
        settings: The plugin's own settings prefix.
        layers: Vector layers the plugin reads and writes.
        rasters: Raster layers and the cells they hold.
        features: Feature and expression reads, and edits.
        project: The QGIS project.
        canvas: The same canvas the plugin context carries.
        files: Refs minted for this owner.
        log: The plugin's log.
        streams: The plugin's ``@stream`` methods, subscribed from this view.
        styles: Styles and symbols.
        ui: Windows the plugin opens.
        jobs: Jobs owned by this view, cancelled with the window.
    """

    host: Host = Host.DESKTOP
    network: Network | None = None
    actions: ViewActions | None = None
    algorithms: Algorithms | None = None
    desktop: DesktopAccess | None = None
    settings: Settings | None = None
    layers: Layers | None = None
    rasters: Rasters | None = None
    features: Features | None = None
    project: Project | None = None
    canvas: Canvas | None = None
    files: Files | None = None
    log: Log | None = None
    streams: ViewStreams | None = None
    styles: Styles | None = None
    ui: Ui | None = None
    jobs: Jobs | None = None


class UiContext(Context):
    """Capabilities for one view; a close request is not synchronous disposal.

    ``actions`` is the view-scoped way into the plugin's own actions
    (:class:`qgis_sdk.ui.actions.ViewActions`): ``ctx.actions.buffer(...)``
    validates, coerces and dispatches to the runtime's bound handler and
    refuses a second call while the first still runs from this view
    (decision-55). The host may also share plugin services such as
    ``algorithms``, ``styles``, ``desktop`` and ``ui`` directly, so surface
    handlers need not declare actions. ``desktop`` is a native escape hatch.
    These are the plugin's service objects, not view-owned copies: capability
    access checks the view scope, but a retained service keeps its plugin
    lifetime. Direct calls are synchronous.

    Args:
        notifications: The sink the view's messages go to.
        view: What this view may do to its own window.
        scope: The scope that ends with the view.
        services: What the host shares, or ``None`` for a bare context.
    """

    __slots__ = (
        "_actions",
        "_algorithms",
        "_canvas",
        "_desktop",
        "_features",
        "_files",
        "_jobs",
        "_layers",
        "_log",
        "_network",
        "_project",
        "_rasters",
        "_settings",
        "_streams",
        "_styles",
        "_ui",
        "host",
        "notifications",
        "scope",
        "view",
    )

    _capability_names = (
        "network",
        "actions",
        "algorithms",
        "desktop",
        "settings",
        "layers",
        "rasters",
        "features",
        "canvas",
        "project",
        "files",
        "log",
        "streams",
        "styles",
        "ui",
        "jobs",
    )

    notifications: Notifications
    view: ViewControl
    scope: ResourceScope
    #: The host this view belongs to, handed down from the plugin context.
    host: Host
    network: Capability[Network] = Capability()
    actions: Capability[ViewActions] = Capability()
    algorithms: Capability[Algorithms] = Capability()
    desktop: Capability[DesktopAccess] = Capability()
    settings: Capability[Settings] = Capability()
    #: What the catalogue's pickers list and the ``FileInput`` mints through
    #: the plugin's own services, handed to its surfaces.
    layers: Capability[Layers] = Capability()
    #: The plugin's raster service, shared like ``layers`` so a surface handler
    #: reads the same cells a page does.
    rasters: Capability[Rasters] = Capability()
    #: The plugin's feature and expression service, shared like ``layers`` so a
    #: surface handler reads the same data a page does.
    features: Capability[Features] = Capability()
    project: Capability[Project] = Capability()
    #: The same canvas the plugin context carries: a surface handler that moves
    #: the map moves the map the page is looking at.
    canvas: Capability[Canvas] = Capability()
    files: Capability[Files] = Capability()
    log: Capability[Log] = Capability()
    #: The plugin's ``@stream`` methods, subscribed from this view
    #: (:class:`qgis_sdk.ui.streams.ViewStreams`); ``ctx.on`` is the short form.
    streams: Capability[ViewStreams] = Capability()
    styles: Capability[Styles] = Capability()
    ui: Capability[Ui] = Capability()
    #: The plugin's named jobs, owned by *this view*: work submitted here is
    #: cancelled with the window unless it goes through ``ctx.jobs.plugin``
    #: (decision-65 §3).
    jobs: Capability[Jobs] = Capability()

    def __init__(
        self,
        notifications: Notifications,
        view: ViewControl,
        scope: ResourceScope,
        services: UiServices | None = None,
    ) -> None:
        services = services if services is not None else UiServices()
        self._assemble(
            notifications=notifications,
            view=view,
            scope=scope,
            host=services.host,
            **{f"_{name}": getattr(services, name) for name in self._capability_names},
        )

    def on(
        self, stream: str, callback: Callable[[Any], None], /, **request: object
    ) -> Any:
        """Subscribe ``callback`` to the plugin's ``stream`` for this view's lifetime.

        The imperative form of ``@subscribe`` (decision-55): the subscription
        is owned by the view's scope and ends with the window. Returns the
        :class:`~qgis_sdk.ui.streams.ViewSubscription`.

        Args:
            stream: The plugin stream's name.
            callback: What each delivery calls.
            request: The stream's declared request, if it takes one.
        """
        return self.streams.subscribe(stream, callback, owner=self.scope, **request)


@dataclass(frozen=True, slots=True)
class AlgorithmServices:
    """Everything one invocation is handed that is not the runner's own state.

    ``algorithms`` is always supplied; ``project``, ``network`` and
    ``processing`` are the capabilities a host may not have, so they default
    to ``None`` - absent, not empty - and the context refuses them by name
    rather than handing a body a service that could not work (decision-39).

    Attributes:
        algorithms: How the body runs its Processing work.
        project: The project it adds results to, when the host has one.
        network: HTTP for a body that fetches, when the host has one.
        processing: The registry ``ctx.processing.run`` reaches raw.
    """

    algorithms: Algorithms
    project: Project | None = None
    network: Network | None = None
    processing: Processing | None = None
