"""``Form``: an action's inputs as catalogue components (decision-55 point 4).

A form is a helper, not a popup. ``Form.from_schema(schema)`` builds one
input per field of a request schema (or an action's description), from the
same ``form_fields`` rule a page's schema and the 0.5 declared dialogs used;
``Form(fields=[...])`` from components an author placed by hand. Both
produce the same tree: ``values()`` reads every field as a model and
``changed(listener)`` reports ``(name, value)``. The form dispatches
nothing - a handler reads ``values()`` and bridges to the bus or calls the
programmatic API itself (decision-87: UI never triggers actions directly).
Mounted, a form is a ``QWidget`` with a ``QFormLayout`` of labelled rows
and no buttons - place a :class:`~qgis_sdk.ui.components.Button` next to
it.
"""

from __future__ import annotations

from ._form import Form
from ._inputs import input_for

__all__ = ["Form", "input_for"]
