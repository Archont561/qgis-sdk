"""Re-export the Schema contract base from the models layer (decision-87)."""

from qgis_sdk.models.schema import (
    Schema,
    resolved_schema_fields,
    schema_fields,
)

__all__ = ["Schema", "resolved_schema_fields", "schema_fields"]
