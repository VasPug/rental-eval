from __future__ import annotations

import shutil
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZipFile

import py7zr

UCI_ARCHIVE_URL = (
    "https://archive.ics.uci.edu/static/public/555/"
    "apartment%2Bfor%2Brent%2Bclassified.zip"
)


def extract_uci_archive(outer_archive: Path, output_csv: Path, size: str = "100K") -> None:
    normalized_size = size.upper()
    if normalized_size not in {"10K", "100K"}:
        raise ValueError("size must be 10K or 100K")
    with tempfile.TemporaryDirectory(prefix="rental-eval-uci-") as temporary_directory:
        temporary = Path(temporary_directory)
        with ZipFile(outer_archive) as outer:
            outer.extractall(temporary)
        nested_candidates = sorted(temporary.rglob(f"*{normalized_size}.7z"))
        if not nested_candidates:
            raise ValueError(f"UCI archive did not contain the {normalized_size} dataset")
        extracted = temporary / "extracted"
        extracted.mkdir()
        with py7zr.SevenZipFile(nested_candidates[0], "r") as nested:
            nested.extractall(extracted)
        csv_candidates = sorted(extracted.rglob("*.csv"))
        if not csv_candidates:
            raise ValueError("UCI dataset did not contain a CSV file")
        output_csv.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(csv_candidates[0], output_csv)


def download_uci(output_csv: Path, size: str = "100K") -> None:
    with tempfile.TemporaryDirectory(prefix="rental-eval-download-") as temporary_directory:
        archive_path = Path(temporary_directory) / "uci.zip"
        with urllib.request.urlopen(UCI_ARCHIVE_URL) as response, archive_path.open("wb") as target:
            shutil.copyfileobj(response, target)
        extract_uci_archive(archive_path, output_csv, size=size)

