from pathlib import Path

from streamlit.testing.v1 import AppTest

from rental_eval.models import FieldDefinition, FieldKind, RentalListing, StudyConfig
from rental_eval.repository import EvaluationRepository
from rental_eval.studies import StudyBuilder


def test_participant_flow_has_click_only_choices(tmp_path: Path, monkeypatch):
    database_url = f"sqlite:///{tmp_path / 'app.db'}"
    repository = EvaluationRepository(database_url)
    repository.create_schema()
    listings = [
        RentalListing(
            id=identifier,
            city="Austin",
            state="TX",
            fields={"price": price},
            provenance={"price": "observed"},
        )
        for identifier, price in [("a", 1500), ("b", 1700)]
    ]
    config = StudyConfig(
        slug="pilot",
        title="Pilot",
        prompt="Choose the better home.",
        city="Austin",
        candidate_count=2,
        comparisons_per_participant=1,
        display_fields=[FieldDefinition(key="price", label="Rent", kind=FieldKind.currency)],
    )
    repository.save_study(StudyBuilder().build(config, listings))
    monkeypatch.setenv("DATABASE_URL", database_url)

    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"))
    app.run()
    assert not app.exception
    assert app.button[0].label == "Start comparing"

    app.button[0].click().run()
    assert not app.exception
    assert [button.label for button in app.button] == [
        "Choose option A",
        "Choose option B",
        "Can't decide",
    ]
