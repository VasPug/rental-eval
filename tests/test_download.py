from pathlib import Path
from zipfile import ZipFile

import py7zr

from rental_eval.download import extract_uci_archive


def test_extract_uci_archive_selects_requested_dataset_size(tmp_path: Path):
    ten_csv = tmp_path / "ten.csv"
    ten_csv.write_text("id;cityname\n1;Austin\n", encoding="utf-8")
    hundred_csv = tmp_path / "hundred.csv"
    hundred_csv.write_text("id;cityname\n2;Dallas\n", encoding="utf-8")
    ten_archive = tmp_path / "apartments_for_rent_classified_10K.7z"
    hundred_archive = tmp_path / "apartments_for_rent_classified_100K.7z"
    with py7zr.SevenZipFile(ten_archive, "w") as archive:
        archive.write(ten_csv, "apartments_for_rent_classified_10K.csv")
    with py7zr.SevenZipFile(hundred_archive, "w") as archive:
        archive.write(hundred_csv, "apartments_for_rent_classified_100K.csv")
    outer = tmp_path / "uci.zip"
    with ZipFile(outer, "w") as archive:
        archive.write(ten_archive, ten_archive.name)
        archive.write(hundred_archive, hundred_archive.name)

    output = tmp_path / "output.csv"
    extract_uci_archive(outer, output, size="100K")

    assert output.read_text(encoding="utf-8") == "id;cityname\n2;Dallas\n"
