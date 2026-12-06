"""The reference workflow through the plugin's declared actions, without QGIS.

These run under ``qgis-sdk test`` (pure target): the services are the SDK
fakes, the actions are the real ones, and the assertions are decision-19's -
new output, source untouched, styled before presented, exports explicit.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import WORKING_CRS, FakeHost, classFactory
from qgis_sdk import describe
from qgis_sdk.models import (
    QgisSdkAlgorithmRejectedError,
    QgisSdkExportRefusedError,
    QgisSdkLayerNotFoundError,
    QgisSdkLayoutNotFoundError,
    QgisSdkUnsupportedCapabilityError,
)
from qgis_sdk.models.canvas import CanvasExtent
from simple.plugin import EXPORT_DIRECTORY_KEY, app
from simple.workflow import LocalGisWorkflow


def _the_buffer_dialog_is_facts212(**values):
    assert values["form"].values()["distance_metres"] == 250.0

    values["run"].click()  # nothing chosen yet: a warning, the window stays
    assert values["fake_host"].notifications.records[-1].level == "warning"
    _the_buffer_dialog_is_facts21(
        ctx=values["ctx"],
        dialog=values["dialog"],
        fake_host=values["fake_host"],
        form=values["form"],
        run=values["run"],
        source=values["source"],
    )


def _the_buffer_dialog_is_facts21(**values):
    assert (
        "action 'buffer': layer_id is required"
        in values["fake_host"].notifications.messages[-1]
    )
    assert values["ctx"].view.close_requests == 0

    _the_buffer_dialog_is_facts2(
        ctx=values["ctx"],
        dialog=values["dialog"],
        fake_host=values["fake_host"],
        form=values["form"],
        run=values["run"],
        source=values["source"],
    )


def _the_buffer_dialog_is_facts2(**values):
    values["form"].set_values(
        {"layer_id": values["source"].id, "working_crs": WORKING_CRS}
    )
    values[
        "run"
    ].click()  # the handler on the button's clicked signal runs as by the host

    assert values["fake_host"].notifications.records[-1].level == "success"
    assert values["ctx"].view.close_requests == 1
    _the_buffer_dialog_is_phase1(
        values["ctx"],
        values["dialog"],
        values["fake_host"],
        values["form"],
        values["source"],
    )


def _the_buffer_dialog_is_phase1(ctx, dialog, fake_host, form, source):
    assert ctx.log.messages[-1] == "buffered"
    output = next(
        layer for layer in fake_host.project.layer_ids() if layer != source.id
    )
    assert fake_host.layers.layer(output).crs == WORKING_CRS
    assert dialog.form is form


def _the_results_dock_lists_phase1(built):
    assert built.find("fixture") is built.surface.fixture

    built.find("fixture").click()
    assert built.surface.results.cells() == (("points", "point", ""),)
    assert built.find("log").lines()[-1] == "[info] layer ready layer='points' crs=''"

    built.find("clear").click()
    assert built.surface.results.rows() == ()
    built.close()


def test_the_plugin_declares_the_workflow_and_nothing_else() -> None:
    description = describe(app)

    assert sorted(a.id for a in description.actions) == [
        "buffer",
        "choose_export_directory",
        "export_layer",
        "export_layout",
        "open_elevation",
        "open_fixture",
        "sample_elevation",
        "selected_features",
    ]


def test_class_factory_starts_and_unloads_without_a_host() -> None:
    plugin = classFactory(None)
    plugin.initGui()
    try:
        assert plugin.runtime.state.value == "running"
        with pytest.raises(QgisSdkUnsupportedCapabilityError):
            plugin.runtime.actions["open_fixture"]()
    finally:
        plugin.unload()
    assert plugin.runtime.state.value == "stopped"


def test_open_fixture_presents_the_bundled_points(fake_host: FakeHost) -> None:
    info = fake_host.runtime.actions["open_fixture"]()

    assert info.name == "points"
    assert info.geometry_type == "point"
    assert fake_host.project.layer_ids() == (info.id,)


def test_open_elevation_presents_a_raster_beside_the_vectors(
    fake_host: FakeHost,
) -> None:
    """A raster is a layer too: it is opened, listed and added like one."""
    info = fake_host.runtime.actions["open_elevation"]()

    assert (info.name, info.kind, info.band_count) == ("elevation", "raster", 1)
    assert fake_host.project.layer_ids() == (info.id,)
    assert [layer.kind for layer in fake_host.layers.list_layers()] == ["raster"]


def test_sample_elevation_reads_the_band_at_a_point(fake_host: FakeHost) -> None:
    info = fake_host.runtime.actions["open_elevation"]()

    sample = fake_host.runtime.actions["sample_elevation"](
        layer_id=info.id, x=21.05, y=52.15
    )
    at_hole = fake_host.runtime.actions["sample_elevation"](
        layer_id=info.id, x=21.15, y=52.05
    )

    assert sample.values == (1.0,)
    assert at_hole.values == (None,)
    statistics = LocalGisWorkflow(fake_host.context).band_statistics(info.id)
    assert statistics.valid_count == 5
    assert statistics.no_data_count == 1
    assert statistics.mean == pytest.approx(3.2)


def test_a_vector_layer_is_refused_by_the_raster_picker(fake_host: FakeHost) -> None:
    """The declared kind is enforced: a vector id is not a raster id."""
    vector = fake_host.runtime.actions["open_fixture"]()

    with pytest.raises(QgisSdkLayerNotFoundError):
        fake_host.runtime.actions["sample_elevation"](
            layer_id=vector.id, x=21.05, y=52.15
        )


def test_selected_features_reads_what_the_host_selected(fake_host: FakeHost) -> None:
    info = fake_host.runtime.actions["open_fixture"]()
    fake_host.layers.select(info.id, (3, 1))

    assert fake_host.runtime.actions["selected_features"](info.id) == [1, 3]


def test_buffer_creates_a_styled_new_layer_and_keeps_the_source(
    fake_host: FakeHost,
) -> None:
    source = fake_host.runtime.actions["open_fixture"]()

    output = fake_host.runtime.actions["buffer"](source.id, 500.0, WORKING_CRS)

    assert output.id != source.id
    assert output.geometry_type == "polygon"
    assert fake_host.styles.applied(output.id) == (LocalGisWorkflow.OUTPUT_STYLE,)
    assert fake_host.project.layer_ids() == (source.id, output.id)
    assert fake_host.layers.layer(source.id) == source


def test_buffer_moves_the_map_onto_the_new_layer(fake_host: FakeHost) -> None:
    """The output is presented where the user is looking, not only added."""
    source = fake_host.runtime.actions["open_fixture"]()

    output = fake_host.runtime.actions["buffer"](source.id, 500.0, WORKING_CRS)

    extent = fake_host.canvas.extent()
    assert extent == CanvasExtent(0.0, 0.0, 100.0, 100.0, WORKING_CRS)
    assert fake_host.canvas.drawn() == ()
    assert output.id in fake_host.project.layer_ids()


def test_centroid_runs_the_generated_request_and_the_fake_records_it(
    fake_host: FakeHost,
) -> None:
    """``simple:centroid`` is the generated ``native_centroids`` wrapper (decision-87)."""
    from qgis_sdk.algorithms import invoke
    from qgis_sdk.models import AlgorithmRun
    from simple.algorithms import centroid_layer

    source = fake_host.runtime.actions["open_fixture"]()

    from simple.algorithms import CentroidInput

    output = invoke(
        centroid_layer, fake_host.context, CentroidInput(layer_id=source.id)
    ).layer

    assert output.name == "centroids"
    assert output.geometry_type == "point"
    assert fake_host.algorithms.runs == [
        AlgorithmRun("native:centroids", {"INPUT": source.id})
    ]


def test_buffer_without_a_working_crs_changes_nothing(fake_host: FakeHost) -> None:
    source = fake_host.runtime.actions["open_fixture"]()

    with pytest.raises(QgisSdkAlgorithmRejectedError):
        fake_host.runtime.actions["buffer"](source.id, 500.0, "")

    assert fake_host.project.layer_ids() == (source.id,)


def test_export_writes_into_the_chosen_directory(
    fake_host: FakeHost, tmp_path: Path
) -> None:
    exports = tmp_path / "exports"
    exports.mkdir()
    fake_host.settings.set(EXPORT_DIRECTORY_KEY, str(exports))
    source = fake_host.runtime.actions["open_fixture"]()

    export = fake_host.runtime.actions["export_layer"](source.id, "points.geojson")

    assert export.path == str(exports / "points.geojson")
    assert (exports / "points.geojson").is_file()


def test_export_layout_writes_the_layout_as_a_pdf(
    fake_host: FakeHost, tmp_path: Path
) -> None:
    """The example's PDF export: a composed page becomes a file, once asked."""
    exports = tmp_path / "layouts-out"
    exports.mkdir()
    fake_host.settings.set(EXPORT_DIRECTORY_KEY, str(exports))

    export = fake_host.runtime.actions["export_layout"]("report", "report.pdf")

    assert export.format == "pdf"
    assert export.pages == 2
    assert export.path == str(exports / "report.pdf")
    assert (exports / "report.pdf").is_file()
    assert (exports / "report.pdf").read_bytes().startswith(b"%PDF")


def test_export_layout_refuses_a_layout_the_project_does_not_hold(
    fake_host: FakeHost, tmp_path: Path
) -> None:
    exports = tmp_path / "layouts-out"
    exports.mkdir()
    fake_host.settings.set(EXPORT_DIRECTORY_KEY, str(exports))

    with pytest.raises(QgisSdkLayoutNotFoundError) as missing:
        fake_host.runtime.actions["export_layout"]("no-such-layout", "x.pdf")

    assert missing.value.name == "no-such-layout"


def test_export_without_a_chosen_directory_is_refused(fake_host: FakeHost) -> None:
    source = fake_host.runtime.actions["open_fixture"]()

    with pytest.raises(QgisSdkExportRefusedError) as error:
        fake_host.runtime.actions["export_layer"](source.id, "points.geojson")

    assert any(EXPORT_DIRECTORY_KEY in reason for reason in error.value.reasons)


@pytest.mark.parametrize("name", ["../points.geojson", "sub/points.geojson", ""])
def test_a_file_name_that_is_a_path_is_refused(
    fake_host: FakeHost, tmp_path: Path, name: str
) -> None:
    fake_host.settings.set(EXPORT_DIRECTORY_KEY, str(tmp_path))
    source = fake_host.runtime.actions["open_fixture"]()

    with pytest.raises(QgisSdkExportRefusedError) as error:
        fake_host.runtime.actions["export_layer"](source.id, name)

    assert any("bare file name" in reason for reason in error.value.reasons)
    assert list(tmp_path.iterdir()) == []


def test_choosing_a_directory_needs_the_desktop(fake_host: FakeHost) -> None:
    with pytest.raises(QgisSdkUnsupportedCapabilityError):
        fake_host.runtime.actions["choose_export_directory"]()


def test_the_buffer_dialog_is_the_buffer_action_as_a_form(fake_host: FakeHost) -> None:
    """``BufferDialog.build()`` returns a ``Column`` of the action's ``Form`` and
    one button; the button's handler calls the action and closes."""
    from qgis_sdk.testing import build_surface, fake_ui_context
    from simple.surfaces import BufferDialog

    source = fake_host.runtime.actions["open_fixture"]()
    ctx = fake_ui_context(
        fake_host.runtime.instance.ctx.scope.child(),
        runtime=fake_host.runtime,
        notifications=fake_host.notifications,
        layers=fake_host.layers,
        project=fake_host.project,
    )
    built = build_surface(BufferDialog, ctx, initial={"distance_metres": 250})
    dialog = built.surface
    snapshot = built.root.snapshot()
    form, run = built.root.children()

    assert [f["objectName"] for f in snapshot["children"][0]["fields"]] == [
        "form/layer_id",
        "form/distance_metres",
        "form/working_crs",
    ]
    assert snapshot["children"][1]["objectName"] == "buttons/run"
    _the_buffer_dialog_is_facts212(
        ctx=ctx, dialog=dialog, fake_host=fake_host, form=form, run=run, source=source
    )


def test_the_results_dock_lists_what_the_plugin_produced(fake_host: FakeHost) -> None:
    """``ResultsDock`` under the fake: ``Open the fixture`` runs the action and
    its result lands in the table; the log view shows ``ctx.log``; ``Clear`` empties."""
    from qgis_sdk.testing import build_surface, fake_ui_context
    from qgis_sdk.ui import ui_snapshot
    from simple.surfaces import ResultsDock

    ctx = fake_ui_context(
        fake_host.runtime.instance.ctx.scope.child(),
        runtime=fake_host.runtime,
        notifications=fake_host.notifications,
        layers=fake_host.layers,
        project=fake_host.project,
    )
    built = build_surface(ResultsDock, ctx)

    # The declared components, named after their attributes, under a column
    # named after the class; the instance holds its own copies.
    names = [node["objectName"] for node in _walk(ui_snapshot(built.root))]
    assert names == [
        "results_dock",
        "tools",
        "buttons/fixture",
        "buttons/clear",
        "feedback/results",
        "log_group",
        "feedback/log",
    ]
    assert built.surface.results is not ResultsDock.results
    _the_results_dock_lists_phase1(built)


def _walk(node: dict) -> list[dict]:
    found = [node]
    for child in node.get("children", ()):
        found.extend(_walk(child))
    return found
