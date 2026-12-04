from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from qgis_sdk.declarations import (
    QgisSdkAction,
    QgisSdkDeclarationError,
    bindings_of,
    derive_title,
    register_describer,
    register_predicate_describer,
)
from qgis_sdk.declarations._describe import describe_lowered_plugin
from qgis_sdk.declarations._plugin import plugin

from ._placement import refuse_stray_placement, resolve_placed_actions
from ._plugin import (
    ActionRegistry,
    S,
    collect_declared_actions,
    collect_declared_providers,
    initial_plugin_fields,
    lowered_handler,
    register_declared_job,
    validate_handler,
    validate_metadata,
)

if TYPE_CHECKING:
    from qgis_sdk.declarations._descriptions import PluginDescription
    from qgis_sdk.providers import Provider
    from qgis_sdk.ui.surfaces import Surface


class _QgisSdkPluginMixin1:
    @property
    def surfaces(self) -> tuple[type[Surface], ...]:
        """The surfaces owned by this application."""
        return tuple(self._surfaces)

    @property
    def providers(self) -> tuple[Provider, ...]:
        """The Processing providers owned by this application."""
        return tuple(self._providers)

    @property
    def jobs(self) -> Any:
        """The named jobs an action reaches as ``ctx.jobs.<name>`` (TASK-116).

        ``None`` until the plugin declares some. Three spellings, one registry:
        a mapping (``app.jobs = {"add": add}``), a sequence of ``@job``
        functions (``app.jobs = (add, count_features)``), or the decorator
        (``@app.job()`` above the function). Each is validated at once, and the
        runtime builds the registry again from the result when the plugin
        starts.
        """
        if not self._declared_jobs:
            return self._jobs
        declared: dict[str, Callable[..., Any]] = {}
        if self._jobs is not None:
            from qgis_sdk.jobs import JobRegistry

            registry = JobRegistry.from_declaration(
                self._jobs, path=f"Plugin {self.id!r}"
            )
            declared = {name: registry.function(name) for name in registry.names}
        declared.update(self._declared_jobs)
        return declared

    @jobs.setter
    def jobs(self, declaration: Any) -> None:
        if declaration is not None:
            from qgis_sdk.jobs import JobRegistry

            registry = JobRegistry.from_declaration(
                declaration, path=f"Plugin {self.id!r}"
            )
            shared = sorted(set(registry.names) & set(self._declared_jobs))
            if shared:
                raise QgisSdkDeclarationError(
                    f"Plugin {self.id!r}: {shared[0]!r} is both assigned in `jobs` "
                    "and declared with @app.job; keep one declaration per name"
                )
        self._jobs = declaration

    def job(
        self,
        function: Callable[..., Any] | None = None,
        /,
        *,
        key: str | None = None,
        id: str | None = None,
        title: str | None = None,
    ) -> Any:
        """Declare one ``@job`` function as ``ctx.jobs.<name>``, decorator style.

        ``@app.job(id="demo.sum", title="Sum")`` and ``@app.job()`` both work;
        ``key=`` renames the entry the way a mapping key does. The name is the
        function's, snake_cased, exactly as a sequence entry of ``app.jobs``
        derives it. The function keeps its ``@job`` metadata - applied here
        when the author did not - so ``describe_job(add)`` works either way.

        Args:
            function: The job function, when used as ``@app.job`` bare.
            key: The entry name to register it under.
            id: The job id to declare, or ``None`` to derive one.
            title: The job title to declare, or ``None`` to derive one.
        """
        if function is None:
            return lambda target: self.job(target, key=key, id=id, title=title)
        return register_declared_job(self, function, key, id, title)

    def surface(self, surface: type[S]) -> type[S]:
        """Declare a Dialog or Dock class as this application's surface.

        Args:
            surface: The Dialog or Dock class to declare.

        Returns:
            The class, unchanged, so the call reads as a decorator.

        Raises:
            QgisSdkDeclarationError: The class is not a surface, or it
                carries placement metadata (decision-87).
        """
        from qgis_sdk.ui.surfaces import is_surface_class

        if not is_surface_class(surface):
            raise QgisSdkDeclarationError("surfaces must be Dialog/Dock subclasses")
        if bindings_of(surface):
            raise QgisSdkDeclarationError(
                f"{surface.__name__}: placement metadata sits on a surface; "
                "stack it on an action that opens the surface (decision-87)"
            )
        self._surfaces.append(surface)
        return surface

    def add_provider(self, provider: Provider) -> None:
        """Register a Processing provider.

        Args:
            provider: The Processing provider to register.
        """
        self._providers.append(provider)

    def describe(self) -> PluginDescription:
        return describe_lowered_plugin(self._plugin_class())


class _QgisSdkPluginMixin2:
    def _plugin_class(self) -> type:
        """Lower the collected declarations into one SDK plugin class."""
        members: dict[str, Any] = {
            "surfaces": tuple(self._surfaces),
            "providers": tuple(self._providers),
        }
        if self.module is not None:
            members["__module__"] = self.module
        jobs = self.jobs
        if jobs is not None:
            members["jobs"] = jobs
        for id, title, function, events in self._actions:
            validate_handler(function, events, id)
            members[function.__name__] = lowered_handler(id, title, function, events)
        return plugin(id=self.id, title=self.title)(
            type("_ApplicationPlugin", (), members)
        )


class QgisSdkPlugin(_QgisSdkPluginMixin1, _QgisSdkPluginMixin2, ActionRegistry):
    """Collect functions explicitly and lower them to an SDK plugin class."""

    def __init__(
        self,
        *,
        id: str | None = None,
        title: str | None = None,
        actions: Any = None,
        providers: Any = None,
    ) -> None:
        """Collect a plugin's declarations explicitly, deriving id and title.

        Args:
            id: The plugin id, or ``None`` to derive it from the declaring module.
            title: The plugin title, or ``None`` to derive it from the id.
            actions: Bare ``@action`` functions to register, or ``None`` for
                none; nothing registers until this constructor runs.
            providers: Processing providers to register, or ``None`` for none.
        """
        module = _declaring_module()
        id = _plugin_id(id, module)
        title = _plugin_title(title, id)
        validate_metadata(id, title)
        super().__init__()
        self.id = id
        self.title = title
        #: The module that declared this application, kept because a host needs
        #: it for the paths a declaration names (a toolbar icon lives beside
        #: the plugin, not beside the runtime) - `qgis_sdk.app.run` fills it.
        self.module = module if isinstance(module, str) else None
        _start_declarations(self, actions, providers, module)

    @property
    def placed_actions(self) -> tuple[QgisSdkAction, ...]:
        """The renderable entry per listed action that carries placement.

        Built from the application's explicit registrations - the constructor
        lists and anything registered through the registry - so the host
        renders every place an action was declared at (decision-87).
        """
        return resolve_placed_actions(self._actions)


def _start_declarations(
    self: QgisSdkPlugin, actions: Any, providers: Any, module: str | None
) -> None:
    """The declaration fields and constructor lists, once the base is up.

    Args:
        self: The application being constructed.
        actions: The ``actions=`` sequence, or ``None`` for none.
        providers: The ``providers=`` sequence, or ``None`` for none.
        module: The declaring module's name, for the placement refusal.
    """
    self._surfaces: list[type[Surface]] = []
    initial_plugin_fields(self)
    if actions is not None:
        collect_declared_actions(self, actions)
    if providers is not None:
        collect_declared_providers(self, providers)
    refuse_stray_placement(module, self._actions)


def _declaring_module() -> str | None:
    try:
        module = sys._getframe(2).f_globals.get("__name__")
    except (AttributeError, ValueError):  # pragma: no cover - no frame to read
        return None
    return module if isinstance(module, str) else None


def _plugin_id(id: str | None, module: str | None) -> str:
    if id is not None:
        return id
    if not isinstance(module, str) or module == "__main__":
        raise QgisSdkDeclarationError(
            "cannot derive plugin id from the declaring module; pass id= explicitly"
        )
    return module


def _plugin_title(title: str | None, id: str) -> str:
    if title is not None:
        return title
    if not isinstance(id, str):
        raise QgisSdkDeclarationError("id and title must be strings")
    parts = id.split(".")
    name = parts[-2] if len(parts) > 1 and parts[-1] == "plugin" else parts[-1]
    return derive_title(name.replace("-", "_"))


def _describe_function(function):
    entry = function.__qgis_sdk_app_action__
    app = QgisSdkPlugin(id="application.description", title="Application description")
    app._actions = [entry]
    description = app.describe()
    return description.actions[0] if entry[3] is None else description.streams[0]


register_describer("__qgis_sdk_app_action__", _describe_function)
register_predicate_describer(
    lambda target: isinstance(target, QgisSdkPlugin), lambda app: app.describe()
)


