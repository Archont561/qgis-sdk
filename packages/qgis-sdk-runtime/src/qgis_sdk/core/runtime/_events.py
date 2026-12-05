"""Event dispatch: the ``@on`` subscribers a runtime hands to its context."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from qgis_sdk.core.contexts import PluginContext
from qgis_sdk.declarations._plugin import (
    EVENT_ATTRIBUTE,
    ON_ATTRIBUTE,
    event_parameter,
)
from qgis_sdk.models import QgisSdkUiError


def attach_event_dispatch(
    context: PluginContext,
    plugin_class: type,
    descriptions: Iterable[Any],
    bound: dict[str, Callable[..., object]],
) -> None:
    """Hand the context the dispatcher over this runtime's subscribers.

    Subscribers are the ``@on`` subscriptions of every declared action,
    keyed by their exact event class and kept in declaration order.
    """
    subscribers = _build_subscribers(plugin_class, descriptions, bound)
    object.__setattr__(context, "_events", _make_dispatcher(context, subscribers))


def _make_dispatcher(
    context: PluginContext,
    subscribers: dict[type, list[tuple[Callable[..., object], str | None]]],
) -> Callable[[object], None]:
    def dispatch(instance: object) -> None:
        if not hasattr(type(instance), EVENT_ATTRIBUTE):
            raise QgisSdkUiError(
                "ctx.emit takes an instance of an @event class; "
                f"{type(instance).__name__} is not one"
            )
        context.scope.ensure_open()
        failures: list[BaseException] = []
        for handler, parameter_name in subscribers.get(type(instance), ()):
            try:
                if parameter_name is None:
                    handler()
                else:
                    handler(**{parameter_name: instance})
            except BaseException as error:  # noqa: BLE001 - attempt all first
                failures.append(error)
        _propagate_failures(failures)

    return dispatch


def _build_subscribers(
    plugin_class: type,
    descriptions: Iterable[Any],
    bound: dict[str, Callable[..., object]],
) -> dict[type, list[tuple[Callable[..., object], str | None]]]:
    subscribers: dict[type, list[tuple[Callable[..., object], str | None]]] = {}
    for description in descriptions:
        member = vars(plugin_class).get(description.handler)
        if member is None:
            continue
        if isinstance(member, (staticmethod, classmethod)):
            member = member.__func__
        parameter = event_parameter(member)
        for event_class in getattr(member, ON_ATTRIBUTE, ()):
            subscribers.setdefault(event_class, []).append(
                (bound[description.id], parameter)
            )
    return subscribers


def _propagate_failures(failures: list[BaseException]) -> None:
    """After every subscriber ran, surface what they raised (issue #241).

    A lone cancellation re-raises as itself; anything else becomes a group,
    so one failing subscriber never strands the ones after it.
    """
    if len(failures) == 1 and not isinstance(failures[0], Exception):
        raise failures[0]
    if failures:
        group = (
            ExceptionGroup
            if all(isinstance(failure, Exception) for failure in failures)
            else BaseExceptionGroup
        )
        raise group("Event subscribers failed", failures)
