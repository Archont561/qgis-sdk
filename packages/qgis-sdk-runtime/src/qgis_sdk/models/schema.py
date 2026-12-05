"""The Schema contract base: a class of typed fields (decision-87).

It lives with the models (the lowest contract layer) so a model contract - an
algorithm request, a layer description - can subclass it without importing
upward; ``qgis_sdk.declarations`` re-exports every name from here.
"""

from __future__ import annotations

from typing import Any

from .errors import QgisSdkDeclarationError


def schema_fields(cls: type) -> dict[str, Any]:
    """The declared field annotations of a Schema subclass, base-first.

    Args:
        cls: The class whose fields are read.

    Returns:
        Field name to annotation, with subclasses overriding bases.
    """
    fields: dict[str, Any] = {}
    for base in reversed(cls.__mro__):
        if base is object:
            continue
        # Attribute access, not ``__dict__``: Python 3.14 evaluates class
        # annotations lazily (PEP 649), so they may not sit in the dict.
        fields.update(getattr(base, "__annotations__", None) or {})
    return fields


def resolved_schema_fields(cls: type, path: str) -> dict[str, Any]:
    """The contract's fields with every annotation resolved through type hints.

    Args:
        cls: The Schema subclass whose fields are read.
        path: The declaration's path, used when a hint cannot resolve.

    Returns:
        Field name to resolved annotation, in declaration order.

    Raises:
        QgisSdkDeclarationError: A field's annotation names something the
            contract's module cannot resolve.
    """
    from typing import get_type_hints

    names = schema_fields(cls)
    try:
        # include_extras keeps the Annotated markers (LayerInput, Metres, ...)
        # a field's type carries, the way resolve_hints keeps them on a
        # function's parameters.
        resolved = get_type_hints(cls, include_extras=True)
    except Exception as error:
        raise QgisSdkDeclarationError(
            f"{path}: cannot resolve the contract's annotations: {error}"
        ) from error
    return {name: resolved[name] for name in names}


class Schema:
    """A contract of typed fields, declared as annotations (decision-87).

    ``class SelectionChanged(Schema): layer_id: str`` — an instance carries
    the field values as attributes, and an unknown or missing field is
    refused at construction.
    """

    def __init__(self, **fields: Any) -> None:
        declared = schema_fields(type(self))
        unknown = [name for name in fields if name not in declared]
        if unknown:
            raise QgisSdkDeclarationError(
                f"{type(self).__name__}: unknown field(s): {', '.join(sorted(unknown))}"
            )
        missing = [
            name
            for name in declared
            if name not in fields and name not in vars(type(self))
        ]
        if missing:
            raise QgisSdkDeclarationError(
                f"{type(self).__name__}: missing field(s): {', '.join(sorted(missing))}"
            )
        for name, value in fields.items():
            setattr(self, name, value)

    def __eq__(self, other: object) -> bool:
        """Two instances of one contract with the same field values are one."""
        if type(other) is not type(self):
            return NotImplemented
        return all(
            getattr(self, name) == getattr(other, name)
            for name in schema_fields(type(self))
        )

    def __repr__(self) -> str:
        """The contract's name and its field values."""
        fields = schema_fields(type(self))
        body = ", ".join(f"{name}={getattr(self, name)!r}" for name in fields)
        return f"{type(self).__name__}({body})"
