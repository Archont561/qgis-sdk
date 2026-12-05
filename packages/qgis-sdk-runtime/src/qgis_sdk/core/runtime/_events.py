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
from qgis_sdk.declarations._triggers import TRIGGER_ATTRIBUTE, TRIGGER_PROPERTY
from qgis_sdk.models import QgisSdkUiError

Subscribers = dict[type, list[tuple[Callable[..., object], str | None]]]


def attach_event_dispatch(
    context: PluginContext,
    plugin_class: type,
    descriptions: Iterable[Any],
    bound: dict[str, Callable[..., object]],
) -> None:
    """Hand the context the dispatcher over this runtime's subscribers.

    Subscribers are every declared action on its auto-derived trigger plus
    its ``@on`` subscriptions, keyed by their exact event class; the
    implicit trigger subscription is registered first so the owner runs
    before an action that subscribed to it for sequencing (decision-87).
    """
    subscribers = _build_subscribers(plugin_class, descriptions, bound)
    object.__setattr__(context, "_events", _make_dispatcher(context, subscribers))


class TriggerEmitMixin:
    """Emitting an action's auto-derived trigger through the bus (decision-87)."""

    def emit_trigger(self, action_id: str) -> object | None:
        """Dispatch a declared action's trigger; what a placement click does.

        The trigger, not the function, so the dispatcher is the single
        execution path for a click, a declared ``@on`` and a programmatic
        emit alike. Emitting it from a console or a test invokes the
        action the same way.

        Args:
            action_id: The id of the declared action whose trigger to emit.

        Returns:
            The owning action's result, so a host can report a job handle.

        Raises:
            QgisSdkUiError: The plugin is not running, no action declares
                that id, or the action carries no trigger.
        """
        dispatcher = getattr(self.context, "_events", None)
        if dispatcher is None:
            raise QgisSdkUiError("triggers dispatch only while the plugin runs")
        return dispatcher(_trigger_class(self, action_id)())


def _trigger_class(runtime: Any, action_id: str) -> type:
    """The generated trigger class of one declared action, by its id.

    Raises:
        QgisSdkUiError: No action declares that id, or it carries no
            trigger.
    """
    description = next(
        (item for item in runtime.description.actions if item.id == action_id),
        None,
    )
    if description is None:
        raise QgisSdkUiError(f"no action {action_id!r} is declared")
    member = vars(runtime._plugin_class).get(description.handler)
    if isinstance(member, (staticmethod, classmethod)):
        member = member.__func__
    trigger = getattr(member, TRIGGER_PROPERTY, None)
    if trigger is None:
        raise QgisSdkUiError(f"action {action_id!r} has no trigger to emit")
    return trigger


def _make_dispatcher(context: PluginContext, subscribers: Subscribers) -> Any:
    """Build ``ctx.emit``: one bus for payloads and payload-less triggers.

    A trigger has no payload, so its subscribers receive ``None`` where a
    payload event delivers the instance, and the owning action is
    registered first - a trigger dispatch returns its result, so a host
    can still report a job handle from a placement click.
    """

    def dispatch(instance: object) -> object | None:
        if not hasattr(type(instance), EVENT_ATTRIBUTE):
            raise QgisSdkUiError(
                "ctx.emit takes an instance of an @event class; "
                f"{type(instance).__name__} is not one"
            )
        context.scope.ensure_open()
        owner_result, failures = _run_subscribers(
            subscribers, instance, hasattr(type(instance), TRIGGER_ATTRIBUTE)
        )
        _propagate_failures(failures)
        return owner_result

    return dispatch


def _run_subscribers(
    subscribers: Subscribers, instance: object, is_trigger: bool
) -> tuple[object | None, list[BaseException]]:
    """Run every subscriber of ``instance``; the trigger owner's result first."""
    failures: list[BaseException] = []
    owner_result: object | None = None
    entries = subscribers.get(type(instance), ())
    for index, (handler, parameter_name) in enumerate(entries):
        try:
            payload = None if is_trigger else instance
            result = (
                handler()
                if parameter_name is None
                else handler(**{parameter_name: payload})
            )
        except BaseException as error:  # noqa: BLE001 - attempt all first
            failures.append(error)
        else:
            if is_trigger and index == 0:
                owner_result = result
    return owner_result, failures


def _build_subscribers(
    plugin_class: type,
    descriptions: Iterable[Any],
    bound: dict[str, Callable[..., object]],
) -> Subscribers:
    """Collect the bus's subscribers: the implicit triggers first, then ``@on``.

    Every action is implicitly subscribed to its own trigger, so a placement
    click, a declared subscription and a programmatic emit all run through
    this one dispatcher (decision-87); the owner is registered before any
    other action that subscribed to its trigger for sequencing.
    """
    subscribers: Subscribers = {}
    entries = _handler_entries(plugin_class, descriptions, bound)
    for action_id, member, parameter in entries:
        trigger = getattr(member, TRIGGER_PROPERTY, None)
        if trigger is not None:
            subscribers.setdefault(trigger, []).append((bound[action_id], parameter))
    for action_id, member, parameter in entries:
        own_trigger = getattr(member, TRIGGER_PROPERTY, None)
        for event_class in getattr(member, ON_ATTRIBUTE, ()):
            if event_class is own_trigger:
                continue  # the implicit subscription above already covers it
            subscribers.setdefault(event_class, []).append(
                (bound[action_id], parameter)
            )
    return subscribers


def _handler_entries(
    plugin_class: type,
    descriptions: Iterable[Any],
    bound: dict[str, Callable[..., object]],
) -> list[tuple[str, Any, str | None]]:
    """The (action id, member, event parameter) of every declared action."""
    entries: list[tuple[str, Any, str | None]] = []
    for description in descriptions:
        member = vars(plugin_class).get(description.handler)
        if member is None:
            continue
        if isinstance(member, (staticmethod, classmethod)):
            member = member.__func__
        entries.append((description.id, member, event_parameter(member)))
    return entries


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
