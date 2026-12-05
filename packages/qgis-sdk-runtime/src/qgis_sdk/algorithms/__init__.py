"""Module algorithms."""

from __future__ import annotations

from ._declaration import (
    ALGORITHM_ATTRIBUTE,
    CRS_PARAMETER,
    LAYER_PARAMETER,
    METRES_PARAMETER,
    AlgorithmDeclaration,
    algorithm,
    parameter_kind,
)
from ._description import (
    AlgorithmDescription,
    describe_algorithm,
    describe_declared_algorithm,
)
from ._invocation import (
    invoke,
)
from ._refusals import input_refusal

__all__ = [
    "ALGORITHM_ATTRIBUTE",
    "CRS_PARAMETER",
    "LAYER_PARAMETER",
    "METRES_PARAMETER",
    "AlgorithmDeclaration",
    "AlgorithmDescription",
    "algorithm",
    "describe_algorithm",
    "describe_declared_algorithm",
    "input_refusal",
    "invoke",
    "parameter_kind",
]

__stability__ = "stable"
