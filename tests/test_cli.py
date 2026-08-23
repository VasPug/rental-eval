import json
from pathlib import Path

from typer.testing import CliRunner

from rental_eval.cli import app
from rental_eval.repository import EvaluationRepository

runner = CliRunner()


def test_generate_study_writes_portable_json(tmp_path: Path):
    csv_path = tmp_path / "rentals.csv"
    csv_path.write_text(
        "id;cityname;state;price;bedrooms\n"
        "1;Austin;TX;1500;2\n"
        "2;Austin;TX;1700;2\n",
        encoding="utf-8",
    )
    config_path = tmp_path / "config.json"
    config_path.write_text(
        json.dumps(
            {
                "slug": "pilot",
                "title": "Pilot",
                "prompt": "Choose one.",
                "city": "Austin",
                "candidate_count": 2,
                "comparisons_per_participant": 1,
                "hard_constraints": {"bedrooms": {"gte": 2}},
                "display_fields": [{"key": "price", "label": "Rent", "kind": "currency"}],
            }
        ),
        encoding="utf-8",
    )
    output_path = tmp_path / "study.json"

    result = runner.invoke(
        app,
        ["generate-study", str(csv_path), str(config_path), str(output_path)],
    )

    assert result.exit_code == 0, result.output
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["slug"] == "pilot"
    assert len(payload["listings"]) == 2


def test_load_study_replace_overwrites_existing_study(tmp_path: Path):
    database_url = f"sqlite:///{tmp_path / 'eval.db'}"
    study_path = tmp_path / "study.json"
    payload = {
        "slug": "pilot",
        "title": "Original",
        "prompt": "Choose one.",
        "city": "Dallas",
        "created_at": "2026-01-01T00:00:00Z",
        "config": {
            "slug": "pilot",
            "title": "Original",
            "prompt": "Choose one.",
            "city": "Dallas",
            "candidate_count": 2,
            "comparisons_per_participant": 1,
            "display_fields": [{"key": "price", "label": "Rent", "kind": "currency"}],
        },
        "listings": [
            {
                "id": listing_id,
                "city": "Dallas",
                "state": "TX",
                "fields": {"price": price},
                "provenance": {"price": "observed"},
            }
            for listing_id, price in [("a", 1000), ("b", 1200)]
        ],
    }
    study_path.write_text(json.dumps(payload), encoding="utf-8")
    assert runner.invoke(app, ["load-study", str(study_path), "--database-url", database_url]).exit_code == 0
    repository = EvaluationRepository(database_url)
    repository.start_participant("pilot", participant_id="person-1")
    payload["title"] = "Replacement"
    payload["config"]["title"] = "Replacement"
    study_path.write_text(json.dumps(payload), encoding="utf-8")

    result = runner.invoke(
        app,
        ["load-study", str(study_path), "--database-url", database_url, "--replace"],
    )

    assert result.exit_code == 0, result.output
    assert repository.get_study("pilot").title == "Replacement"
    assert repository.participant_ids("pilot") == []
