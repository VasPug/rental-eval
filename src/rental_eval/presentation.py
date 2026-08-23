from __future__ import annotations

from typing import Any, List, Sequence, Tuple

from .models import FieldDefinition, FieldKind, RentalListing


def format_value(value: Any, kind: FieldKind) -> str:
    if value is None or value == "" or value == []:
        return "Not provided"
    if kind == FieldKind.currency:
        return f"${float(value):,.0f}"
    if kind == FieldKind.boolean:
        return "Yes" if bool(value) else "No"
    if kind in (FieldKind.tags, FieldKind.gallery):
        return ", ".join(str(item) for item in value)
    if kind == FieldKind.number and isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def display_rows(
    listing: RentalListing, definitions: Sequence[FieldDefinition]
) -> List[Tuple[str, str]]:
    return [
        (definition.label, format_value(listing.fields.get(definition.key), definition.kind))
        for definition in definitions
    ]

