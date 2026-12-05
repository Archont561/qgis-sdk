"""Streams discovered from generator actions (decision-87, TASK-171 AC5)."""

from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass

from pytest_bdd import given, scenarios, then, when
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.core import PluginContext
from qgis_sdk.declarations import QgisSdkDeclarationError
from qgis_sdk.declarations._plugin import action

scenarios("features/streams_discovery.feature")


@dataclass(frozen=True)
class Reading:
    value: float


@given(
    "an application whose action is a generator yielding a payload class",
    target_fixture="app",
)
def generator_app() -> QgisSdkPlugin:
    @action(id="watch", title="Watch gauge")
    def watch(ctx: PluginContext):
        yield Reading(value=1.0)

    return QgisSdkPlugin(id="discovery.generator", title="Generator", actions=[watch])


@when("the application is described", target_fixture="description")
def describe_app(app: QgisSdkPlugin):
    return app.describe()


@then("the description lists the generator as a stream")
def listed_as_stream(description) -> None:
    assert [item.handler for item in description.streams] == ["watch"]
    assert description.actions == ()


@then("the stream's data payload schema matches the payload class")
def payload_matches(description) -> None:
    from qgis_sdk.declarations._schemas import _schema, object_schema

    assert description.streams[0].events == {
        "data": object_schema(
            {"value": _schema(float, "value", result=True)}, ["value"]
        )
    }


@given(
    "an application pair whose generator and @stream declare one contract",
    target_fixture="pair",
)
def declared_pair() -> tuple[QgisSdkPlugin, QgisSdkPlugin]:
    def discovered_function():
        @action(id="watch", title="Watch gauge")
        def watch(ctx: PluginContext):
            yield Reading(value=1.0)

        return watch

    def declared_function():
        # The registry method is the declaration: it takes a bare function.
        def watch(ctx: PluginContext):
            yield Reading(value=1.0)

        return watch

    discovered = QgisSdkPlugin(
        id="discovery.pair", title="Pair", actions=[discovered_function()]
    )
    declared = QgisSdkPlugin(id="discovery.pair", title="Pair")
    declared.stream(id="watch", title="Watch gauge", events={"data": Reading})(
        declared_function()
    )
    return discovered, declared


@when("both applications are described", target_fixture="descriptions")
def describe_both(pair: tuple[QgisSdkPlugin, QgisSdkPlugin]):
    return pair[0].describe(), pair[1].describe()


@then("their stream descriptions are equal")
def streams_equal(descriptions) -> None:
    discovered, declared = descriptions
    assert discovered.streams == declared.streams
    assert discovered.streams[0].events == declared.streams[0].events


@given(
    "an application whose action yields a kinded payload mapping",
    target_fixture="app",
)
def kinded_app() -> QgisSdkPlugin:
    @action(id="watch", title="Watch gauge")
    def watch(ctx: PluginContext):
        yield Reading(value=1.0)
        yield {"kind": "progress", "payload": Reading(value=0.5)}

    return QgisSdkPlugin(id="discovery.kinded", title="Kinded", actions=[watch])


@then("the stream advertises the kinded payload beside data")
def kinded_advertised(description) -> None:
    assert sorted(description.streams[0].events) == ["data", "progress"]


@given("an application whose action is an async iterator", target_fixture="app")
def async_app() -> QgisSdkPlugin:
    @action(id="watch", title="Watch gauge")
    async def watch(ctx: PluginContext) -> AsyncIterator[Reading]:
        yield Reading(value=1.0)

    return QgisSdkPlugin(id="discovery.async", title="Async", actions=[watch])


@given("an application whose action returns a plain value", target_fixture="app")
def plain_app() -> QgisSdkPlugin:
    @action(id="count", title="Count")
    def count(ctx: PluginContext) -> int:
        return 1

    return QgisSdkPlugin(id="discovery.plain", title="Plain", actions=[count])


@then("the description lists the action among the actions")
def listed_as_action(description) -> None:
    assert [item.id for item in description.actions] == ["count"]
    assert description.streams == ()


@when("a generator action yielding a bare name is declared", target_fixture="outcome")
def declare_bare_name() -> str:
    try:

        @action(id="bad", title="Bad")
        def bad(ctx: PluginContext) -> Iterator[Reading]:
            item = Reading(value=1.0)
            yield item
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming the inference")
def refused_inference(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "infer" in outcome


@when(
    "a generator action yielding an unknown event kind is declared",
    target_fixture="outcome",
)
def declare_unknown_kind() -> str:
    try:

        @action(id="bad", title="Bad")
        def bad(ctx: PluginContext):
            yield {"kind": "ticks", "payload": Reading(value=1.0)}
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming the event kinds")
def refused_kind(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "stream event kind" in outcome


@when(
    "a generator action yielding an unsupported payload is declared",
    target_fixture="outcome",
)
def declare_unsupported() -> str:
    try:

        @action(id="bad", title="Bad")
        def bad(ctx: PluginContext):
            yield object()
    except QgisSdkDeclarationError as error:
        return f"refused: {error}"
    return "declared"


@then("the declaration is refused naming the payload")
def refused_payload(outcome: str) -> None:
    assert outcome.startswith("refused:")
    assert "unsupported" in outcome
