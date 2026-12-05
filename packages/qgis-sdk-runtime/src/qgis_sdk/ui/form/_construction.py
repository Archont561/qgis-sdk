"""How a ``Form`` is built: from a request schema or an action's description."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from qgis_sdk.ui.form_fields import schema_fields

from ._inputs import inputs_for

if TYPE_CHECKING:
    from qgis_sdk.declarations import ActionDescription

from ._form import Form

__all__ = ["from_schema"]


def from_schema(
    cls: type[Form],
    schema: Mapping[str, Any] | ActionDescription,
    *,
    name: str = "form",
    initial: Mapping[str, object] | None = None,
) -> Form:
    """Build the inputs a request schema (or an action's description) declares.

    The kind of each field comes from the ``x-qgis-sdk`` annotation the
    describer put on it; a ``FieldInput`` follows the layer field its
    ``of`` names, which must be in the same schema.

    Args:
        schema: The request schema or action description to build from.
        name: The form's name in the surface.
        initial: The values the fields start with.
    """
    request = schema if isinstance(schema, Mapping) else schema.request
    owner = f"action {schema.id!r}" if not isinstance(schema, Mapping) else "form"
    specs = schema_fields(request, owner=owner)
    form = cls(inputs_for(specs, owner=owner), name=name)
    if initial:
        form.set_values(initial)
    return form
