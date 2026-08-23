from pathlib import Path

from rental_eval.sources import SourceFactory


def test_uci_adapter_normalizes_semicolon_export(tmp_path: Path):
    source_file = tmp_path / "rentals.csv"
    source_file.write_text(
        "id;cityname;state;price;bedrooms;bathrooms;square_feet;amenities;"
        "pets_allowed;has_photo;title;body\n"
        "42;Austin;TX;1850;2;1.5;900;Parking,AC;Cats,Dogs;Thumbnail;Sunny;Near transit\n",
        encoding="utf-8",
    )

    rows = SourceFactory.create("uci").load(source_file)

    assert len(rows) == 1
    assert rows[0].id == "42"
    assert rows[0].fields["price"] == 1850
    assert rows[0].fields["bedrooms"] == 2
    assert rows[0].fields["amenities"] == ["Parking", "AC"]
    assert rows[0].provenance["price"] == "observed"
    assert rows[0].raw["body"] == "Near transit"


def test_source_factory_rejects_unknown_adapter():
    try:
        SourceFactory.create("imaginary")
    except ValueError as exc:
        assert "imaginary" in str(exc)
    else:
        raise AssertionError("Expected an unknown-source error")


def test_uci_adapter_reads_windows_1252_text_used_by_official_export(tmp_path: Path):
    source_file = tmp_path / "rentals.csv"
    source_file.write_bytes(
        b"id;cityname;state;price;bedrooms;body\r\n"
        b"42;Austin;TX;1850;2;Owner\x92s apartment\r\n"
    )

    rows = SourceFactory.create("uci").load(source_file)

    assert rows[0].fields["description"] == "Owner’s apartment"


def test_uci_adapter_treats_unescaped_quotes_as_description_text(tmp_path: Path):
    source_file = tmp_path / "rentals.csv"
    source_file.write_text(
        "id;cityname;state;price;bedrooms;body\n"
        '1;Austin;TX;1850;2;"Apartment" available now\n'
        "2;Austin;TX;1900;2;Near transit\n",
        encoding="cp1252",
    )

    rows = SourceFactory.create("uci").load(source_file)

    assert len(rows) == 2
    assert rows[0].fields["description"] == '"Apartment" available now'
