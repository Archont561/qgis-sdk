"""Emit Schema-typed wrapper functions over ``ctx.processing.run`` (decision-87).

Pure: a :class:`~qgis_sdk.models.Catalogue` in, files out, no QGIS.
``qgis-sdk generate algorithms <path>`` writes what this renders, and the
repository drift-checks the module it keeps the way ``bridge generate`` is
checked.

What is emitted per algorithm:

* ``<Name>Input(Schema)`` - one field per parameter under its Python name,
  typed with the GIS field type where one names the same thing (a layer, a
  CRS, a distance in metres) and the catalogue's value types elsewhere.
  Required parameters are required fields; everything else defaults to
  ``None``, the way a left-out parameter is left out of the run.
* ``<Name>Output(Schema)`` - one field per declared output, typed with the
  value :class:`~qgis_sdk.models.RunResult` answers with.
* ``def <provider>_<name>(ctx, input) -> <Name>Output`` - maps the input
  fields onto the algorithm's QGIS parameter names, drops the ones left out,
  calls ``ctx.processing.run`` and reads the outputs back. The mapping lives
  in the generated code, so the wrapper needs only the SDK context.

The files chunk like the shipped provider modules: ``__init__.py``
re-exports every wrapper from ``_<n>.py`` chunks that each stay under the
generated-line limit, so no single module carries the whole catalogue.
"""

from __future__ import annotations

from ._blocks import WRAPPER_HEADER
from ._render import render_wrappers

__all__ = ["WRAPPER_HEADER", "render_wrappers"]
