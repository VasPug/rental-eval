from rental_eval.models import FieldDefinition, FieldKind, RentalListing
from rental_eval.presentation import display_rows, format_value


def test_field_values_are_formatted_without_inventing_missing_data():
    assert format_value(1850, FieldKind.currency) == "$1,850"
    assert format_value(["Parking", "AC"], FieldKind.tags) == "Parking, AC"
    assert format_value(True, FieldKind.boolean) == "Yes"
    assert format_value(None, FieldKind.text) == "Not provided"


def test_display_rows_follow_study_field_order():
    listing = RentalListing(
        id="a",
        city="Austin",
        state="TX",
        fields={"price": 1850, "bedrooms": 2},
        provenance={"price": "observed", "bedrooms": "observed"},
    )
    definitions = [
        FieldDefinition(key="bedrooms", label="Bedrooms", kind=FieldKind.number),
        FieldDefinition(key="price", label="Monthly rent", kind=FieldKind.currency),
    ]

    assert display_rows(listing, definitions) == [
        ("Bedrooms", "2"),
        ("Monthly rent", "$1,850"),
    ]

