"""``qgis-sdk generate algorithms``: where wrappers land, how drift is caught.

Pure: ``--catalogue`` feeds a fixture JSON, so the command's wiring - the
package directory it writes, what ``--check`` says about missing, changed and
stale files, the provider filter - is proven without QGIS.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from qgis_sdk.models import (
    AlgorithmInfo,
    Catalogue,
    OutputInfo,
    ParameterInfo,
    ProviderInfo,
)
from qgis_sdk_tools.__main__ import app
from qgis_sdk_tools.testing import FakeCliRuntime
from typer.testing import CliRunner

runner = CliRunner()

CATALOGUE = Catalogue(
    qgis_version="4.2.3-Test",
    providers=(
        ProviderInfo(id="native", label="QGIS"),
        ProviderInfo(id="saga", label="SAGA"),
    ),
    algorithms=(
        AlgorithmInfo(
            id="native:buffer",
            provider="native",
            name="buffer",
            label="Buffer",
            parameters=(
                ParameterInfo(name="INPUT", kind="source"),
                ParameterInfo(name="DISTANCE", kind="distance", default=10),
                ParameterInfo(name="OUTPUT", kind="sink"),
            ),
            outputs=(OutputInfo(name="OUTPUT", kind="outputVector"),),
        ),
        AlgorithmInfo(
            id="saga:slope",
            provider="saga",
            name="slope",
            label="Slope",
            parameters=(
                ParameterInfo(name="ELEVATION", kind="raster"),
                ParameterInfo(name="SLOPE", kind="rasterDestination"),
            ),
            outputs=(OutputInfo(name="SLOPE", kind="outputRaster"),),
        ),
    ),
)


@pytest.fixture
def catalogue_file(tmp_path: Path) -> Path:
    path = tmp_path / "catalogue.json"
    path.write_text(CATALOGUE.to_json(), encoding="utf-8")
    return path


def _invoke(tmp_path: Path, *arguments: str):
    runtime = FakeCliRuntime(tmp_path)
    result = runner.invoke(app, ["generate", "algorithms", *arguments], obj=runtime)
    return result, runtime


def test_generate_writes_the_package_and_check_accepts_it(
    tmp_path: Path, catalogue_file: Path
) -> None:
    package = tmp_path / "generated" / "algorithms"

    written, _runtime = _invoke(
        tmp_path, str(package), "--catalogue", str(catalogue_file)
    )
    assert written.exit_code == 0, written.output
    assert sorted(p.name for p in package.iterdir()) == ["_0.py", "__init__.py"]
    chunk = (package / "_0.py").read_text(encoding="utf-8")
    assert "def native_buffer(" in chunk
    assert "def saga_slope(" in chunk
    assert 'result = ctx.processing.run("native:buffer", params)' in chunk
    init = (package / "__init__.py").read_text(encoding="utf-8")
    assert "from ._0 import *" in init
    assert "native_buffer" in init

    checked, _runtime = _invoke(
        tmp_path, str(package), "--catalogue", str(catalogue_file), "--check"
    )
    assert checked.exit_code == 0, checked.output
    assert "2 generated files are up to date" in checked.output


def test_check_reports_missing_changed_and_stale_files_without_writing(
    tmp_path: Path, catalogue_file: Path
) -> None:
    package = tmp_path / "generated" / "algorithms"

    missing, runtime = _invoke(
        tmp_path, str(package), "--catalogue", str(catalogue_file), "--check"
    )
    assert missing.exit_code == 1
    assert "does not exist" in runtime.stderr
    assert not package.exists()

    _invoke(tmp_path, str(package), "--catalogue", str(catalogue_file))
    chunk = package / "_0.py"
    chunk.write_text(chunk.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    (package / "_stale.py").write_text("# not generated\n", encoding="utf-8")

    drift, runtime = _invoke(
        tmp_path, str(package), "--catalogue", str(catalogue_file), "--check"
    )
    assert drift.exit_code == 1
    assert "_0.py is out of date" in runtime.stderr
    assert "_stale.py no fresh generation writes" in runtime.stderr
    assert "# edited" in chunk.read_text(encoding="utf-8")


def test_provider_filters_the_wrappers(tmp_path: Path, catalogue_file: Path) -> None:
    package = tmp_path / "generated" / "algorithms"

    written, _runtime = _invoke(
        tmp_path,
        str(package),
        "--catalogue",
        str(catalogue_file),
        "--provider",
        "saga",
    )
    assert written.exit_code == 0, written.output
    chunk = (package / "_0.py").read_text(encoding="utf-8")
    assert "def saga_slope(" in chunk
    assert "native_buffer" not in chunk
    assert "saga" in (package / "__init__.py").read_text(encoding="utf-8")


def test_an_unknown_provider_is_refused_with_what_the_catalogue_has(
    tmp_path: Path, catalogue_file: Path
) -> None:
    result, runtime = _invoke(
        tmp_path,
        str(tmp_path / "generated" / "algorithms"),
        "--catalogue",
        str(catalogue_file),
        "--provider",
        "nope",
    )
    assert result.exit_code == 2
    assert "the catalogue has no provider nope" in runtime.stderr
    assert "native" in runtime.stderr
