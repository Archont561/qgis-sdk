"""Guard the public, QGIS-free package boundary without running QGIS."""

import ast
import importlib.util
import subprocess
import sys
import textwrap
from pathlib import Path

import layers
import pytest

_CC_TEXT_1 = """
        import importlib
        import sys

        sys.path[:0] = sys.argv[1:]

        class RejectNative:
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split('.')[0] in {'qgis', 'PyQt5', 'PyQt6'}:
                    raise AssertionError(f'eager native import: {fullname}')
                return None

        sys.meta_path.insert(0, RejectNative())
        server = importlib.import_module('qgis_sdk.adapters.qgis.server')
        package = importlib.import_module('qgis_sdk.adapters.qgis')
        assert package.QgsServerHost is server.QgsServerHost
        assert 'qgis_sdk.adapters.qgis.algorithms' not in sys.modules
        assert 'qgis' not in sys.modules
        print('server-only')
        """
_CC_TEXT_2 = """
        import importlib
        import sys

        sys.path[:0] = sys.argv[1:]

        class RejectNative:
            def find_spec(self, fullname, path=None, target=None):
                if fullname.split('.')[0] in {'qgis', 'PyQt5', 'PyQt6', 'PySide2', 'PySide6', 'pydantic'}:
                    raise AssertionError(f'eager native import: {fullname}')
                return None

        sys.meta_path.insert(0, RejectNative())
        for module in ('qgis_sdk', 'qgis_sdk.models', 'qgis_sdk.declarations',
                       'qgis_sdk.services', 'qgis_sdk_tools.scaffold', 'qgis_sdk_tools.__main__',
                       'qgis_sdk_tools.check', 'qgis_sdk_tools.cli',
                       'qgis_sdk.core', 'qgis_sdk.jobs',
                       'qgis_sdk.core.contexts', 'qgis_sdk.core.runtime',
                       'qgis_sdk.console',
                       'qgis_sdk.adapters.desktop',
                       'qgis_sdk.adapters.webengine',
                       'qgis_sdk.testing'):
            importlib.import_module(module)
        from qgis_sdk import QgisSdkPlugin, describe
        from qgis_sdk.core import PluginContext

        app = QgisSdkPlugin(id='isolated', title='Isolated')
        @app.action(id='run', title='Run')
        def run(ctx: PluginContext, count: int) -> str:
            raise AssertionError('inspection dispatched a handler')

        assert describe(app).actions[0].id == 'run'
        assert 'qgis' not in sys.modules
        assert 'pydantic' not in sys.modules
        print('native-free')
        """


def _pure_public_imports_succeed_phase1(script, tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, *map(str, layers.SOURCE_ROOTS)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "native-free"


def _the_server_adapter_imports_phase2(tmp_path):
    script = textwrap.dedent(_CC_TEXT_1)
    _the_server_adapter_imports_phase1(script, tmp_path)


def _the_server_adapter_imports_phase1(script, tmp_path):
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, *map(str, layers.SOURCE_ROOTS)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "server-only"


SOURCE_ROOT = layers.RUNTIME_SOURCE / "qgis_sdk"
TOOLS_ROOT = layers.TOOLS_SOURCE / "qgis_sdk_tools"
# Ranked dependency direction inside the runtime: a layer may import only
# itself and lower layers. `testing` is outermost on purpose: the in-memory
# service fakes depend on the contracts, and nothing that ships may depend on
# the fakes (TASK-25.1). The developer tools (`qgis_sdk_tools`) are not in the
# table at all: they may import the runtime, Typer and pytest, and the runtime
# never imports them (decision-35).
LAYER_ORDER = {
    # The stdlib-only published-signature helper sits at the base so every
    # layer may declare a wide external contract without importing upward.
    "_published": 0,
    "models": 0,
    "environment": 0,
    "declarations": 1,
    "services": 1,
    "processing": 1,
    "resources": 1,
    "exports": 1,
    "ui": 2,
    "bindings": 2,
    "core": 2,
    "algorithms": 2,
    "batch": 2,
    "jobs": 2,
    "providers": 2,
    "network": 2,
    "bridge": 2,
    "files": 2,
    "layouts": 2,
    "http": 3,
    "server": 3,
    "testing": 3,
}
LAYER_PATHS = {
    "_published": SOURCE_ROOT / "_published.py",
    "http": SOURCE_ROOT / "http",
    "algorithms": SOURCE_ROOT / "algorithms",
    "batch": SOURCE_ROOT / "batch.py",
    "bindings": SOURCE_ROOT / "bindings",
    "bridge": SOURCE_ROOT / "bridge",
    "core": SOURCE_ROOT / "core",
    "exports": SOURCE_ROOT / "exports.py",
    "files": SOURCE_ROOT / "files.py",
    "layouts": SOURCE_ROOT / "layouts.py",
    "jobs": SOURCE_ROOT / "jobs",
    "declarations": SOURCE_ROOT / "declarations",
    "environment": SOURCE_ROOT / "environment.py",
    "models": SOURCE_ROOT / "models",
    "network": SOURCE_ROOT / "network",
    "processing": SOURCE_ROOT / "processing",
    "providers": SOURCE_ROOT / "providers.py",
    "services": SOURCE_ROOT / "services",
    "resources": SOURCE_ROOT / "resources",
    "server": SOURCE_ROOT / "server",
    "testing": SOURCE_ROOT / "testing",
    "ui": SOURCE_ROOT / "ui",
}
#: Third-party packages the tools tree is allowed to import; the runtime
#: tree is allowed none. ``qgis`` is the host: the pytest plugin's fixtures
#: reach it from inside the QGIS process ``qgis-sdk test`` started.
TOOLS_DEPENDENCIES = frozenset({"typer", "click", "pytest", "qgis"})


def imports_in(
    path: Path, layer: str, *, package: str | None = None
) -> list[tuple[str, int]]:
    """Read declared imports even inside functions or conditional blocks."""
    package = f"qgis_sdk.{layer}" if package is None else package
    imports: list[tuple[str, int]] = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imports.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            name = node.module or ""
            if node.level:
                name = importlib.util.resolve_name("." * node.level + name, package)
            imports.append((name, node.lineno))
            # `from qgis_sdk import adapters` and `from . import adapters`
            # must not bypass the dependency-direction check.
            if name == "qgis_sdk" or node.module is None:
                imports.extend(
                    (f"{name}.{alias.name}", node.lineno) for alias in node.names
                )
    return imports


@pytest.mark.parametrize("layer", LAYER_ORDER)
def test_pure_layers_only_import_the_stdlib_and_lower_pure_layers(layer: str) -> None:
    path = LAYER_PATHS[layer]
    files = sorted(path.rglob("*.py")) if path.is_dir() else [path]
    assert files, f"Missing public pure layer: {layer}"
    for file in files:
        # Resolve against the file's own package: a nested module's
        # ``from ..sibling`` means its parent, not the layer root.
        for module, line in imports_in(
            file, layer, package=package_of(file, SOURCE_ROOT)
        ):
            parts = module.split(".")
            if parts[0] == "qgis_sdk":
                allowed = len(parts) > 1 and parts[1] in LAYER_ORDER
                allowed = allowed and LAYER_ORDER[parts[1]] <= LAYER_ORDER[layer]
            else:
                allowed = parts[0] in sys.stdlib_module_names
            assert allowed, (
                f"{file.relative_to(SOURCE_ROOT)}:{line}: forbidden import {module}"
            )


def package_of(file: Path, root: Path) -> str:
    """The package a module's relative imports resolve against."""
    parts = (root.name, *file.relative_to(root).parent.parts)
    return ".".join(parts)


def test_the_runtime_tree_never_imports_the_tools_tree() -> None:
    """``qgis_sdk`` is what a plugin vendors; ``qgis_sdk_tools`` never ships."""
    for file in sorted(SOURCE_ROOT.rglob("*.py")):
        for module, line in imports_in(file, "", package=package_of(file, SOURCE_ROOT)):
            assert module.split(".")[0] != "qgis_sdk_tools", (
                f"{file.relative_to(SOURCE_ROOT)}:{line}: runtime imports tools "
                f"({module})"
            )


def test_the_runtime_tree_never_reaches_for_synthetic_input() -> None:
    """Driving a surface is tooling; what a plugin vendors never synthesises input.

    decision-51 point 4: ``act`` ships in ``qgis_sdk_tools``, where ``QtTest``
    and a developer's QGIS are, and a plugin ZIP carries neither. So the user
    facing side of a surface - the tree, the screenshot, the declared link -
    has no way to press anything.
    """
    for file in sorted(SOURCE_ROOT.rglob("*.py")):
        assert "QtTest" not in file.read_text(encoding="utf-8"), (
            f"{file.relative_to(SOURCE_ROOT)} reaches QtTest"
        )


def test_the_tools_tree_imports_the_runtime_the_stdlib_and_its_declared_deps() -> None:
    files = sorted(TOOLS_ROOT.rglob("*.py"))
    assert files, "missing src/qgis_sdk_tools"
    for file in files:
        for module, line in imports_in(file, "", package=package_of(file, TOOLS_ROOT)):
            top = module.split(".")[0]
            allowed = top in {"qgis_sdk", "qgis_sdk_tools"}
            allowed = allowed or top in sys.stdlib_module_names
            # `annotationlib` is the 3.14 addition to the standard library that
            # `qgis_sdk_tools.api` imports under a guard: it exists there and
            # nowhere earlier, and `sys.stdlib_module_names` cannot vouch for a
            # module this interpreter does not ship.
            allowed = allowed or top == "annotationlib"
            allowed = allowed or top in TOOLS_DEPENDENCIES
            # The optional MCP SDK is confined to its lazy entrypoint/adapter.
            optional_mcp_files = {
                TOOLS_ROOT / "mcp" / "__init__.py",
                TOOLS_ROOT / "mcp" / "_serve.py",
                TOOLS_ROOT / "mcp" / "_types.py",
                TOOLS_ROOT / "_commands" / "_mcp.py",
            }
            allowed = allowed or (
                file in optional_mcp_files and top in {"mcp", "typing_extensions"}
            )
            assert allowed, (
                f"{file.relative_to(TOOLS_ROOT)}:{line}: forbidden import {module}"
            )


def test_pure_public_imports_succeed_with_native_modules_forbidden(
    tmp_path: Path,
) -> None:
    script = textwrap.dedent(_CC_TEXT_2)
    _pure_public_imports_succeed_phase1(script, tmp_path)


def test_every_export_of_the_adapters_package_has_a_module_behind_it() -> None:
    """``__all__`` and the lazy table are one contract, checked without QGIS.

    A name listed for export but missing from ``_EXPORTS`` raises ``KeyError``
    the first time somebody asks for it - which is a plugin that fails to start,
    not a typo a linter sees. The two lists are compared here so the next adapter
    added to the package cannot land half-wired.
    """
    from qgis_sdk.adapters import qgis as package

    exports = set(package.__all__)
    table = set(package._EXPORTS)
    assert exports - table == set(), "listed for export, no module to import"
    assert table - exports == set(), "importable, but not listed for export"


def test_the_server_adapter_imports_where_qgis_is_not(tmp_path: Path) -> None:
    """A server host must be checkable without Qt Widgets or Processing.

    `qgis_sdk.adapters.qgis` imports an adapter when its name is asked for, so
    `...adapters.qgis.server` - the module a generated `serverClassFactory`
    imports - does not pull in the rest of the QGIS surface. That is what lets
    `tests/test_server_factory.py` drive the generated entry against the
    ``qgis.server`` stand-ins.
    """
    _the_server_adapter_imports_phase2(tmp_path)


def test_only_the_testing_package_imports_the_test_doubles() -> None:
    """A fake must never become a runtime fallback for a missing adapter."""
    offenders: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        if path.is_relative_to(SOURCE_ROOT / "testing"):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            imported: list[str] = []
            if isinstance(node, ast.ImportFrom):
                if node.module == "qgis_sdk.testing":
                    imported.append("qgis_sdk.testing")
                if node.level and (
                    node.module == "testing"
                    or (
                        node.module is None
                        and any(alias.name == "testing" for alias in node.names)
                    )
                ):
                    imported.append("relative testing")
            elif isinstance(node, ast.Import):
                imported.extend(
                    alias.name
                    for alias in node.names
                    if alias.name == "qgis_sdk.testing"
                )
            offenders.extend(
                f"{path.relative_to(SOURCE_ROOT)}:{node.lineno}: {name}"
                for name in imported
            )
    assert offenders == []


def test_settings_reach_the_profile_only_through_the_qgis_adapter() -> None:
    """TASK-25.3: a global settings instance is an adapter concern, not a leak."""
    offenders: list[str] = []
    for path in sorted(SOURCE_ROOT.rglob("*.py")):
        if path.is_relative_to(SOURCE_ROOT / "adapters" / "qgis"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, (ast.ImportFrom, ast.Import)):
                names.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.Name):
                names.append(node.id)
            offenders.extend(
                f"{path.relative_to(SOURCE_ROOT)}:{node.lineno}: {name}"
                for name in names
                if name == "QgsSettings"
            )
    assert offenders == []


def test_the_catalogue_reaches_qt_only_by_name_at_mount_time() -> None:
    """``qgis_sdk.ui`` stays pure; ``Component.mount()`` looks the adapter up by name.

    The one edge from the pure ``ui`` layer to the Qt-importing adapters is
    the module name ``NATIVE_CATALOGUE``, resolved with ``importlib`` when a
    component is mounted and never by an import statement, so the layer
    table above holds and this test keeps the edge visible.
    """
    from qgis_sdk.ui import components

    assert components.NATIVE_CATALOGUE == "qgis_sdk.adapters.qgis.components"
    assert (SOURCE_ROOT / "adapters" / "qgis" / "components" / "__init__.py").is_file()
    declared = {
        module
        for file in sorted((SOURCE_ROOT / "ui" / "components").glob("*.py"))
        for module, _ in imports_in(file, "ui")
    }
    assert not {name for name in declared if name.startswith("qgis_sdk.adapters")}
    assert not {name for name in declared if name.split(".")[0] in ("qgis", "PyQt6")}
