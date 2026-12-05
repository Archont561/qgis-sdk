"""Flat constructor registration: ``actions=``/``providers=`` and contract-only ``@event``."""

import pytest
from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.core import PluginContext
from qgis_sdk.declarations import QgisSdkDeclarationError
from qgis_sdk.declarations._plugin import action
from qgis_sdk.providers import Provider

scenarios("features/flat_authoring.feature")


@given(
    "a plain function carrying a bare action declaration",
    target_fixture="action_function",
)
def action_function() -> object:
    @action
    def refresh_results(ctx: PluginContext) -> None:
        return None

    return refresh_results


@given(
    "another action function declaring the same id", target_fixture="duplicate_function"
)
def duplicate_function() -> object:
    @action(id="refresh_results")
    def other_name(ctx: PluginContext) -> None:
        return None

    return other_name


@given(
    "a second action function with a different name", target_fixture="second_function"
)
def second_function() -> object:
    @action
    def watch_layers(ctx: PluginContext) -> None:
        return None

    return watch_layers


@when(
    "an application is constructed with that action in its actions list",
    target_fixture="app",
)
def construct_app(action_function: object) -> QgisSdkPlugin:
    return QgisSdkPlugin(id="example.flat", title="Flat", actions=[action_function])


@when(
    "an application is constructed with both in its actions list",
    target_fixture="construction_error",
)
def construct_duplicate(
    action_function: object, duplicate_function: object
) -> BaseException:
    try:
        QgisSdkPlugin(
            id="example.flat",
            title="Flat",
            actions=[action_function, duplicate_function],
        )
    except QgisSdkDeclarationError as error:
        return error
    raise AssertionError("construction with a duplicate id did not raise")


@when(
    "two applications are each constructed with one of them",
    target_fixture="app_pair",
)
def construct_pair(
    action_function: object, second_function: object
) -> tuple[QgisSdkPlugin, QgisSdkPlugin]:
    first = QgisSdkPlugin(id="example.one", title="One", actions=[action_function])
    second = QgisSdkPlugin(id="example.two", title="Two", actions=[second_function])
    return (first, second)


@then("the application describes one action")
def describes_one_action(app: QgisSdkPlugin) -> None:
    assert len(app.describe().actions) == 1


@then("the action id is the function name")
def action_id(app: QgisSdkPlugin) -> None:
    assert app.describe().actions[0].id == "refresh_results"


@then("the action title reads as a sentence")
def action_title(app: QgisSdkPlugin) -> None:
    assert app.describe().actions[0].title == "Refresh results"


@then("the construction is refused with a duplicate id message")
def refused_duplicate(construction_error: BaseException) -> None:
    assert "duplicate" in str(construction_error)


@then("a later construction with the first action alone succeeds")
def later_construction_succeeds(action_function: object) -> None:
    app = QgisSdkPlugin(id="example.flat", title="Flat", actions=[action_function])
    assert [entry.id for entry in app.describe().actions] == ["refresh_results"]


@then("each application describes only its own action")
def isolation(app_pair: tuple[QgisSdkPlugin, QgisSdkPlugin]) -> None:
    first, second = app_pair
    assert [entry.id for entry in first.describe().actions] == ["refresh_results"]
    assert [entry.id for entry in second.describe().actions] == ["watch_layers"]


@given("a processing provider with an id and a title", target_fixture="provider")
def provider() -> Provider:
    return Provider(id="example.tools", title="Example tools")


@when(
    "an application is constructed with that provider in its providers list",
    target_fixture="app",
)
def construct_with_provider(provider: Provider) -> QgisSdkPlugin:
    return QgisSdkPlugin(id="example.flat", title="Flat", providers=[provider])


@then("the application exposes that provider")
def exposes_provider(app: QgisSdkPlugin) -> None:
    assert [entry.id for entry in app.providers] == ["example.tools"]


@given("an application instance", target_fixture="bare_app")
def bare_app() -> QgisSdkPlugin:
    return QgisSdkPlugin(id="example.flat", title="Flat")


@when(
    "the application is inspected for composition methods",
    target_fixture="composition_methods",
)
def inspect_composition(bare_app: QgisSdkPlugin) -> list[str]:
    return [name for name in dir(bare_app) if "include" in name]


@then("it has no include method")
def no_include(composition_methods: list[str]) -> None:
    assert composition_methods == []


@given("a payload Schema subclass", target_fixture="payload_class")
def payload_class() -> type:
    from qgis_sdk.declarations import Schema

    class SelectionChanged(Schema):
        layer_id: str

    return SelectionChanged


@when("the class is decorated as an event", target_fixture="event_class")
def decorate_as_event(payload_class: type) -> type:
    from qgis_sdk.declarations._plugin import event

    return event(payload_class)


@then("it carries event metadata with an id derived from its name")
def carries_event_metadata(event_class: type) -> None:
    from qgis_sdk.declarations._metadata import Metadata

    declared = vars(event_class).get("__qgis_sdk_event__")
    assert isinstance(declared, Metadata)
    assert declared.id == "selection_changed"


@given("a payload Schema subclass decorated as an event", target_fixture="event_class")
def decorated_payload_class() -> type:
    from qgis_sdk.declarations import Schema
    from qgis_sdk.declarations._plugin import event

    class SelectionChanged(Schema):
        layer_id: str

    return event(SelectionChanged)


@when(
    "an application is constructed with that class in an events list",
    target_fixture="refusal",
)
def construct_with_events(event_class: type) -> str:
    with pytest.raises(TypeError):
        QgisSdkPlugin(id="example.flat", title="Flat", events=[event_class])
    return "refused"


@then("the construction is refused")
def construction_refused(refusal: str) -> None:
    assert refusal == "refused"
