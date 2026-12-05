"""One plain function per algorithm, declared with ``@algorithm`` and run with a context.

decision-87 made an algorithm a plain function under a standalone decorator -
the same shape a ``@job`` body already has: the first parameter is the
:class:`~qgis_sdk.core.AlgorithmContext` the runtime injects, the second
parameter is a single input :class:`~qgis_sdk.declarations.Schema` subclass,
and the return type is a required output Schema subclass::

    class BufferInput(Schema):
        layer_id: LayerInput
        distance_metres: Metres
        working_crs: CrsInput

    @algorithm(title="Buffer a layer in an explicit working CRS", group="Geometry")
    def buffer_layer(ctx: AlgorithmContext, input: BufferInput) -> BufferOutput:
        return BufferOutput(
            layer=ctx.algorithms.execute(BufferRequest(**vars(input)))
        )

    tools = Provider(
        id="field_tools", title="Field tools", algorithms=[buffer_layer]
    )

The provider is assembled explicitly from the decorated functions, the way the
application assembles its actions: ``Provider(id=..., title=..., algorithms=
[...])`` validates every function at construction and refuses the whole
provider when one of them is wrong, so nothing registers half-built.

Each input field maps to one *parameter kind* - what a host renders for it -
and the field's name and type carry the QGIS conversion and validation the
per-parameter marker aliases used to: the kinds are deliberately few: a marked
layer, a marked CRS, a marked distance in metres, or a plain primitive.
Anything else is refused at decoration, naming the field and the supported
kinds, so no adapter has to invent a widget at run time. On the way out the
first field of the output Schema is what the host publishes, so the result
kind is read from the same field table.

This module is the authoring surface behind that: :func:`describe_algorithm`
inspects a declared function without calling it, and :func:`invoke` runs one
from the context an action, a job or another algorithm already holds. The work
itself goes through the injected ``Algorithms`` service, so the same function
runs against QGIS and against a fake, and nothing here imports QGIS.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from qgis_sdk.core import AlgorithmContext
from qgis_sdk.declarations import (
    Metadata,
    QgisSdkDeclarationError,
    Schema,
    check_field_parents,
    derive_id,
    derive_title,
    mark_function,
    metadata,
    resolve_hints,
    resolve_kind,
    resolved_schema_fields,
    schema_for,
    type_name,
    validate_given,
)
from qgis_sdk.models import (
    output_kind_for,
)

ALGORITHM_ATTRIBUTE = "__qgis_sdk_algorithm__"
"""The marker ``@algorithm`` sets on the function it declares."""
LAYER_PARAMETER = "layer"
"""Kind of an input the host fills with a vector layer."""
CRS_PARAMETER = "crs"
"""Kind of an input the host fills with a coordinate reference system."""
METRES_PARAMETER = "metres"
"""Kind of an input that is a distance in metres."""


@dataclass(frozen=True)
class AlgorithmDeclaration(Metadata):
    """What ``@algorithm`` records: id, title, group and (once assembled) the provider.

    Attributes:
        id: The algorithm's own id, unique within its provider.
        title: The label a toolbox shows for it.
        provider_id: The provider that assembled it, or ``None`` while the
            function only carries its ``@algorithm`` marker.
        group: The toolbox group, or ``None`` for the provider's root.
    """

    provider_id: str | None = None
    group: str | None = None

    @property
    def qualified_id(self) -> str:
        """The ``provider:algorithm`` id a host registers, bare until assembled."""
        if self.provider_id is None:
            return self.id
        return f"{self.provider_id}:{self.id}"


def parameter_kind(path: str, annotation: Any) -> str:
    """Map one input annotation onto a host parameter kind name, or refuse it.

    The rule is :func:`qgis_sdk.declarations.resolve_kind`; this returns the
    name a Processing adapter and a form switch on.

    Args:
        path: Where the input sits, so the refusal can name it.
        annotation: The marked type the input was declared with.
    """
    kind, _marker = resolve_kind(path, annotation)
    return kind.name


def algorithm(
    function: Callable[..., Any] | None = None,
    /,
    *,
    id: str | None = None,
    title: str | None = None,
    group: str | None = None,
) -> Any:
    """Declare a plain function as an algorithm without wrapping it.

    The function takes :class:`~qgis_sdk.core.AlgorithmContext` first, then
    one Schema input, and declares its Schema result (decision-87). A bare
    ``@algorithm`` derives the id and title from the plain snake_case
    function name, so a toolbox shows ``field_tools:buffer``; nothing is
    wrapped - the function gains ``describe()``, and a ``Provider``
    assembles it with its siblings.

    Raises:
        QgisSdkDeclarationError: The function is not the plain
            ``(ctx, input) -> output`` shape, an input field no host can
            render, or an output that is not a Schema of publishable fields.
    """
    validate_given(id, title)
    if group is not None and (not isinstance(group, str) or not group.strip()):
        raise QgisSdkDeclarationError(
            f"{id if id is not None else 'algorithm'}: group must be a nonempty string"
        )
    if function is None:
        return lambda target: _decorate_algorithm(target, id, title, group)
    return _decorate_algorithm(function, id, title, group)


def _decorate_algorithm(
    target: Any, id: str | None, title: str | None, group: str | None
) -> Callable[..., Any]:
    """Stamp ``@algorithm``'s marker on a plain function (decision-87)."""
    if inspect.isclass(target):
        raise QgisSdkDeclarationError(
            "@algorithm declares a function, not a class: write "
            "`@algorithm def name(ctx: AlgorithmContext, input: SomeSchema) "
            "-> SomeOutput` (the class form was removed; see the 0.6.0 "
            "migration notes)"
        )
    if not inspect.isfunction(target):
        raise QgisSdkDeclarationError("@algorithm requires a function")
    derived_id, derived_title = _derived_identity(target, id, title)
    validated = metadata(derived_id, derived_title)
    # Described before it is marked: a refused function keeps no marker,
    # so it cannot describe as an algorithm while registered nowhere.
    _algorithm_shape(target, f"algorithm {validated.id}")
    declared = AlgorithmDeclaration(
        id=validated.id, title=validated.title, provider_id=None, group=group
    )
    mark_function(target, ALGORITHM_ATTRIBUTE, declared, "@algorithm")
    return target


def _derived_identity(
    target: Any, id: str | None, title: str | None
) -> tuple[str, str]:
    """The id and title ``@algorithm`` records, from the name when absent."""
    name = getattr(target, "__name__", None)
    if id is None:
        if not isinstance(name, str):
            raise QgisSdkDeclarationError(
                "cannot derive an id without a name; pass id= explicitly"
            )
        id = derive_id(name)
    if title is None:
        if not isinstance(name, str):
            raise QgisSdkDeclarationError(
                f"{id}: cannot derive a title without a name; pass title= explicitly"
            )
        title = derive_title(name)
    return id, title


def _is_plain_function(function: Any) -> bool:
    """Whether ``function`` is the plain synchronous callable an algorithm is.

    A coroutine or a generator is refused because the provider calls the
    function and reads its answer; there is nothing to await and nothing to
    iterate there.
    """
    if not inspect.isfunction(function) or inspect.iscoroutinefunction(function):
        return False
    return not (
        inspect.isgeneratorfunction(function) or inspect.isasyncgenfunction(function)
    )


def _algorithm_shape(
    function: Callable[..., Any], path: str
) -> tuple[type, type, str | None, str]:
    """Validate ``(ctx, input: Schema) -> Schema``; return its live types.

    Returns:
        The input Schema class, the output Schema class, the output field a
        host publishes (``None`` when the result type itself names the kind),
        and that kind's name.
    """
    if not _is_plain_function(function):
        raise QgisSdkDeclarationError(
            f"{path}: an algorithm is a plain synchronous function, not a "
            "coroutine or a generator"
        )
    hints, input_annotation = _algorithm_inputs(function, path)
    _algorithm_fields(input_annotation, path)
    result_type, result_field, result_kind = _algorithm_result(hints, path)
    return input_annotation, result_type, result_field, result_kind


def _algorithm_inputs(
    function: Callable[..., Any], path: str
) -> tuple[dict[str, Any], Any]:
    """The signature half: the injected context and the one Schema input."""
    parameters = list(inspect.signature(function).parameters.values())
    hints = resolve_hints(function, path)
    context_first = (
        bool(parameters)
        and parameters[0].kind
        in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.POSITIONAL_ONLY)
        and hints.get(parameters[0].name) is AlgorithmContext
    )
    if not context_first:
        raise QgisSdkDeclarationError(
            f"{path}: first parameter must be the AlgorithmContext the runtime "
            "injects (annotate it `ctx: AlgorithmContext`)"
        )
    inputs = parameters[1:]
    if len(inputs) != 1 or inputs[0].kind in (
        inspect.Parameter.VAR_POSITIONAL,
        inspect.Parameter.VAR_KEYWORD,
        inspect.Parameter.POSITIONAL_ONLY,
    ):
        raise QgisSdkDeclarationError(
            f"{path}: variadic and positional-only inputs are unsupported; an "
            "algorithm takes one Schema input after the context (annotate it "
            f"`input: SomeSchema`), not {len(inputs)} parameters"
        )
    return hints, _input_schema(hints.get(inputs[0].name), path, inputs[0].name)


def _input_schema(annotation: Any, path: str, name: str) -> type:
    """The one input Schema class, or the refusal naming what it must be."""
    if annotation is None:
        raise QgisSdkDeclarationError(f"{path}.{name}: every input must be annotated")
    if not (inspect.isclass(annotation) and issubclass(annotation, Schema)):
        raise QgisSdkDeclarationError(
            f"{path}: the input must be a Schema subclass (decision-87), "
            f"not {type_name(annotation)}"
        )
    return annotation


def _algorithm_fields(input_type: type, path: str) -> None:
    """Every input field maps to a host kind; field inputs name a layer."""
    fields = resolved_schema_fields(input_type, f"{path}.inputs")
    properties = {
        name: schema_for(annotation, f"{path}.inputs.{name}", result=False)
        for name, annotation in fields.items()
    }
    for name, annotation in fields.items():
        parameter_kind(f"{path}.{name}", annotation)
    # A field input's ``of=`` must name a layer input of the same contract,
    # checked here so the refusal lands at decoration, not at first describe.
    check_field_parents(properties, f"{path}.inputs")


def _algorithm_result(hints: dict[str, Any], path: str) -> tuple[type, str | None, str]:
    """Resolve and validate the one declared output the algorithm returns.

    The return type is a required output Schema subclass, so a missing result
    type is refused. The host publishes one output: the Schema's first field
    whose type names an output kind - unless the Schema itself is a declared
    output (the migrated contract models are), in which case the result is
    published directly.
    """
    result_type = _result_type(hints, path)
    direct = output_kind_for(result_type)
    if direct is not None:
        return result_type, None, direct.name
    primary, kind_name = _result_field(result_type, path)
    return result_type, primary, kind_name


def _result_type(hints: dict[str, Any], path: str) -> type:
    """The declared return: a required output Schema subclass."""
    result_type = hints.get("return", inspect.Signature.empty)
    if result_type is inspect.Signature.empty:
        raise QgisSdkDeclarationError(f"{path}: an algorithm must declare its result")
    if not (inspect.isclass(result_type) and issubclass(result_type, Schema)):
        raise QgisSdkDeclarationError(
            f"{path}: an algorithm returns an output Schema subclass "
            f"(decision-87), not {type_name(result_type)}; wrap the value, "
            "for example `class Output(Schema): layer: VectorLayerInfo`"
        )
    return result_type


def _result_field(result_type: type, path: str) -> tuple[str, str]:
    """The output field the host publishes, or a refusal naming every kind."""
    fields = resolved_schema_fields(result_type, f"{path}.result")
    if not fields:
        raise QgisSdkDeclarationError(
            f"{path}: an output Schema of declared fields is required, "
            f"{type_name(result_type)} declares none"
        )
    for name, annotation in fields.items():
        kind = output_kind_for(annotation)
        if kind is None:
            raise QgisSdkDeclarationError(
                f"{path}.result.{name}: every output field must be one "
                f"declared output - the VectorLayerInfo or RasterLayerInfo it "
                f"produced, a FileRef, FolderOutput or HtmlOutput ref, a "
                f"number, a string, a boolean or MultipleLayers - not "
                f"{type_name(annotation)}"
            )
    primary = next(iter(fields))
    return primary, output_kind_for(fields[primary]).name
