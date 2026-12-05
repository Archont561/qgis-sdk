"""Event contracts, ``@on`` subscriptions and ``ctx.emit`` dispatch."""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.core import PluginContext, PluginRuntime, ResourceScope
from qgis_sdk.declarations import QgisSdkDeclarationError, Schema
from qgis_sdk.declarations._plugin import action, event, on

scenarios("features/events.feature")


@dataclass
class _Notes:
    """The bare notifications a context without a host needs."""

    def info(self, message: str) -> None:
        """Swallow the message; the scenario does not assert on it."""


@dataclass
class Harness:
    """A started application and the records its subscribers fill."""

    context: PluginContext
    runtime: PluginRuntime
    event_class: type
    received: list[Any] = field(default_factory=list)
    outcome: str = ""

    def emit(self, instance: object) -> str:
        try:
            self.context.emit(instance)
        except BaseException as error:  # noqa: BLE001 - the step reports it
            return f"refused: {type(error).__name__}: {error}"
        return "emitted"


def _start(app: QgisSdkPlugin, scope: ResourceScope, event_class: type) -> Harness:
    context = PluginContext(_Notes(), scope)
    runtime = PluginRuntime(app, context)
    runtime.start()
    return Harness(context=context, runtime=runtime, event_class=event_class)


@pytest.fixture
def scope_resource() -> Iterator[ResourceScope]:
    scope = ResourceScope()
    yield scope
    scope.close()


@given("a payload Schema subclass carrying a field", target_fixture="payload")
def payload_class() -> type:
    class SelectionChanged(Schema):
        layer_id: str

    return SelectionChanged


@when("the class is decorated as an event", target_fixture="decorated")
def decorate_payload(payload: type) -> type:
    return event(payload)


@then("it carries event metadata with an id derived from its name")
def carries_metadata(decorated: type) -> None:
    declaration = vars(decorated)["__qgis_sdk_event__"]
    assert declaration.id == "selection_changed"


@then("an instance built with that field reads it directly")
def instance_reads_field(decorated: type) -> None:
    instance = decorated(layer_id="l1")
    assert instance.layer_id == "l1"


@when("a plain class is decorated as an event", target_fixture="outcome")
def decorate_plain() -> str:
    class Plain:
        note: str

    try:
        event(Plain)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming Schema")
def refused_naming_schema(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "Schema" in outcome


def _selection_changed() -> type:
    @event
    class SelectionChanged(Schema):
        layer_id: str

    return SelectionChanged


@given(
    "a running application whose action subscribes to an event",
    target_fixture="harness",
)
def running_subscriber(scope_resource: ResourceScope) -> Iterator[Harness]:
    selection_changed = _selection_changed()
    received: list[Any] = []

    @on(selection_changed)
    @action(id="watch", title="Watch")
    def watch(ctx: PluginContext, event: selection_changed) -> None:
        received.append(event)

    app = QgisSdkPlugin(id="events.subscriber", title="Subscriber", actions=[watch])
    harness = _start(app, scope_resource, selection_changed)
    harness.received = received
    yield harness
    harness.runtime.unload()


@when("the context emits an event instance", target_fixture="outcome")
def emit_instance(harness: Harness) -> str:
    harness.outcome = harness.emit(harness.event_class(layer_id="l1"))
    return harness.outcome


@then("the subscriber received that instance")
def subscriber_received(harness: Harness) -> None:
    (received,) = harness.received
    assert isinstance(received, harness.event_class)


@then("the instance's field reads directly")
def instance_field(harness: Harness) -> None:
    (received,) = harness.received
    assert received.layer_id == "l1"


@given(
    "a running application whose bare action subscribes to an event",
    target_fixture="harness",
)
def running_bare_subscriber(scope_resource: ResourceScope) -> Iterator[Harness]:
    selection_changed = _selection_changed()
    ran: list[Any] = []

    @on(selection_changed)
    @action(id="watch_bare", title="Watch bare")
    def watch_bare(ctx: PluginContext) -> None:
        ran.append("ran")

    app = QgisSdkPlugin(id="events.bare", title="Bare subscriber", actions=[watch_bare])
    harness = _start(app, scope_resource, selection_changed)
    harness.received = ran
    yield harness
    harness.runtime.unload()


@then("the bare subscriber ran")
def bare_ran(harness: Harness) -> None:
    assert harness.received == ["ran"]


@given(
    "an action subscribing to one event with a parameter annotated another",
    target_fixture="mismatched",
)
def mismatched_subscription() -> object:
    selection_changed = _selection_changed()

    @event
    class OtherChanged(Schema):
        note: str

    @on(selection_changed)
    @action(id="mismatched", title="Mismatched")
    def mismatched(ctx: PluginContext, event: OtherChanged) -> None:
        return None

    return mismatched


@when("the application is constructed with that action", target_fixture="outcome")
def construct_with_mismatch(mismatched: object) -> str:
    try:
        QgisSdkPlugin(id="events.mismatch", title="Mismatch", actions=[mismatched])
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "constructed"


@then("the construction is refused naming the mismatch")
def mismatch_refused(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "SelectionChanged" in outcome
    assert "OtherChanged" in outcome


@given("a running application", target_fixture="harness")
def running_application(scope_resource: ResourceScope) -> Iterator[Harness]:
    selection_changed = _selection_changed()

    @action(id="idle", title="Idle")
    def idle(ctx: PluginContext) -> None:
        return None

    app = QgisSdkPlugin(id="events.idle", title="Idle", actions=[idle])
    harness = _start(app, scope_resource, selection_changed)
    yield harness
    harness.runtime.unload()


@when("the context emits a plain object", target_fixture="outcome")
def emit_plain(harness: Harness) -> str:
    harness.outcome = harness.emit(object())
    return harness.outcome


@then("the emit is refused naming the event contract")
def emit_refused(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "@event" in outcome


@given(
    "a running application whose first subscriber fails with an interrupt",
    target_fixture="harness",
)
def running_failing_subscriber(scope_resource: ResourceScope) -> Iterator[Harness]:
    selection_changed = _selection_changed()
    order: list[Any] = []

    @on(selection_changed)
    @action(id="first_sub", title="First subscriber")
    def first_sub(ctx: PluginContext, event: selection_changed) -> None:
        order.append("first")
        raise KeyboardInterrupt("subscriber interrupted")

    @on(selection_changed)
    @action(id="second_sub", title="Second subscriber")
    def second_sub(ctx: PluginContext, event: selection_changed) -> None:
        order.append("second")

    app = QgisSdkPlugin(
        id="events.failing",
        title="Failing subscriber",
        actions=[first_sub, second_sub],
    )
    harness = _start(app, scope_resource, selection_changed)
    harness.received = order
    yield harness
    harness.runtime.unload()


@then("the later subscriber still ran in declaration order")
def later_ran(harness: Harness) -> None:
    assert harness.received == ["first", "second"]


@then("the interruption propagated")
def interruption_propagated(harness: Harness) -> None:
    assert "KeyboardInterrupt" in harness.outcome


@when("the context emits an event instance twice", target_fixture="outcome")
def emit_twice(harness: Harness) -> str:
    first = harness.emit(harness.event_class(layer_id="l1"))
    second = harness.emit(harness.event_class(layer_id="l2"))
    harness.outcome = f"{first};{second}"
    return harness.outcome


@then("the subscriber received two instances")
def received_twice(harness: Harness) -> None:
    assert len(harness.received) == 2
    assert [item.layer_id for item in harness.received] == ["l1", "l2"]


@given(
    "an application whose action subscribes to one event and ignores another",
    target_fixture="described_app",
)
def described_application() -> QgisSdkPlugin:
    selection_changed = _selection_changed()

    @event
    class OtherChanged(Schema):
        note: str

    @on(selection_changed)
    @action(id="watch_only", title="Watch only")
    def watch_only(ctx: PluginContext) -> None:
        return None

    return QgisSdkPlugin(id="events.described", title="Described", actions=[watch_only])


@when("the application is described", target_fixture="description")
def describe_application(described_app: QgisSdkPlugin) -> object:
    return described_app.describe()


@then("the description carries the subscribed event's payload schema")
def description_carries_event(description: object) -> None:
    subscribed = next(
        item for item in description.events if item.id == "selection_changed"
    )
    assert "layer_id" in subscribed.payload["properties"]


@then("the unsubscribed event is absent")
def unsubscribed_absent(description: object) -> None:
    assert [item.id for item in description.events] == [
        "selection_changed",
        "watch_only",  # the action's auto-derived trigger (decision-87)
    ]


@then("the action's auto-derived trigger appears as an event")
def trigger_appears(description: object) -> None:
    trigger = next(item for item in description.events if item.id == "watch_only")
    assert trigger.payload == {
        "type": "object",
        "properties": {},
        "additionalProperties": False,
    }


@when("an action stacks a subscription on a plain class", target_fixture="outcome")
def on_plain_class() -> str:
    class NotAnEvent:
        note: str

    try:

        @on(NotAnEvent)
        @action(id="bad_sub", title="Bad subscription")
        def bad_sub(ctx: PluginContext) -> None:
            return None
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming the event decorator")
def on_refused(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "@event" in outcome


# -- auto-derived triggers (decision-87 AC12) ---------------------------------


@given("an application with one plain action", target_fixture="described_app")
def plain_action_app() -> QgisSdkPlugin:
    @action(id="refresh_results", title="Refresh results")
    def refresh_results(ctx: PluginContext) -> None:
        return None

    return QgisSdkPlugin(
        id="events.trigger", title="Trigger", actions=[refresh_results]
    )


@then("the description carries an event with the action's id")
def trigger_event_present(description: object) -> None:
    trigger = next(
        (item for item in description.events if item.id == "refresh_results"), None
    )
    assert trigger is not None, [item.id for item in description.events]


@then("that event's payload is empty")
def trigger_payload_empty(description: object) -> None:
    trigger = next(item for item in description.events if item.id == "refresh_results")
    assert trigger.payload == {
        "type": "object",
        "properties": {},
        "additionalProperties": False,
    }


@given(
    "a running application whose action records what it receives",
    target_fixture="recording",
)
def running_recorder(scope_resource: ResourceScope) -> Iterator[Harness]:
    received: list[Any] = []
    selection_changed = _selection_changed()

    @action(id="record", title="Record")
    def record(ctx: PluginContext, event: selection_changed | None = None) -> None:
        received.append(event)

    app = QgisSdkPlugin(id="events.recording", title="Recording", actions=[record])
    harness = _start(app, scope_resource, _selection_changed())
    harness.received = received  # type: ignore[attr-defined]
    harness.trigger_function = record  # type: ignore[attr-defined]
    yield harness
    harness.runtime.unload()


@when("the context emits the action's trigger", target_fixture="outcome")
def emit_own_trigger(recording: Harness) -> str:
    trigger = recording.trigger_function.trigger  # type: ignore[attr-defined]
    try:
        recording.context.emit(trigger())
    except BaseException as error:  # noqa: BLE001 - the step reports it
        return f"refused: {type(error).__name__}: {error}"
    return "emitted"


@then("the action ran with no payload")
def ran_with_no_payload(recording: Harness) -> None:
    assert recording.received == [None]  # type: ignore[attr-defined]


@given(
    "a running application whose second action subscribes to the first's trigger",
    target_fixture="sequencing",
)
def running_sequencing(scope_resource: ResourceScope) -> Iterator[Harness]:
    order: list[str] = []

    @action(id="first", title="First")
    def first(ctx: PluginContext) -> None:
        order.append("first")

    @on(first.trigger)
    @action(id="second", title="Second")
    def second(ctx: PluginContext) -> None:
        order.append("second")

    app = QgisSdkPlugin(id="events.sequence", title="Sequence", actions=[first, second])
    harness = _start(app, scope_resource, _selection_changed())
    harness.order = order  # type: ignore[attr-defined]
    harness.trigger_function = first  # type: ignore[attr-defined]
    yield harness
    harness.runtime.unload()


@when("the context emits the first action's trigger", target_fixture="outcome")
def emit_first_trigger(sequencing: Harness) -> str:
    trigger = sequencing.trigger_function.trigger  # type: ignore[attr-defined]
    try:
        sequencing.context.emit(trigger())
    except BaseException as error:  # noqa: BLE001 - the step reports it
        return f"refused: {type(error).__name__}: {error}"
    return "emitted"


@then("the owner ran before the subscriber")
def owner_before_subscriber(sequencing: Harness) -> None:
    assert sequencing.order == ["first", "second"]  # type: ignore[attr-defined]


@when("an action stacks a subscription on its own trigger", target_fixture="outcome")
def subscribe_own_trigger() -> str:
    @action(id="solo", title="Solo")
    def solo(ctx: PluginContext) -> None:
        return None

    try:
        on(solo.trigger)(solo)
        QgisSdkPlugin(id="events.solo", title="Solo", actions=[solo])
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "constructed"


@then("the construction is refused naming the implicit subscription")
def own_trigger_refused(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "implicitly subscribed" in outcome


@when("a placed action declares a required event parameter", target_fixture="outcome")
def placed_required_event() -> str:
    from qgis_sdk.bindings import menu
    from qgis_sdk.declarations import Schema as _Schema

    @event(id="changed")
    class Changed(_Schema):
        note: str

    @menu("Vector")
    @action(id="placed_bad", title="Placed bad")
    def placed_bad(ctx: PluginContext, event: Changed) -> None:
        return None

    try:
        QgisSdkPlugin(id="events.placed", title="Placed", actions=[placed_bad])
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "constructed"


@then("the construction is refused naming the optional rule")
def optional_rule_refused(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "must be optional" in outcome
    assert "None = None" in outcome
