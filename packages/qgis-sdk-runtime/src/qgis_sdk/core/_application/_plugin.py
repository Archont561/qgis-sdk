"""Explicit plugin declarations and composition."""

from __future__ import annotations

import inspect
from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING, Any, TypeVar

from qgis_sdk.core.contexts import PluginContext
from qgis_sdk.declarations import (
    QgisSdkDeclarationError,
    attach_describe,
    validate_given,
)
from qgis_sdk.declarations._triggers import (
    attach_trigger,
    validate_event_subscriptions,
)

if TYPE_CHECKING:
    from qgis_sdk.core._application._sdk_plugin import QgisSdkPlugin


def initial_plugin_fields(self: QgisSdkPlugin) -> None:
    """The mutable declarations a plugin starts with."""
    self._providers: list[Provider] = []
    self._jobs: Any = None
    self._declared_jobs: dict[str, Callable[..., Any]] = {}
    self.context_factory: Callable[[object | None], PluginContext] | None = None


if TYPE_CHECKING:
    from qgis_sdk.providers import Provider
    from qgis_sdk.ui.surfaces import Surface
F = TypeVar("F", bound=Callable[..., Any])
S = TypeVar("S", bound="Surface")
_Entry = tuple[str, str, Callable[..., Any], dict[str, Any] | None]


def _action_entry(function: Any) -> _Entry:
    """The registry entry a bare ``@action`` function already declares.

    Args:
        function: A candidate from the constructor's ``actions=`` list.

    Raises:
        QgisSdkDeclarationError: The candidate is not a function or carries
            no ``@action`` declaration.
    """
    if not inspect.isfunction(function):
        raise QgisSdkDeclarationError("actions= takes functions")
    declared = vars(function).get("__qgis_sdk_action__")
    if declared is None:
        streamed = vars(function).get("__qgis_sdk_stream__")
        if streamed is not None:
            return (streamed.id, streamed.title, function, dict(streamed.events))
        existing = vars(function).get("__qgis_sdk_app_action__")
        if (
            isinstance(existing, tuple)
            and len(existing) == 4
            and existing[2] is function
        ):
            return existing
        name = getattr(function, "__name__", repr(function))
        raise QgisSdkDeclarationError(
            f"{name}: actions= requires a function decorated with @action"
        )
    return (declared.id, declared.title, function, None)


def collect_declared_actions(self: QgisSdkPlugin, functions: Any) -> None:
    """Register bare ``@action`` functions from the constructor list.

    Every candidate is read and the whole list validated against the
    collection before anything is registered, so a rejected list changes
    nothing (decision-87: registration is flat, explicit and atomic).

    Args:
        functions: The ``actions=`` sequence the application was built with.

    Raises:
        QgisSdkDeclarationError: A candidate carries no declaration, or the
            list duplicates an id or handler name already registered.
    """
    candidates = [_action_entry(function) for function in functions]
    before = self._actions
    self._extend(candidates)
    try:
        for entry in candidates:
            validate_event_subscriptions(entry[2], entry[0])
            attach_describe(entry[2])
            entry[2].__qgis_sdk_app_action__ = entry
            # The declaration is consumed into the application marker so
            # ``describe(function)`` routes through the registered entry, the
            # way a function registered through the application does.
            vars(entry[2]).pop("__qgis_sdk_action__", None)
    except BaseException:
        self._actions = before
        raise


def collect_declared_providers(self: QgisSdkPlugin, providers: Any) -> None:
    """Take the constructor's provider list, all or nothing.

    Args:
        providers: The ``providers=`` sequence the application was built with.

    Raises:
        QgisSdkDeclarationError: An entry is not a Provider, or an id is
            duplicated inside the list or against what is already registered.
    """
    from qgis_sdk.providers import Provider

    candidates = list(providers)
    if any(not isinstance(provider, Provider) for provider in candidates):
        raise QgisSdkDeclarationError("providers= takes Provider instances")
    provider_ids: set[str] = set()
    for provider in (*self._providers, *candidates):
        if provider.id in provider_ids:
            raise QgisSdkDeclarationError(f"duplicate provider id {provider.id!r}")
        provider_ids.add(provider.id)
    self._providers = [*self._providers, *candidates]


def validate_metadata(id: str, title: str) -> None:
    if not isinstance(id, str) or not isinstance(title, str):
        raise QgisSdkDeclarationError("id and title must be strings")
    validate_given(id, title)


def _declare_job_function(
    function: Callable[..., Any], id: str | None, title: str | None
) -> None:
    """Apply ``@job`` metadata to a function the author left undecorated."""
    from qgis_sdk.jobs import job as declare_job

    if id is not None or title is not None:
        declare_job(id=id, title=title)(function)
    elif "__qgis_sdk_job__" not in vars(function):
        declare_job(function)


def _job_registry_conflict(
    self: QgisSdkPlugin, name: str, function: Callable[..., Any]
) -> None:
    """One call validates the name, decoration, reserved names and collisions."""
    from qgis_sdk.jobs import JobRegistry

    path = f"Plugin {self.id!r}"
    JobRegistry.from_declaration({**self._declared_jobs, name: function}, path=path)
    if self._jobs is None:
        return
    assigned = JobRegistry.from_declaration(self._jobs, path=path)
    if name in assigned:
        raise QgisSdkDeclarationError(
            f"Plugin {self.id!r}: {name!r} is both assigned in `jobs` and "
            "declared with @app.job; keep one declaration per name"
        )


def register_declared_job(
    self: QgisSdkPlugin,
    function: Callable[..., Any],
    key: str | None,
    id: str | None,
    title: str | None,
) -> Any:
    """Validate and record one decorator-declared job."""
    if not inspect.isfunction(function):
        raise QgisSdkDeclarationError("@app.job declares a function")
    from qgis_sdk.declarations import derive_id

    _declare_job_function(function, id, title)
    name = key if key is not None else derive_id(function.__name__)
    if name in self._declared_jobs:
        raise QgisSdkDeclarationError(
            f"Plugin {self.id!r}: two jobs are named {name!r}; give one of "
            "them another name with @app.job(key=...)"
        )
    _job_registry_conflict(self, name, function)
    self._declared_jobs = {**self._declared_jobs, name: function}
    return function


def _refuse_double_declaration(function: Callable[..., Any]) -> None:
    """Refuse a function that already carries an SDK action or stream."""
    if any(
        marker in vars(function)
        for marker in ("__qgis_sdk_action__", "__qgis_sdk_stream__")
    ):
        raise QgisSdkDeclarationError(
            "function already has an SDK action or stream declaration"
        )


class ActionRegistry:
    """A reusable, explicitly included collection of functions."""

    def __init__(self) -> None:
        self._actions: list[_Entry] = []

    def action(self, *, id: str, title: str) -> Callable[[F], F]:
        """Register a function as an action of this collection.

        Args:
            id: The action id to register under.
            title: The action title.
        """
        validate_metadata(id, title)

        def register(function: F) -> F:
            self._register(id, title, function, None)
            return function

        return register

    def stream(
        self, *, id: str, title: str, events: Mapping[str, Any]
    ) -> Callable[[F], F]:
        """Register a function as a stream of this collection.

        Args:
            id: The stream id to register under.
            title: The stream title.
            events: The event kinds the stream emits.
        """
        validate_metadata(id, title)

        def register(function: F) -> F:
            self._register(id, title, function, dict(events))
            return function

        return register

    def _register(
        self,
        id: str,
        title: str,
        function: Callable[..., Any],
        events: dict[str, Any] | None,
    ) -> None:
        if not inspect.isfunction(function):
            raise QgisSdkDeclarationError("registration requires a function")
        entry = (id, title, function, events)
        existing = vars(function).get("__qgis_sdk_app_action__")
        if existing is not None and existing != entry:
            raise QgisSdkDeclarationError(
                "duplicate function with different application metadata"
            )
        _refuse_double_declaration(function)
        if events is None:
            attach_trigger(function, id)
        before = self._actions
        self._extend([entry])
        try:
            attach_describe(function)
        except BaseException:
            self._actions = before
            raise
        function.__qgis_sdk_app_action__ = entry

    def _extend(self, candidates: list[_Entry]) -> None:
        combined = [*self._actions, *candidates]
        if any(not inspect.isfunction(entry[2]) for entry in combined):
            raise QgisSdkDeclarationError("registration requires a function")
        ids = [entry[0] for entry in combined]
        names = [entry[2].__name__ for entry in combined]
        if len(ids) != len(set(ids)) or len(names) != len(set(names)):
            raise QgisSdkDeclarationError("duplicate action id or handler name")
        self._actions = combined
