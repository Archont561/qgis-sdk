"""Component signals: native default signals, the element decorator, removals.

TASK-171 AC7: components emit their default signals natively with typed
payloads, handlers attach through the element decorator, the bus carries
only ``@event`` classes, and component action triggers (RunButton, Form
submission) are gone.
"""

from __future__ import annotations

import inspect
import textwrap
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from qgis_sdk.core import PluginContext, PluginRuntime, ResourceScope
from qgis_sdk.declarations import Schema
from qgis_sdk.declarations._plugin import action, event, on
from qgis_sdk.testing import build_surface, fake_ui_context
from qgis_sdk.ui import Dialog, Form, Number
from qgis_sdk.ui.components import Button

scenarios("features/component_signals.feature")


@event
class RunRequested(Schema):
    source: str


@dataclass
class _Notes:
    def info(self, message: str) -> None:
        """Swallow the message; the scenario does not assert on it."""


@dataclass
class Held:
    """A built surface plus the payloads its handlers recorded."""

    built: Any
    recorded: list[Any] = field(default_factory=list)
    nested: list[Any] = field(default_factory=list)


@dataclass
class Recorded:
    """A booted plugin and the events its actions received."""

    context: PluginContext
    runtime: PluginRuntime
    received: list[Any] = field(default_factory=list)
    refusal: str = ""

    def emit(self, instance: object) -> str:
        try:
            self.context.emit(instance)
        except BaseException as error:  # noqa: BLE001 - the step reports it
            return f"refused: {type(error).__name__}: {error}"
        return "emitted"


def _boot(app, scope: ResourceScope) -> Recorded:
    context = PluginContext(_Notes(), scope)
    runtime = PluginRuntime(app, context)
    runtime.start()
    return Recorded(context=context, runtime=runtime)


@pytest.fixture
def scope_resource() -> Iterator[ResourceScope]:
    scope = ResourceScope()
    yield scope
    scope.close()


@pytest.fixture
def ui_ctx(scope_resource: ResourceScope):
    return fake_ui_context(scope_resource.child())


# -- a Button carries a clicked signal ------------------------------------------


@given(
    parsers.parse('a surface holding a Button named "{name}"'), target_fixture="built"
)
def holding_button(name: str, ui_ctx) -> Held:
    panel = type("Panel", (Dialog,), {"__module__": __name__, name: Button(name)})
    held = Held(built=build_surface(panel, ui_ctx))
    getattr(held.built.surface, name).clicked.subscribe(held.recorded.append)
    return held


@when("the test clicks the live Button")
def click_live_button(built: Held) -> None:
    built.built.surface.run.click()


@then("the handler received one Button.Clicked payload")
def one_clicked_payload(built: Held) -> None:
    (payload,) = built.recorded
    assert type(payload).__name__ == "Clicked"
    assert type(payload).__module__.startswith("qgis_sdk")


@then("the payload carries the button name")
def payload_has_name(built: Held) -> None:
    assert built.recorded[0].name == "run"


# -- an input carries a changed signal ------------------------------------------


@given(
    parsers.parse('a surface holding a Number input named "{name}"'),
    target_fixture="built_input",
)
def holding_input(name: str, ui_ctx) -> Held:
    panel = type("Panel", (Dialog,), {"__module__": __name__, name: Number(name)})
    held = Held(built=build_surface(panel, ui_ctx))
    getattr(held.built.surface, name).changed.subscribe(held.recorded.append)
    return held


@when(parsers.parse("the test sets the input's value to {value:d}"))
def set_input_value(built_input: Held, value: int) -> None:
    built_input.built.surface.count.set_value(value)


@then("the handler received one Changed payload")
def one_changed_payload(built_input: Held) -> None:
    (payload,) = built_input.recorded
    assert type(payload).__name__ == "Changed"


@then(parsers.parse('the payload carries the name "{name}" and the value {value:d}'))
def changed_payload_fields(built_input: Held, name: str, value: int) -> None:
    payload = built_input.recorded[0]
    assert (payload.name, payload.value) == (name, value)


# -- no emits parameter ----------------------------------------------------------


@when('the test builds Button("run", emits=[])', target_fixture="emits_error")
def build_with_emits() -> BaseException | None:
    try:
        Button("run", emits=[])
    except TypeError as error:
        return error
    return None


@then("construction refused it with TypeError")
def refused_emits(emits_error) -> None:
    assert isinstance(emits_error, TypeError)


# -- no handler-less emission ----------------------------------------------------


@given("a plugin that records every event it dispatches", target_fixture="recording")
def recording_plugin(scope_resource: ResourceScope) -> Recorded:
    from qgis_sdk import QgisSdkPlugin

    received: list[Any] = []

    @on(RunRequested)
    @action(id="signals.watch", title="Watch")
    def watch(ctx: PluginContext, event: RunRequested) -> None:
        received.append(event)

    app = QgisSdkPlugin(id="signals.recorder", title="Recorder", actions=[watch])
    booted = _boot(app, scope_resource.child())
    booted.received = received
    return booted


@when("a handler-less Button is clicked")
def click_handlerless() -> None:
    Button("idle").click()


@then("the plugin recorded no event")
def no_event_recorded(recording) -> None:
    assert recording.received == []


# -- the bus refuses a component payload ----------------------------------------


@given("a running plugin", target_fixture="running")
def running_plugin(scope_resource: ResourceScope) -> Recorded:
    from qgis_sdk import QgisSdkPlugin

    @on(RunRequested)
    @action(id="signals.bus_watch", title="Bus watch")
    def watch(ctx: PluginContext, event: RunRequested) -> None:
        """Only here so the plugin has an action to subscribe."""

    app = QgisSdkPlugin(id="signals.bus", title="Bus", actions=[watch])
    return _boot(app, scope_resource.child())


@when("ctx.emit is given a Button.Clicked instance", target_fixture="emit_answer")
def emit_component_payload(running) -> str:
    return running.emit(Button("run").Clicked(name="run"))


@then("the emit is refused as not a declared event")
def emit_refused(emit_answer) -> None:
    assert emit_answer.startswith("refused: QgisSdkUiError")
    assert "@event" in emit_answer


# -- the class-var root ----------------------------------------------------------


@given("a surface class declaring", target_fixture="declared")
def declared_surface(docstring: str, ui_ctx) -> Any:
    body = textwrap.indent(textwrap.dedent(docstring).strip("\n"), "    ")
    namespace: dict[str, Any] = {
        "__module__": __name__,
        "Button": Button,
        "Dialog": Dialog,
    }
    exec(f"class Declared(Dialog):\n{body}", namespace)  # noqa: S102 - the scenario's code
    return build_surface(namespace["Declared"], ui_ctx)


@when("the surface opens and the live export Button is clicked")
def click_declared(declared) -> None:
    declared.surface.export.click()


@then("the handler recorded one Button.Clicked payload")
def declared_recorded(declared) -> None:
    (payload,) = declared.surface.pressed
    assert type(payload).__name__ == "Clicked"
    assert payload.name == "export"


# -- the runtime root ------------------------------------------------------------


@when("a nested handler decorates the live handle with @btn.clicked")
def decorate_live_handle(built: Held) -> None:
    btn = built.built.surface.run

    @btn.clicked
    def nested(event) -> None:
        built.nested.append(event)


@when("the live Button is clicked")
def click_again(built: Held) -> None:
    built.built.surface.run.click()


@then("the nested handler recorded one Button.Clicked payload")
def nested_recorded(built: Held) -> None:
    (payload,) = built.nested
    assert type(payload).__name__ == "Clicked"
    assert payload.name == "run"


# -- the bridge ------------------------------------------------------------------


@given("a plugin declares", target_fixture="bridge_plugin")
def bridge_declares(docstring: str, scope_resource: ResourceScope) -> Recorded:
    from qgis_sdk import QgisSdkPlugin

    received: list[Any] = []
    body = textwrap.dedent(docstring).strip("\n")
    namespace: dict[str, Any] = {
        "__module__": __name__,
        "Schema": Schema,
        "event": event,
        "on": on,
        "action": action,
        "PluginContext": PluginContext,
        "received": received,
    }
    exec(body, namespace)  # noqa: S102 - the scenario's code
    ping = namespace["ping"]
    app = QgisSdkPlugin(id="signals.bridge", title="Bridge", actions=[ping])
    booted = _boot(app, scope_resource.child())
    booted.received = received
    booted.event_class = namespace["RunRequested"]  # type: ignore[attr-defined]
    return booted


@given(
    "the plugin's surface holds a Button whose decorated handler emits RunRequested",
    target_fixture="bridge_panel",
)
def _bridge_panel_step(bridge_plugin) -> Any:
    panel = type("Panel", (Dialog,), {"__module__": __name__, "run": Button("run")})
    built = build_surface(panel, bridge_plugin.context)
    btn = built.surface.run

    @btn.clicked
    def go(event) -> None:
        bridge_plugin.context.emit(
            bridge_plugin.event_class(source=event.name)  # type: ignore[attr-defined]
        )

    return built


@when("the plugin opens its surface and the Button is clicked")
def bridge_click(bridge_plugin, bridge_panel) -> None:
    bridge_panel.surface.run.click()


@then('the action received one RunRequested with the source "run"')
def bridge_received(bridge_plugin) -> None:
    (received,) = bridge_plugin.received
    assert isinstance(received, bridge_plugin.event_class)  # type: ignore[attr-defined]
    assert received.source == "run"


# -- removals --------------------------------------------------------------------


@when("the test imports RunButton from qgis_sdk.ui", target_fixture="import_error")
def import_run_button() -> BaseException | None:
    try:
        from qgis_sdk.ui import RunButton  # noqa: F401
    except ImportError as error:
        return error
    return None


@then("the import fails")
def import_fails(import_error) -> None:
    assert isinstance(import_error, ImportError)


@when("the test inspects the Form API")
def inspect_form_api() -> None:
    """Nothing to do: the assertion is the inspection."""


@then("Form exposes no submit, no for_action and no action_id")
def form_has_no_triggers() -> None:
    assert not hasattr(Form, "submit")
    assert not hasattr(Form, "for_action")
    assert "action_id" not in inspect.signature(Form.__init__).parameters
