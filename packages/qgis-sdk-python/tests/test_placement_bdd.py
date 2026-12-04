"""Placement resolution: ``@menu``/``@toolbar``/``@shortcut`` on listed actions."""

import pytest
from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin, menu, shortcut, toolbar
from qgis_sdk.declarations._plugin import action

scenarios("features/placement.feature")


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
