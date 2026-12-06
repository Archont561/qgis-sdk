"""The authoring surface: inspect a function without calling it, run it with a fresh context."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import pytest
from qgis_sdk.algorithms import (
    ALGORITHM_ATTRIBUTE,
    AlgorithmDescription,
    algorithm,
    describe_algorithm,
    input_refusal,
    invoke,
)
from qgis_sdk.algorithms._refusals import check_inputs
from qgis_sdk.core import (
    AlgorithmContext,
    AlgorithmServices,
    JobContext,
    JobServices,
    PluginContext,
    PluginServices,
    ResourceScope,
)
from qgis_sdk.declarations import Metadata, QgisSdkDeclarationError, Schema, describe
from qgis_sdk.models import (
    AlgorithmRun,
    BufferRequest,
    CanvasExtent,
    CentroidRequest,
    CrsInput,
    FileRef,
    FolderOutput,
    HtmlOutput,
    LayerInput,
    LayerParameter,
    Metres,
    MetresParameter,
    MultipleLayers,
    QgisSdkAlgorithmCancelledError,
    QgisSdkAlgorithmRejectedError,
    QgisSdkScopeClosedError,
    QgisSdkUnsupportedCapabilityError,
    RasterLayerInfo,
    VectorLayerInfo,
    parameter_kinds,
)
from qgis_sdk.providers import Provider
from qgis_sdk.testing import (
    DeclaredOutput,
    FakeAlgorithms,
    FakeAlgorithmSetup,
    FakeLayers,
    FakeProcessing,
    FakeProject,
    FakeRasters,
    RecordingNotifications,
    VectorLayerDeclaration,
)
from sample_algorithms import (
    BufferInput,
    BufferOutput,
    CentroidInput,
    CentroidOutput,
    buffer_layer,
    centroid_layer,
    sample_provider,
)


def _declared_facts1(algorithms, layers, scope, source):
    algorithms.declare_output(
        DeclaredOutput(
            CentroidRequest,
            source.with_name("centroid.gpkg"),
            name="centroid",
            geometry_type="point",
            field_names=("id", "value"),
            crs="EPSG:4326",
        )
    )
    return algorithms, layers, FakeProject(layers, scope), scope


def _every_output_kind_describes_phase1(kinds):
    assert kinds == {
        "produced": "outputVector",
        "rendered": "outputRaster",
        "written": "outputFile",
        "foldered": "outputFolder",
        "reported": "outputHtml",
        "counted": "outputNumber",
        "titled": "outputString",
        "flagged": "outputBoolean",
        "split": "outputMultilayer",
    }


class Clock:
    """A cancellation signal a test can flip, including from inside the function."""

    def __init__(self, cancelled: bool = False) -> None:
        self.cancelled = cancelled

    def is_cancelled(self) -> bool:
        return self.cancelled


class Silent:
    """Count nothing; present so a test can pass a Progress explicitly."""

    def report(self, fraction: float) -> None:
        """Ignore the fraction."""


def _declared(
    source: Path = Path("output.gpkg"),
) -> tuple[FakeAlgorithms, FakeLayers, FakeProject, ResourceScope]:
    """Build the three fakes over one scope with a source and declared outputs."""
    scope = ResourceScope()
    layers = FakeLayers(scope)
    layers.register(
        VectorLayerDeclaration(
            Path("source.gpkg"),
            name="points",
            geometry_type="point",
            field_names=("id", "value"),
            crs="EPSG:4326",
        )
    )
    layers.open_vector(Path("source.gpkg"))
    algorithms = FakeAlgorithms(FakeAlgorithmSetup(layers, scope))
    algorithms.declare_output(
        DeclaredOutput(
            BufferRequest,
            source,
            name="buffer",
            geometry_type="polygon",
            field_names=("id", "value"),
            crs="EPSG:3857",
        )
    )
    return _declared_facts1(algorithms, layers, scope, source)


def _plugin_context(
    algorithms: FakeAlgorithms, project: FakeProject, scope: ResourceScope
) -> PluginContext:
    return PluginContext(
        RecordingNotifications(scope),
        scope,
        PluginServices(algorithms=algorithms, project=project),
    )


BUFFER = {"layer_id": "layer-1", "distance_metres": 10.0, "working_crs": "EPSG:3857"}


class ValueInput(Schema):
    """One plain string field, for the local algorithms that only need a value."""

    value: str


class NoInput(Schema):
    """An algorithm that takes nothing: an input contract with no fields."""


class LayerOutput(Schema):
    """The produced layer, as the host publishes it."""

    layer: VectorLayerInfo


class ObserveInput(Schema):
    """A required value beside an optional count."""

    value: str
    count: int = 1


class ObserveOutput(Schema):
    """What an observe run produces: the observed layer."""

    layer: VectorLayerInfo


class AliasedInput(Schema):
    """The marker aliases as field types: layer, distance and CRS."""

    layer: LayerInput
    distance: Metres
    crs: CrsInput


class ExplicitInput(Schema):
    """The explicit Annotated spelling of the same three fields."""

    layer: Annotated[str, LayerParameter()]
    distance: Annotated[float, MetresParameter()]
    crs: CrsInput


class BoundedInput(Schema):
    """A metres field bounded to a range the host renders as a slider."""

    distance: Annotated[float, MetresParameter(minimum=1.0, maximum=50.0)]


# -- describe_algorithm: inputs, kinds, required names, result ---------------------


def test_describing_an_algorithm_never_calls_it() -> None:
    calls: list[Any] = []

    @algorithm(id="observe", title="Observe")
    def observe(ctx: AlgorithmContext, input: ObserveInput) -> ObserveOutput:
        calls.append(ctx)
        raise AssertionError("describe_algorithm must not call the function")

    provider = Provider(id="test", title="Test provider", algorithms=[observe])
    description = describe_algorithm(observe)

    assert isinstance(description, AlgorithmDescription)
    assert (description.id, description.title) == ("observe", "Observe")
    assert description.qualified_id == "test:observe"
    assert provider.describe().algorithms[0] == description
    assert calls == []
    assert description.parameters == ("value", "count")
    assert description.required == ("value",)
    assert description.kinds == {"value": "string", "count": "integer"}
    assert description.annotations == {"value": str, "count": int}
    assert description.result_type is ObserveOutput
    assert description.result_field == "layer"
    assert description.inputs_schema["required"] == ["value"]
    assert description.inputs_schema["properties"]["count"]["type"] == "integer"
    assert description.result_schema["required"][0] == "layer"


def test_the_sample_algorithms_report_their_kinds_and_qualified_ids() -> None:
    buffer = describe_algorithm(buffer_layer)

    assert buffer.id == "buffer"
    assert buffer.group == "Geometry"
    assert buffer.kinds == {
        "layer_id": "layer",
        "distance_metres": "metres",
        "working_crs": "crs",
    }
    assert buffer.required == ("layer_id", "distance_metres", "working_crs")
    assert describe_algorithm(centroid_layer).kinds == {"layer_id": "layer"}
    qualified = [
        algorithm["qualified_id"]
        for algorithm in sample_provider.describe().to_dict()["algorithms"]
    ]
    assert qualified == ["sample:buffer", "sample:centroid"]


def test_the_description_serialises_without_live_types() -> None:
    import json

    payload = describe_algorithm(buffer_layer).to_dict()

    assert payload["schema_version"] == 1
    assert payload["provider"] == "sample"
    assert payload["parameters"] == {
        "layer_id": "layer",
        "distance_metres": "metres",
        "working_crs": "crs",
    }
    # The working CRS is required by the generated contract, not just by prose.
    assert "working_crs" in payload["inputs"]["required"]
    assert payload["result"]["type"] == "BufferOutput"
    assert payload["result"]["field"] == "layer"
    assert '"centroid"' in json.dumps(describe_algorithm(centroid_layer).to_dict())


def test_the_alias_and_the_explicit_annotated_form_describe_identically() -> None:
    @algorithm
    def aliased(ctx: AlgorithmContext, input: AliasedInput) -> LayerOutput: ...

    @algorithm
    def explicit(ctx: AlgorithmContext, input: ExplicitInput) -> LayerOutput: ...

    first, second = describe_algorithm(aliased), describe_algorithm(explicit)

    assert (
        first.kinds
        == second.kinds
        == {
            "layer": "layer",
            "distance": "metres",
            "crs": "crs",
        }
    )
    assert first.inputs_schema == second.inputs_schema
    assert first.annotations == second.annotations


def test_a_bounded_distance_keeps_the_metres_kind() -> None:
    @algorithm
    def bounded(ctx: AlgorithmContext, input: BoundedInput) -> LayerOutput: ...

    assert describe_algorithm(bounded).kinds == {"distance": "metres"}


def test_describe_dispatches_to_the_algorithm_describer() -> None:
    assert describe(buffer_layer) == describe_algorithm(buffer_layer)


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: describe_algorithm(lambda ctx: None), "requires a function with"),
        (lambda: describe_algorithm(type("Bare", (), {})), "requires a function with"),
    ],
)
def test_an_undeclared_target_is_refused(build, message) -> None:
    with pytest.raises(QgisSdkDeclarationError, match=message):
        build()


def test_a_hand_set_marker_is_refused() -> None:
    def forged(ctx: AlgorithmContext, input: NoInput) -> LayerOutput: ...

    forged.__qgis_sdk_algorithm__ = object()  # type: ignore[attr-defined]

    with pytest.raises(QgisSdkDeclarationError, match="requires a function with"):
        describe_algorithm(forged)


def test_an_algorithm_description_is_not_mutable() -> None:
    from dataclasses import FrozenInstanceError

    description = describe_algorithm(buffer_layer)

    with pytest.raises(FrozenInstanceError):
        description.id = "other"  # type: ignore[misc]


# -- invoke: one runner from any context ---------------------------------------------


def test_each_invocation_gets_a_fresh_context_over_a_child_scope() -> None:
    seen: list[AlgorithmContext] = []

    @algorithm
    def fresh(ctx: AlgorithmContext, input: ValueInput) -> CentroidOutput:
        seen.append(ctx)
        # The caller's own services, under a scope of this invocation's own.
        assert (ctx.algorithms, ctx.project) == (algorithms, project)
        return CentroidOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id="layer-1"))
        )

    algorithms, _, project, scope = _declared()
    ctx = _plugin_context(algorithms, project, scope)
    for _ in range(2):
        invoke(fresh, ctx, ValueInput(value="x"))
    scope.close()

    first, second = seen
    assert first is not second, "the context must not be reused"
    assert first.scope is not second.scope
    assert first.scope is not scope
    assert (first.scope.closed, second.scope.closed) == (True, True)


def test_a_successful_invocation_adds_the_output_to_the_project() -> None:
    algorithms, _, project, scope = _declared()

    output = invoke(
        buffer_layer, _plugin_context(algorithms, project, scope), BufferInput(**BUFFER)
    )

    assert isinstance(output, BufferOutput)
    assert project.layer_ids() == (output.layer.id,)
    assert algorithms.requests == [BufferRequest(**BUFFER)]


def test_add_to_project_false_leaves_presentation_to_the_caller() -> None:
    algorithms, _, project, scope = _declared()
    ctx = _plugin_context(algorithms, project, scope)

    output = invoke(
        centroid_layer,
        ctx,
        CentroidInput(layer_id="layer-1"),
        add_to_project=False,
    )

    assert output.layer.geometry_type == "point"
    assert project.layer_ids() == ()


def _job_observe_rig():
    """An algorithm that records its context, and the job context that runs it."""
    algorithms, _, project, scope = _declared()
    seen: list[AlgorithmContext] = []

    @algorithm
    def observe(ctx: AlgorithmContext, input: CentroidInput) -> CentroidOutput:
        seen.append(ctx)
        return CentroidOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id=input.layer_id))
        )

    progress, clock = Silent(), Clock()
    ctx = JobContext(
        progress=progress,
        cancellation=clock,
        scope=scope,
        services=JobServices(algorithms=algorithms, project=project),
    )
    return seen, observe, ctx, progress, clock, project, scope


# -- the output Schemas every kind publishes through ---------------------------------


class ProducedOutput(Schema):
    layer: VectorLayerInfo


class RenderedOutput(Schema):
    raster: RasterLayerInfo


class WrittenOutput(Schema):
    ref: FileRef


class FolderedOutput(Schema):
    folder: FolderOutput


class ReportedOutput(Schema):
    report: HtmlOutput


class CountedOutput(Schema):
    value: float


class TitledOutput(Schema):
    value: str


class FlaggedOutput(Schema):
    value: bool


class SplitOutput(Schema):
    layers: MultipleLayers


def _output_stub(output: type) -> Any:
    """A no-op ``@algorithm`` whose declared result is ``output``."""

    def run(ctx: AlgorithmContext, input: NoInput) -> None:
        raise AssertionError("describe must not run the handler")

    run.__name__ = output.__name__.removesuffix("Output").lower()
    run.__annotations__ = {"ctx": AlgorithmContext, "input": NoInput, "return": output}
    return algorithm(run)


def _output_kind_provider():
    """One provider declaring every result kind the SDK can describe."""
    outputs = [
        ProducedOutput,
        RenderedOutput,
        WrittenOutput,
        FolderedOutput,
        ReportedOutput,
        CountedOutput,
        TitledOutput,
        FlaggedOutput,
        SplitOutput,
    ]
    return Provider(
        id="test",
        title="Test provider",
        algorithms=[_output_stub(output) for output in outputs],
    )


@dataclass(frozen=True)
class _FileRefRig:
    """The three ref handlers, their expected values and one plugin context."""

    written: object
    foldered: object
    reported: object
    ref: FileRef
    folder: FileRef
    report: FileRef
    context: PluginContext
    project: FakeProject


def _file_refs():
    """The three ref values the handlers return unchanged."""
    return (
        FileRef(id="file-1", name="out.csv", operations=("read",)),
        FileRef(id="dir-1", name="export", operations=("read",), kind="directory"),
        FileRef(id="html-1", name="report.html", operations=("read",)),
    )


def _file_ref_handlers():
    """Three handlers returning the three ref kinds a result can declare."""
    ref, folder, report = _file_refs()

    @algorithm
    def written(ctx: AlgorithmContext, input: NoInput) -> WrittenOutput:
        return WrittenOutput(ref=ref)

    @algorithm
    def foldered(ctx: AlgorithmContext, input: NoInput) -> FolderedOutput:
        return FolderedOutput(folder=folder)

    @algorithm
    def reported(ctx: AlgorithmContext, input: NoInput) -> ReportedOutput:
        return ReportedOutput(report=report)

    return written, foldered, reported, ref, folder, report


def _plugin_rig():
    """A fake plugin context and the project it owns."""
    algorithms, _, project, scope = _declared()
    return _plugin_context(algorithms, project, scope), project


def _file_ref_rig() -> _FileRefRig:
    """Everything the file-result test asserts against, as one record."""
    context, project = _plugin_rig()
    return _FileRefRig(*_file_ref_handlers(), context, project)


def _raster_result_rig():
    """A raster/layers pair of handlers over a project that owns the layers."""
    rasters, layers, project, scope = _raster_rig()
    layers.register(_source_layer_declaration())
    algorithms = FakeAlgorithms(FakeAlgorithmSetup(layers, scope))

    @algorithm
    def rendered(ctx: AlgorithmContext, input: NoInput) -> RenderedOutput:
        return RenderedOutput(raster=rasters.open_raster(Path("dem.tif")))

    @algorithm
    def split(ctx: AlgorithmContext, input: NoInput) -> SplitOutput:
        return SplitOutput(
            layers=(
                layers.open_vector(Path("source.gpkg")),
                layers.open_vector(Path("source.gpkg")),
            )
        )

    return rendered, split, _plugin_context(algorithms, project, scope), project


def test_invoke_runs_from_a_job_context() -> None:
    seen, observe, ctx, progress, clock, project, scope = _job_observe_rig()
    output = invoke(observe, ctx, CentroidInput(layer_id="layer-1"))
    assert project.layer_ids() == (output.layer.id,)
    # Left out, progress and cancellation are the job's own.
    assert (seen[0].progress, seen[0].cancellation) == (progress, clock)
    assert seen[0].scope is not scope


def test_invoke_runs_from_an_algorithm_context_for_composition() -> None:
    algorithms, _, project, scope = _declared()
    inner_contexts: list[AlgorithmContext] = []

    @algorithm
    def inner(ctx: AlgorithmContext, input: CentroidInput) -> CentroidOutput:
        inner_contexts.append(ctx)
        return CentroidOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id=input.layer_id))
        )

    @algorithm
    def outer(ctx: AlgorithmContext, input: CentroidInput) -> CentroidOutput:
        return invoke(inner, ctx, input, add_to_project=False)

    output = invoke(
        outer,
        _plugin_context(algorithms, project, scope),
        CentroidInput(layer_id="layer-1"),
    )

    assert project.layer_ids() == (output.layer.id,)
    assert inner_contexts[0].scope.closed
    assert algorithms.requests == [CentroidRequest(layer_id="layer-1")]


def test_an_invoked_body_reaches_the_processing_escape_hatch() -> None:
    """``ctx.processing.run`` inside a body answers from the host's registry."""
    algorithms, layers, project, scope = _declared()
    processing = FakeProcessing(scope, algorithms=algorithms)
    algorithms.script_run("native:centroids", {"OUTPUT": Path("centroid.gpkg")})
    source = layers.open_vector(Path("source.gpkg"))
    context = PluginContext(
        RecordingNotifications(scope),
        scope,
        PluginServices(algorithms=algorithms, project=project, processing=processing),
    )
    seen: list[object] = []

    @algorithm
    def raw(ctx: AlgorithmContext, input: CentroidInput) -> CentroidOutput:
        # Read while the invocation's scope is open; it closes when invoke returns.
        seen.append(ctx.processing)
        return CentroidOutput(
            layer=ctx.processing.run(
                "native:centroids", {"INPUT": input.layer_id}
            ).vector("OUTPUT")
        )

    output = invoke(raw, context, CentroidInput(layer_id=source.id))

    assert seen == [processing]
    assert output.layer.name == "centroid"
    assert algorithms.runs == [AlgorithmRun("native:centroids", {"INPUT": source.id})]


def test_a_job_context_without_processing_refuses_by_name() -> None:
    scope = ResourceScope()
    ctx = JobContext(progress=Silent(), cancellation=Clock(), scope=scope)

    with pytest.raises(QgisSdkUnsupportedCapabilityError, match="algorithms"):
        invoke(centroid_layer, ctx, CentroidInput(layer_id="layer-1"))


def test_adding_to_a_project_the_context_lacks_refuses_before_anything_runs() -> None:
    algorithms, _, _project, scope = _declared()
    ctx = PluginContext(
        RecordingNotifications(scope), scope, PluginServices(algorithms=algorithms)
    )

    with pytest.raises(QgisSdkUnsupportedCapabilityError, match="project"):
        invoke(centroid_layer, ctx, CentroidInput(layer_id="layer-1"))

    assert algorithms.requests == []


def test_something_other_than_a_context_is_refused_with_the_new_shape() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="PluginContext, JobContext"):
        invoke(
            buffer_layer,
            BufferRequest(**BUFFER),  # type: ignore[arg-type]
            BufferInput(**BUFFER),
        )


@pytest.mark.parametrize(
    ("values", "reason"),
    [
        (
            {
                "layer_id": "layer-1",
                "distance_metres": "far",
                "working_crs": "EPSG:3857",
            },
            "distance_metres must be a number",
        ),
        (
            {"layer_id": 3, "distance_metres": 1.0, "working_crs": "EPSG:3857"},
            "layer_id must be a str layer id",
        ),
        (
            {
                "layer_id": "layer-1",
                "distance_metres": True,
                "working_crs": "EPSG:3857",
            },
            "distance_metres must be a number",
        ),
    ],
)
def test_inputs_of_the_wrong_shape_are_refused_before_anything_runs(
    values, reason
) -> None:
    algorithms, _, project, scope = _declared()

    with pytest.raises(QgisSdkAlgorithmRejectedError) as error:
        invoke(
            buffer_layer,
            _plugin_context(algorithms, project, scope),
            BufferInput(**values),
        )

    assert error.value.request == "buffer"
    assert any(reason in item for item in error.value.reasons)
    assert (algorithms.requests, project.layer_ids()) == ([], ())


def test_an_input_schema_refuses_missing_and_unknown_fields() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="missing field"):
        BufferInput(layer_id="layer-1", distance_metres=1.0)

    with pytest.raises(QgisSdkDeclarationError, match="unknown field"):
        BufferInput(**BUFFER, extra=1)


def test_a_refusal_reports_every_reason_at_once() -> None:
    algorithms, _, project, scope = _declared()

    with pytest.raises(QgisSdkAlgorithmRejectedError) as error:
        invoke(
            buffer_layer,
            _plugin_context(algorithms, project, scope),
            BufferInput(layer_id=1, distance_metres="far", working_crs=3),
        )

    assert len(error.value.reasons) == 3


def test_the_function_still_has_the_last_word_on_the_values() -> None:
    algorithms, _, project, scope = _declared()

    with pytest.raises(QgisSdkAlgorithmRejectedError) as error:
        invoke(
            buffer_layer,
            _plugin_context(algorithms, project, scope),
            BufferInput(**{**BUFFER, "working_crs": "  "}),
        )

    assert "working_crs is required" in error.value.reasons[0]
    assert (algorithms.requests, project.layer_ids()) == ([], ())


def test_cancellation_before_the_operation_starts_runs_nothing() -> None:
    algorithms, _, project, scope = _declared()

    with pytest.raises(QgisSdkAlgorithmCancelledError) as error:
        invoke(
            buffer_layer,
            _plugin_context(algorithms, project, scope),
            BufferInput(**BUFFER),
            cancellation=Clock(cancelled=True),
        )

    assert error.value.algorithm_id == "buffer"
    assert (algorithms.requests, project.layer_ids()) == ([], ())


def test_cancellation_after_the_operation_keeps_the_output_out_of_the_project() -> None:
    algorithms, _, project, scope = _declared()
    clock = Clock()

    @algorithm
    def cancel_after(ctx: AlgorithmContext, input: ValueInput) -> LayerOutput:
        output = ctx.algorithms.execute(CentroidRequest(layer_id="layer-1"))
        clock.cancelled = True
        return LayerOutput(layer=output)

    with pytest.raises(QgisSdkAlgorithmCancelledError):
        invoke(
            cancel_after,
            _plugin_context(algorithms, project, scope),
            ValueInput(value="x"),
            cancellation=clock,
            progress=Silent(),
        )

    assert project.layer_ids() == ()


def test_a_failing_algorithm_leaves_the_project_untouched() -> None:
    algorithms, _, project, scope = _declared()

    @algorithm
    def failing(ctx: AlgorithmContext, input: ValueInput) -> LayerOutput:
        raise QgisSdkValidationIssueError("boom")

    with pytest.raises(QgisSdkValidationIssueError):
        invoke(
            failing, _plugin_context(algorithms, project, scope), ValueInput(value="x")
        )

    assert project.layer_ids() == ()


class QgisSdkValidationIssueError(Exception):
    """A local failure, to prove nothing is added on the way out."""


def test_a_result_of_the_wrong_type_is_refused_and_not_added() -> None:
    algorithms, _, project, scope = _declared()

    @algorithm
    def wrong(ctx: AlgorithmContext, input: ValueInput) -> LayerOutput:
        return "not a layer"  # type: ignore[return-value]

    with pytest.raises(QgisSdkDeclarationError, match="not the declared"):
        invoke(
            wrong, _plugin_context(algorithms, project, scope), ValueInput(value="x")
        )

    assert project.layer_ids() == ()


def test_invoking_after_the_owner_scope_closed_is_refused() -> None:
    algorithms, _, project, scope = _declared()
    ctx = _plugin_context(algorithms, project, scope)
    scope.close()

    with pytest.raises(QgisSdkScopeClosedError):
        invoke(buffer_layer, ctx, BufferInput(**BUFFER))


def test_progress_is_handed_to_the_context_unchanged() -> None:
    seen: list[Any] = []

    @algorithm
    def reporting(ctx: AlgorithmContext, input: ValueInput) -> LayerOutput:
        seen.append(ctx.progress)
        return LayerOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id="layer-1"))
        )

    algorithms, _, project, scope = _declared()
    progress = Silent()
    invoke(
        reporting,
        _plugin_context(algorithms, project, scope),
        ValueInput(value="x"),
        progress=progress,
    )

    assert seen == [progress]


def test_a_function_can_be_called_directly_with_a_fake_context() -> None:
    """Nothing is injected at decoration: a unit test needs no runner at all."""
    algorithms, _, _project, scope = _declared()
    ctx = AlgorithmContext(
        progress=Silent(),
        cancellation=Clock(),
        scope=scope,
        services=AlgorithmServices(algorithms=algorithms),
    )

    output = centroid_layer(ctx, CentroidInput(layer_id="layer-1"))

    assert output.layer.geometry_type == "point"
    assert algorithms.requests == [CentroidRequest(layer_id="layer-1")]


# -- the request models the sample functions build ------------------------------


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (
            lambda: BufferRequest(
                layer_id="", distance_metres=1.0, working_crs="EPSG:3857"
            ),
            "layer_id is required",
        ),
        (
            lambda: BufferRequest(
                layer_id="a", distance_metres=0.0, working_crs="EPSG:3857"
            ),
            "positive finite",
        ),
        (
            lambda: BufferRequest(
                layer_id="a", distance_metres=float("nan"), working_crs="EPSG:3857"
            ),
            "positive finite",
        ),
        (
            lambda: BufferRequest(layer_id="a", distance_metres=1.0, working_crs="  "),
            "working_crs is required",
        ),
        (lambda: CentroidRequest(layer_id=""), "layer_id is required"),
    ],
)
def test_a_request_without_its_explicit_values_is_refused(build, message) -> None:
    with pytest.raises(QgisSdkAlgorithmRejectedError) as error:
        build()

    assert message in error.value.reasons[0]
    assert error.value.request in {"buffer", "centroid"}


def test_a_request_refusal_reports_every_reason_at_once() -> None:
    with pytest.raises(QgisSdkAlgorithmRejectedError) as error:
        BufferRequest(layer_id="", distance_metres=-1.0, working_crs="")

    assert len(error.value.reasons) == 3


def test_the_working_crs_cannot_be_omitted_positionally_by_accident() -> None:
    with pytest.raises(TypeError):
        BufferRequest("layer", 10.0)  # type: ignore[call-arg]


def test_an_unknown_request_type_is_refused_by_the_fake() -> None:
    from dataclasses import dataclass

    algorithms, _, _, _scope = _declared()

    @dataclass(frozen=True, slots=True)
    class Undeclared:
        layer_id: str

    with pytest.raises(QgisSdkAlgorithmRejectedError, match="no output declared"):
        algorithms.execute(Undeclared(layer_id="layer-1"))  # type: ignore[arg-type]


def test_the_fake_refuses_after_its_scope_closed() -> None:
    algorithms, _, _, scope = _declared()
    scope.close()

    with pytest.raises(QgisSdkScopeClosedError):
        algorithms.execute(CentroidRequest(layer_id="layer-1"))


# -- every output kind (TASK-94) ----------------------------------------------


def _raster_rig() -> tuple[FakeRasters, FakeLayers, FakeProject, ResourceScope]:
    """A layers fake that knows one raster, beside the vector fixtures."""
    scope = ResourceScope()
    rasters = FakeRasters(scope)
    rasters.register(
        Path("dem.tif"),
        name="dem",
        extent=CanvasExtent(0.0, 0.0, 10.0, 10.0),
        crs="EPSG:4326",
    )
    layers = FakeLayers(scope, rasters=rasters)
    return rasters, layers, FakeProject(layers, scope), scope


def test_every_output_kind_describes_its_result_kind() -> None:
    kinds = {
        description.id: description.result_kind
        for description in _output_kind_provider().describe().algorithms
    }
    _every_output_kind_describes_phase1(kinds)


def test_a_value_result_comes_back_as_the_value_and_leaves_the_project() -> None:
    algorithms, _, project, scope = _declared()

    @algorithm
    def counted(ctx: AlgorithmContext, input: NoInput) -> CountedOutput:
        return CountedOutput(value=4.5)

    @algorithm
    def titled(ctx: AlgorithmContext, input: NoInput) -> TitledOutput:
        return TitledOutput(value="report title")

    @algorithm
    def flagged(ctx: AlgorithmContext, input: NoInput) -> FlaggedOutput:
        return FlaggedOutput(value=True)

    context = _plugin_context(algorithms, project, scope)
    assert invoke(counted, context, NoInput()).value == 4.5
    assert invoke(titled, context, NoInput()).value == "report title"
    assert invoke(flagged, context, NoInput()).value is True
    assert project.layer_ids() == ()


def test_a_file_result_comes_back_as_the_ref_the_handler_made() -> None:
    rig = _file_ref_rig()
    assert invoke(rig.written, rig.context, NoInput()).ref is rig.ref
    assert invoke(rig.foldered, rig.context, NoInput()).folder is rig.folder
    assert invoke(rig.reported, rig.context, NoInput()).report is rig.report
    assert rig.project.layer_ids() == ()


def _source_layer_declaration() -> VectorLayerDeclaration:
    return VectorLayerDeclaration(
        Path("source.gpkg"),
        name="points",
        geometry_type="point",
        field_names=("id",),
        crs="EPSG:4326",
    )


def test_a_raster_or_layers_result_adds_every_produced_layer() -> None:
    rendered, split, context, project = _raster_result_rig()
    produced = invoke(rendered, context, NoInput()).raster
    parts = invoke(split, context, NoInput()).layers
    assert produced.kind == "raster"
    assert len(parts) == 2
    assert project.layer_ids() == (produced.id, parts[0].id, parts[1].id)


def test_a_result_of_the_wrong_kind_is_refused_by_name() -> None:
    algorithms, _, project, scope = _declared()

    @algorithm
    def counted(ctx: AlgorithmContext, input: NoInput) -> CountedOutput:
        return CountedOutput(value="not a number")  # type: ignore[arg-type]

    with pytest.raises(QgisSdkDeclarationError, match="the number it produced"):
        invoke(counted, _plugin_context(algorithms, project, scope), NoInput())

    @algorithm
    def split(ctx: AlgorithmContext, input: NoInput) -> SplitOutput:
        return SplitOutput(layers=("not a layer",))  # type: ignore[arg-type]

    with pytest.raises(QgisSdkDeclarationError, match="the MultipleLayers it produced"):
        invoke(split, _plugin_context(algorithms, project, scope), NoInput())

    assert project.layer_ids() == ()


# -- the refusals at the edges of the declaration and the invocation -----------


def test_an_input_that_is_not_a_schema_is_refused_at_decoration() -> None:
    with pytest.raises(
        QgisSdkDeclarationError, match="the input must be a Schema subclass"
    ):

        @algorithm
        def raw(ctx: AlgorithmContext, input: int) -> LayerOutput: ...


def test_describe_before_assembly_reports_the_bare_id() -> None:
    @algorithm
    def loose(ctx: AlgorithmContext, input: NoInput) -> LayerOutput: ...

    described = describe_algorithm(loose)
    assert described.provider_id is None
    assert described.qualified_id == "loose"


def test_describe_requires_the_algorithm_declaration_not_just_a_marker() -> None:
    @algorithm
    def marked(ctx: AlgorithmContext, input: NoInput) -> LayerOutput: ...

    vars(marked)[ALGORITHM_ATTRIBUTE] = Metadata(id="x", title="X")
    with pytest.raises(
        QgisSdkDeclarationError,
        match="describe_algorithm requires a function with @algorithm",
    ):
        describe_algorithm(marked)


def test_invoke_refuses_an_input_that_is_not_the_declared_schema() -> None:
    algorithms, _, project, scope = _declared()
    with pytest.raises(QgisSdkDeclarationError, match="input must be"):
        invoke(
            buffer_layer,
            _plugin_context(algorithms, project, scope),
            {"layer_id": "layer-1"},
        )
    scope.close()


def test_check_inputs_lists_an_unknown_field_alongside_the_other_reasons() -> None:
    described = describe_algorithm(buffer_layer)
    with pytest.raises(QgisSdkAlgorithmRejectedError, match="unknown input"):
        check_inputs(described, {**BUFFER, "extra": 1})


def test_a_range_value_whose_annotation_bounds_nothing_is_left_to_the_kind() -> None:
    assert input_refusal("distance", parameter_kinds()["range"], int, 5) is None


class HollowOutput(Schema):
    """An output that declares no field: nothing for a host to publish."""


class PayloadOutput(Schema):
    """An output whose field names no host kind: a plain mapping."""

    payload: dict


class NotAnAlgorithm:
    """A plain class listed where an ``@algorithm`` function belongs."""


def test_an_output_schema_of_no_fields_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="declares none"):

        @algorithm
        def hollow(ctx: AlgorithmContext, input: NoInput) -> HollowOutput: ...


def test_an_output_field_that_names_no_host_kind_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="every output field must be one"):

        @algorithm
        def payload(ctx: AlgorithmContext, input: NoInput) -> PayloadOutput: ...


def test_a_provider_entry_that_is_not_an_algorithm_is_refused() -> None:
    with pytest.raises(QgisSdkDeclarationError, match="is not an algorithm"):
        Provider(id="test", title="Test", algorithms=[NotAnAlgorithm])
