"""``ctx.ui`` as the runtime builder: no ``@ui``, no node functions, no bare name.

The builders assemble detached catalogue components inside an action body,
``ctx.ui.show`` windows the tree, a built handle wires through the same
signal decorators as a declared one, and an action's return answers rather
than opens (decision-87).
"""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.core import PluginContext, PluginRuntime, PluginServices, ResourceScope
from qgis_sdk.declarations import Schema
from qgis_sdk.declarations._plugin import action, event, on
from qgis_sdk.testing import FakeUi, RecordingNotifications
from qgis_sdk.ui import Button, Dialog
from qgis_sdk.ui.actions import ViewActions

scenarios("features/ui_namespace.feature")

#: What the built handle's nested handler recorded, reset per scenario.
CLICKED: list[Any] = []
#: What the subscriber action received through the bus, reset per scenario.
RECEIVED: list[Any] = []


@event
class ExportCancelled(Schema):
    source: str


class Panel(Dialog):
    title = "Panel"


@action(id="build.panel", title="Build panel")
def build_panel(ctx: PluginContext) -> str:
    export = ctx.ui.button("export", text="Export")
    cancel = ctx.ui.button("cancel", text="Cancel")

    @export.clicked
    def exported(event) -> None:
        CLICKED.append(event)
        ctx.emit(ExportCancelled(source=event.name))

    ctx.ui.show(ctx.ui.row(export, cancel))
    return "panel"


@on(ExportCancelled)
@action(id="watch.cancel", title="Watch cancel")
def watch_cancel(ctx: PluginContext, event: ExportCancelled) -> None:
    RECEIVED.append(event)


@action(id="answer.value", title="Answer value")
def answer_value(ctx: PluginContext) -> int:
    return 17


@action(id="answer.surface", title="Answer surface")
def answer_surface(ctx: PluginContext) -> None:
    # The annotation is the bridge contract; the value - a surface class -
    # answers the caller, and returning it must open nothing (decision-87).
    return Panel  # type: ignore[return-value]


@action(id="probe.bare", title="Probe the bare ui name")
def probe_bare(ctx: PluginContext) -> None:
    return ui  # type: ignore[return-value]  # noqa: F821 - the name must not exist


APP = QgisSdkPlugin(
    id="ui_namespace.builder",
    title="Builder",
    actions=[build_panel, watch_cancel, answer_value, answer_surface, probe_bare],
)


@dataclass
class Harness:
    """A started application over a recording fake, and one call's outcome."""

    context: PluginContext
    runtime: PluginRuntime
    ui: FakeUi
    actions: ViewActions


Outcome = tuple[str, ...] | tuple[str, Any] | tuple[str, str, str]


@pytest.fixture
def scope_resource() -> Iterator[ResourceScope]:
    scope = ResourceScope()
    yield scope
    scope.close()


@given("a running application that assembles through ctx.ui", target_fixture="harness")
def running_builder(scope_resource: ResourceScope) -> Harness:
    CLICKED.clear()
    RECEIVED.clear()
    ui = FakeUi(scope_resource)
    context = PluginContext(
        RecordingNotifications(scope_resource), scope_resource, PluginServices(ui=ui)
    )
    runtime = PluginRuntime(APP, context)
    runtime.start()
    return Harness(
        context=context,
        runtime=runtime,
        ui=ui,
        actions=ViewActions(runtime, view_id="ui_namespace"),
    )


@when(
    parsers.parse('the test calls the "{action_id}" action'),
    target_fixture="outcome",
)
def call_action(harness: Harness, action_id: str) -> Outcome:
    try:
        return ("answered", harness.actions.call(action_id))
    except BaseException as error:  # noqa: BLE001 - the step reports it
        return ("raised", type(error).__name__, str(error))


@when(
    "the test imports the ui decorator and the node functions from qgis_sdk.ui",
    target_fixture="import_error",
)
def import_ui_names() -> BaseException | None:
    try:
        from qgis_sdk.ui import button, columns, row, ui  # noqa: F401
    except ImportError as error:
        return error
    return None


@when('the test clicks the built handle named "export"')
def click_export(harness: Harness) -> None:
    (recorded,) = harness.ui.opened
    export, _cancel = recorded.surface.children()
    export.click()


@then("the import fails")
def import_fails(import_error: BaseException | None) -> None:
    assert isinstance(import_error, ImportError)


@then(parsers.parse("the call fails with {error_type}"))
def call_fails(outcome: Outcome, error_type: str) -> None:
    assert outcome[0] == "raised"
    assert outcome[1] == error_type


@then(parsers.parse("the call answers {value:d}"))
def call_answers_int(outcome: Outcome, value: int) -> None:
    assert outcome == ("answered", value)


@then('the call answers "panel"')
def call_answers_panel(outcome: Outcome) -> None:
    assert outcome == ("answered", "panel")


@then("the call answers the surface class")
def call_answers_surface(outcome: Outcome) -> None:
    assert outcome == ("answered", Panel)


@then("no window was opened")
def nothing_opened(harness: Harness) -> None:
    assert tuple(harness.ui.opened) == ()


@then("the fake recorded a row of two buttons")
def recorded_row(harness: Harness) -> None:
    (recorded,) = harness.ui.opened
    row = recorded.surface
    assert type(row).__name__ == "Row"
    export, cancel = row.children()
    assert (export.name, cancel.name) == ("export", "cancel")


@then('the handler received one Button.Clicked payload named "export"')
def handler_received_payload() -> None:
    (payload,) = CLICKED
    assert isinstance(payload, Button.Clicked)
    assert payload.name == "export"


@then('the subscriber received one ExportCancelled with the source "export"')
def subscriber_received_event() -> None:
    (received,) = RECEIVED
    assert isinstance(received, ExportCancelled)
    assert received.source == "export"
