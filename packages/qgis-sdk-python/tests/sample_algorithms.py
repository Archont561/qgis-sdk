"""A sample provider the runtime tests share.

The same shape ``examples/simple/simple/algorithms.py`` has - a distance
operation that needs an explicit working CRS and a geometric one that does not
- declared here so the runtime's own tests depend on no example code.
"""

from __future__ import annotations

from qgis_sdk.algorithms import algorithm
from qgis_sdk.core import AlgorithmContext
from qgis_sdk.declarations import Schema
from qgis_sdk.models import (
    BufferRequest,
    CentroidRequest,
    CrsInput,
    LayerInput,
    Metres,
    VectorLayerInfo,
)
from qgis_sdk.providers import Provider

__all__ = [
    "BufferInput",
    "BufferOutput",
    "CentroidInput",
    "CentroidOutput",
    "buffer_layer",
    "centroid_layer",
    "sample_provider",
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
    """Buffer ``input.layer_id`` by ``input.distance_metres`` inside its CRS."""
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
    """Replace each geometry of ``input.layer_id`` with its centroid, in a new layer."""
    return CentroidOutput(
        layer=ctx.algorithms.execute(CentroidRequest(layer_id=input.layer_id))
    )


sample_provider = Provider(
    id="sample", title="Sample tools", algorithms=[buffer_layer, centroid_layer]
)
