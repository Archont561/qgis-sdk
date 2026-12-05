"""A Qt Designer tree declared as a class attribute (decision-87).

``tree = UITree("export_panel.ui")`` pulls a Designer file into the
surface's declared assembly: the tree is itself a declared element, so a
``Layout = Column([tree, buttons])`` composes it with hand-laid
components, and a widget inside it is wired by kind and id -::

    @tree.button("run").clicked
    def run(self, event: Button.Clicked): ...

The kind names the catalogue component whose signals the widget exposes
(``button`` is a ``Button``: ``clicked`` carrying ``Button.Clicked``), and
the id is the ``objectName`` the ``.ui`` file declares. An unknown kind or
signal fails where the decorator is written; an unknown id fails when the
surface class is defined, once the file can be read against it.
"""

from __future__ import annotations

import contextlib
import inspect
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypeVar

from qgis_sdk.declarations import WIRES_ATTRIBUTE, attach_describe, derive_id
from qgis_sdk.models import QgisSdkUiError
from qgis_sdk.ui.uifile import FakeUiTree, fake_ui_tree, read_ui, resolve_ui_path

from ._base import Component, Input
from ._layout import Button

__all__ = ["TreeBinding", "TreeTarget", "UITree", "tree_kinds", "tree_signal"]

T = TypeVar("T", bound=Callable[..., Any])


@dataclass(frozen=True, slots=True)
class TreeKind:
    """One widget kind of a Designer tree: its Qt class and its signals.

    Attributes:
        name: The kind as ``tree.<name>(...)`` spells it.
        widget: The ``.ui`` widget class the kind stands for.
        signals: ``signal -> (Qt signal name, typed payload)``.
    """

    name: str
    widget: str
    signals: dict[str, tuple[str, type]]


#: The kinds a tree exposes, each with the signals of its catalogue
#: component type (decision-87: signals are declared per component type).
_KINDS: dict[str, TreeKind] = {
    "button": TreeKind(
        "button", "QPushButton", {"clicked": ("clicked", Button.Clicked)}
    ),
    "line_edit": TreeKind(
        "line_edit",
        "QLineEdit",
        {
            "changed": ("textChanged", Input.Changed),
            "edited": ("textEdited", Input.Changed),
        },
    ),
    "text_edit": TreeKind(
        "text_edit", "QTextEdit", {"changed": ("textChanged", Input.Changed)}
    ),
    "checkbox": TreeKind(
        "checkbox", "QCheckBox", {"changed": ("toggled", Input.Changed)}
    ),
    "spin_box": TreeKind(
        "spin_box", "QSpinBox", {"changed": ("valueChanged", Input.Changed)}
    ),
    "double_spin_box": TreeKind(
        "double_spin_box",
        "QDoubleSpinBox",
        {"changed": ("valueChanged", Input.Changed)},
    ),
    "slider": TreeKind(
        "slider", "QSlider", {"changed": ("valueChanged", Input.Changed)}
    ),
    "layer_picker": TreeKind(
        "layer_picker",
        "QgsMapLayerComboBox",
        {"changed": ("layerChanged", Input.Changed)},
    ),
    "field_picker": TreeKind(
        "field_picker", "QgsFieldComboBox", {"changed": ("fieldChanged", Input.Changed)}
    ),
    "crs_picker": TreeKind(
        "crs_picker",
        "QgsProjectionSelectionWidget",
        {"changed": ("crsChanged", Input.Changed)},
    ),
    "file_input": TreeKind(
        "file_input", "QgsFileWidget", {"changed": ("fileChanged", Input.Changed)}
    ),
    "button_box": TreeKind(
        "button_box",
        "QDialogButtonBox",
        {
            "accepted": ("accepted", Button.Clicked),
            "cancelled": ("rejected", Button.Clicked),
        },
    ),
    "tab_widget": TreeKind(
        "tab_widget", "QTabWidget", {"changed": ("currentChanged", Input.Changed)}
    ),
    "combo_box": TreeKind(
        "combo_box",
        "QComboBox",
        {
            "changed": ("currentTextChanged", Input.Changed),
            "activated": ("activated", Input.Changed),
        },
    ),
}


def tree_kinds() -> tuple[str, ...]:
    """Every kind name ``tree.<kind>(...)`` accepts, sorted."""
    return tuple(sorted(_KINDS))


@dataclass(frozen=True, slots=True)
class TreeTarget:
    """The widget a tree wire listens to: the tree, its kind and its id.

    Attributes:
        tree: The ``UITree`` prototype the wire was written against.
        kind: The kind the widget was picked under.
        element_id: The ``objectName`` inside the ``.ui`` file.
    """

    tree: UITree
    kind: str
    element_id: str

    @property
    def shown(self) -> str:
        """How the target reads in a message: the tree, kind and id."""
        return f"{self.tree.name}.{self.kind}({self.element_id!r})"


class TreeBinding:
    """``tree.<kind>("<id>")``: one widget of a tree, wired by its signal.

    Args:
        tree: The declared tree the widget lives in.
        kind: The kind the widget was picked under.
        element_id: The ``objectName`` inside the ``.ui`` file.
    """

    __slots__ = ("_element_id", "_kind", "_tree")

    def __init__(self, tree: UITree, kind: str, element_id: str) -> None:
        self._tree = tree
        self._kind = kind
        self._element_id = element_id

    def __getattr__(self, signal: str) -> Callable[[T], T]:
        if signal.startswith("_"):
            raise AttributeError(signal)
        spec = _KINDS[self._kind]
        declared = spec.signals.get(signal)
        if declared is None:
            known = ", ".join(spec.signals) or "none"
            raise AttributeError(
                f"tree.{spec.name}({self._element_id!r}) has no signal {signal!r}; "
                f"it declares {known}"
            )

        def decorate(method: T) -> T:
            return _mark_tree(
                method, TreeTarget(self._tree, spec.name, self._element_id), signal
            )

        return decorate


def tree_signal(kind: str, signal: str) -> tuple[str, type]:
    """The Qt signal name and typed payload a kind declares for ``signal``.

    Args:
        kind: The kind the wire picked the widget under.
        signal: The catalogue signal name the decorator used.
    """
    spec = _KINDS.get(kind)
    if spec is None:
        raise QgisSdkUiError(
            f"no tree kind {kind!r}; it exposes {', '.join(tree_kinds())}"
        )
    declared = spec.signals.get(signal)
    if declared is None:
        known = ", ".join(spec.signals) or "none"
        raise QgisSdkUiError(
            f"tree.{kind} declares no signal {signal!r}; it has {known}"
        )
    return declared


def _mark_tree(method: T, target: TreeTarget, signal: str) -> T:
    """Record a tree wire on ``method`` for the surface's wire pass."""
    if not inspect.isfunction(method):
        raise QgisSdkUiError(f"tree wire marks an instance method: {method!r}")
    attach_describe(method)
    from qgis_sdk.ui.wiring._types import Wire

    _check_payload_annotation(
        method, _KINDS[target.kind].signals[signal][1], target.shown
    )
    wires = list(getattr(method, WIRES_ATTRIBUTE, ()))
    wires.append(Wire("on", target, signal))
    setattr(method, WIRES_ATTRIBUTE, tuple(wires))
    return method


def _first_parameter_annotation(method: Callable[..., Any]) -> Any:
    """The handler's first positional parameter's annotation, or ``empty``.

    ``empty`` means a bare handler or one whose annotation cannot be
    resolved - neither claims a payload, so neither is ours to judge.
    """
    try:
        parameters = [
            parameter
            for parameter in inspect.signature(method).parameters.values()
            if parameter.kind
            in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
            )
        ]
    except (TypeError, ValueError):
        return inspect.Parameter.empty
    if not parameters:
        return inspect.Parameter.empty
    annotation = parameters[0].annotation
    if isinstance(annotation, str):
        hints: dict[str, Any] = {}
        with contextlib.suppress(Exception):  # an unresolvable name
            hints = typing_get_type_hints(method)
        annotation = hints.get(parameters[0].name, annotation)
    return annotation


def _check_payload_annotation(
    method: Callable[..., Any], payload: type, shown: str
) -> None:
    """Refuse a declared handler annotation that is not the signal's payload."""
    annotation = _first_parameter_annotation(method)
    if annotation is inspect.Parameter.empty or annotation is payload:
        return
    raise QgisSdkUiError(
        f"{shown}: the handler declares {annotation!r}; this signal "
        f"injects {payload.__name__} (or declare no parameter at all)"
    )


def typing_get_type_hints(method: Callable[..., Any]) -> dict[str, Any]:
    """``typing.get_type_hints`` imported late so this module stays light."""
    from typing import get_type_hints

    return get_type_hints(method)


class UITree(Component):
    """A Qt Designer ``.ui`` file declared as a class attribute (decision-87).

    The path is relative to the module that declares the surface; the
    surface class resolves it when the class is defined, which is also when
    every ``tree.<kind>("<id>")`` wire is checked against the file.

    Args:
        path: The Designer file, absolute or relative to the surface module.
        name: The element's name; the file's stem when omitted.
    """

    def __init__(self, path: str, name: str | None = None) -> None:
        if not isinstance(path, str) or not path:
            raise QgisSdkUiError("UITree needs the path of a Designer .ui file")
        super().__init__(name or derive_id(Path(path).stem))
        self.path = path
        self._resolved: Path | None = None
        self._fake: FakeUiTree | None = None

    def __getattr__(self, kind: str) -> Callable[[str], TreeBinding]:
        if kind.startswith("_"):
            raise AttributeError(kind)
        spec = _KINDS.get(kind)
        if spec is None:
            raise AttributeError(
                f"UITree has no kind {kind!r}; it exposes {', '.join(tree_kinds())}"
            )

        def pick(element_id: str) -> TreeBinding:
            if not isinstance(element_id, str) or not element_id:
                raise QgisSdkUiError(
                    f"tree.{kind}(...): the id inside the .ui file must be a name"
                )
            return TreeBinding(self, spec.name, element_id)

        return pick

    @property
    def resolved_path(self) -> Path:
        """The Designer file once the surface class resolved it."""
        if self._resolved is None:
            raise QgisSdkUiError(
                f"UITree {self.path!r} is declared outside a surface class; "
                "only a surface's class body resolves its tree"
            )
        return self._resolved

    def resolve_for(self, cls: type) -> Path:
        """Resolve the path against ``cls``'s module; idempotent.

        Args:
            cls: The surface class declaring the tree.
        """
        if self._resolved is None:
            resolved = resolve_ui_path(cls, self.path)
            if not resolved.exists():
                raise QgisSdkUiError(
                    f"{cls.__name__}: {self.path!r} does not exist ({resolved})"
                )
            self._resolved = resolved
        return self._resolved

    @property
    def fake_tree(self) -> FakeUiTree:
        """The declared widgets by ``objectName``, without Qt (pure tests).

        Parsed once per copy, so the signals a wire connects to are the
        ones a test drives.
        """
        if self._fake is None:
            self._fake = fake_ui_tree(self.resolved_path)
        return self._fake

    def validate_id(self, element_id: str, kind: str) -> None:
        """Refuse an id the Designer file does not declare for ``kind``.

        Args:
            element_id: The ``objectName`` a wire picked.
            kind: The kind the wire picked it under.
        """
        path = self.resolved_path
        spec = _KINDS[kind]
        node = _find_node(read_ui(path), element_id)
        if node is None:
            from qgis_sdk.ui.uifile import ui_names

            known = ", ".join(name for name in ui_names(path) if name) or "none"
            raise QgisSdkUiError(
                f"{path.name} declares no widget {element_id!r}; it has: {known}"
            )
        if node.cls != spec.widget:
            raise QgisSdkUiError(
                f"{path.name}: {element_id!r} is a {node.cls}, not a "
                f"{spec.widget}; wire it as tree.{_kind_for_widget(node.cls)}"
            )


def _find_node(node: Any, element_id: str) -> Any:
    for child in node.walk():
        if child.name == element_id:
            return child
    return None


def _kind_for_widget(widget_class: str) -> str:
    for kind in _KINDS.values():
        if kind.widget == widget_class:
            return kind.name
    return "?"
