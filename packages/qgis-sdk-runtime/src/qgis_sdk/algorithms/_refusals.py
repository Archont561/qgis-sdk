"""Value refusals for a described algorithm's inputs (decision-87).

``check_inputs`` is the gate every invocation runs before a handler sees a
value: unknown fields, missing required fields and wrongly shaped values are
all reported at once. ``input_refusal`` is the per-value half, shared with the
form coercion so a toolbox run, a page call and a native form refuse the same
values with the same words.
"""

from __future__ import annotations

from typing import Annotated, Any, get_args, get_origin

from qgis_sdk.declarations import type_name
from qgis_sdk.models import (
    COLOUR_PATTERN,
    QgisSdkAlgorithmRejectedError,
    RangeParameter,
    parameter_kinds,
)

from ._description import AlgorithmDescription

__all__ = ["check_inputs", "input_refusal"]


def check_inputs(description: AlgorithmDescription, inputs: dict[str, Any]) -> None:
    """Refuse unknown, missing or wrongly shaped inputs, all reasons at once."""
    reasons = [
        f"unknown input {name!r}"
        for name in inputs
        if name not in description.parameters
    ]
    reasons.extend(
        f"{name} is required" for name in description.required if name not in inputs
    )
    for name, value in inputs.items():
        kind_name = description.kinds.get(name)
        if kind_name is None:
            continue
        reason = input_refusal(
            name, parameter_kinds()[kind_name], description.annotations[name], value
        )
        if reason is not None:
            reasons.append(reason)
    if reasons:
        raise QgisSdkAlgorithmRejectedError(description.id, reasons)


def input_refusal(name: str, kind: Any, annotation: Any, value: Any) -> str | None:
    """Say why ``value`` is not what ``kind`` hands a handler, or ``None``.

    Shared by :func:`invoke` and the form coercion, so a toolbox run, a page
    call and a native form refuse the same values with the same words.

    Args:
        name: The input's name, as the message names it.
        kind: The parameter kind the value has to satisfy.
        annotation: The annotation, for the refusals a kind alone cannot make.
        value: What the caller passed.

    Returns:
        The reason, or ``None`` when the value is what the handler expects.
    """
    # bool is an int to Python but not to a spin box.
    if not isinstance(value, kind.accepted) or (
        isinstance(value, bool) and bool not in kind.accepted
    ):
        return f"{name} must be {kind.expected}, not {type_name(type(value))}"
    return _kind_refusal(name, kind, annotation, value)


def _kind_refusal(name: str, kind: Any, annotation: Any, value: Any) -> str | None:
    """The refusals that depend on which kind the parameter is."""
    if kind.name in ("file", "directory") and value.kind != kind.name:
        return f"{name} must be a {kind.name} FileRef, not a {value.kind} FileRef"
    if kind.name == "range":
        bounds = _range_of(annotation)
        if bounds is not None and not (bounds.minimum <= value <= bounds.maximum):
            return f"{name} must be between {bounds.minimum} and {bounds.maximum}"
    if kind.name == "colour" and not COLOUR_PATTERN.match(value):
        return f"{name} must be a #RRGGBB or #RRGGBBAA colour"
    if kind.name == "enum":
        choices = get_args(annotation)
        if value not in choices:
            return f"{name} must be one of {', '.join(choices)}"
    return None


def _range_of(annotation: Any) -> RangeParameter | None:
    if get_origin(annotation) is not Annotated:
        return None
    return next(
        (m for m in get_args(annotation)[1:] if isinstance(m, RangeParameter)), None
    )
