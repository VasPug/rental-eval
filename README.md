# Rental Eval

A small, Python-only web app for collecting pairwise human judgments about rental listings. It deterministically filters the UCI Apartment for Rent Classified dataset, presents only feasible homes, and turns click-only A/B choices into personal and aggregate rankings.

## What participants see

Participants open an unlisted study URL, read one shared preference prompt, and complete 40 comparisons sampled from 20 feasible homes. Each screen has three buttons:

- **Choose option A**
- **Choose option B**
- **Can't decide**

There is no free-text input. Each click is saved before the next comparison is shown. At completion, the participant sees their estimated top five. The researcher dashboard shows the aggregate top five, Bradley–Terry scores, participant-clustered uncertainty intervals, pair agreement, completion counts, and downloadable results.

## Local setup

Python 3.12 is recommended; the package remains compatible with Python 3.9 for local development.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev]'
```

Download the official 100K UCI export, inspect available cities, and generate the included Dallas example:

```bash
rental-eval download-uci data/uci-rentals-100k.csv
rental-eval inspect-cities data/uci-rentals-100k.csv
rental-eval generate-study \
  data/uci-rentals-100k.csv \
  examples/dallas-pilot.json \
  data/dallas-pilot-study.json
```

For a local smoke test, initialize SQLite and load the study:

```bash
export DATABASE_URL='sqlite:///rental_eval.db'
export ADMIN_PASSWORD='local-only-password'
rental-eval init-db
rental-eval load-study data/dallas-pilot-study.json
streamlit run app.py
```

Open the participant URL shown by Streamlit. Add `?admin=1` to open the password-protected researcher dashboard. The participant token is added to the URL so an interrupted session can resume in the same browser or from the copied URL.

## Neon and Streamlit Community Cloud

1. Create a Neon PostgreSQL database and copy its pooled connection string.
2. Generate and load the study using the Neon URL:

   ```bash
   export DATABASE_URL='postgresql+psycopg://...'
   rental-eval init-db
   rental-eval load-study data/dallas-pilot-study.json
   ```

3. Push the repository to GitHub and create a Streamlit Community Cloud app with `app.py` as the entry point.
4. In the app's Secrets settings, add:

   ```toml
   DATABASE_URL = "postgresql+psycopg://..."
   ADMIN_PASSWORD = "a-long-random-password"
   ```

5. Share `https://your-app.streamlit.app/?study=dallas-remote-couple-v1` with participants. Keep the `?admin=1` researcher URL and password private.

The app stores no names or email addresses. Anonymous participant tokens, pair assignments, choices, and timestamps are stored in PostgreSQL. Raw judgments remain the source of truth; rankings can always be regenerated. The deployed app deliberately refuses to start without `DATABASE_URL`; it never silently falls back to ephemeral storage.

## Commands

```text
rental-eval download-uci       Download and extract the 10K or 100K UCI data
rental-eval inspect-cities     Count listings by city
rental-eval generate-study     Create an immutable JSON study package
rental-eval init-db            Create database tables
rental-eval load-study         Load a study package into the database
rental-eval export-results     Export normalized raw judgments
```

## Architecture

- `sources.py`: rental source interface, UCI adapter, and source factory
- `studies.py`: deterministic hard filtering and candidate sampling
- `pairing.py`: balanced, connected pair assignment and strategy factory
- `ranking.py`: Bradley–Terry aggregation, personal/aggregate rankings, uncertainty, and agreement
- `repository.py`: Neon/PostgreSQL-compatible durable storage
- `app.py`: Streamlit participant and researcher experiences

Factories are intentionally limited to extension boundaries. The Streamlit UI does not own filtering, pair selection, ranking, or persistence logic, so it can be replaced without rewriting the evaluation core.

## Dataset attribution

The app uses **Apartment for Rent Classified**, donated to the UCI Machine Learning Repository in 2019, DOI [10.24432/C5X623](https://doi.org/10.24432/C5X623). The dataset is licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). It is a historical evaluation corpus, not a representation of current rental inventory or market prices.

## Verification

```bash
pytest
ruff check .
```
