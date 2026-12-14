"""What an author's surfaces are made of, without importing Qt here.

``Dialog`` and ``Dock`` are the surface base classes (decision-55); the
form-field rules that back the 0.5 declared forms stay in
:mod:`qgis_sdk.ui.form_fields` and are re-exported for the adapters that
still use them. The catalogue - the input components, the buttons, the
containers, the feedback components, ``Custom`` and ``Form`` - lives in the
sibling modules and imports Qt only when mounted; ``ui_snapshot`` reads a
tree built either way. The scope-owned observation helpers in
:mod:`qgis_sdk.ui.observations` reach Qt the same way - by name, when they
are called.
"""

from .actions import ActionCall, ViewActions
from .behaviours import HasAcceptCancel, RunsJobs, SubscribesStreams
from .buttons import AcceptCancel
from .components import (
    Button,
    Choice,
    Colour,
    Column,
    Component,
    Container,
    CrsPicker,
    DirectoryInput,
    Distance,
    FieldPicker,
    FileInput,
    Input,
    LayerPicker,
    Number,
    Option,
    Text,
    Toggle,
    UITree,
)
from .containers import Group, Panel, Row, Tabs
from .custom import Custom
from .feedback import JobProgress, LogView, ResultTable
from .form import Form, input_for
from .form_fields import (
    FieldSpec,
    coerce_value,
    coerce_values,
    form_fields,
    schema_fields,
)
from .observations import PeriodicTimer, SignalConnection, connect, every
from .snapshot import canonical_json, snapshot_names, surface_snapshot, ui_snapshot
from .streams import StreamEvent, ViewStreams, ViewSubscription
from .surfaces import (
    DOCK_AREAS,
    Dialog,
    Dock,
    Surface,
    SurfaceDescription,
    describe_surface,
    is_dock,
    is_surface_class,
    is_widget_surface,
)
from .wiring import subscribe, wire_surface, wires_of

__all__ = [
    "DOCK_AREAS",
    "AcceptCancel",
    "ActionCall",
    "Button",
    "Choice",
    "Colour",
    "Column",
    "Component",
    "Container",
    "CrsPicker",
    "Custom",
    "Dialog",
    "DirectoryInput",
    "Distance",
    "Dock",
    "FieldPicker",
    "FieldSpec",
    "FileInput",
    "Form",
    "Group",
    "HasAcceptCancel",
    "Input",
    "JobProgress",
    "LayerPicker",
    "LogView",
    "Number",
    "Option",
    "Panel",
    "PeriodicTimer",
    "ResultTable",
    "Row",
    "RunsJobs",
    "SignalConnection",
    "StreamEvent",
    "SubscribesStreams",
    "Surface",
    "SurfaceDescription",
    "Tabs",
    "Text",
    "Toggle",
    "UITree",
    "ViewActions",
    "ViewStreams",
    "ViewSubscription",
    "canonical_json",
    "coerce_value",
    "coerce_values",
    "connect",
    "describe_surface",
    "every",
    "form_fields",
    "input_for",
    "is_dock",
    "is_surface_class",
    "is_widget_surface",
    "schema_fields",
    "snapshot_names",
    "subscribe",
    "surface_snapshot",
    "ui_snapshot",
    "wire_surface",
    "wires_of",
]

__stability__ = "stable"
