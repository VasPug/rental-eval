from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import typer

from .download import download_uci
from .models import StudyConfig, StudyPackage
from .repository import EvaluationRepository
from .sources import SourceFactory
from .studies import StudyBuilder

app = typer.Typer(no_args_is_help=True, help="Build and operate rental preference studies.")


@app.command("download-uci")
def download_uci_command(
    output_csv: Path = typer.Argument(Path("data/uci-rentals-100k.csv")),
    size: str = typer.Option("100K", help="Choose the 10K or 100K UCI export."),
) -> None:
    """Download and extract the official UCI rental dataset."""
    download_uci(output_csv, size=size)
    typer.echo(f"Downloaded the UCI {size.upper()} dataset to {output_csv}")


@app.command("inspect-cities")
def inspect_cities(
    source_csv: Path = typer.Argument(..., exists=True, readable=True),
    limit: int = typer.Option(25, min=1),
) -> None:
    """Show cities with enough UCI records to support a study."""
    listings = SourceFactory.create("uci").load(source_csv)
    counts = Counter(listing.city for listing in listings)
    for city, count in counts.most_common(limit):
        typer.echo(f"{city}\t{count}")


@app.command("generate-study")
def generate_study(
    source_csv: Path = typer.Argument(..., exists=True, readable=True),
    config_json: Path = typer.Argument(..., exists=True, readable=True),
    output_json: Path = typer.Argument(...),
) -> None:
    """Filter UCI rows and write an immutable, portable study package."""
    config = StudyConfig.model_validate_json(config_json.read_text(encoding="utf-8"))
    listings = SourceFactory.create("uci").load(source_csv)
    package = StudyBuilder().build(config, listings)
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(package.model_dump_json(indent=2), encoding="utf-8")
    typer.echo(f"Wrote {len(package.listings)} listings to {output_json}")


@app.command("init-db")
def init_db(database_url: str = typer.Option(..., envvar="DATABASE_URL")) -> None:
    """Create the Neon/PostgreSQL tables."""
    EvaluationRepository(database_url).create_schema()
    typer.echo("Database schema is ready")


@app.command("load-study")
def load_study(
    study_json: Path = typer.Argument(..., exists=True, readable=True),
    database_url: str = typer.Option(..., envvar="DATABASE_URL"),
    replace: bool = typer.Option(
        False,
        "--replace",
        help="Replace this slug and permanently remove its participants and responses.",
    ),
) -> None:
    """Load a generated study package into the evaluation database."""
    repository = EvaluationRepository(database_url)
    repository.create_schema()
    package = StudyPackage.model_validate_json(study_json.read_text(encoding="utf-8"))
    if replace:
        repository.replace_study(package)
        typer.echo(f"Replaced study {package.slug!r}")
    else:
        repository.save_study(package)
        typer.echo(f"Loaded study {package.slug!r}")


@app.command("export-results")
def export_results(
    study_slug: str,
    output_json: Path,
    database_url: str = typer.Option(..., envvar="DATABASE_URL"),
) -> None:
    """Export normalized judgments for reproducible analysis."""
    repository = EvaluationRepository(database_url)
    rows = [
        {
            **assignment.model_dump(mode="json"),
        }
        for assignment in repository.get_raw_assignments(study_slug)
    ]
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    typer.echo(f"Exported {len(rows)} raw assignments")


if __name__ == "__main__":
    app()
