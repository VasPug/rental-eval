from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any, Iterable, List

from .models import RentalListing, StudyConfig, StudyPackage


def _meets(value: Any, rules: dict[str, Any]) -> bool:
    if value is None:
        return False
    return all(
        (
            (operator == "lte" and value <= expected)
            or (operator == "gte" and value >= expected)
            or (operator == "eq" and value == expected)
            or (operator == "in" and value in expected)
        )
        for operator, expected in rules.items()
    )


class StudyBuilder:
    def build(self, config: StudyConfig, listings: Iterable[RentalListing]) -> StudyPackage:
        feasible: List[RentalListing] = []
        for listing in sorted(listings, key=lambda item: item.id):
            if listing.city.casefold() != config.city.casefold():
                continue
            if all(_meets(listing.fields.get(key), rules) for key, rules in config.hard_constraints.items()):
                feasible.append(listing)

        if len(feasible) < config.candidate_count:
            raise ValueError(
                f"Only {len(feasible)} feasible listings remain; {config.candidate_count} required"
            )

        rng = random.Random(config.random_seed)
        selected = rng.sample(feasible, config.candidate_count)
        selected.sort(key=lambda item: item.id)
        return StudyPackage(
            slug=config.slug,
            title=config.title,
            prompt=config.prompt,
            city=config.city,
            created_at=datetime(2019, 1, 1, tzinfo=timezone.utc),
            config=config,
            listings=selected,
        )
