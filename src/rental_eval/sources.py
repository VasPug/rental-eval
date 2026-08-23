from __future__ import annotations

import csv
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

from .models import RentalListing


class RentalSource(ABC):
    @abstractmethod
    def load(self, path: Path) -> List[RentalListing]:
        raise NotImplementedError


def _first(row: Dict[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip() and str(value).lower() != "nan":
            return str(value).strip()
    return None


def _number(value: Optional[str], integer: bool = False) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(str(value).replace(",", "").replace("$", ""))
        return int(number) if integer else number
    except ValueError:
        return None


def _tags(value: Optional[str]) -> List[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


class UciRentalSource(RentalSource):
    """Adapter for the UCI Apartment for Rent Classified CSV exports."""

    def load(self, path: Path) -> List[RentalListing]:
        frame = pd.read_csv(
            path,
            sep=";",
            engine="python",
            dtype=str,
            encoding="cp1252",
            quoting=csv.QUOTE_NONE,
        )
        frame.columns = [str(column).strip().lower() for column in frame.columns]
        listings: List[RentalListing] = []
        for index, series in frame.iterrows():
            raw = {str(key): value for key, value in series.to_dict().items() if pd.notna(value)}
            identifier = _first(raw, "id", "listing_id") or str(index)
            city = _first(raw, "cityname", "city") or "Unknown"
            state = _first(raw, "state") or "Unknown"
            fields: Dict[str, Any] = {
                "title": _first(raw, "title"),
                "description": _first(raw, "body", "description"),
                "price": _number(_first(raw, "price"), integer=True),
                "bedrooms": _number(_first(raw, "bedrooms", "beds"), integer=True),
                "bathrooms": _number(_first(raw, "bathrooms", "baths")),
                "square_feet": _number(_first(raw, "square_feet", "sqft"), integer=True),
                "amenities": _tags(_first(raw, "amenities")),
                "pets_allowed": _tags(_first(raw, "pets_allowed", "pets")),
                "has_photo": _first(raw, "has_photo"),
                "address": _first(raw, "address"),
                "latitude": _number(_first(raw, "latitude", "lat")),
                "longitude": _number(_first(raw, "longitude", "lon", "lng")),
            }
            fields = {key: value for key, value in fields.items() if value not in (None, [], "")}
            return_provenance = {key: "observed" for key in fields}
            listings.append(
                RentalListing(
                    id=identifier,
                    city=city,
                    state=state,
                    fields=fields,
                    provenance=return_provenance,
                    raw=raw,
                )
            )
        return listings


class SourceFactory:
    @staticmethod
    def create(name: str) -> RentalSource:
        if name.casefold() == "uci":
            return UciRentalSource()
        raise ValueError(f"Unknown rental source: {name}")
