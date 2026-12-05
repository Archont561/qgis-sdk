"""The inspectable description of one declared algorithm (decision-87).

``AlgorithmDescription`` is the record a provider, a toolbox adapter and a
form all read; ``describe_algorithm`` builds it from the live function without
calling it, and ``describe_declared_algorithm`` does the same for a provider
that is about to commit a function it has not assembled yet.
"""

from __future__ import annotations

import inspect
from collections import namedtuple
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from qgis_sdk.declarations import (
    QgisSdkDeclarationError,
    canonical_json,
    declared_function_metadata,
    keyword_inputs,
    object_schema,
    register_describer,
    resolved_schema_fields,
    schema_for,
    type_name,
)

from ._declaration import (
    ALGORITHM_ATTRIBUTE,
    AlgorithmDeclaration,
    _algorithm_shape,
    parameter_kind,
)

__all__ = [
    "AlgorithmDescription",
    "describe_algorithm",
    "describe_declared_algorithm",
]

_Pieces = namedtuple(
    "_Pieces",
    [
        "fields",
        "required",
        "kinds",
        "annotations",
        "input_type",
        "result_type",
        "result_field",
        "result_kind",
        "inputs_schema",
        "result_schema",
    ],
)


@dataclass(frozen=True)
class AlgorithmDescription:
    """Inspectable algorithm structure: inputs, their kinds, and the result.

    ``annotations``, ``input_type`` and ``result_type`` stay live because an
    invocation checks values against them; ``to_dict`` is the transport view
    and names types.

    Attributes:
        id: The algorithm's own id, unique within its provider.
        title: The label a toolbox shows for it.
        provider_id: The provider that declared it, or ``None`` before assembly.
        group: The toolbox group, or ``None`` for the provider's root.
        parameters: The input field names, in declaration order.
        required: The subset a caller has to pass.
        kinds: Each input's host parameter kind, for a form to render.
        annotations: Each input's live annotation, checked on invocation.
        input_type: The live input Schema class the invocation packs into.
        result_type: The live annotation of what the function returns.
        result_kind: The output kind name a host switches on.
        result_field: The output Schema field the host publishes, or ``None``
            when the result type itself names the kind.
        inputs_schema: The JSON schema the inputs are validated against.
        result_schema: The JSON schema a host checks the result with.
        schema_version: The description schema this object speaks.
    """

    id: str
    title: str
    provider_id: str | None
    group: str | None
    parameters: tuple[str, ...]
    required: tuple[str, ...]
    kinds: dict[str, str]
    annotations: dict[str, Any]
    input_type: Any
    result_type: Any
    result_kind: str
    result_field: str | None
    inputs_schema: dict[str, Any]
    result_schema: dict[str, Any]
    schema_version: int = 1

    @property
    def qualified_id(self) -> str:
        """The ``provider:algorithm`` id a host registers, bare until assembled."""
        if self.provider_id is None:
            return self.id
        return f"{self.provider_id}:{self.id}"

    def to_dict(self) -> dict[str, Any]:
        """Return the transport representation without live Python types."""
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "title": self.title,
            "qualified_id": self.qualified_id,
            "provider": self.provider_id,
            "group": self.group,
            "parameters": dict(self.kinds),
            "inputs": self.inputs_schema,
            "result": {
                "type": type_name(self.result_type),
                "kind": self.result_kind,
                "field": self.result_field,
                "schema": self.result_schema,
            },
        }

    def to_json(self) -> str:
        """The canonical JSON form shared by every description."""
        return canonical_json(self.to_dict())


def describe_algorithm(function: Callable[..., Any]) -> AlgorithmDescription:
    """Inspect one declared function without calling it.

    The input fields come from the same generator the plugin declarations
    use, so an algorithm's inputs are held to the same documented typing subset
    as an action's - and on top of that each field has to map to a host
    parameter kind. Both are checked when ``@algorithm`` runs; this function
    re-reads the same declaration for a caller that holds only the function.

    Args:
        function: The function ``@algorithm`` decorated.

    Returns:
        The description the provider records, inputs and result included.

    Raises:
        QgisSdkDeclarationError: The function carries no algorithm declaration.
    """
    declared = declared_function_metadata(
        function, ALGORITHM_ATTRIBUTE, "describe_algorithm", "@algorithm"
    )
    if not isinstance(declared, AlgorithmDeclaration):
        raise QgisSdkDeclarationError(
            "describe_algorithm requires a function with @algorithm"
        )
    return describe_declared_algorithm(function, declared)


def describe_declared_algorithm(
    function: Callable[..., Any], declared: AlgorithmDeclaration
) -> AlgorithmDescription:
    """Describe ``function`` under ``declared`` before the provider commits.

    Args:
        function: The decorated function whose fields are read.
        declared: The declaration the provider is about to record.
    """
    pieces = _describe_pieces(function, declared)
    return AlgorithmDescription(
        id=declared.id,
        title=declared.title,
        provider_id=declared.provider_id,
        group=declared.group,
        parameters=tuple(pieces.fields),
        required=tuple(pieces.required),
        kinds=pieces.kinds,
        annotations=pieces.annotations,
        input_type=pieces.input_type,
        result_type=pieces.result_type,
        result_kind=pieces.result_kind,
        result_field=pieces.result_field,
        inputs_schema=pieces.inputs_schema,
        result_schema=pieces.result_schema,
    )


def _describe_pieces(
    function: Callable[..., Any], declared: AlgorithmDeclaration
) -> _Pieces:
    """Read the function's shape and field table for ``describe_declared_algorithm``."""
    path = f"algorithm {declared.qualified_id}"
    shape = _algorithm_shape(function, path)
    fields = resolved_schema_fields(shape[0], f"{path}.inputs")
    synthetic, hints = _field_parameters(fields, shape[0])
    properties, required = keyword_inputs(synthetic, hints, f"{path}.inputs")
    kinds = {
        name: parameter_kind(f"{path}.{name}", annotation)
        for name, annotation in fields.items()
    }
    return _Pieces(
        fields,
        required,
        kinds,
        dict(fields),
        *shape,
        object_schema(properties, required),
        schema_for(shape[1], f"{path}.result", result=True),
    )


def _field_parameters(
    fields: dict[str, Any], input_type: type
) -> tuple[list[inspect.Parameter], dict[str, Any]]:
    """One keyword-only parameter per Schema field, class defaults included."""
    synthetic = [
        inspect.Parameter(
            name,
            inspect.Parameter.KEYWORD_ONLY,
            annotation=annotation,
            default=(
                inspect.Parameter.empty
                if not any(name in vars(base) for base in input_type.__mro__)
                else None
            ),
        )
        for name, annotation in fields.items()
    ]
    return synthetic, dict(fields)


register_describer(ALGORITHM_ATTRIBUTE, describe_algorithm)
