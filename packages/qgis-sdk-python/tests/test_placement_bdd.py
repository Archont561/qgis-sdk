"""Placement resolution: ``@menu``/``@toolbar``/``@shortcut`` on listed actions."""

from collections.abc import Iterator

import pytest
from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin, menu, shortcut, toolbar
from qgis_sdk.core import PluginContext, PluginRuntime, ResourceScope
from qgis_sdk.declarations import QgisSdkDeclarationError
from qgis_sdk.declarations._plugin import action, on

scenarios("features/placement.feature")


@pytest.fixture
def scope() -> Iterator[ResourceScope]:
    """A resource scope the running scenarios start and close."""
    resource = ResourceScope()
    yield resource
    resource.close()


@given(
    "an action carrying menu, toolbar and shortcut declarations",
    target_fixture="placed_fn",
)
def placed_action() -> object:
    @menu("Plugins/Simple")
    @toolbar(icon="refresh.png", text="Refresh")
    @shortcut("Ctrl+R")
    @action(id="refresh_results", title="Refresh results")
    def refresh_results(ctx: object) -> None:
        return None

    return refresh_results


@when(
    "an application is constructed with that action in its actions list",
    target_fixture="app",
)
def construct_with_action(placed_fn: object) -> QgisSdkPlugin:
    return QgisSdkPlugin(id="placement.demo", title="Demo", actions=[placed_fn])


@then("the application exposes one placed action")
def exposes_one_placed(app: QgisSdkPlugin) -> None:
    assert [entry.id for entry in app.placed_actions] == ["refresh_results"]


@then("the placed action carries its menu path, toolbar button and key sequence")
def carries_places(app: QgisSdkPlugin) -> None:
    (entry,) = app.placed_actions
    assert entry.title == "Refresh results"
    assert entry.menus == ("Plugins/Simple",)
    assert [(bar.icon, bar.text) for bar in entry.toolbars] == [
        ("refresh.png", "Refresh")
    ]
    assert entry.shortcuts == ("Ctrl+R",)


@given("an action carrying two menu declarations", target_fixture="placed_fn")
def two_menu_action() -> object:
    @menu("Vector/Field tools")
    @menu("Plugins/Field tools")
    @action(id="buffer", title="Buffer")
    def buffer_selection(ctx: object) -> None:
        return None

    return buffer_selection


@then("the placed action carries both menu paths")
def carries_both_menus(app: QgisSdkPlugin) -> None:
    (entry,) = app.placed_actions
    assert entry.menus == ("Plugins/Field tools", "Vector/Field tools")


@given("a bomb wired as the QAction factory", target_fixture="calls")
def qaction_bomb(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    calls: list[str] = []

    def bomb() -> object:
        calls.append("called")
        raise AssertionError("decoration must not build a QAction")

    monkeypatch.setattr("qgis_sdk.adapters._qt.action_class", bomb)
    return calls


@when("an action is decorated with menu, toolbar and shortcut declarations")
def decorate_placed() -> None:
    @menu("Plugins/Simple")
    @toolbar(icon="refresh.png")
    @shortcut("Ctrl+R")
    @action(id="decorated", title="Decorated")
    def decorated(ctx: object) -> None:
        return None


@then("the QAction factory was never called")
def no_qaction(calls: list[str]) -> None:
    assert calls == []


@when(
    "an application registers an action with a menu parameter",
    target_fixture="refusal",
)
def register_with_menu_param() -> str:
    app = QgisSdkPlugin(id="placement.params", title="Params")
    try:
        app.action(id="placed", title="Placed", menu="Plugins/X")
    except TypeError:
        return "refused"
    return "accepted"


@then("the registration is refused")
def registration_refused(refusal: str) -> None:
    assert refusal == "refused"


@given(
    "a generated module declaring an application and an orphan placed function",
    target_fixture="orphan_module",
)
def orphan_module(tmp_path, monkeypatch: pytest.MonkeyPatch) -> str:
    package = tmp_path / "placement_orphan"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "plugin.py").write_text(
        "from qgis_sdk import QgisSdkPlugin, menu\n"
        "from qgis_sdk.declarations._plugin import action\n"
        "\n"
        "@menu('Plugins/Orphan')\n"
        "@action(id='orphan', title='Orphan')\n"
        "def orphan(ctx):\n"
        "    return None\n"
        "\n"
        "app = QgisSdkPlugin(id='placement.orphan', title='Orphan')\n",
        encoding="utf-8",
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    return f"{package.name}.plugin"


@when("the module is imported", target_fixture="import_outcome")
def import_orphan(orphan_module: str) -> str:
    import importlib

    try:
        importlib.import_module(orphan_module)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "imported"


@then("the import is refused naming the function")
def import_refused(import_outcome: str) -> None:
    assert import_outcome.startswith("refused:")
    assert "orphan" in import_outcome


@given("a surface class carrying a menu declaration", target_fixture="placed_surface")
def placed_surface() -> type:
    from qgis_sdk.ui import Dialog

    @menu("Plugins/Surface")
    class Panel(Dialog):
        title = "Panel"

        def build(self, ctx) -> object:
            return object()

    return Panel


@when("the application registers that surface", target_fixture="surface_refusal")
def register_surface(placed_surface: type) -> str:
    app = QgisSdkPlugin(id="placement.surface", title="Surface")
    try:
        app.surface(placed_surface)
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "registered"


@then("the registration is refused naming the surface")
def surface_refused(surface_refusal: str) -> None:
    assert surface_refusal.startswith("refused:")
    assert "Panel" in surface_refusal


# -- the click runs through the event bus (decision-87 AC12) -------------------


def _click(app: QgisSdkPlugin, runtime: PluginRuntime, entry_id: str) -> None:
    """Run the host's click path over ``entry_id`` without Qt."""
    from pathlib import Path

    from qgis_sdk.adapters.surfaces._bindings import DesktopBindings
    from qgis_sdk.adapters.surfaces._host import SurfaceHost
    from qgis_sdk.bindings import describe_bindings

    bindings = describe_bindings(app)
    surfaces = SurfaceHost(None, plugin_id=app.id, title="Placement", bindings=bindings)
    desktop = DesktopBindings(
        None,
        plugin_id=app.id,
        title="Placement",
        bindings=bindings,
        surfaces=surfaces,
        package_directory=Path(),
    )
    desktop.install(runtime)
    entry = next(item for item in bindings.entries if item.id == entry_id)
    desktop.trigger(entry)


class _BareNotes:
    """The bare notifications a context without a host needs."""

    def info(self, message: str) -> None:
        """Swallow the message; the scenario does not assert on it."""


@given(
    "a running application with a placed action and a trigger subscriber",
    target_fixture="harness",
)
def running_click(scope: ResourceScope) -> Iterator[dict]:
    order: list[str] = []

    @menu("Vector")
    @action(id="refresh_results", title="Refresh results")
    def refresh_results(ctx: PluginContext) -> None:
        order.append("clicked")

    @on(refresh_results.trigger)
    @action(id="after_refresh", title="After refresh")
    def after_refresh(ctx: PluginContext) -> None:
        order.append("subscriber")

    app = QgisSdkPlugin(
        id="placement.click", title="Click", actions=[refresh_results, after_refresh]
    )
    context = PluginContext(_BareNotes(), scope)
    runtime = PluginRuntime(app, context)
    runtime.start()
    yield {"app": app, "runtime": runtime, "order": order, "context": context}
    runtime.unload()


@when("the host clicks the placed action's entry", target_fixture="click_outcome")
def host_clicks(harness: dict) -> str:
    target = harness.get("entry_id", "refresh_results")
    try:
        _click(harness["app"], harness["runtime"], target)
    except BaseException as error:  # noqa: BLE001 - the step reports it
        return f"refused: {type(error).__name__}: {error}"
    return "clicked"


@then("the placed action ran")
def placed_ran(harness: dict) -> None:
    assert harness["order"][0] == "clicked"


@then("the trigger subscriber observed the dispatch")
def subscriber_observed(harness: dict) -> None:
    assert harness["order"] == ["clicked", "subscriber"]


@given(
    "a running application whose placed action opens a window through ctx.ui",
    target_fixture="harness",
)
def running_show(scope: ResourceScope) -> Iterator[dict]:
    opened: list[object] = []

    class Window:
        """The surface the action shows; the fake ui records it."""

    class FakeUi:
        def show(self, target: object) -> object:
            opened.append(target)
            return target

    @menu("Vector")
    @action(id="open_panel", title="Open panel")
    def open_panel(ctx: PluginContext) -> None:
        ctx.ui.show(Window)

    app = QgisSdkPlugin(id="placement.show", title="Show", actions=[open_panel])
    context = PluginContext(_BareNotes(), scope).with_services(ui=FakeUi())
    runtime = PluginRuntime(app, context)
    runtime.start()
    yield {
        "app": app,
        "runtime": runtime,
        "opened": opened,
        "function": open_panel,
        "context": context,
        "entry_id": "open_panel",
    }
    runtime.unload()


@then("the window opened once")
def opened_once(harness: dict, click_outcome: str) -> None:
    assert click_outcome == "clicked", click_outcome
    assert len(harness["opened"]) == 1


@when("the action's trigger is emitted directly", target_fixture="emit_outcome")
def emit_directly(harness: dict) -> str:
    try:
        harness["context"].emit(harness["function"].trigger())
    except BaseException as error:  # noqa: BLE001 - the step reports it
        return f"refused: {type(error).__name__}: {error}"
    return "emitted"


@then("the window opened twice")
def opened_twice(harness: dict) -> None:
    assert len(harness["opened"]) == 2
