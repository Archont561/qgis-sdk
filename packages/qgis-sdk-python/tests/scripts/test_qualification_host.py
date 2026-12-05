"""Tests for the offscreen host harness (TASK-171 AC6).

The end-to-end run is opt-in because it needs a real QGIS installation: it
proves placement, ``ctx.ui.show``, a built node windowed as an ephemeral
window, an event round-trip and a discovered stream against the real host. The report helpers are pure, so the QGIS-free
suite exercises them here.
"""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from smoke_support import run_isolated_smoke
from smoke_support.desktop_host_smoke import HostReport


def successful_report() -> HostReport:
    return HostReport(
        platform="Linux-6.1.0-x86_64",
        python_version="3.14.8",
        qgis_version="4.2.3-Belem do Para",
        qt_version="6.11.2",
        qgis_initialised=True,
        plugin_started=True,
        placed_names=(
            "qualification.host.greet",
            "qualification.host.listen",
            "qualification.host.watch",
        ),
        toolbar_icons=1,
        menu_entries=1,
        shortcuts=1,
        surface_opened=True,
        node_shown=True,
        event_seen=True,
        stream_data="data",
        plugin_unloaded=True,
        qgis_exited=True,
    )


def test_report_passes_only_when_every_host_stage_succeeds() -> None:
    assert successful_report().passed is True
    assert successful_report().to_dict()["passed"] is True

    assert replace(successful_report(), surface_opened=False).passed is False
    assert replace(successful_report(), node_shown=False).passed is False
    assert replace(successful_report(), event_seen=False).passed is False
    assert replace(successful_report(), stream_data=None).passed is False
    assert replace(successful_report(), toolbar_icons=0).passed is False

    failed = HostReport.unavailable(error="QGIS import failed")

    assert failed.passed is False
    assert failed.to_dict()["error"] == "QGIS import failed"


def test_report_serialises_to_a_stable_json_shape() -> None:
    payload = json.loads(json.dumps(successful_report().to_dict(), sort_keys=True))

    assert payload["placed_names"] == [
        "qualification.host.greet",
        "qualification.host.listen",
        "qualification.host.watch",
    ]
    assert payload["stream_data"] == "data"
    assert set(payload) == {
        "error",
        "event_seen",
        "menu_entries",
        "node_shown",
        "passed",
        "platform",
        "placed_names",
        "plugin_started",
        "plugin_unloaded",
        "python_version",
        "qgis_exited",
        "qgis_initialised",
        "qgis_version",
        "shortcuts",
        "stream_data",
        "surface_opened",
        "toolbar_icons",
        "qt_version",
    }


@pytest.mark.desktop
@pytest.mark.smoke
def test_offscreen_host_smoke_proves_the_five_host_stages() -> None:
    result = run_isolated_smoke("desktop_host_smoke", timeout=180)

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["passed"] is True, payload
    assert payload["qgis_initialised"] is True
    assert payload["plugin_started"] is True
    assert len(payload["placed_names"]) >= 1
    assert payload["toolbar_icons"] >= 1
    assert payload["menu_entries"] >= 1
    assert payload["shortcuts"] >= 1
    assert payload["surface_opened"] is True
    assert payload["node_shown"] is True
    assert payload["event_seen"] is True
    assert payload["stream_data"] == "data"
    assert payload["plugin_unloaded"] is True
    assert payload["qgis_exited"] is True
