"""The Processing algorithms this plugin owns (decision-19, decision-87).

Two of them, deliberately: a distance operation that forces an explicit
projected working CRS and metres, and a geometric one that needs neither. That
pair is what keeps "explicit units" from being a blanket rule the SDK applies
to every possible operation - decision-19 requires a projected CRS *where the
operation has a distance*, not everywhere.

The functions are thin on purpose. Request validation lives in the SDK models,
the conversion to Processing parameters lives in the SDK's native adapter, and
this module only binds typed inputs to the produced layer through the injected
service. That is why the same functions run against the in-memory double in a
QGIS-free test, and why they live here rather than in the runtime: what a
plugin computes is the plugin's.

The two also show both spellings of a Processing call (decision-64): the
buffer keeps the hand-written ``BufferRequest`` with its CRS policy, the
centroid calls the generated wrapper that ``qgis-sdk generate algorithms``
emitted over the raw ``ctx.processing.run`` escape hatch (decision-87).
"""

from __future__ import annotations

from qgis_sdk.algorithms import algorithm
from qgis_sdk.core import AlgorithmContext
from qgis_sdk.declarations import Schema
from qgis_sdk.models import (
    BufferRequest,
    CrsInput,
    LayerInput,
    Metres,
    VectorLayerInfo,
)
from qgis_sdk.providers import Provider

from .generated.algorithms import NativeCentroidsInput, native_centroids

__all__ = [
    "BufferInput",
    "BufferOutput",
    "CentroidInput",
    "CentroidOutput",
    "buffer_layer",
    "centroid_layer",
    "provider",
]


class BufferInput(Schema):
    """What a buffer run takes: the layer, the distance and the working CRS."""

    layer_id: LayerInput
    distance_metres: Metres
    working_crs: CrsInput


class BufferOutput(Schema):
    """What a buffer run produces: the buffered layer."""

    layer: VectorLayerInfo


class CentroidInput(Schema):
    """What a centroid run takes: the layer to replace."""

    layer_id: LayerInput


class CentroidOutput(Schema):
    """What a centroid run produces: the centroid layer."""

    layer: VectorLayerInfo


@algorithm(
    id="buffer", title="Buffer a layer in an explicit working CRS", group="Geometry"
)
def buffer_layer(ctx: AlgorithmContext, input: BufferInput) -> BufferOutput:
    """Buffer ``input.layer_id`` by ``input.distance_metres`` inside its CRS.

    The request refuses an empty CRS or a non-positive distance before anything
    runs; the native service refuses a geographic or non-metre CRS.
    """
    return BufferOutput(
        layer=ctx.algorithms.execute(
            BufferRequest(
                layer_id=input.layer_id,
                distance_metres=input.distance_metres,
                working_crs=input.working_crs,
            )
        )
    )


@algorithm(id="centroid", title="Replace geometries with centroids", group="Geometry")
def centroid_layer(ctx: AlgorithmContext, input: CentroidInput) -> CentroidOutput:
    """Replace each geometry of ``input.layer_id`` with its centroid, in a new layer.

    ``native_centroids`` is the generated wrapper over ``ctx.processing.run``;
    the omitted ``output`` is allocated by the run and comes back as an owned
    layer.
    """
    return CentroidOutput(
        layer=native_centroids(ctx, NativeCentroidsInput(input=input.layer_id)).output
    )


#: One provider owns the plugin's operations, the way one app owns its routes;
#: the toolbox shows them as ``simple:buffer`` and ``simple:centroid``.
provider = Provider(
    id="simple", title="Simple", algorithms=[buffer_layer, centroid_layer]
)
