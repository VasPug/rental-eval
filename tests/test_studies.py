from rental_eval.models import FieldDefinition, FieldKind, RentalListing, StudyConfig
from rental_eval.studies import StudyBuilder


def listing(identifier: str, city: str, price: int, bedrooms: int) -> RentalListing:
    return RentalListing(
        id=identifier,
        city=city,
        state="CA",
        fields={"price": price, "bedrooms": bedrooms},
        provenance={"price": "observed", "bedrooms": "observed"},
        raw={"source_id": identifier},
    )


def test_builder_filters_before_sampling_and_is_reproducible():
    candidates = [
        listing("a", "Austin", 1600, 2),
        listing("b", "Austin", 1900, 2),
        listing("c", "Austin", 2300, 2),
        listing("d", "Dallas", 1500, 2),
    ]
    config = StudyConfig(
        slug="pilot",
        title="Austin pilot",
        prompt="Choose the better home for a couple working remotely.",
        city="Austin",
        candidate_count=2,
        comparisons_per_participant=1,
        random_seed=7,
        hard_constraints={"price": {"lte": 2000}, "bedrooms": {"gte": 2}},
        display_fields=[FieldDefinition(key="price", label="Monthly rent", kind=FieldKind.currency)],
    )

    first = StudyBuilder().build(config, candidates)
    second = StudyBuilder().build(config, list(reversed(candidates)))

    assert [item.id for item in first.listings] == ["a", "b"]
    assert first.model_dump(mode="json") == second.model_dump(mode="json")
    assert first.dataset_vintage == "2019"


def test_builder_rejects_too_few_feasible_listings():
    config = StudyConfig(
        slug="pilot",
        title="Pilot",
        prompt="Choose one.",
        city="Austin",
        candidate_count=2,
        comparisons_per_participant=1,
        hard_constraints={"price": {"lte": 1000}},
        display_fields=[],
    )

    try:
        StudyBuilder().build(config, [listing("a", "Austin", 1600, 2)])
    except ValueError as exc:
        assert "feasible" in str(exc).lower()
    else:
        raise AssertionError("Expected an explicit feasibility error")


def test_config_rejects_disconnected_or_impossible_comparison_counts():
    common = {
        "slug": "pilot",
        "title": "Pilot",
        "prompt": "Choose one.",
        "city": "Austin",
        "candidate_count": 4,
        "display_fields": [],
    }
    for comparison_count in (0, 2, 7):
        try:
            StudyConfig(**common, comparisons_per_participant=comparison_count)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected {comparison_count} comparisons to be rejected")


def test_package_rejects_duplicate_or_wrong_count_listings():
    config = StudyConfig(
        slug="pilot",
        title="Pilot",
        prompt="Choose one.",
        city="Austin",
        candidate_count=2,
        comparisons_per_participant=1,
        display_fields=[],
    )
    one = listing("a", "Austin", 1600, 2)
    try:
        from datetime import datetime, timezone

        from rental_eval.models import StudyPackage

        StudyPackage(
            slug="pilot",
            title="Pilot",
            prompt="Choose one.",
            city="Austin",
            created_at=datetime.now(timezone.utc),
            config=config,
            listings=[one, one],
        )
    except ValueError as exc:
        assert "unique" in str(exc).lower()
    else:
        raise AssertionError("Expected duplicate listings to be rejected")
