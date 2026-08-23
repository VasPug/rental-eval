from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator


class FieldKind(str, Enum):
    text = "text"
    number = "number"
    currency = "currency"
    boolean = "boolean"
    tags = "tags"
    url = "url"
    image = "image"
    gallery = "gallery"


class FieldDefinition(BaseModel):
    key: str
    label: str
    kind: FieldKind = FieldKind.text
    help_text: Optional[str] = None


class RentalListing(BaseModel):
    id: str
    city: str
    state: str
    fields: Dict[str, Any]
    provenance: Dict[str, Literal["observed", "derived"]]
    raw: Dict[str, Any] = Field(default_factory=dict)


class StudyConfig(BaseModel):
    slug: str
    title: str
    prompt: str
    city: str
    candidate_count: int = 20
    comparisons_per_participant: int = 40
    random_seed: int = 42
    hard_constraints: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    display_fields: List[FieldDefinition]

    @field_validator("candidate_count")
    @classmethod
    def candidate_count_must_support_comparisons(cls, value: int) -> int:
        if value < 2:
            raise ValueError("candidate_count must be at least 2")
        return value


class PairAssignment(BaseModel):
    sequence: int
    left_listing_id: str
    right_listing_id: str


class StudyPackage(BaseModel):
    schema_version: str = "1.0"
    slug: str
    title: str
    prompt: str
    city: str
    dataset_name: str = "UCI Apartment for Rent Classified"
    dataset_vintage: str = "2019"
    dataset_license: str = "CC BY 4.0"
    created_at: datetime
    config: StudyConfig
    listings: List[RentalListing]


class Choice(str, Enum):
    left = "left"
    right = "right"
    cannot_decide = "cannot_decide"

