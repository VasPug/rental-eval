from __future__ import annotations

import random
from datetime import datetime, timezone
from math import dist
from typing import Any, Iterable, List

from .derivations import distance_miles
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
        for source_listing in sorted(listings, key=lambda item: item.id):
            listing = source_listing.model_copy(deep=True)
            if listing.city.casefold() != config.city.casefold():
                continue
            if config.workplace and all(
                key in listing.fields for key in ("latitude", "longitude")
            ):
                listing.fields["distance_to_work_miles"] = distance_miles(
                    float(listing.fields["latitude"]),
                    float(listing.fields["longitude"]),
                    config.workplace.latitude,
                    config.workplace.longitude,
                )
                listing.provenance["distance_to_work_miles"] = "derived"
            if all(_meets(listing.fields.get(key), rules) for key, rules in config.hard_constraints.items()):
                feasible.append(listing)

        if len(feasible) < config.candidate_count:
            raise ValueError(
                f"Only {len(feasible)} feasible listings remain; {config.candidate_count} required"
            )

        selected = self._select_candidates(config, feasible)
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

    @staticmethod
    def _select_candidates(
        config: StudyConfig, feasible: List[RentalListing]
    ) -> List[RentalListing]:
        rng = random.Random(config.random_seed)
        if not config.diversity_fields and not config.diversity_tags:
            return rng.sample(feasible, config.candidate_count)

        numeric_ranges = {}
        for key in config.diversity_fields:
            values = [float(row.fields[key]) for row in feasible if row.fields.get(key) is not None]
            if values:
                numeric_ranges[key] = (min(values), max(values))

        vectors = {}
        for row in feasible:
            vector = []
            for key in config.diversity_fields:
                minimum, maximum = numeric_ranges.get(key, (0.0, 0.0))
                value = row.fields.get(key)
                if value is None or maximum == minimum:
                    vector.append(0.5)
                else:
                    vector.append((float(value) - minimum) / (maximum - minimum))
            for field_key, desired_tags in config.diversity_tags.items():
                observed = {str(value).casefold() for value in row.fields.get(field_key, [])}
                vector.extend(float(tag.casefold() in observed) for tag in desired_tags)
            vectors[row.id] = vector

        tie_breakers = {row.id: rng.random() for row in feasible}
        centroid = [
            sum(vectors[row.id][index] for row in feasible) / len(feasible)
            for index in range(len(next(iter(vectors.values()))))
        ]
        first = max(feasible, key=lambda row: (dist(vectors[row.id], centroid), tie_breakers[row.id]))
        selected = [first]
        remaining = [row for row in feasible if row.id != first.id]
        while len(selected) < config.candidate_count:
            next_row = max(
                remaining,
                key=lambda row: (
                    min(dist(vectors[row.id], vectors[picked.id]) for picked in selected),
                    tie_breakers[row.id],
                ),
            )
            selected.append(next_row)
            remaining.remove(next_row)
        return selected
