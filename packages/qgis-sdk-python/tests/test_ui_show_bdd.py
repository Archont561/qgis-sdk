"""The one opener: ``ctx.ui.show`` over imported surfaces and built trees."""

from collections.abc import Iterator

import pytest
from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.core import PluginContext, PluginServices, ResourceScope
from qgis_sdk.testing import FakeUi, RecordingNotifications
from qgis_sdk.ui import Dialog, Text

scenarios("features/ui_show.feature")


class Panel(Dialog):
    title = "Panel"

    def build(self) -> object:
        return Text("panel", value="panel")


@pytest.fixture
def scope() -> Iterator[ResourceScope]:
    resource = ResourceScope()
    yield resource
    resource.close()


def _context(ui: FakeUi, scope: ResourceScope) -> PluginContext:
    return PluginContext(
        RecordingNotifications(scope), scope, PluginServices(ui=ui)
    )


@given(
    "an application declaring a surface with the surface decorator",
    target_fixture="app",
)
def declared_surface_app() -> QgisSdkPlugin:
    app = QgisSdkPlugin(id="ui_show.declared", title="Declared")
    app.surface(Panel)
    return app


@given("a context whose UI service is that application's fake", target_fixture="ctx")
def context_with_app_fake(app: QgisSdkPlugin, scope: ResourceScope) -> PluginContext:
    return _context(FakeUi(scope, app=app), scope)


@when("the context opens the surface through ctx.ui.show", target_fixture="answer")
def open_through_show(ctx: PluginContext) -> object:
    return ctx.ui.show(Panel)


@then("the fake recorded the opening of that surface")
def recorded_opening(ctx: PluginContext) -> None:
    (recorded,) = ctx.ui.opened
    assert recorded.surface is Panel


@then("the answer names that surface")
def answer_names_surface(answer: object, ctx: PluginContext) -> None:
    assert getattr(answer, "surface", answer) is Panel


@given(
    "a context whose UI service is a fake without an application",
    target_fixture="ctx",
)
def context_with_bare_fake(scope: ResourceScope) -> PluginContext:
    return _context(FakeUi(scope), scope)


@when("the context shows a built tree through ctx.ui.show", target_fixture="answer")
def show_built_tree(ctx: PluginContext) -> object:
    return ctx.ui.show(Text("greeting", value="hello"))


@then("the fake recorded an ephemeral window")
def recorded_ephemeral(ctx: PluginContext) -> None:
    (recorded,) = ctx.ui.opened
    assert getattr(recorded.surface, "name", None) == "greeting"


@when("the author registers a Dialog class as an action", target_fixture="refusal")
def register_surface_as_action() -> str:
    app = QgisSdkPlugin(id="ui_show.as_action", title="As action")
    from qgis_sdk.declarations import QgisSdkDeclarationError

    try:
        app.action(id="panel", title="Panel")(Panel)
    except (QgisSdkDeclarationError, TypeError) as error:
        return f"refused: {error}"
    return "accepted"


@then("the registration is refused naming a function")
def surface_action_refused(refusal: str) -> None:
    assert refusal.startswith("refused:")
    assert "function" in refusal


@when("an application is constructed with a surfaces parameter", target_fixture="refusal")
def construct_with_surfaces() -> str:
    try:
        QgisSdkPlugin(id="ui_show.surfaces", title="Surfaces", surfaces=[Panel])
    except TypeError:
        return "refused"
    return "accepted"


@then("the construction is refused")
def construction_refused(refusal: str) -> None:
    assert refusal == "refused"


@when("the authoring surface is asked for add_surface", target_fixture="refusal")
def ask_for_add_surface() -> str:
    app = QgisSdkPlugin(id="ui_show.add_surface", title="Add surface")
    if hasattr(app, "add_surface"):
        return "present"
    return "missing"


@then("the request is refused as missing")
def add_surface_missing(refusal: str) -> None:
    assert refusal == "missing"
