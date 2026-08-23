from __future__ import annotations

import hmac
import json
import os
from typing import Optional

import pandas as pd
import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from rental_eval.models import Choice, RentalListing, StudyPackage
from rental_eval.presentation import display_rows
from rental_eval.ranking import RankingFactory, pairwise_agreement
from rental_eval.repository import EvaluationRepository


def _secret(name: str, default: Optional[str] = None) -> Optional[str]:
    environment_value = os.getenv(name)
    if environment_value:
        return environment_value
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


@st.cache_resource
def repository(database_url: str) -> EvaluationRepository:
    result = EvaluationRepository(database_url)
    result.create_schema()
    return result


def render_listing(listing: RentalListing, package: StudyPackage, option: str) -> None:
    with st.container(border=True):
        st.subheader(f"Option {option}")
        title = listing.fields.get("title")
        if title:
            st.markdown(f"**{title}**")
        for label, value in display_rows(listing, package.config.display_fields):
            st.markdown(f"**{label}:** {value}")
        description = listing.fields.get("description")
        if description:
            with st.expander("Description"):
                st.write(description)


def render_personal_results(repo: EvaluationRepository, package: StudyPackage, participant_id: str) -> None:
    st.success("All comparisons are complete. Thank you!")
    judgments = repo.get_judgments(package.slug)
    personal = RankingFactory.create("bradley_terry").rank(
        [listing.id for listing in package.listings],
        judgments,
        participant_id=participant_id,
    )
    listing_map = {listing.id: listing for listing in package.listings}
    st.subheader("Your estimated top five")
    for row in personal.rows[:5]:
        listing = listing_map[row.listing_id]
        title = listing.fields.get("title") or f"Rental {listing.id}"
        price = listing.fields.get("price")
        suffix = f" — ${float(price):,.0f}/month" if price is not None else ""
        st.write(f"{row.rank}. {title}{suffix}")
    st.caption("This ranking is estimated from your pairwise choices and may contain uncertainty.")


def start_named_session(
    repo: EvaluationRepository,
    study_slug: str,
    participant_name: str,
) -> None:
    participant = repo.start_named_participant(study_slug, participant_name)
    progress = repo.get_progress(participant.id)
    st.session_state["participant_id"] = participant.id
    st.session_state["participant_name"] = participant.name
    st.session_state["participant_study_slug"] = study_slug
    st.session_state["participant_assignments"] = participant.assignments
    st.session_state["comparison_index"] = progress.completed
    st.query_params["study"] = study_slug
    st.query_params.pop("p", None)


def clear_named_session() -> None:
    for key in (
        "participant_id",
        "participant_name",
        "participant_study_slug",
        "participant_assignments",
        "comparison_index",
        "save_error",
    ):
        st.session_state.pop(key, None)


def save_choice(
    repo: EvaluationRepository,
    participant_id: str,
    sequence: int,
    choice: Choice,
) -> None:
    try:
        repo.submit_choice(participant_id, sequence, choice)
    except (SQLAlchemyError, ValueError, KeyError):
        st.session_state["save_error"] = (
            "That choice could not be saved. Please check your connection and try again."
        )
        return
    st.session_state.pop("save_error", None)
    st.session_state["comparison_index"] += 1


def render_participant(repo: EvaluationRepository) -> None:
    requested_slug = st.query_params.get("study")
    cached_package = st.session_state.get("study_package")
    if cached_package is not None and (
        requested_slug is None or cached_package.slug == requested_slug
    ):
        package = cached_package
        study_slug = package.slug
    else:
        study_slugs = repo.list_studies()
        if not study_slugs:
            st.info("No study has been loaded yet. Use the researcher page or CLI to load one.")
            return
        study_slug = requested_slug if requested_slug in study_slugs else study_slugs[0]
        package = repo.get_study(study_slug)
        st.session_state["study_package"] = package
    st.title(package.title)
    st.markdown(package.prompt)
    st.caption(
        f"You will make {package.config.comparisons_per_participant} quick comparisons. "
        "There is no typing and no objectively correct answer."
    )

    participant_id = st.session_state.get("participant_id")
    participant_study_slug = st.session_state.get("participant_study_slug")
    if not participant_id or participant_study_slug != study_slug:
        with st.form("participant_name_form"):
            participant_name = st.text_input(
                "Your name",
                max_chars=200,
                help="Use the same name later to resume your saved comparisons.",
            )
            submitted = st.form_submit_button("Continue", type="primary", use_container_width=True)
        st.caption("Please use a name that is unique within this study.")
        if submitted:
            if participant_name.strip():
                start_named_session(repo, study_slug, participant_name)
                st.rerun()
            else:
                st.error("Enter your name to continue.")
        return

    assignments = st.session_state["participant_assignments"]
    comparison_index = st.session_state["comparison_index"]
    participant_name = st.session_state["participant_name"]
    identity_column, switch_column = st.columns([4, 1])
    identity_column.caption(f"Labeling as {participant_name}")
    switch_column.button(
        "Switch person",
        on_click=clear_named_session,
        use_container_width=True,
    )
    st.progress(
        comparison_index / len(assignments),
        text=f"{comparison_index} of {len(assignments)}",
    )
    if comparison_index >= len(assignments):
        render_personal_results(repo, package, participant_id)
        return
    current = assignments[comparison_index]

    if st.session_state.get("save_error"):
        st.error(st.session_state["save_error"])

    listing_map = {listing.id: listing for listing in package.listings}
    left_column, right_column = st.columns(2)
    with left_column:
        render_listing(listing_map[current.left_listing_id], package, "A")
    with right_column:
        render_listing(listing_map[current.right_listing_id], package, "B")

    left_button, right_button, abstain_button = st.columns([2, 2, 1.4])
    with left_button:
        st.button(
            "Choose option A",
            type="primary",
            use_container_width=True,
            on_click=save_choice,
            args=(repo, participant_id, current.sequence, Choice.left),
        )
    with right_button:
        st.button(
            "Choose option B",
            type="primary",
            use_container_width=True,
            on_click=save_choice,
            args=(repo, participant_id, current.sequence, Choice.right),
        )
    with abstain_button:
        st.button(
            "Can't decide",
            use_container_width=True,
            on_click=save_choice,
            args=(repo, participant_id, current.sequence, Choice.cannot_decide),
        )


def render_researcher(repo: EvaluationRepository) -> None:
    st.title("Researcher dashboard")
    configured_password = _secret("ADMIN_PASSWORD")
    if not configured_password:
        st.error("Set ADMIN_PASSWORD before using the researcher dashboard.")
        return
    if not st.session_state.get("researcher_authenticated"):
        supplied = st.text_input("Researcher password", type="password")
        if st.button("Sign in"):
            if hmac.compare_digest(supplied, configured_password):
                st.session_state["researcher_authenticated"] = True
                st.rerun()
            else:
                st.error("Incorrect password")
        return

    upload = st.file_uploader("Load a study package", type=["json"])
    if upload is not None and st.button("Load uploaded study"):
        package = StudyPackage.model_validate_json(upload.getvalue())
        repo.save_study(package)
        st.success(f"Loaded {package.slug}")

    study_slugs = repo.list_studies()
    if not study_slugs:
        st.info("Load a study package to begin collecting responses.")
        return
    slug = st.selectbox("Study", study_slugs)
    package = repo.get_study(slug)
    participant_ids = repo.participant_ids(slug)
    judgments = repo.get_judgments(slug)
    completed = sum(repo.get_progress(identifier).completed == repo.get_progress(identifier).total for identifier in participant_ids)
    abstentions = sum(row.winner_id is None for row in judgments)
    agreement = pairwise_agreement(judgments)
    metric_participants, metric_complete, metric_judgments, metric_abstentions, metric_agreement = st.columns(5)
    metric_participants.metric("Participants", len(participant_ids))
    metric_complete.metric("Completed", completed)
    metric_judgments.metric("Judgments", len(judgments))
    metric_abstentions.metric("Can't decide", abstentions)
    metric_agreement.metric("Pair agreement", f"{agreement:.0%}" if agreement is not None else "—")

    if judgments:
        ranking = RankingFactory.create("bradley_terry").rank(
            [listing.id for listing in package.listings],
            judgments,
            bootstrap_samples=200,
            seed=package.config.random_seed,
        )
        listing_map = {listing.id: listing for listing in package.listings}
        ranking_rows = [
            {
                "rank": row.rank,
                "listing_id": row.listing_id,
                "title": listing_map[row.listing_id].fields.get("title", ""),
                "score": row.score,
                "ci_low": row.ci_low,
                "ci_high": row.ci_high,
            }
            for row in ranking.rows
        ]
        st.subheader("Aggregate ranking")
        st.dataframe(pd.DataFrame(ranking_rows), hide_index=True, use_container_width=True)
    else:
        ranking_rows = []
        st.info("No judgments have been submitted yet.")

    raw_rows = [row.model_dump(mode="json") for row in repo.get_raw_assignments(slug)]
    st.download_button(
        "Download raw judgments (CSV)",
        pd.DataFrame(raw_rows).to_csv(index=False),
        file_name=f"{slug}-judgments.csv",
        mime="text/csv",
        disabled=not raw_rows,
    )
    st.download_button(
        "Download ranking (JSON)",
        json.dumps(ranking_rows, indent=2),
        file_name=f"{slug}-ranking.json",
        mime="application/json",
        disabled=not ranking_rows,
    )


def main() -> None:
    st.set_page_config(page_title="Rental preference study", page_icon="🏠", layout="wide")
    st.markdown(
        """
        <style>
        .block-container {max-width: 1100px; padding-top: 2rem;}
        div[data-testid="stVerticalBlockBorderWrapper"] {height: 100%;}
        </style>
        """,
        unsafe_allow_html=True,
    )
    database_url = _secret("DATABASE_URL")
    if not database_url:
        st.error(
            "DATABASE_URL is required. Use a Neon/PostgreSQL URL for deployed studies "
            "or set an explicit SQLite URL for local development."
        )
        st.stop()
    repo = repository(database_url)
    if st.query_params.get("admin") == "1":
        render_researcher(repo)
    else:
        render_participant(repo)


if __name__ == "__main__":
    main()
