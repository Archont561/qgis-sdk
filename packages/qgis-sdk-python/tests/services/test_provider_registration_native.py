"""Real QGIS: a plugin's providers appear in Processing while it runs, and execute.

This is the acceptance test for TASK-39 and TASK-63. A ``QgisSdkPlugin`` registers
the shared sample provider; starting its runtime over the native context
puts ``sample:buffer`` in ``QgsApplication.processingRegistry()``, running it
through ``processing.run`` the way a user or the modeler would goes through the
same ``invoke`` an action uses, and unloading removes it again. Then the two
things decision-19 cares about: the source is untouched and the produced layer
really arrived in the destination the caller asked for.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Literal

import pytest
from qgis_sdk import QgisSdkPlugin
from qgis_sdk.algorithms import algorithm, describe_algorithm
from qgis_sdk.core import (
    AlgorithmContext,
    PluginContext,
    PluginRuntime,
    PluginServices,
    ResourceScope,
)
from qgis_sdk.declarations import Schema
from qgis_sdk.models import (
    CentroidRequest,
    Colour,
    DirectoryInput,
    FieldInput,
    FileInput,
    FileRef,
    LayerInput,
    Range,
    VectorLayerInfo,
)
from qgis_sdk.providers import Provider
from sample_algorithms import buffer_layer, sample_provider


class ClassifyInput(Schema):
    """Every new parameter kind as one field (TASK-68)."""

    layer_id: LayerInput
    attribute: FieldInput(of="layer_id")
    table: FileInput(filters=("*.csv",))
    folder: DirectoryInput()
    weight: Range(0.0, 1.0)
    fill: Colour()
    mode: Literal["fast", "safe"]


class ClassifyOutput(Schema):
    layer: VectorLayerInfo


class CopyInput(Schema):
    layer_id: LayerInput


class CopyOutput(Schema):
    layer: VectorLayerInfo


def _the_new_kinds_become_phase1(seen, tmp_path):
    assert (seen["table"].kind, seen["table"].name) == ("file", "lookup.csv")
    assert isinstance(seen["folder"], FileRef)
    assert (seen["folder"].kind, seen["folder"].name) == ("directory", tmp_path.name)
    assert seen["weight"] == 0.25
    assert seen["fill"] == "#ff001080"
    assert seen["mode"] == "safe"


pytestmark = pytest.mark.qgis

if TYPE_CHECKING:
    from .conftest import Services


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _processing(native_services: Services):
    """The ``ctx.processing`` service a QGIS host builds over these services."""
    # The fixture starts QGIS; the adapters below must be imported after it.
    from qgis_sdk.adapters.qgis import NativeProcessing, ProcessingServices

    return NativeProcessing(
        ProcessingServices(
            layers=native_services.layers,
            algorithms=native_services.algorithms,
            project=native_services.project,
            scope=native_services.scope,
        )
    )


def _runtime(native_services: Services, app: QgisSdkPlugin) -> PluginRuntime:
    context = PluginContext(
        native_services.notifications,
        native_services.scope.child(),
        PluginServices(
            layers=native_services.layers,
            project=native_services.project,
            algorithms=native_services.algorithms,
            processing=_processing(native_services),
        ),
    )
    return PluginRuntime(app, context)


sample_app = QgisSdkPlugin(
    id="sample_owner", title="Sample owner", providers=[sample_provider]
)


@pytest.fixture
def running(native_services: Services):
    """Start a plugin that lists the sample provider; always unload it."""
    runtime = _runtime(native_services, sample_app)
    runtime.start()
    try:
        yield runtime
    finally:
        runtime.unload()


def _algorithm_ids(provider_id: str) -> list[str]:
    from qgis.core import QgsApplication

    registry = QgsApplication.processingRegistry()
    return sorted(
        algorithm.id()
        for algorithm in registry.algorithms()
        if algorithm.provider() is not None and algorithm.provider().id() == provider_id
    )


def test_start_advertises_the_provider_with_both_algorithms(running) -> None:
    assert running.registered_providers == ("sample",)
    assert _algorithm_ids("sample") == ["sample:buffer", "sample:centroid"]


def test_unload_removes_the_algorithms_again(native_services: Services) -> None:
    runtime = _runtime(native_services, sample_app)
    runtime.start()
    assert _algorithm_ids("sample")

    runtime.unload()

    assert _algorithm_ids("sample") == []
    assert runtime.registered_providers == ()


def test_the_registered_algorithm_reports_the_declared_metadata(running) -> None:
    from qgis.core import QgsApplication

    algorithm = QgsApplication.processingRegistry().algorithmById("sample:buffer")

    assert algorithm is not None
    assert algorithm.displayName() == "Buffer a layer in an explicit working CRS"
    assert algorithm.group() == "Geometry"
    assert algorithm.provider().name() == "Sample tools"


def test_the_algorithm_declares_no_threading_because_none_is_qualified(
    running,
) -> None:
    from qgis.core import QgsApplication, QgsProcessingAlgorithm

    algorithm = QgsApplication.processingRegistry().algorithmById("sample:buffer")

    assert algorithm.flags() & QgsProcessingAlgorithm.FlagNoThreading


def test_the_parameters_follow_the_functions_inputs(running) -> None:
    from qgis.core import QgsApplication

    algorithm = QgsApplication.processingRegistry().algorithmById("sample:buffer")
    names = [parameter.name() for parameter in algorithm.parameterDefinitions()]

    assert names == ["layer_id", "distance_metres", "working_crs", "OUTPUT"]
    assert describe_algorithm(buffer_layer).kinds == {
        "layer_id": "layer",
        "distance_metres": "metres",
        "working_crs": "crs",
    }


def test_running_through_processing_writes_the_requested_output(
    running, native_services: Services, tmp_path: Path
) -> None:
    from qgis import processing
    from qgis.core import QgsVectorLayer

    destination = tmp_path / "toolbox-buffer.gpkg"
    before = _digest(native_services.dataset)

    result = processing.run(
        "sample:buffer",
        {
            "layer_id": str(native_services.dataset),
            "distance_metres": 250.0,
            "working_crs": native_services.working_crs,
            "OUTPUT": str(destination),
        },
    )

    produced = QgsVectorLayer(result["OUTPUT"], "produced", "ogr")
    assert produced.isValid()
    assert produced.featureCount() == 3
    assert produced.crs().authid() == native_services.working_crs
    assert _digest(native_services.dataset) == before


def test_a_run_does_not_add_its_output_to_the_project(
    running, native_services: Services, tmp_path: Path
) -> None:
    """QGIS owns the destination here, so the bridge must not add a second layer."""
    from qgis import processing

    processing.run(
        "sample:centroid",
        {
            "layer_id": str(native_services.dataset),
            "OUTPUT": str(tmp_path / "centroid.gpkg"),
        },
    )

    assert native_services.project.layer_ids() == ()


def test_a_refused_request_surfaces_as_a_processing_error(
    running, native_services: Services, tmp_path: Path
) -> None:
    from qgis import processing

    with pytest.raises(Exception) as error:
        processing.run(
            "sample:buffer",
            {
                "layer_id": str(native_services.dataset),
                "distance_metres": 250.0,
                "working_crs": "EPSG:4326",
                "OUTPUT": str(tmp_path / "never.gpkg"),
            },
        )

    assert "geographic" in str(error.value)
    assert not (tmp_path / "never.gpkg").exists()


def test_a_second_plugin_with_the_same_provider_id_is_refused_by_name(
    running, native_services: Services
) -> None:
    from qgis_sdk.declarations import QgisSdkDeclarationError

    twin = Provider(id="sample", title="Another sample")

    twin_app = QgisSdkPlugin(id="twin", title="Twin", providers=[twin])

    other = _runtime(native_services, twin_app)
    with pytest.raises(QgisSdkDeclarationError, match="'sample' is already"):
        other.start()

    assert _algorithm_ids("sample") == ["sample:buffer", "sample:centroid"]


def _assert_same_context(seen, native_services) -> None:
    """The toolbox handed the body the same service context the runtime built."""
    assert len(seen) == 1
    assert isinstance(seen[0], AlgorithmContext)
    assert seen[0].algorithms is native_services.algorithms
    assert seen[0].scope.closed
    assert _algorithm_ids("usertest") == []


def _kinds_algorithm(seen: dict[str, object]) -> Provider:
    """One algorithm declaring every new parameter kind, recording its values."""

    @algorithm(id="classify", title="Classify")
    def classify(ctx: AlgorithmContext, input: ClassifyInput) -> ClassifyOutput:
        seen.update(
            attribute=input.attribute,
            table=input.table,
            folder=input.folder,
            weight=input.weight,
            fill=input.fill,
            mode=input.mode,
        )
        return ClassifyOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id=input.layer_id))
        )

    return Provider(id="kinds", title="Kinds provider", algorithms=[classify])


def _assert_kind_definitions() -> None:
    """Each declared kind is its QGIS parameter type with the right settings."""
    from qgis.core import (
        QgsApplication,
        QgsProcessingParameterColor,
        QgsProcessingParameterEnum,
        QgsProcessingParameterField,
        QgsProcessingParameterFile,
        QgsProcessingParameterNumber,
    )

    algorithm = QgsApplication.processingRegistry().algorithmById("kinds:classify")
    definitions = {d.name(): d for d in algorithm.parameterDefinitions()}
    assert isinstance(definitions["attribute"], QgsProcessingParameterField)
    assert definitions["attribute"].parentLayerParameterName() == "layer_id"
    assert isinstance(definitions["table"], QgsProcessingParameterFile)
    assert definitions["table"].behavior() == QgsProcessingParameterFile.Behavior.File
    assert definitions["table"].fileFilter() == "CSV (*.csv)"
    assert isinstance(definitions["folder"], QgsProcessingParameterFile)
    assert (
        definitions["folder"].behavior() == QgsProcessingParameterFile.Behavior.Folder
    )
    assert isinstance(definitions["weight"], QgsProcessingParameterNumber)
    assert (definitions["weight"].minimum(), definitions["weight"].maximum()) == (
        0.0,
        1.0,
    )
    assert isinstance(definitions["fill"], QgsProcessingParameterColor)
    assert isinstance(definitions["mode"], QgsProcessingParameterEnum)
    assert definitions["mode"].options() == ["fast", "safe"]


def _classify_run(native_services, kinds_app, tmp_path: Path, table: Path) -> None:
    """Register, inspect, run and unload one provider in the real toolbox."""
    from qgis import processing
    from qgis.core import QgsVectorLayer

    runtime = _runtime(native_services, kinds_app)
    runtime.start()
    try:
        _assert_kind_definitions()
        result = processing.run(
            "kinds:classify",
            {
                "layer_id": str(native_services.dataset),
                "attribute": "value",
                "table": str(table),
                "folder": str(tmp_path),
                "weight": 0.25,
                "fill": "#ff001080",
                "mode": 1,
                "OUTPUT": str(tmp_path / "classified.gpkg"),
            },
        )
        assert QgsVectorLayer(result["OUTPUT"], "x", "ogr").featureCount() == 3
    finally:
        runtime.unload()


def _copy_run(native_services, user_app, tmp_path: Path) -> None:
    """Run one declared algorithm through the real toolbox and unload it."""
    from qgis import processing
    from qgis.core import QgsVectorLayer

    runtime = _runtime(native_services, user_app)
    runtime.start()
    try:
        assert _algorithm_ids("usertest") == ["usertest:copy"]
        destination = tmp_path / "user-copy.gpkg"
        result = processing.run(
            "usertest:copy",
            {"layer_id": str(native_services.dataset), "OUTPUT": str(destination)},
        )
        assert QgsVectorLayer(result["OUTPUT"], "x", "ogr").featureCount() == 3
    finally:
        runtime.unload()


def test_the_toolbox_calls_the_function_through_the_same_context_type(
    running, native_services: Services, tmp_path: Path
) -> None:
    """A provider a plugin declares itself runs exactly like the shipped one."""
    seen: list[AlgorithmContext] = []

    @algorithm(id="copy", title="Copy layer")
    def copy_layer(ctx: AlgorithmContext, input: CopyInput) -> CopyOutput:
        seen.append(ctx)
        return CopyOutput(
            layer=ctx.algorithms.execute(CentroidRequest(layer_id=input.layer_id))
        )

    provider = Provider(
        id="usertest", title="User test provider", algorithms=[copy_layer]
    )
    user_app = QgisSdkPlugin(id="user", title="User plugin", providers=[provider])

    _copy_run(native_services, user_app, tmp_path)
    _assert_same_context(seen, native_services)


def _raw_escape_hatch_plugin(
    seen: list[AlgorithmContext], reached: list[object]
) -> QgisSdkPlugin:
    """An owner plugin whose algorithm runs ``native:centroids`` raw."""

    @algorithm(id="rawcentroids", title="Centroids through the escape hatch")
    def raw_centroids(ctx: AlgorithmContext, input: CopyInput) -> CopyOutput:
        seen.append(ctx)
        # Read while the invocation's scope is open; it closes when run returns.
        reached.append(ctx.processing)
        return CopyOutput(
            layer=ctx.processing.run(
                "native:centroids", {"INPUT": input.layer_id}
            ).vector("OUTPUT")
        )

    provider = Provider(
        id="rawtest", title="Raw escape hatch provider", algorithms=[raw_centroids]
    )
    return QgisSdkPlugin(id="rawowner", title="Raw owner", providers=[provider])


def test_an_invoked_body_reaches_the_registry_through_ctx_processing(
    running, native_services: Services, tmp_path: Path
) -> None:
    """The bridge hands the body ``ctx.processing``; it runs a host algorithm raw."""
    from qgis import processing
    from qgis.core import QgsVectorLayer
    from qgis_sdk.adapters.qgis.processing import NativeProcessing

    seen: list[AlgorithmContext] = []
    reached: list[object] = []
    runtime = _runtime(native_services, _raw_escape_hatch_plugin(seen, reached))
    runtime.start()
    try:
        result = processing.run(
            "rawtest:rawcentroids",
            {
                "layer_id": str(native_services.dataset),
                "OUTPUT": str(tmp_path / "raw.gpkg"),
            },
        )
        assert QgsVectorLayer(result["OUTPUT"], "x", "ogr").featureCount() == 3
    finally:
        runtime.unload()

    assert len(seen) == 1
    assert isinstance(reached[0], NativeProcessing)
    assert seen[0].scope.closed


def test_the_new_kinds_become_their_processing_parameters_and_values(
    running, native_services: Services, tmp_path: Path
) -> None:
    """TASK-68: file, directory, field, range, colour and enum through the toolbox."""
    seen: dict[str, object] = {}
    provider = _kinds_algorithm(seen)
    kinds_app = QgisSdkPlugin(
        id="kinds_owner", title="Kinds owner", providers=[provider]
    )
    table = tmp_path / "lookup.csv"
    table.write_text("a,b\n")
    _classify_run(native_services, kinds_app, tmp_path, table)

    assert seen["attribute"] == "value"
    assert isinstance(seen["table"], FileRef)
    _the_new_kinds_become_phase1(seen, tmp_path)


def test_a_plugin_over_a_context_without_processing_registers_nothing(
    native_services: Services,
) -> None:
    context = PluginContext(
        native_services.notifications,
        ResourceScope(),
        PluginServices(algorithms=native_services.algorithms),
    )
    runtime = PluginRuntime(sample_app, context)

    runtime.start()
    try:
        assert runtime.registered_providers == ()
        assert _algorithm_ids("sample") == []
    finally:
        runtime.unload()


def test_the_service_takes_a_record_or_the_same_keys_as_a_mapping(
    native_services: Services,
) -> None:
    """A host names its services once: a ``ProcessingServices``, or the same keys.

    A mapping is checked at construction, so a mistyped key is refused where the
    host wrote it rather than becoming a provider registered with ``None`` inside.
    """
    from qgis_sdk.adapters.qgis import NativeProcessing, ProcessingServices

    keys = {
        "layers": native_services.layers,
        "algorithms": native_services.algorithms,
        "project": native_services.project,
        "scope": native_services.scope,
    }
    for processing in (
        NativeProcessing(ProcessingServices(**keys)),
        NativeProcessing(keys),
    ):
        assert processing._scope is native_services.scope

    with pytest.raises(TypeError):
        NativeProcessing({**keys, "raster": None})
