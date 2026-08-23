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
    assert app.text_input[0].label == "Your name"
    assert app.button[0].label == "Continue"

    app.text_input[0].input("Ada Lovelace")
    app.button[0].click().run()
    assert not app.exception
    assert [button.label for button in app.button][-3:] == [
        "Choose option A",
        "Choose option B",
        "Can't decide",
    ]

    app.button[1].click().run()
    assert not app.exception
    assert "complete" in app.success[0].value.lower()
    participant_id = repository.participant_ids("pilot")[0]
    raw = repository.get_raw_assignments("pilot")
    assert len(raw) == 1
    assert raw[0].participant_id == participant_id
    assert raw[0].participant_name == "Ada Lovelace"

    resumed = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"))
    resumed.query_params["study"] = "pilot"
    resumed.run()
    resumed.text_input[0].input("ada lovelace")
    resumed.button[0].click().run()
    assert not resumed.exception
    assert "complete" in resumed.success[0].value.lower()


def test_app_refuses_to_collect_without_durable_database_configuration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"))
    app.run()

    assert not app.exception
    assert "DATABASE_URL" in app.error[0].value
