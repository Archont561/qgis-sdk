"""The auto-derived trigger event every action owns (decision-87)."""

from __future__ import annotations

from typing import Any

from qgis_sdk.declarations._contract import QgisSdkDeclarationError
from qgis_sdk.declarations._metadata import mark_class, method_metadata

#: The marker a generated per-action trigger class carries, naming the action
#: that owns it. A trigger has no payload, so the dispatcher delivers
#: ``None`` to its subscribers where a payload event delivers the instance.
TRIGGER_ATTRIBUTE = "__qgis_sdk_trigger__"
#: The attribute an action function carries its trigger class under, so
#: another action can ``@on(fn.trigger)`` and a test or console can emit it.
TRIGGER_PROPERTY = "trigger"


def attach_trigger(function: Any, action_id: str) -> None:
    """Give ``function`` the payload-less trigger event every action owns.

    The trigger's id is the action id - decision-30 already derived that id
    from the method name, or the author gave it explicitly - the action is
    implicitly subscribed to it, and a placement click dispatches it through
    the bus instead of calling the function (decision-87). The class is
    generated, never authored, and exposed as ``function.trigger``.

    Args:
        function: The action function gaining the trigger.
        action_id: The id the action declares; the trigger carries that id.

    Raises:
        QgisSdkDeclarationError: The function already carries a trigger for
            a different id.
    """
    existing = vars(function).get(TRIGGER_PROPERTY)
    if existing is not None:
        _require_same_trigger(existing, action_id)
        return
    trigger = _make_trigger_class(function, action_id)
    setattr(trigger, TRIGGER_ATTRIBUTE, action_id)
    setattr(function, TRIGGER_PROPERTY, trigger)


def _require_same_trigger(existing: type, action_id: str) -> None:
    """Refuse a second trigger under a different id; re-attach is a no-op."""
    from qgis_sdk.declarations._plugin import EVENT_ATTRIBUTE

    declared = getattr(existing, EVENT_ATTRIBUTE, None)
    if declared is None or declared.id != action_id:
        raise QgisSdkDeclarationError(
            f"{action_id}: the function already carries another trigger"
        )


def _make_trigger_class(function: Any, action_id: str) -> type:
    """Build the generated Schema subclass one action's trigger is."""
    from qgis_sdk.declarations._plugin import EVENT_ATTRIBUTE
    from qgis_sdk.declarations._schema import Schema

    class_name = "".join(
        character if character.isalnum() else "_" for character in action_id
    )
    trigger = type(
        f"{class_name}_trigger",
        (Schema,),
        {"__module__": getattr(function, "__module__", __name__)},
    )
    mark_class(
        trigger,
        EVENT_ATTRIBUTE,
        method_metadata(trigger, action_id, None),
        f"the trigger of action {action_id}",
    )
    return trigger


def refuse_own_trigger(
    subscriptions: tuple[Any, ...], own_trigger: Any, path: str
) -> None:
    """Refuse ``@on`` on the action's own trigger: the subscription is implicit.

    Args:
        subscriptions: The classes the action stacked ``@on`` with.
        own_trigger: The action's own trigger class, or None.
        path: The action id, used in the refusal.

    Raises:
        QgisSdkDeclarationError: The action subscribes to its own trigger.
    """
    for subscribed in subscriptions:
        if subscribed is own_trigger:
            raise QgisSdkDeclarationError(
                f"{path}: @on names this action's own trigger, to which it "
                "is already implicitly subscribed (decision-87)"
            )


def validate_event_subscriptions(function: Any, path: str) -> None:
    """Check every ``@on`` subscription against the event parameter.

    A subscription to the action's own trigger is refused (it is implicit),
    a subscription to any trigger skips the payload check (a trigger carries
    no payload: ``None`` arrives), and a payload class must match the
    parameter's annotation.

    Args:
        function: The declared action carrying subscriptions and hints.
        path: The action id, used in the refusal.

    Raises:
        QgisSdkDeclarationError: A subscription names a class the event
            parameter does not accept, or the action's own trigger.
    """
    from qgis_sdk.declarations._plugin import ON_ATTRIBUTE, event_parameter
    from qgis_sdk.declarations._schemas import resolve_hints

    subscriptions = vars(function).get(ON_ATTRIBUTE, ())
    if not subscriptions:
        return
    refuse_own_trigger(subscriptions, vars(function).get(TRIGGER_PROPERTY), path)
    event_parameter_name = event_parameter(function)
    if event_parameter_name is None:
        return  # bare: runs with no arguments, so any subscription fits
    hints = resolve_hints(function, path)
    _refuse_mismatched_payload(subscriptions, hints.get(event_parameter_name), path)


def _refuse_mismatched_payload(
    subscriptions: tuple[Any, ...], expected: Any, path: str
) -> None:
    """Refuse a payload class the event parameter's annotation does not accept."""
    for subscribed in subscriptions:
        if getattr(subscribed, TRIGGER_ATTRIBUTE, None) is not None:
            continue  # a trigger carries no payload: None arrives, not a T
        if not issubclass(subscribed, expected):
            raise QgisSdkDeclarationError(
                f"{path}: @on({subscribed.__name__}) does not match the "
                f"event parameter annotated {expected.__name__}"
            )
