"""The provider: declaration is validated where a plugin author can see it fail."""

from __future__ import annotations

from typing import Annotated, Literal

import pytest
from qgis_sdk.algorithms import algorithm, describe_algorithm, parameter_kind
from qgis_sdk.core import AlgorithmContext, WorkerContext
from qgis_sdk.core.runtime import _declared_providers as declared_providers
from qgis_sdk.declarations import QgisSdkDeclarationError, Schema
from qgis_sdk.declarations._plugin import plugin
from qgis_sdk.models import (
    CrsInput,
    CrsParameter,
    LayerInput,
    LayerParameter,
    Metres,
    MetresParameter,
    VectorLayerInfo,
)
from qgis_sdk.providers import Provider, ProviderDescription
from sample_algorithms import buffer_layer, sample_provider


def _provider(algorithms=()) -> Provider:
    return Provider(id="test", title="Test provider", algorithms=algorithms)


class NoInput(Schema):
    """An algorithm that takes nothing: an input contract with no fields."""


class LayerOut(Schema):
    """The produced layer, as the host publishes it."""

    layer: VectorLayerInfo


class BufferishInput(Schema):
    """The fields the shared ``_buffer`` helper declares."""

    layer_id: LayerInput
    distance: Metres
    note: str = "n"


class IntOut(Schema):
    value: int


class FloatOut(Schema):
    value: float


class StrOut(Schema):
    value: str


class BoolOut(Schema):
    value: bool


class ModeIn(Schema):
    mode: Literal["a", "b"]


class BadModeIn(Schema):
    mode: Literal[1, 2]


class NestedIn(Schema):
    inner: list[str]


def _buffer(ctx: AlgorithmContext, input: BufferishInput) -> LayerOut:
    raise AssertionError("declaration must not run anything")


# -- what a declaration records ------------------------------------------------------


def test_a_provider_describes_its_algorithms_with_qualified_ids() -> None:
    declared = algorithm(id="buffer", title="Buffer", group="Geometry")(_buffer)
    provider = _provider(algorithms=[declared])

    description = provider.describe()

    assert isinstance(description, ProviderDescription)
    payload = description.to_dict()
    assert (payload["id"], payload["title"]) == ("test", "Test provider")
    assert payload["algorithms"][0]["qualified_id"] == "test:buffer"
    assert payload["algorithms"][0]["group"] == "Geometry"
    assert payload["algorithms"][0]["parameters"] == {
        "layer_id": "layer",
        "distance": "metres",
        "note": "string",
    }


def test_declaration_attaches_the_metadata_describe_needs() -> None:
    @algorithm(id="plain", title="Plain")
    def plain(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    provider = _provider(algorithms=[plain])

    assert describe_algorithm(plain).id == "plain"
    assert describe_algorithm(plain).provider_id == "test"
    assert provider.algorithms == (plain,)
    assert provider.function_for("plain") is plain
    assert repr(provider) == "Provider(id='test', title='Test provider')"


def test_the_derived_id_is_the_plain_function_name() -> None:
    @algorithm
    def smooth_geometries(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    @algorithm(group="Geometry")
    def buffer(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    provider = _provider(algorithms=[smooth_geometries, buffer])
    described = [describe_algorithm(function) for function in provider.algorithms]

    # The provider is the namespace, so the toolbox shows ``test:buffer`` and
    # not a hashed suffix the way a cross-module ``@job`` id needs one.
    assert [item.id for item in described] == ["smooth_geometries", "buffer"]
    assert [item.title for item in described] == ["Smooth geometries", "Buffer"]
    assert [item.qualified_id for item in described] == [
        "test:smooth_geometries",
        "test:buffer",
    ]


def test_a_duplicate_id_is_refused_atomically() -> None:
    @algorithm(id="once", title="Once")
    def once(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    @algorithm(id="once", title="Again")
    def again(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    with pytest.raises(QgisSdkDeclarationError, match="duplicate algorithm id"):
        _provider(algorithms=[once, again])

    # Nothing registered: the failed construction left both markers provider-less.
    assert describe_algorithm(once).provider_id is None
    assert describe_algorithm(again).provider_id is None
    assert _provider(algorithms=[once]).algorithms == (once,)


def test_a_function_cannot_be_declared_on_two_providers() -> None:
    @algorithm(id="mine", title="Mine")
    def mine(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    _provider(algorithms=[mine])

    with pytest.raises(QgisSdkDeclarationError, match="already declared"):
        Provider(id="other", title="Other", algorithms=[mine])


def test_the_class_form_is_refused_with_the_way_forward() -> None:
    class Buffer:
        def run(self, inputs: object) -> VectorLayerInfo: ...

    with pytest.raises(QgisSdkDeclarationError, match="class form was removed"):
        algorithm(id="buffer", title="Buffer")(Buffer)


def test_decorating_a_non_function_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="requires a function"):
        algorithm(id="obj", title="Obj")(object())  # type: ignore[arg-type]


def test_an_empty_group_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="group must be a nonempty"):
        algorithm(id="g", title="G", group=" ")


@pytest.mark.parametrize("bad_id", ["1abc", "has space", ""])
def test_the_provider_uses_the_shared_id_grammar(bad_id: str) -> None:
    with pytest.raises(QgisSdkDeclarationError, match="Invalid declaration id"):
        Provider(id=bad_id, title="Bad")


def test_an_explicit_bad_id_is_refused_before_the_function_exists() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="Invalid declaration id"):
        algorithm(id="9bad")


# -- the shape a declaration must have -----------------------------------------------


def test_a_missing_leading_context_parameter_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="first parameter must be the"):

        @algorithm
        def no_context(layer_id: LayerInput) -> LayerOut: ...

    with pytest.raises(QgisSdkDeclarationError, match="first parameter must be the"):

        @algorithm
        def wrong_context(ctx: WorkerContext, input: NoInput) -> LayerOut: ...

    with pytest.raises(QgisSdkDeclarationError, match="first parameter must be the"):

        @algorithm
        def nothing() -> LayerOut: ...


def test_a_coroutine_or_generator_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="plain synchronous function"):

        @algorithm
        async def later(ctx: AlgorithmContext, input: NoInput) -> LayerOut: ...

    with pytest.raises(QgisSdkDeclarationError, match="plain synchronous function"):

        @algorithm
        def stream(ctx: AlgorithmContext, input: NoInput) -> LayerOut:
            yield  # type: ignore[misc]


def test_an_unannotated_input_or_result_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="every input must be annotated"):

        @algorithm
        def bare(ctx: AlgorithmContext, value) -> LayerOut: ...  # type: ignore[no-untyped-def]

    with pytest.raises(QgisSdkDeclarationError, match="must declare its result"):

        @algorithm
        def silent(ctx: AlgorithmContext, input: NoInput): ...  # type: ignore[return-value]


def test_a_result_outside_the_output_schema_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="output Schema subclass"):

        @algorithm
        def table(ctx: AlgorithmContext, input: NoInput) -> dict[str, str]: ...  # type: ignore[return-value]


def test_each_output_kind_registers_and_describes_its_result() -> None:
    @algorithm
    def counted(ctx: AlgorithmContext, input: NoInput) -> IntOut: ...

    @algorithm
    def measured(ctx: AlgorithmContext, input: NoInput) -> FloatOut: ...

    @algorithm
    def titled(ctx: AlgorithmContext, input: NoInput) -> StrOut: ...

    @algorithm
    def flagged(ctx: AlgorithmContext, input: NoInput) -> BoolOut: ...

    provider = _provider(algorithms=[counted, measured, titled, flagged])
    described = provider.describe().algorithms
    kinds = {description.id: description.result_kind for description in described}
    assert kinds == {
        "counted": "outputNumber",
        "measured": "outputNumber",
        "titled": "outputString",
        "flagged": "outputBoolean",
    }


def test_an_input_outside_the_parameter_kinds_is_refused_naming_it() -> None:
    def nested(ctx: AlgorithmContext, input: NestedIn) -> LayerOut: ...

    with pytest.raises(QgisSdkDeclarationError) as error:
        algorithm(nested)

    assert "algorithm nested.inner" in str(error.value)
    assert "use Annotated markers" in str(error.value)
    # The refused function keeps no marker: it neither describes nor registers.
    with pytest.raises(QgisSdkDeclarationError, match="requires a function with"):
        describe_algorithm(nested)


def test_a_literal_input_is_the_enum_kind() -> None:
    @algorithm
    def mode(ctx: AlgorithmContext, input: ModeIn) -> LayerOut: ...

    assert describe_algorithm(mode).kinds == {"mode": "enum"}


def test_a_literal_of_non_strings_is_refused_rather_than_guessed() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="enum choices must be strings"):

        @algorithm
        def mode(ctx: AlgorithmContext, input: BadModeIn) -> LayerOut: ...


def test_a_variadic_input_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="variadic"):

        @algorithm
        def many(ctx: AlgorithmContext, *values: str) -> LayerOut: ...  # type: ignore[no-untyped-def]


@pytest.mark.parametrize(
    ("annotation", "message"),
    [
        (Annotated[int, LayerParameter()], "must be a str layer id"),
        (Annotated[int, CrsParameter()], "must be a str authority code"),
        (Annotated[str, MetresParameter()], "must be a number"),
        (Annotated[str, "unknown"], "unknown parameter marker"),
    ],
)
def test_a_marker_that_does_not_fit_its_type_is_refused(annotation, message) -> None:
    with pytest.raises(QgisSdkDeclarationError, match=message):
        parameter_kind("test.value", annotation)


def test_primitives_and_aliases_map_to_their_own_kinds() -> None:
    assert [
        parameter_kind("p", annotation)
        for annotation in (str, float, int, bool, LayerInput, CrsInput, Metres)
    ] == ["string", "number", "integer", "boolean", "layer", "crs", "metres"]
    assert parameter_kind("p", Annotated[int, MetresParameter()]) == "metres"


def test_an_annotated_input_describes_its_stored_type_and_its_kind() -> None:
    schema = describe_algorithm(buffer_layer).inputs_schema

    assert schema["properties"]["layer_id"] == {
        "type": "string",
        "x-qgis-sdk": {"kind": "layer"},
    }
    assert schema["properties"]["distance_metres"] == {
        "type": "number",
        "x-qgis-sdk": {"kind": "metres"},
    }


def test_a_provider_reports_its_own_id_and_title() -> None:
    provider = Provider(id="shown", title="Shown provider")

    assert (provider.id, provider.title) == ("shown", "Shown provider")


def test_asking_for_an_undeclared_algorithm_names_the_provider() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="test: no algorithm 'ghost'"):
        _provider().function_for("ghost")


def test_the_sample_provider_declares_the_workflow_operations() -> None:
    described = sample_provider.describe()

    assert sample_provider.id == "sample"
    assert [item.id for item in described.algorithms] == ["buffer", "centroid"]
    assert sample_provider.algorithms[0] is buffer_layer


# -- providers = [...] on a plugin class ---------------------------------------------


def test_a_plugin_lists_the_providers_it_owns() -> None:
    tools = Provider(id="tools", title="Tools")

    @plugin
    class WithProviders:
        providers = [tools, sample_provider]  # noqa: RUF012 - the list form

    @plugin
    class Without:
        pass

    assert declared_providers(WithProviders) == (tools, sample_provider)
    assert declared_providers(Without) == ()


@pytest.mark.parametrize(
    "listed",
    [sample_provider, "sample", [sample_provider, "tools"], {"a": 1}],
)
def test_anything_but_a_list_of_providers_is_refused_naming_the_class(listed) -> None:
    @plugin
    class Wrong:
        providers = listed

    with pytest.raises(QgisSdkDeclarationError, match="Wrong.providers must be a list"):
        declared_providers(Wrong)


def test_a_provider_listed_twice_is_refused_by_id() -> None:
    @plugin
    class Twice:
        providers = (sample_provider, sample_provider)

    with pytest.raises(QgisSdkDeclarationError, match="'sample' is listed twice"):
        declared_providers(Twice)
