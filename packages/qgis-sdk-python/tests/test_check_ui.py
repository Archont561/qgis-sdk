"""UI001, UI003 and ICON001: native UI ``check`` refuses before QGIS does (TASK-67/68)."""

from __future__ import annotations

import textwrap
from pathlib import Path

from qgis_sdk_tools.check import check_project
from qgis_sdk_tools.check.ui import check_bindings

_UI001_SOURCE = """
        from qgis_sdk.ui import Dialog as Window, Form


        class Buffer(Window):
            def build(self, ctx):
                from qgis.PyQt.QtWidgets import QLabel, QLineEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget

                widget = QWidget()
                layout = QVBoxLayout(widget)
                self.name = QLineEdit(widget)
                self.name.setObjectName("form/name")
                count = QSpinBox(widget)
                layout.addWidget(QLabel("Count"))
                layout.addWidget(count)
                layout.addWidget(QPushButton("Run", widget))
                self.form = Form.from_schema(self.ctx.actions.describe("buffer"))
                return widget

            def helper(self):
                from qgis import gui

                picker = gui.QgsMapLayerComboBox()
                picker.setObjectName("form/layer")
                return picker


        class NotASurface:
            def build(self, ctx):
                from qgis.PyQt.QtWidgets import QSpinBox

                return QSpinBox()
        """


_UI002_SOURCE = """
        from qgis_sdk import ui
        from qgis_sdk.ui import Dialog, UITree, on as wired


        class Buffer(Dialog):
            ui = "buffer.ui"

            @wired("distance").changed
            def distance(self, value): ...

            @ui.on("go", "clicked")
            def go(self): ...

            @wired("gone").clicked
            def gone(self): ...

            @ui.on("missing", "toggled")
            def missing(self, state): ...


        class Lost(ui.Dock):
            ui = "lost.ui"

            @wired("x").changed
            def x(self, value): ...


        class HandBuilt(Dialog):
            @wired("anything").changed
            def anything(self, value): ...


        GO = "go"
        GONE = "gone"


        class Constants(Dialog):
            ui = "buffer.ui"
            spare = ui.Button(text="Spare")

            @wired(GO).clicked
            def go(self): ...

            @wired(GONE).clicked
            def gone(self): ...

            @wired(spare).clicked
            def spare_clicked(self): ...

            @wired(unknown_name).clicked
            def unknown(self): ...


        class TreeForm(Dialog):
            tree = UITree("buffer.ui")
            go = Button(text="Go")

            @tree.button("gone2").clicked
            def gone(self): ...

            @go.clicked
            def went(self): ...


        class NoTree(Dialog):
            tree = UITree("nope.ui")

            @tree.button("go").clicked
            def go(self): ...
        """


_UI005_SOURCE = """
        from qgis.PyQt.QtWidgets import QLabel

        from qgis_sdk import ui
        from qgis_sdk.ui import Button, Custom, Dialog, Dock, Row, UITree, on


        def make_label(parent=None):
            return QLabel("made", parent)


        class Fine(Dialog):
            go = Button(text="Go")
            tools = Row([go])
            canvas = Custom(make_label)
            klass = Custom(widget=QLabel)
            lazy = ui.Custom(widget=lambda parent=None: QLabel("x", parent))
            helper = make_button()  # the checker cannot tell; the host will

            @on(go).clicked
            def went(self): ...

            @on(helper).clicked
            def helped(self): ...


        class Broken(Dock):
            title = "Broken"
            clear = "clear"
            count = 3
            label = Custom(widget=QLabel("built at import"))
            other = ui.Custom(QLabel("positional"))

            @on(clear).clicked
            def cleared(self): ...

            @on(count).changed
            def counted(self, value): ...

            @on(title).clicked
            def titled(self): ...

            @on(nowhere).clicked
            def lost(self): ...


        class NewBroken(Dock):
            title = "New"
            clear = "clear"

            @clear.clicked
            def cleared(self): ...

            @missing.clicked
            def lost(self): ...
        """


def _a_bound_typed_action_facts1(source, tmp_path):
    typed = (
        "UI003:7:typed is bound to the Desktop (@toolbar) but takes inputs "
        "(distance, note); nothing collects them"
    )
    below = (
        "UI003:12:below is bound to the Desktop (@menu, @shortcut) but takes "
        "inputs (layer_id); nothing collects them"
    )
    assert findings(source, tmp_path=tmp_path) == [typed, below]


def _check_project_reports_both_facts11(package, tmp_path):
    (package / "plugin.py").write_text(
        textwrap.dedent(
            """
            from qgis_sdk import QgisSdkPlugin, toolbar
            from qgis_sdk.core import PluginContext


            app = QgisSdkPlugin(id="field_tools", title="Field tools")


            @toolbar(icon="buffer.svg")
            @app.action(id="buffer", title="Buffer")
            def buffer(ctx: PluginContext, distance: float) -> None: ...
            """
        ),
        encoding="utf-8",
    )

    report = check_project(tmp_path)

    by_rule = {d.rule: d for d in report.diagnostics}
    _check_project_reports_both_facts1(by_rule)


def _check_project_reports_both_facts1(by_rule):
    assert "UI003" in by_rule and "ICON001" in by_rule
    assert by_rule["UI003"].path == Path("field_tools/plugin.py")
    assert "self.ctx.actions.buffer(" in by_rule["UI003"].remediation
    assert "field_tools/icons/buffer.svg" in by_rule["ICON001"].remediation
    rendered = by_rule["ICON001"].render()
    assert rendered.startswith("field_tools/plugin.py:9:")


def _an_on_name_missing_facts11(package, source):
    found = list(
        check_bindings(
            textwrap.dedent(source),
            path=Path("pkg/views.py"),
            package_directory=package,
            directory=package,
        )
    )
    _an_on_name_missing_facts1(found)


def _an_on_name_missing_facts1(found):
    assert [f"{d.rule}:{d.line}:{d.message}" for d in found] == [
        "UI002:15:@on('gone') in Buffer: buffer.ui declares no widget named 'gone'",
        (
            "UI002:18:@on('missing') in Buffer: buffer.ui declares no widget named "
            "'missing'"
        ),
        "UI002:22:Lost.ui = 'lost.ui': pkg/lost.ui does not exist",
        # A module-level constant resolves; a declared component is fine; a
        # name the class never declares is UI005.
        "UI002:45:@on('gone') in Constants: buffer.ui declares no widget named 'gone'",
        (
            "UI005:51:@on(unknown_name) in Constants: the class declares no "
            "component named 'unknown_name'"
        ),
        # The flat form: ``tree = UITree(...)`` with ``@tree.<kind>("<id>")``
        # and the missing file it points at.
        (
            "UI002:59:@tree.button('gone2') in TreeForm: buffer.ui declares "
            "no widget named 'gone2'"
        ),
        ("UI002:66:tree = UITree('nope.ui'): pkg/nope.ui does not exist"),
    ]
    assert "distance, go" in found[0].remediation
    assert all(d.severity == "error" for d in found)


def _declared_surfaces_are_read_phase2(source, tmp_path):
    found = list(
        check_bindings(
            textwrap.dedent(source),
            path=Path("pkg/views.py"),
            package_directory=tmp_path,
            directory=tmp_path,
        )
    )
    _declared_surfaces_are_read_phase1(found)


def _declared_surfaces_are_read_phase1(found):
    assert [f"{d.rule}:{d.line}:{d.message}" for d in found] == [
        (
            "UI005:31:Broken.label = Custom(QLabel(...)): a widget built when the "
            "class is defined cannot be copied for each window"
        ),
        (
            "UI005:32:Broken.other = Custom(QLabel(...)): a widget built when the "
            "class is defined cannot be copied for each window"
        ),
        "UI005:34:@on(clear) in Broken: 'clear' is a str, not a component",
        "UI005:37:@on(count) in Broken: 'count' is an int, not a component",
        "UI005:40:@on(title) in Broken: 'title' is a str, not a component",
        (
            "UI005:43:@on(nowhere) in Broken: the class declares no component "
            "named 'nowhere'"
        ),
        # The flat binding form: ``@attribute.<signal>``.
        ("UI005:51:@clear.clicked in NewBroken: 'clear' is a str, not a component"),
        (
            "UI005:54:@missing.clicked in NewBroken: the class declares no "
            "component named 'missing'"
        ),
    ]
    assert all(d.severity == "error" for d in found)
    assert "factory" in found[0].remediation
    assert "class attribute" in found[2].remediation


def findings(source: str, *, icons: tuple[str, ...] = (), tmp_path: Path) -> list[str]:
    package = tmp_path / "pkg"
    (package / "icons").mkdir(parents=True, exist_ok=True)
    for icon in icons:
        (package / "icons" / icon).write_text("<svg/>", encoding="utf-8")
    return [
        f"{d.rule}:{d.line}:{d.message}"
        for d in check_bindings(
            textwrap.dedent(source),
            path=Path("pkg/plugin.py"),
            package_directory=package,
        )
    ]


def test_a_bound_typed_action_is_ui003_whatever_the_stacking_order(
    tmp_path: Path,
) -> None:
    source = """
        from qgis_sdk import QgisSdkPlugin, menu, shortcut, toolbar
        app = QgisSdkPlugin(id="x", title="X")

        @toolbar
        @app.action(id="typed", title="Typed")
        def typed(ctx, distance: float, note: str = "") -> None: ...

        @app.action(id="below", title="Below")
        @menu("Vector/X")
        @shortcut("F9")
        def below(ctx, *, layer_id: str) -> None: ...

        @toolbar
        @app.action(id="plain", title="Plain")
        def plain(ctx) -> None: ...

        @app.action(id="unbound", title="Unbound")
        def unbound(ctx, value: int) -> int: ...
        """
    _a_bound_typed_action_facts1(source, tmp_path)


def test_aliases_and_module_imports_are_recognised(tmp_path: Path) -> None:
    source = """
        import qgis_sdk as sdk
        from qgis_sdk.bindings import toolbar as button
        group = sdk.QgisSdkPlugin()

        @button
        @group.action(id="one", title="One")
        def one(ctx, a: int) -> None: ...

        @sdk.menu("Plugins/X")
        @group.action(id="two", title="Two")
        def two(ctx, b: int) -> None: ...
        """
    assert [f.split(":")[1] for f in findings(source, tmp_path=tmp_path)] == ["8", "12"]


def test_a_binding_from_elsewhere_is_not_ours(tmp_path: Path) -> None:
    source = """
        from somewhere import action, toolbar


        class X:
            @toolbar
            @action
            def typed(self, distance: float) -> None: ...
        """
    assert findings(source, tmp_path=tmp_path) == []


def test_a_missing_icon_is_icon001_on_actions_and_surfaces(tmp_path: Path) -> None:
    source = """
        from qgis_sdk import QgisSdkPlugin, toolbar
        from qgis_sdk.ui import Dialog
        app = QgisSdkPlugin(id="x", title="X")

        @toolbar(icon="present.svg")
        class Present(Dialog): ...

        @toolbar(icon="missing.svg")
        class Missing(Dialog): ...

        @toolbar(icon="../escape.svg", text="Run")
        @app.action(id="run", title="Run")
        def run(ctx) -> None: ...

        @toolbar(text="No icon")
        @app.action(id="plain", title="Plain")
        def plain(ctx) -> None: ...
        """
    assert findings(source, icons=("present.svg",), tmp_path=tmp_path) == [
        "ICON001:9:@toolbar icon 'missing.svg' is not a file under pkg/icons/",
        "ICON001:12:@toolbar icon '../escape.svg' is not a file under pkg/icons/",
    ]


def test_an_unnamed_interactive_widget_in_a_surface_is_ui001(tmp_path: Path) -> None:
    source = _UI001_SOURCE
    assert findings(source, tmp_path=tmp_path) == [
        "UI001:13:count (QSpinBox) in Buffer.build() has no objectName",
        "UI001:16:an unassigned QPushButton in Buffer.build() has no objectName",
    ]


def test_check_project_reports_both_rules_with_remediation(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        textwrap.dedent(
            """
            [project]
            name = "field-tools"
            version = "0.1.0"
            description = "Field tools"
            authors = [{name = "A", email = "a@example.invalid"}]
            dependencies = ["qgis-sdk-runtime>=0.6,<0.7"]

            [tool.qgis-sdk]
            plugin = "field_tools.plugin:app"
            qgis-minimum-version = "4.0"
            """
        ),
        encoding="utf-8",
    )
    package = tmp_path / "field_tools"
    package.mkdir()
    (package / "__init__.py").write_text("", encoding="utf-8")
    _check_project_reports_both_facts11(package, tmp_path)


UI_FILE = """\
<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0">
 <class>Buffer</class>
 <widget class="QWidget" name="Buffer">
  <layout class="QVBoxLayout" name="layout">
   <item><widget class="QDoubleSpinBox" name="distance"/></item>
   <item><widget class="QPushButton" name="go"/></item>
  </layout>
 </widget>
</ui>
"""


def test_an_on_name_missing_from_the_designer_file_is_ui002(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    (package / "buffer.ui").write_text(UI_FILE, encoding="utf-8")
    source = _UI002_SOURCE
    _an_on_name_missing_facts11(package, source)


def test_declared_surfaces_are_read_statically_ui005(tmp_path: Path) -> None:
    """TASK-108 AC #2: what the host refuses at open, ``check`` says first."""
    source = _UI005_SOURCE
    _declared_surfaces_are_read_phase2(source, tmp_path)
