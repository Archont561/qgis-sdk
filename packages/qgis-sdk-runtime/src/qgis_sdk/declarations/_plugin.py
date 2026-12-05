"""The decorators: ``@plugin``, ``@action``, ``@stream`` and the binding attributes."""

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import (
    Any,
)

from qgis_sdk.declarations._contract import STREAM_EVENT_KINDS, QgisSdkDeclarationError
from qgis_sdk.declarations._discover import declare_discovered_stream
from qgis_sdk.declarations._metadata import (
    Metadata,
    T,
    attach_describe,
    declare_class,
    mark_class,
    method_metadata,
    validate_given,
)


class _CcState:
    """A mutable record shared by the phases of one long function."""

    def __init__(_cc_self, **values):
        _cc_self.__dict__.update(values)


class _CcReturn:
    """An early return travelling out of a phase."""

    def __init__(_cc_self, value):
        _cc_self.value = value


def _cc_stream_p1(_s):
    validate_given(_s.id, _s.title)
    _s.label = _s.id if _s.id is not None else "stream"
    if not isinstance(_s.events, dict):
        raise QgisSdkDeclarationError(
            f"{_s.label}: events must be a mapping of kind to type"
        )
    if not _s.events:
        raise QgisSdkDeclarationError(
            f"{_s.label}: a stream declares at least one event kind"
        )


def _cc_stream_p2(_s):
    for kind in _s.events:
        _s.kind = kind
        if _s.kind not in STREAM_EVENT_KINDS:
            raise QgisSdkDeclarationError(
                f"{_s.label}: {_s.kind!r} is not a stream event kind; "
                f"use one of {', '.join(STREAM_EVENT_KINDS)}"
            )


def _cc_stream_p3(_s):

    def decorate(method: T) -> T:
        if not inspect.isfunction(method):
            raise QgisSdkDeclarationError("@stream requires an instance method")
        declared = method_metadata(method, _s.id, _s.title)
        _require_undeclared(method, declared.id, "@stream")
        refuse_bindings(method, "@stream")
        attach_describe(method)
        method.__qgis_sdk_stream__ = _StreamMetadata(
            declared.id, declared.title, dict(_s.events)
        )
        return method

    _s.decorate = decorate


def _cc_stream_p4(_s):

    return _CcReturn(_s.decorate)


PLUGIN_ATTRIBUTE = "__qgis_sdk_plugin__"
#: An SDK class with this dict describes itself as an action *result* (the
#: handle a job-submitting action returns); ``WIRE_VALUE_METHOD`` is how the
#: dispatcher turns the instance into that JSON.
WIRE_SCHEMA_ATTRIBUTE = "__qgis_sdk_schema__"
WIRE_VALUE_METHOD = "__qgis_sdk_wire__"


def plugin(
    cls: type[T] | None = None,
    /,
    *,
    id: str | None = None,
    title: str | None = None,
) -> Any:
    """Attach plugin metadata without wrapping or constructing the class.

    ``@plugin`` alone derives the id (``field_tools_<hash>`` for a class named
    ``FieldTools``) and the title (``Field Tools``); ``id=`` and ``title=``
    override either one.
    """
    decorate = declare_class(PLUGIN_ATTRIBUTE, "@plugin", id=id, title=title)

    def decorate_plugin(target: type[T]) -> type[T]:
        decorate(target)
        validate_plugin_bindings(target)
        return target

    if cls is None:
        return decorate_plugin
    return decorate_plugin(cls)


EVENT_ATTRIBUTE = "__qgis_sdk_event__"


def event(
    cls: type[T] | None = None,
    /,
    *,
    id: str | None = None,
) -> Any:
    """Attach event metadata to a payload class without registering it.

    ``@event`` alone derives the id from the class name (``SelectionChanged``
    becomes ``selection_changed``, the plain derivation a method id gets and
    never a location hash); ``id=`` overrides it. The decorated class stays a
    contract: the application constructor takes no events list, so an event
    reaches the wire only through the subscriptions of registered actions
    (decision-87).

    Args:
        cls: The payload class being decorated, when used bare.
        id: The id to give the event, or ``None`` to derive it.

    Returns:
        The decorated class, or the decorator when called with arguments.
    """
    validate_given(id, None)

    def decorate(target: type[T]) -> type[T]:
        return _declare_event(target, id)

    if cls is None:
        return decorate
    return decorate(cls)


def _declare_event(target: type[T], id: str | None) -> type[T]:
    """Stamp ``@event``'s marker on a payload class.

    Args:
        target: The class the decorator received.
        id: The id the author passed, or ``None`` to derive it.

    Returns:
        The decorated class.

    Raises:
        QgisSdkDeclarationError: The target is not a class.
    """
    if not inspect.isclass(target):
        raise QgisSdkDeclarationError("@event requires a class")
    from qgis_sdk.declarations._schema import Schema

    if not issubclass(target, Schema):
        raise QgisSdkDeclarationError(
            f"@event requires a Schema subclass (decision-87): "
            f"{target.__name__} carries no field contract"
        )
    mark_class(target, EVENT_ATTRIBUTE, method_metadata(target, id, None), "@event")
    return target


ON_ATTRIBUTE = "__qgis_sdk_on__"


def on(event_class: type[T]) -> Callable[[T], T]:
    """Subscribe the stacked ``@action`` to a declared event class.

    Args:
        event_class: The ``@event`` class to subscribe to.

    Returns:
        The decorator that appends the subscription.

    Raises:
        QgisSdkDeclarationError: The named class is not an ``@event``
            declaration, so there is no contract to subscribe to.
    """
    if not inspect.isclass(event_class) or not hasattr(event_class, EVENT_ATTRIBUTE):
        name = getattr(event_class, "__name__", repr(event_class))
        raise QgisSdkDeclarationError(
            f"@on subscribes to an @event class; {name} is not one"
        )

    def decorate(target: T) -> T:
        if not inspect.isfunction(target):
            raise QgisSdkDeclarationError("@on stacks on an @action function")
        subscriptions = vars(target).get(ON_ATTRIBUTE, ())
        vars(target)[ON_ATTRIBUTE] = subscriptions + (event_class,)
        return target

    return decorate


def event_parameter(function: Any) -> str | None:
    """The name of the action's ``@event``-annotated parameter, if any.

    Args:
        function: The action function whose signature is read.

    Returns:
        The parameter's name, or None when the action runs bare.
    """
    from qgis_sdk.declarations._schemas import resolve_hints

    try:
        hints = resolve_hints(function, getattr(function, "__name__", "action"))
    except QgisSdkDeclarationError:
        return None
    event_params = [
        name
        for name, annotation in hints.items()
        if name != "return"
        and inspect.isclass(annotation)
        and hasattr(annotation, EVENT_ATTRIBUTE)
    ]
    if not event_params:
        return None
    if len(event_params) > 1:
        raise QgisSdkDeclarationError(
            f"{getattr(function, '__name__', 'action')}: at most one @event "
            f"payload parameter, found {', '.join(sorted(event_params))}"
        )
    return event_params[0]


def validate_event_subscriptions(function: Any, path: str) -> None:
    """Check every ``@on`` subscription against the event parameter.

    Args:
        function: The declared action carrying subscriptions and hints.
        path: The action id, used in the refusal.

    Raises:
        QgisSdkDeclarationError: A subscription names a class that the
            event parameter's annotation does not accept.
    """
    subscriptions = vars(function).get(ON_ATTRIBUTE, ())
    if not subscriptions:
        return
    event_parameter_name = event_parameter(function)
    if event_parameter_name is None:
        return  # bare: runs with no arguments, so any subscription fits
    from qgis_sdk.declarations._schemas import resolve_hints

    hints = resolve_hints(function, path)
    expected = hints.get(event_parameter_name)
    for subscribed in subscriptions:
        if not issubclass(subscribed, expected):
            raise QgisSdkDeclarationError(
                f"{path}: @on({subscribed.__name__}) does not match the "
                f"event parameter annotated {expected.__name__}"
            )


BINDINGS_ATTRIBUTE = "__qgis_sdk_bindings__"
BINDING_ORDER_ATTRIBUTE = "__qgis_sdk_binding_order__"


def bindings_of(target: object) -> tuple[Any, ...]:
    """The Desktop bindings declared on ``target`` itself (:mod:`qgis_sdk.bindings`).

    Read from ``vars`` so a binding on a parent class is never the child's;
    innermost decorator first, the way the source reads bottom-up.

    Args:
        target: The class or function the binding decorators were applied to.
    """
    if not hasattr(target, "__dict__"):
        return ()
    return tuple(vars(target).get(BINDINGS_ATTRIBUTE, ()))


def refuse_bindings(
    target: Any, decorator: str, *, instead: str = "bind an @action instead"
) -> None:
    """``@job``/``@stream``/``@tool`` applied over a binding: refuse, with a way forward.

    A binding puts a button on a surface, and a surface invokes an operation by
    its id, so it belongs on an ``@action``.

    Args:
        target: The function the decorator was applied to.
        decorator: The decorator's own spelling, for the message.
        instead: What to do instead, spelled for the reader.

    Raises:
        QgisSdkDeclarationError: The target carries a binding.
    """
    if bindings_of(target):
        raise QgisSdkDeclarationError(
            f"{decorator} cannot carry a toolbar, menu or shortcut binding "
            f"({target.__name__}); {instead}"
        )


def validate_plugin_bindings(cls: type) -> None:
    """Refuse a method that carries a binding but no ``@action``.

    ``@tool`` refuses a binding itself, in either order; a plain method is
    refused here, when the class is created, because that is where the
    declaration would have had to be.
    """
    for name, member in vars(cls).items():
        function = member.__func__ if isinstance(member, staticmethod) else member
        if not inspect.isfunction(function) or not bindings_of(function):
            continue
        if not hasattr(function, "__qgis_sdk_action__"):
            raise QgisSdkDeclarationError(
                f"{cls.__name__}.{name} carries a binding but is not an @action; "
                "add one (a @tool is started by an @action that calls start())"
            )


def action(
    method: T | None = None,
    /,
    *,
    id: str | None = None,
    title: str | None = None,
) -> Any:
    """Attach allowlisted action metadata to an ordinary instance method.

    ``@action`` alone names the action after the method (``list_layers``, titled
    ``List layers``); ``id=`` and ``title=`` override either one.
    """
    validate_given(id, title)

    def decorate(method: T) -> T:
        if not inspect.isfunction(method):
            raise QgisSdkDeclarationError("@action requires an instance method")
        declared = method_metadata(method, id, title)
        _require_undeclared(method, declared.id, "@action")
        attach_describe(method)
        if declare_discovered_stream(method, declared):
            return method
        method.__qgis_sdk_action__ = declared
        return method

    if method is None:
        return decorate
    return decorate(method)


@dataclass(frozen=True)
class _StreamMetadata(Metadata):
    events: dict[str, Any]


def stream(
    *, events: Any, id: str | None = None, title: str | None = None
) -> Callable[[T], T]:
    """Attach stream metadata to an instance method that produces events.

    ``events`` maps each event kind the stream emits (``data``, ``progress``,
    ``state``) to the annotation of that kind's payload. It is the declaration of
    the wire (decision-28): the method's parameters are the subscribe request,
    its return annotation is not described (it still has to resolve, like every
    annotation), and a kind the map does not name is one the host refuses to
    emit. An omitted ``id`` or ``title`` comes from the method name, as for
    ``@action``.

    Args:
        events: Each event kind, mapped to the annotation of its payload.
        id: The identifier, or ``None`` to derive one.
        title: The label, or ``None`` to derive it.
    """
    _s = _CcState(events=events, id=id, title=title)
    for _p in (_cc_stream_p1, _cc_stream_p2, _cc_stream_p3, _cc_stream_p4):
        _r = _p(_s)
        if isinstance(_r, _CcReturn):
            return _r.value
    return None


def _require_undeclared(method: Any, id: str, decorator: str) -> None:
    """One method is one operation: it cannot be an action and a stream at once."""
    for marker in ("__qgis_sdk_action__", "__qgis_sdk_stream__"):
        if hasattr(method, marker):
            raise QgisSdkDeclarationError(f"{id}: duplicate {decorator} declaration")
