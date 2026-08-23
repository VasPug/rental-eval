from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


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


class Workplace(BaseModel):
    label: str
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class StudyConfig(BaseModel):
    slug: str
    title: str
    prompt: str
    city: str
    candidate_count: int = 20
    comparisons_per_participant: int = 40
    random_seed: int = 42
    hard_constraints: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    workplace: Optional[Workplace] = None
    diversity_fields: List[str] = Field(default_factory=list)
    diversity_tags: Dict[str, List[str]] = Field(default_factory=dict)
    display_fields: List[FieldDefinition]

    @field_validator("candidate_count")
    @classmethod
    def candidate_count_must_support_comparisons(cls, value: int) -> int:
        if value < 2:
            raise ValueError("candidate_count must be at least 2")
        return value

    @model_validator(mode="after")
    def comparison_count_must_form_connected_unique_pairs(self) -> StudyConfig:
        minimum = self.candidate_count - 1
        maximum = self.candidate_count * (self.candidate_count - 1) // 2
        if not minimum <= self.comparisons_per_participant <= maximum:
            raise ValueError(
                "comparisons_per_participant must be between "
                f"{minimum} and {maximum} for {self.candidate_count} candidates"
            )
        return self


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

    @model_validator(mode="after")
    def package_must_match_config(self) -> StudyPackage:
        if self.schema_version != "1.0":
            raise ValueError(f"Unsupported study schema version: {self.schema_version}")
        if self.slug != self.config.slug:
            raise ValueError("Study slug must match config slug")
        if self.city.casefold() != self.config.city.casefold():
            raise ValueError("Study city must match config city")
        if len(self.listings) != self.config.candidate_count:
            raise ValueError("Study listing count must equal config candidate_count")
        listing_ids = [listing.id for listing in self.listings]
        if len(set(listing_ids)) != len(listing_ids):
            raise ValueError("Study listing IDs must be unique")
        if any(listing.city.casefold() != self.city.casefold() for listing in self.listings):
            raise ValueError("Every study listing must match the study city")
        return self


class Choice(str, Enum):
    left = "left"
    right = "right"
    cannot_decide = "cannot_decide"
