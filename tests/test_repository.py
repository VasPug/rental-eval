from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from rental_eval.models import Choice, FieldDefinition, FieldKind, RentalListing, StudyConfig
from rental_eval.repository import EvaluationRepository
from rental_eval.studies import StudyBuilder


def study_package():
    listings = [
        RentalListing(
            id=identifier,
            city="Austin",
            state="TX",
            fields={"price": price},
            provenance={"price": "observed"},
        )
        for identifier, price in [("a", 1500), ("b", 1700), ("c", 1900)]
    ]
    config = StudyConfig(
        slug="pilot",
        title="Pilot",
        prompt="Choose the better home.",
        city="Austin",
        candidate_count=3,
        comparisons_per_participant=3,
        random_seed=5,
        display_fields=[FieldDefinition(key="price", label="Rent", kind=FieldKind.currency)],
    )
    return StudyBuilder().build(config, listings)


def test_repository_round_trips_study_and_resumes_participant(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())

    participant = repository.start_participant("pilot", participant_id="person-1")
    resumed = repository.start_participant("pilot", participant_id="person-1")

    assert repository.get_study("pilot").prompt == "Choose the better home."
    assert participant.id == resumed.id == "person-1"
    assert len(participant.assignments) == 3
    assert participant.assignments == resumed.assignments


def test_named_participant_resumes_case_insensitively_and_exports_name(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())

    participant = repository.start_named_participant("pilot", "  Ada   Lovelace ")
    assignment = participant.assignments[0]
    repository.submit_choice(participant.id, assignment.sequence, Choice.left)
    resumed = repository.start_named_participant("pilot", "ada lovelace")

    assert resumed.id == participant.id
    assert resumed.name == "Ada Lovelace"
    assert repository.get_progress(resumed.id).completed == 1
    assert repository.get_raw_assignments("pilot")[0].participant_name == "Ada Lovelace"


def test_submission_is_idempotent_and_progress_is_durable(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())
    participant = repository.start_participant("pilot", participant_id="person-1")
    first = participant.assignments[0]

    repository.submit_choice("person-1", first.sequence, Choice.left)
    repository.submit_choice("person-1", first.sequence, Choice.left)
    progress = repository.get_progress("person-1")

    assert progress.completed == 1
    assert progress.total == 3
    assert repository.next_assignment("person-1").sequence == 1
    judgments = repository.get_judgments("pilot")
    assert judgments[0].winner_id == first.left_listing_id
    assert judgments[0].loser_id == first.right_listing_id


def test_conflicting_duplicate_submission_is_rejected(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())
    assignment = repository.start_participant("pilot", participant_id="person-1").assignments[0]
    repository.submit_choice("person-1", assignment.sequence, Choice.left)

    try:
        repository.submit_choice("person-1", assignment.sequence, Choice.right)
    except ValueError as exc:
        assert "already" in str(exc).lower()
    else:
        raise AssertionError("Expected conflicting duplicate to be rejected")


def test_cannot_decide_becomes_abstention(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())
    assignment = repository.start_participant("pilot", participant_id="person-1").assignments[0]

    repository.submit_choice("person-1", assignment.sequence, Choice.cannot_decide)
    judgment = repository.get_judgments("pilot")[0]

    assert judgment.winner_id is None
    assert judgment.loser_id is None


def test_concurrent_session_starts_are_idempotent(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(
            executor.map(
                lambda _: repository.start_participant("pilot", participant_id="person-1"),
                range(8),
            )
        )

    assert {result.id for result in results} == {"person-1"}
    assert all(len(result.assignments) == 3 for result in results)


def test_concurrent_identical_submissions_are_idempotent(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())
    assignment = repository.start_participant("pilot", participant_id="person-1").assignments[0]

    with ThreadPoolExecutor(max_workers=8) as executor:
        list(
            executor.map(
                lambda _: repository.submit_choice("person-1", assignment.sequence, Choice.left),
                range(8),
            )
        )

    assert repository.get_progress("person-1").completed == 1


def test_raw_assignments_preserve_orientation_choice_sequence_and_time(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    repository.save_study(study_package())
    assignment = repository.start_participant("pilot", participant_id="person-1").assignments[0]
    repository.submit_choice("person-1", assignment.sequence, Choice.left)

    raw = repository.get_raw_assignments("pilot")

    assert raw[0].participant_id == "person-1"
    assert raw[0].sequence == assignment.sequence
    assert raw[0].left_listing_id == assignment.left_listing_id
    assert raw[0].right_listing_id == assignment.right_listing_id
    assert raw[0].choice == Choice.left
    assert raw[0].answered_at is not None


def test_replace_study_deletes_existing_participants_and_assignments(tmp_path: Path):
    repository = EvaluationRepository(f"sqlite:///{tmp_path / 'eval.db'}")
    repository.create_schema()
    original = study_package()
    repository.save_study(original)
    assignment = repository.start_participant("pilot", participant_id="person-1").assignments[0]
    repository.submit_choice("person-1", assignment.sequence, Choice.left)
    replacement = original.model_copy(update={"title": "Replacement study"})

    repository.replace_study(replacement)

    assert repository.get_study("pilot").title == "Replacement study"
    assert repository.participant_ids("pilot") == []
    assert repository.get_raw_assignments("pilot") == []
