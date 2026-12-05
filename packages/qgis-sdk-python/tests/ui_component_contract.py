"""The component contract both renderings must meet (TASK-68 AC 2).

Not a test module itself: ``test_ui_components.py`` runs these functions
against the fake rendering (attached, never mounted) and
``test_ui_components_native.py`` against the mounted widgets under a
``QgsApplication``. Each defines its own ``rendering`` fixture over
:func:`make_rendering`; the assertions are shared so fake/native parity is
a property of the run, as it is for the services (``tests/services``).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict, Unpack

import pytest
from qgis_sdk.core import (
    PluginContext,
    PluginRuntime,
    PluginServices,
    ResourceScope,
    UiContext,
    UiServices,
    WorkerContext,
)
from qgis_sdk.declarations import Schema
from qgis_sdk.declarations._plugin import action, plugin
from qgis_sdk.jobs import JobHandle, JobService, job
from qgis_sdk.models import (
    FileRef,
    QgisSdkFormError,
    QgisSdkUiError,
)
from qgis_sdk.models.canvas import CanvasExtent
from qgis_sdk.testing import (
    FakeFiles,
    FakeLayers,
    FakeProject,
    FakeRasters,
    FakeViewControl,
    FakeWorkers,
    RecordingLog,
    RecordingNotifications,
    VectorLayerDeclaration,
)
from qgis_sdk.ui import (
    Choice,
    Colour,
    Component,
    CrsPicker,
    DirectoryInput,
    Distance,
    FieldPicker,
    FileInput,
    LayerPicker,
    Number,
    Text,
    Toggle,
)
from qgis_sdk.ui.actions import ViewActions

_CC_TEXT_1 = """{"type": "FeatureCollection", "features": [{"type": "Feature",
"properties": {"name": "a", "kind": "b"}, "geometry": {"type": "Point",
"coordinates": [21.0, 52.2]}}]}"""


GEOJSON = _CC_TEXT_1


class SlowSumInput(Schema):
    a: int
    b: int
    fail: bool = False


@job(id="slow_sum", title="Slow sum")
def slow_sum(ctx: WorkerContext, input: SlowSumInput) -> int:
    ctx.progress.report(0.5)
    if input.fail:
        raise ValueError("no sum today")
    return input.a + input.b


@plugin(id="catalogue", title="Catalogue")
class CataloguePlugin:
    """The actions the button contract presses: one plain, one job."""

    ctx: PluginContext
    jobs: JobService
    calls: list[tuple[str, dict]]

    @action(id="buffer", title="Buffer")
    def buffer(self, distance: float, note: str = "") -> str:
        self.calls.append(("buffer", {"distance": distance, "note": note}))
        return f"{distance}:{note}"

    @action
    def sum_slowly(self, a: int, b: int, fail: bool = False) -> JobHandle:
        return self.jobs.delay(slow_sum, input=SlowSumInput(a=a, b=b, fail=fail))


class Rendering:
    """One backend of the contract: a context and a way to attach a component."""

    def __init__(
        self,
        ctx: UiContext,
        scope: ResourceScope,
        dataset: Path,
        **options: Unpack[_InitOptions1],
    ) -> None:
        values = _InitValues1(**options)
        self.ctx = ctx
        self.scope = scope
        self.dataset = dataset
        self.raster_dataset = values.raster_dataset
        self.native = values.native
        self.runtime = values.runtime

    @property
    def plugin(self) -> CataloguePlugin:
        """The running plugin instance behind ``ctx.actions``."""
        assert self.runtime is not None
        instance = self.runtime.instance
        assert isinstance(instance, CataloguePlugin)
        return instance

    def tick(self) -> None:
        """Drive the plugin's jobs one round trip, as the host and its pool would.

        Since 0.9.0 a job body runs on a worker (decision-65), so one round trip
        is three moves: the tick hands the body to a worker, the worker runs it,
        and the tick delivers what changed.
        """
        jobs = self.plugin.jobs
        jobs.tick()
        self.plugin.workers.run_all()
        jobs.tick()

    def attach(self, component: Component) -> Component:
        component.attach(self.ctx)
        if self.native:
            component.mount()
        return component

    def add_layer(self) -> str:
        info = self.ctx.layers.open_vector(self.dataset)
        self.ctx.project.add_layer(info.id)
        return info.id

    def add_raster(self) -> str:
        """Open the fixture raster and add it to the project."""
        assert self.raster_dataset is not None
        info = self.ctx.rasters.open_raster(self.raster_dataset)
        self.ctx.project.add_layer(info.id)
        return info.id


class _RenderingSetup:
    """One mutable record shared by the rendering fixture's phases."""

    def __init__(self, **values):
        self.__dict__.update(values)


def _rendering_facts(request, tmp_path, backend):
    """Write the fixture dataset and name the paths both backends share."""
    state = _RenderingSetup(request=request, backend=backend)
    state.scope = ResourceScope()
    state.notifications = RecordingNotifications(state.scope)
    state.dataset = tmp_path / "sites.geojson"
    state.dataset.write_text(GEOJSON, encoding="utf-8")
    state.raster_dataset = (
        Path(__file__).parent / "fixtures" / "reference" / "elevation.asc"
    )
    return state


def _rendering_native_context(state):
    """Build the plugin context from a real QGIS application."""
    state.request.getfixturevalue("qgis_app")
    from qgis_sdk.adapters.qgis import NativeContextOptions, native_plugin_context

    state.context = native_plugin_context(
        state.scope,
        NativeContextOptions(
            settings_prefix="components", notifications=state.notifications
        ),
    )


def _rendering_fake_context(state):
    """Build the plugin context from the in-memory doubles."""
    rasters = FakeRasters(state.scope)
    rasters.register(
        state.raster_dataset,
        name="elevation",
        extent=CanvasExtent(x_min=21.0, y_min=52.0, x_max=21.3, y_max=52.2),
        crs="EPSG:4326",
        values=(1.0,),
    )
    layers = FakeLayers(state.scope, rasters=rasters)
    layers.register(
        VectorLayerDeclaration(
            state.dataset,
            name="sites",
            geometry_type="point",
            field_names=("name", "kind"),
        )
    )
    state.context = PluginContext(
        state.notifications,
        state.scope,
        PluginServices(
            layers=layers,
            rasters=rasters,
            project=FakeProject(layers, state.scope),
            files=FakeFiles(state.scope),
            log=RecordingLog(state.scope, "catalogue"),
        ),
    )


def _rendering_runtime(state):
    """Start the plugin and build the view's own context and scope."""
    state.runtime = PluginRuntime._from_plugin_class(CataloguePlugin, state.context)
    state.runtime.start()
    state.instance = state.runtime.instance
    assert isinstance(state.instance, CataloguePlugin)
    state.instance.workers = FakeWorkers()
    state.instance.jobs = JobService(
        state.scope, workers=state.instance.workers, gui_thread=lambda: False
    )
    state.instance.calls = []
    # The view's scope is a child of the plugin's, as under the host: closing
    # the window detaches its components while the plugin's services live on.
    state.view_scope = state.scope.child()
    state.ctx = UiContext(
        state.notifications,
        FakeViewControl(),
        state.view_scope,
        UiServices(
            actions=ViewActions(state.runtime, view_id="catalogue.test#1"),
            layers=state.context.layers,
            rasters=state.context.rasters if state.context.has("rasters") else None,
            project=state.context.project,
            files=state.context.files,
            log=state.context.log,
        ),
    )


def _rendering_value(state):
    """The one record the tests receive from the fixture."""
    return Rendering(
        state.ctx,
        state.view_scope,
        state.dataset,
        native=state.backend == "native",
        runtime=state.runtime,
        raster_dataset=state.raster_dataset,
    )


def _rendering_teardown(state):
    """Unload the plugin, close its scope and clear native map layers."""
    state.runtime.unload()
    if not state.scope.closed:
        state.scope.close()
    if state.backend == "native":
        from qgis.core import QgsProject

        QgsProject.instance().removeAllMapLayers()


def make_rendering(
    request: pytest.FixtureRequest, tmp_path: Path, backend: str
) -> Iterator[Rendering]:
    """Yield the ``fake`` or ``native`` rendering; the native one needs ``qgis_app``."""
    state = _rendering_facts(request, tmp_path, backend)
    if state.backend == "native":
        _rendering_native_context(state)
    else:
        _rendering_fake_context(state)
    _rendering_runtime(state)
    yield _rendering_value(state)
    _rendering_teardown(state)


@pytest.mark.parametrize(
    ("factory", "value"),
    [
        (lambda: Text("note"), "hello"),
        (lambda: Toggle("enabled"), True),
        (lambda: Number("count", range=(0, 10)), 7),
        (lambda: Number("ratio"), 0.25),
        (lambda: Number("ratio", range=(0.0, 1.0), step=0.1), 0.5),
        (lambda: Distance("distance"), 12.5),
        (lambda: Choice("mode", options=("fast", "safe")), "safe"),
        (lambda: Colour("fill"), "#11223344"),
        (lambda: Colour("fill", alpha=False), "#112233"),
        (lambda: CrsPicker("crs"), "EPSG:3857"),
    ],
    ids=[
        "text",
        "toggle",
        "integer",
        "number",
        "bounded",
        "distance",
        "choice",
        "colour",
        "opaque",
        "crs",
    ],
)
def test_a_value_set_is_the_value_read(
    rendering: Rendering, factory: Callable[[], Component], value: object
) -> None:
    component = rendering.attach(factory())
    seen: list[object] = []
    component.changed(seen.append)

    component.set_value(value)

    assert component.value() == value
    assert type(component.value()) is type(value)
    assert [event.value for event in seen] == [value]
    assert component.snapshot()["value"] == value


@pytest.mark.parametrize(
    ("factory", "default"),
    [
        (lambda: Text("note"), ""),
        (lambda: Toggle("enabled"), False),
        (lambda: Number("count", range=(2, 10)), 2),
        (lambda: Number("ratio"), 0.0),
        (lambda: Distance("distance"), 0.0),
        (lambda: Choice("mode", options=("fast", "safe")), "fast"),
        (lambda: Colour("fill"), "#000000ff"),
        (lambda: CrsPicker("crs"), None),
        (lambda: LayerPicker("layer"), None),
        (lambda: FileInput("source"), None),
        (lambda: DirectoryInput("folder"), None),
    ],
    ids=[
        "text",
        "toggle",
        "integer",
        "number",
        "distance",
        "choice",
        "colour",
        "crs",
        "layer",
        "file",
        "directory",
    ],
)
def test_the_initial_value_is_the_same_under_both_renderings(
    rendering: Rendering, factory: Callable[[], Component], default: object
) -> None:
    component = rendering.attach(factory())

    assert component.value() == default


@pytest.mark.parametrize(
    ("factory", "value", "expected"),
    [
        (lambda: Number("count", range=(0, 10)), 11, "between 0 and 10"),
        (lambda: Number("ratio"), True, "a number"),
        (lambda: Choice("mode", options=("fast", "safe")), "slow", "one of"),
        (lambda: Colour("fill"), "red", "colour"),
        (lambda: Toggle("enabled"), "yes", "a boolean"),
        (lambda: Text("note"), 3, "a string"),
        (lambda: Distance("distance"), -1.0, "0 or more"),
        (lambda: FileInput("source"), "/tmp/x.csv", "FileRef"),
    ],
    ids=[
        "above-range",
        "bool-number",
        "unknown-choice",
        "named-colour",
        "string-toggle",
        "int-text",
        "negative-distance",
        "path-not-ref",
    ],
)
def test_a_value_outside_the_component_s_rule_is_refused_and_nothing_changes(
    rendering: Rendering,
    factory: Callable[[], Component],
    value: object,
    expected: str,
) -> None:
    component = rendering.attach(factory())
    before = component.value()
    seen: list[object] = []
    component.changed(seen.append)

    with pytest.raises(QgisSdkFormError, match=expected):
        component.set_value(value)

    assert component.value() == before
    assert seen == []


def test_a_layer_picker_lists_the_project_and_follows_additions(
    rendering: Rendering,
) -> None:
    picker = rendering.attach(LayerPicker("layer"))
    assert picker.options() == ()
    assert picker.value() is None

    layer_id = rendering.add_layer()
    picker.refresh()

    assert [option.id for option in picker.options()] == [layer_id]
    assert picker.options()[0].label == "sites"
    picker.set_value(layer_id)
    assert picker.value() == layer_id
    assert picker.snapshot()["value"] == layer_id


def test_a_layer_picker_refuses_an_id_the_project_does_not_hold(
    rendering: Rendering,
) -> None:
    picker = rendering.attach(LayerPicker("layer"))

    with pytest.raises(QgisSdkFormError, match="layer-9.*not in the project"):
        picker.set_value("layer-9")


def test_a_raster_picker_lists_only_rasters(rendering: Rendering) -> None:
    """``LayerPicker(kind="raster")`` is the raster half of one picker (TASK-87)."""
    vector_id = rendering.add_layer()
    raster_id = rendering.add_raster()
    picker = rendering.attach(LayerPicker("elevation", kind="raster"))
    picker.refresh()

    assert [option.id for option in picker.options()] == [raster_id]
    picker.set_value(raster_id)
    assert picker.value() == raster_id
    with pytest.raises(QgisSdkFormError, match="not in the project"):
        picker.set_value(vector_id)


def test_an_any_kind_picker_lists_both_kinds(rendering: Rendering) -> None:
    vector_id = rendering.add_layer()
    raster_id = rendering.add_raster()
    picker = rendering.attach(LayerPicker("layer", kind="any"))
    picker.refresh()

    assert {option.id for option in picker.options()} == {vector_id, raster_id}


def test_a_vector_picker_lists_only_vectors(rendering: Rendering) -> None:
    vector_id = rendering.add_layer()
    rendering.add_raster()
    picker = rendering.attach(LayerPicker("layer"))
    picker.refresh()

    assert [option.id for option in picker.options()] == [vector_id]


def test_a_field_picker_follows_its_layer_picker(rendering: Rendering) -> None:
    layer = LayerPicker("layer")
    field = FieldPicker("attribute", of=layer)
    rendering.attach(layer)
    rendering.attach(field)
    assert field.options() == ()
    assert field.value() is None
    with pytest.raises(QgisSdkFormError, match="name.*not a field"):
        field.set_value("name")

    layer_id = rendering.add_layer()
    layer.refresh()
    layer.set_value(layer_id)

    assert [option.id for option in field.options()] == ["name", "kind"]
    field.set_value("kind")
    assert field.value() == "kind"
    assert field.snapshot()["of"] == "layer"

    layer.set_value(None)
    assert field.options() == ()
    assert field.value() is None


def test_a_file_input_mints_a_ref_through_ctx_files(
    rendering: Rendering, tmp_path: Path
) -> None:
    source = tmp_path / "sites.csv"
    source.write_text("id\n1\n", encoding="utf-8")
    component = rendering.attach(FileInput("source", filters=("*.csv",)))
    seen: list[object] = []
    component.changed(seen.append)

    component.set_path(source)

    ref = component.value()
    assert isinstance(ref, FileRef)
    assert (ref.kind, ref.name) == ("file", "sites.csv")
    assert rendering.ctx.files.resolve(ref) == source.resolve()
    assert [event.value for event in seen] == [ref]
    assert component.snapshot()["value"] == ref.to_wire()
    assert component.snapshot()["filters"] == ["*.csv"]
    assert component.path() == source.resolve()


def test_a_directory_input_mints_a_directory_ref(
    rendering: Rendering, tmp_path: Path
) -> None:
    component = rendering.attach(DirectoryInput("folder"))

    component.set_path(tmp_path)

    ref = component.value()
    assert ref.kind == "directory"
    assert rendering.ctx.files.resolve(ref) == tmp_path.resolve()
    with pytest.raises(QgisSdkFormError, match="a file FileRef, not a directory one"):
        FileInput("other").attach(rendering.ctx).set_value(ref)


def test_a_file_input_accepts_a_ref_it_can_resolve_and_refuses_a_stranger(
    rendering: Rendering, tmp_path: Path
) -> None:
    source = tmp_path / "a.csv"
    source.write_text("", encoding="utf-8")
    minted = rendering.ctx.files.grant_file(source)
    component = rendering.attach(FileInput("source"))

    component.set_value(minted)
    assert component.value() == minted
    assert component.path() == source.resolve()

    stranger = FileRef(id="f" * 16, name="a.csv", operations=("read",))
    with pytest.raises(QgisSdkFormError, match="unknown"):
        component.set_value(stranger)
    assert component.value() == minted


def test_a_file_input_without_a_files_service_refuses_by_name(tmp_path: Path) -> None:
    scope = ResourceScope()
    ctx = UiContext(RecordingNotifications(scope), FakeViewControl(), scope)
    component = FileInput("source").attach(ctx)

    with pytest.raises(QgisSdkUiError, match="files"):
        component.set_path(tmp_path / "x.csv")
    with pytest.raises(QgisSdkUiError, match="attach"):
        FileInput("loose").set_path(tmp_path / "x.csv")


def test_subscriptions_drop_with_the_scope(rendering: Rendering) -> None:
    component = rendering.attach(Text("note"))
    seen: list[object] = []
    unsubscribe = component.changed(seen.append)
    component.set_value("one")
    unsubscribe()
    component.set_value("two")
    assert [event.value for event in seen] == ["one"]

    component.changed(seen.append)
    rendering.scope.close()

    assert component.attached is False
    assert component.value() == "two"
    component.set_value("three")
    assert [event.value for event in seen] == ["one"]


def test_a_snapshot_is_the_component_s_semantic_node(rendering: Rendering) -> None:
    component = rendering.attach(Number("count", range=(0, 10), label="How many"))
    component.set_value(3)

    assert component.snapshot() == {
        "type": "Number",
        "name": "count",
        "label": "How many",
        "objectName": "form/count",
        "kind": "range",
        "value": 3,
        "minimum": 0,
        "maximum": 10,
    }


__all__ = [
    "Rendering",
    "make_rendering",
    "test_a_directory_input_mints_a_directory_ref",
    "test_a_field_picker_follows_its_layer_picker",
    "test_a_file_input_accepts_a_ref_it_can_resolve_and_refuses_a_stranger",
    "test_a_file_input_mints_a_ref_through_ctx_files",
    "test_a_file_input_without_a_files_service_refuses_by_name",
    "test_a_layer_picker_lists_the_project_and_follows_additions",
    "test_a_layer_picker_refuses_an_id_the_project_does_not_hold",
    "test_a_raster_picker_lists_only_rasters",
    "test_a_snapshot_is_the_component_s_semantic_node",
    "test_a_value_outside_the_component_s_rule_is_refused_and_nothing_changes",
    "test_a_value_set_is_the_value_read",
    "test_a_vector_picker_lists_only_vectors",
    "test_an_any_kind_picker_lists_both_kinds",
    "test_subscriptions_drop_with_the_scope",
    "test_the_initial_value_is_the_same_under_both_renderings",
]


class _InitOptions1(TypedDict, total=False):
    native: bool
    runtime: PluginRuntime | None
    raster_dataset: Path | None


@dataclass(frozen=True, slots=True)
class _InitValues1:
    native: bool
    runtime: PluginRuntime | None = None
    raster_dataset: Path | None = None
