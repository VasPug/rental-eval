import json
from pathlib import Path

from typer.testing import CliRunner

from rental_eval.cli import app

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

