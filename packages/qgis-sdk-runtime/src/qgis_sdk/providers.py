"""A provider owns a set of algorithms, the way an app owns its actions.

Declaring one is the whole setup step (decision-87) - the flat assembly,
validated at construction:

```python
@algorithm(title="Buffer in a projected CRS", group="Geometry")
def buffer(ctx: AlgorithmContext, input: BufferInput) -> BufferOutput: ...


tools = Provider(id="field_tools", title="Field tools", algorithms=[buffer])
```

Construction is where the checking happens, not when the algorithm first
runs: every function has to carry ``@algorithm``, take the
``AlgorithmContext`` first, map every input Schema field to a host parameter
kind, declare an output Schema of fields the host can publish, and the ids
have to be unique inside the provider. One wrong function refuses the whole
provider - atomically, before anything registers - which is where a plugin
author can still see it.

An application owns a provider through ``providers=[tools]`` alongside its
actions. ``PluginRuntime.start()`` registers them with the host's Processing
registry when the context carries one (``ctx.processing``), so
``field_tools:buffer`` appears in the toolbox, the modeler and
``processing.run``; ``unload()`` removes them. Outside QGIS the same
application registers nothing. This module stays QGIS-free; only the adapter
knows about the toolbox.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, TypeVar

from qgis_sdk.algorithms import (
    ALGORITHM_ATTRIBUTE,
    CRS_PARAMETER,
    LAYER_PARAMETER,
    METRES_PARAMETER,
    AlgorithmDeclaration,
    AlgorithmDescription,
    describe_declared_algorithm,
)
from qgis_sdk.declarations import (
    QgisSdkDeclarationError,
    canonical_json,
    metadata,
    register_predicate_describer,
)

__all__ = [
    "CRS_PARAMETER",
    "LAYER_PARAMETER",
    "METRES_PARAMETER",
    "Provider",
    "ProviderDescription",
]

__stability__ = "stable"
T = TypeVar("T", bound=Callable[..., Any])


@dataclass(frozen=True)
class ProviderDescription:
    """A provider and its algorithms, with the ids a host will register.

    Attributes:
        id: The provider's identifier, which its algorithm ids are prefixed with.
        title: The label a toolbox groups them under.
        algorithms: Every declared algorithm, in declaration order.
        schema_version: The description schema the object speaks.
    """

    id: str
    title: str
    algorithms: tuple[AlgorithmDescription, ...]
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Return the transport representation; ids are ``provider:algorithm``."""
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "title": self.title,
            "algorithms": [described.to_dict() for described in self.algorithms],
        }

    def to_json(self) -> str:
        """The canonical JSON form shared by every description."""
        return canonical_json(self.to_dict())


def _attach(
    declared: Any,
    described: dict[str, AlgorithmDescription],
    function: Any,
) -> tuple[AlgorithmDeclaration, AlgorithmDescription]:
    """Validate one ``algorithms=`` entry and describe it under ``declared``."""
    if not inspect.isfunction(function):
        marker = None
    else:
        marker = vars(function).get(ALGORITHM_ATTRIBUTE)
    if not isinstance(marker, AlgorithmDeclaration):
        raise QgisSdkDeclarationError(
            f"{declared.id}: {function!r} is not an algorithm; declare "
            "it with @algorithm first, then list it in algorithms="
        )
    if marker.provider_id is not None and marker.provider_id != declared.id:
        raise QgisSdkDeclarationError(
            f"{declared.id}: {marker.id!r} is already declared on "
            f"provider {marker.provider_id!r}; declare a function on "
            "one provider"
        )
    attached = AlgorithmDeclaration(
        id=marker.id, title=marker.title, provider_id=declared.id, group=marker.group
    )
    if attached.id in described:
        raise QgisSdkDeclarationError(
            f"{declared.id}: duplicate algorithm id {attached.id!r}"
        )
    return attached, describe_declared_algorithm(function, attached)


class Provider:
    """A named collection of algorithm functions, assembled at construction.

    Args:
        id: The provider's identifier, which every algorithm id is prefixed with.
        title: The label a toolbox shows for the group.
        algorithms: The ``@algorithm`` functions this provider owns, in
            declaration order.

    Raises:
        QgisSdkDeclarationError: An entry is not a function marked with
            ``@algorithm``, its shape or fields are wrong, or two entries
            would share an id - and then nothing about the provider is kept.
    """

    def __init__(
        self,
        *,
        id: str,
        title: str,
        algorithms: Iterable[Callable[..., Any]] = (),
    ) -> None:
        declared = metadata(id, title)
        # Everything is validated into locals first: a failure leaves no
        # half-built provider behind (decision-87, atomic construction).
        described: dict[str, AlgorithmDescription] = {}
        functions: dict[str, Callable[..., Any]] = {}
        rebound: list[tuple[Callable[..., Any], AlgorithmDeclaration]] = []
        for function in algorithms:
            # Described before it is committed: a refused function keeps the
            # provider empty, so nothing registers half-built.
            attached, description = _attach(declared, described, function)
            described[attached.id] = description
            functions[attached.id] = function
            rebound.append((function, attached))
        self._id = declared.id
        self._title = declared.title
        self._described = described
        self._functions = functions
        # Only now that every function passed does each marker learn its
        # provider, so ``describe(function)`` answers with the qualified id.
        for function, attached in rebound:
            vars(function)[ALGORITHM_ATTRIBUTE] = attached

    @property
    def id(self) -> str:
        """Return the provider id hosts prefix their algorithm ids with."""
        return self._id

    @property
    def title(self) -> str:
        """Return the human-readable provider title."""
        return self._title

    def __repr__(self) -> str:
        return f"Provider(id={self._id!r}, title={self._title!r})"

    @property
    def algorithms(self) -> tuple[Callable[..., Any], ...]:
        """Return the declared functions in declaration order."""
        return tuple(self._functions.values())

    def function_for(self, algorithm_id: str) -> Callable[..., Any]:
        """Return the function declared under ``algorithm_id``.

        Args:
            algorithm_id: The id as it was declared, without the provider prefix.

        Raises:
            QgisSdkDeclarationError: No algorithm of this provider has that id.
        """
        try:
            return self._functions[algorithm_id]
        except KeyError:
            raise QgisSdkDeclarationError(
                f"{self._id}: no algorithm {algorithm_id!r} is registered"
            ) from None

    def describe(self) -> ProviderDescription:
        """Return the provider's structure without calling an algorithm."""
        return ProviderDescription(
            id=self._id, title=self._title, algorithms=tuple(self._described.values())
        )


register_predicate_describer(
    lambda value: isinstance(value, Provider), Provider.describe
)
