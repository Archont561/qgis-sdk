"""The native windows: a dialog for ``buffer`` and a dock that shows the results.

``BufferDialog`` is a ``Form`` over the action: ``Form.from_schema`` builds
the inputs the action declares - a layer picker, a distance in metres and a
CRS picker - from the same request schema the page's generated client is
typed against, so the dialog can never drift from the handler. The form
collects values only; the button's handler is what calls the action
(decision-87: UI never triggers actions directly). ``ResultsDock`` is the
plugin's panel: a ``Button`` whose handler opens the fixture, a
``ResultTable`` of the layers the plugin produced this session and a
``LogView`` over ``ctx.log``, which is how the dialog's outcomes reach the
panel without the two windows knowing each other.

The two show the two ways of writing a surface. The dialog builds its tree
in ``build()`` because the form depends on ``ctx``; the dock declares its
components as class attributes - each takes the attribute's name, the
default ``build()`` stacks them, and ``@component.clicked`` wires the
handlers - and every opening gets its own copies. Under the fake
(``build_surface``) the same methods are plain calls. No Qt is imported
here: a tree of catalogue components is what the host mounts, so this
module imports in a pure test.
"""

from __future__ import annotations

from qgis_sdk.models import QgisSdkError, VectorLayerInfo
from qgis_sdk.ui import (
    Button,
    Column,
    Dialog,
    Dock,
    Form,
    Group,
    LogView,
    ResultTable,
    Row,
)


class BufferDialog(Dialog):
    """Buffer a layer in a projected CRS, from a window instead of the page."""

    title = "Buffer in a projected CRS"

    def build(self, ctx) -> Column:
        self.form = Form.from_schema(
            self.ctx.actions.describe("buffer"), initial=self.initial
        )
        self.form.attach(self.ctx)
        run = Button("run", "Buffer")

        @run.clicked
        def run_buffered(event) -> None:
            """The handler bridges: read the form, call the action, close."""
            values = {k: v for k, v in self.form.values().items() if v is not None}
            try:
                output = self.ctx.actions.buffer(**values)
            except QgisSdkError as error:
                self.ctx.notifications.warning(str(error))
                return
            self.ctx.log.info("buffered", layer=output.name, crs=output.crs or "")
            self.ctx.notifications.success(f"Buffered into {output.name}")
            self.ctx.view.request_close()

        return Column("buffer_dialog", [self.form, run])


class ResultsDock(Dock, area="right"):
    """What the plugin produced this session, and what it logged while doing so."""

    title = "Simple results"

    fixture = Button("fixture", "Open the fixture")
    clear = Button(text="Clear")
    tools = Row([fixture, clear])
    results = ResultTable(
        columns=[("name", "Layer"), ("geometry_type", "Geometry"), ("crs", "CRS")]
    )
    log = LogView()
    log_group = Group([log], label="Log", collapsible=True)

    @fixture.clicked
    def opened(self, event) -> None:
        """The handler opens the fixture and adds its layer to the table."""
        layer = self.ctx.actions.open_fixture()
        if isinstance(layer, VectorLayerInfo):
            self.add(layer)

    @clear.clicked
    def cleared(self, event) -> None:
        self.results.set_rows([])

    def add(self, layer: VectorLayerInfo) -> None:
        """Append one produced layer and say so in the log."""
        row = {
            "name": layer.name,
            "geometry_type": layer.geometry_type,
            "crs": layer.crs,
        }
        self.results.set_rows([*self.results.rows(), row])
        self.ctx.log.info("layer ready", layer=layer.name, crs=layer.crs or "")


surfaces = (BufferDialog, ResultsDock)
