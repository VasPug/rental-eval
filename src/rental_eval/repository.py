from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    UniqueConstraint,
    create_engine,
    delete,
    func,
    inspect,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.engine import Engine

from .models import Choice, PairAssignment, StudyPackage
from .pairing import PairSelectionFactory
from .ranking import Judgment

metadata = MetaData()

studies = Table(
    "studies",
    metadata,
    Column("slug", String(100), primary_key=True),
    Column("package_json", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

participants = Table(
    "participants",
    metadata,
    Column("id", String(64), primary_key=True),
    Column("study_slug", ForeignKey("studies.slug"), nullable=False, index=True),
    Column("participant_name", String(200), nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("completed_at", DateTime(timezone=True), nullable=True),
)

assignments = Table(
    "assignments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("participant_id", ForeignKey("participants.id"), nullable=False, index=True),
    Column("sequence", Integer, nullable=False),
    Column("left_listing_id", String(255), nullable=False),
    Column("right_listing_id", String(255), nullable=False),
    Column("choice", String(32), nullable=True),
    Column("answered_at", DateTime(timezone=True), nullable=True),
    UniqueConstraint("participant_id", "sequence", name="uq_assignment_sequence"),
)


class ParticipantView(BaseModel):
    id: str
    study_slug: str
    name: Optional[str] = None
    assignments: List[PairAssignment]


class Progress(BaseModel):
    completed: int
    total: int


class RawAssignment(BaseModel):
    participant_id: str
    participant_name: Optional[str] = None
    sequence: int
    left_listing_id: str
    right_listing_id: str
    choice: Choice
    answered_at: datetime


class EvaluationRepository:
    def __init__(self, database_url: str):
        connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
        self.engine: Engine = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args=connect_args,
        )

    def create_schema(self) -> None:
        metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            column_names = {
                column["name"] for column in inspect(connection).get_columns("participants")
            }
            if "participant_name" not in column_names:
                connection.execute(
                    text("ALTER TABLE participants ADD COLUMN participant_name VARCHAR(200)")
                )

    def save_study(self, package: StudyPackage) -> None:
        payload = package.model_dump_json()
        with self.engine.begin() as connection:
            existing = connection.execute(
                select(studies.c.package_json).where(studies.c.slug == package.slug)
            ).scalar_one_or_none()
            if existing is not None:
                if existing != payload:
                    raise ValueError(f"Study slug {package.slug!r} already exists with different content")
                return
            connection.execute(
                studies.insert().values(
                    slug=package.slug,
                    package_json=payload,
                    created_at=datetime.now(timezone.utc),
                )
            )

    def replace_study(self, package: StudyPackage) -> None:
        """Replace a study package and discard all data collected under its slug."""
        payload = package.model_dump_json()
        with self.engine.begin() as connection:
            participant_ids = select(participants.c.id).where(
                participants.c.study_slug == package.slug
            )
            connection.execute(
                delete(assignments).where(assignments.c.participant_id.in_(participant_ids))
            )
            connection.execute(delete(participants).where(participants.c.study_slug == package.slug))
            result = connection.execute(
                update(studies)
                .where(studies.c.slug == package.slug)
                .values(package_json=payload, created_at=datetime.now(timezone.utc))
            )
            if result.rowcount == 0:
                connection.execute(
                    studies.insert().values(
                        slug=package.slug,
                        package_json=payload,
                        created_at=datetime.now(timezone.utc),
                    )
                )

    def get_study(self, slug: str) -> StudyPackage:
        with self.engine.connect() as connection:
            payload = connection.execute(
                select(studies.c.package_json).where(studies.c.slug == slug)
            ).scalar_one_or_none()
        if payload is None:
            raise KeyError(f"Unknown study: {slug}")
        return StudyPackage.model_validate_json(payload)

    def list_studies(self) -> List[str]:
        with self.engine.connect() as connection:
            return list(connection.execute(select(studies.c.slug).order_by(studies.c.slug)).scalars())

    def start_named_participant(self, study_slug: str, name: str) -> ParticipantView:
        clean_name = " ".join(name.split())
        if not clean_name:
            raise ValueError("Participant name is required")
        if len(clean_name) > 200:
            raise ValueError("Participant name must be 200 characters or fewer")
        digest = hashlib.sha256(
            f"{study_slug}\0{clean_name.casefold()}".encode()
        ).hexdigest()
        return self.start_participant(
            study_slug,
            participant_id=digest[:32],
            participant_name=clean_name,
        )

    def start_participant(
        self,
        study_slug: str,
        participant_id: Optional[str] = None,
        participant_name: Optional[str] = None,
    ) -> ParticipantView:
        participant_id = participant_id or uuid.uuid4().hex
        package = self.get_study(study_slug)
        with self.engine.begin() as connection:
            participant_values = {
                "id": participant_id,
                "study_slug": study_slug,
                "participant_name": participant_name,
                "created_at": datetime.now(timezone.utc),
            }
            if connection.dialect.name == "postgresql":
                statement = postgresql_insert(participants).values(participant_values)
                statement = statement.on_conflict_do_nothing(index_elements=[participants.c.id])
            elif connection.dialect.name == "sqlite":
                statement = sqlite_insert(participants).values(participant_values)
                statement = statement.on_conflict_do_nothing(index_elements=[participants.c.id])
            else:
                statement = participants.insert().values(participant_values)
            connection.execute(statement)
            existing_study, stored_name = connection.execute(
                select(participants.c.study_slug, participants.c.participant_name).where(
                    participants.c.id == participant_id
                )
            ).one()
            if existing_study != study_slug:
                raise ValueError("Participant token belongs to another study")
            if participant_name and stored_name is None:
                connection.execute(
                    update(participants)
                    .where(participants.c.id == participant_id)
                    .values(participant_name=participant_name)
                )
                stored_name = participant_name
            digest = hashlib.sha256(participant_id.encode("utf-8")).digest()
            participant_seed = package.config.random_seed + int.from_bytes(digest[:4], "big")
            pairs = PairSelectionFactory.create("balanced").select(
                [listing.id for listing in package.listings],
                package.config.comparisons_per_participant,
                participant_seed,
            )
            assignment_values = [
                {
                    "participant_id": participant_id,
                    "sequence": pair.sequence,
                    "left_listing_id": pair.left_listing_id,
                    "right_listing_id": pair.right_listing_id,
                }
                for pair in pairs
            ]
            if connection.dialect.name == "postgresql":
                assignment_statement = postgresql_insert(assignments).values(assignment_values)
                assignment_statement = assignment_statement.on_conflict_do_nothing(
                    index_elements=[assignments.c.participant_id, assignments.c.sequence]
                )
            elif connection.dialect.name == "sqlite":
                assignment_statement = sqlite_insert(assignments).values(assignment_values)
                assignment_statement = assignment_statement.on_conflict_do_nothing(
                    index_elements=[assignments.c.participant_id, assignments.c.sequence]
                )
            else:
                assignment_statement = assignments.insert().values(assignment_values)
            connection.execute(assignment_statement)

            rows = connection.execute(
                select(
                    assignments.c.sequence,
                    assignments.c.left_listing_id,
                    assignments.c.right_listing_id,
                )
                .where(assignments.c.participant_id == participant_id)
                .order_by(assignments.c.sequence)
            ).mappings()
            pair_views = [PairAssignment.model_validate(row) for row in rows]
        return ParticipantView(
            id=participant_id,
            study_slug=study_slug,
            name=stored_name,
            assignments=pair_views,
        )

    def submit_choice(self, participant_id: str, sequence: int, choice: Choice) -> None:
        choice_value = choice.value if isinstance(choice, Choice) else Choice(choice).value
        with self.engine.begin() as connection:
            result = connection.execute(
                update(assignments)
                .where(
                    assignments.c.participant_id == participant_id,
                    assignments.c.sequence == sequence,
                    assignments.c.choice.is_(None),
                )
                .values(choice=choice_value, answered_at=datetime.now(timezone.utc))
            )
            if result.rowcount != 1:
                stored_choice = connection.execute(
                    select(assignments.c.choice).where(
                        assignments.c.participant_id == participant_id,
                        assignments.c.sequence == sequence,
                    )
                ).scalar_one_or_none()
                if stored_choice == choice_value:
                    return
                if stored_choice is not None:
                    raise ValueError("This comparison was already answered")
                raise KeyError("Unknown participant comparison")
            remaining = connection.execute(
                select(func.count())
                .select_from(assignments)
                .where(assignments.c.participant_id == participant_id, assignments.c.choice.is_(None))
            ).scalar_one()
            if remaining == 0:
                connection.execute(
                    update(participants)
                    .where(participants.c.id == participant_id)
                    .values(completed_at=datetime.now(timezone.utc))
                )

    def next_assignment(self, participant_id: str) -> Optional[PairAssignment]:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(
                    assignments.c.sequence,
                    assignments.c.left_listing_id,
                    assignments.c.right_listing_id,
                )
                .where(assignments.c.participant_id == participant_id, assignments.c.choice.is_(None))
                .order_by(assignments.c.sequence)
                .limit(1)
            ).mappings().first()
        return PairAssignment.model_validate(row) if row else None

    def get_progress(self, participant_id: str) -> Progress:
        with self.engine.connect() as connection:
            total, completed = connection.execute(
                select(
                    func.count(),
                    func.count(assignments.c.choice),
                ).where(assignments.c.participant_id == participant_id)
            ).one()
        return Progress(completed=completed, total=total)

    def get_judgments(self, study_slug: str) -> List[Judgment]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(
                    assignments.c.participant_id,
                    assignments.c.left_listing_id,
                    assignments.c.right_listing_id,
                    assignments.c.choice,
                )
                .select_from(assignments.join(participants))
                .where(participants.c.study_slug == study_slug, assignments.c.choice.is_not(None))
                .order_by(assignments.c.participant_id, assignments.c.sequence)
            ).mappings()
            judgments: List[Judgment] = []
            for row in rows:
                if row["choice"] == Choice.left.value:
                    winner, loser = row["left_listing_id"], row["right_listing_id"]
                elif row["choice"] == Choice.right.value:
                    winner, loser = row["right_listing_id"], row["left_listing_id"]
                else:
                    winner, loser = None, None
                judgments.append(
                    Judgment(
                        winner_id=winner,
                        loser_id=loser,
                        participant_id=row["participant_id"],
                    )
                )
        return judgments

    def get_raw_assignments(self, study_slug: str) -> List[RawAssignment]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                select(
                    assignments.c.participant_id,
                    participants.c.participant_name,
                    assignments.c.sequence,
                    assignments.c.left_listing_id,
                    assignments.c.right_listing_id,
                    assignments.c.choice,
                    assignments.c.answered_at,
                )
                .select_from(assignments.join(participants))
                .where(participants.c.study_slug == study_slug, assignments.c.choice.is_not(None))
                .order_by(assignments.c.participant_id, assignments.c.sequence)
            ).mappings()
            return [RawAssignment.model_validate(row) for row in rows]

    def participant_ids(self, study_slug: str) -> List[str]:
        with self.engine.connect() as connection:
            return list(
                connection.execute(
                    select(participants.c.id)
                    .where(participants.c.study_slug == study_slug)
                    .order_by(participants.c.created_at)
                ).scalars()
            )
