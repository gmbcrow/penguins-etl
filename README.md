# Penguins ETL Pipeline

A small containerized ETL pipeline built for Data Project 1 (Fall 2026).

**Purpose:** read the Palmer Penguins CSV, clean it, convert body mass from grams to kilograms, and save the penguin count and average body mass by species and island.

![Architecture diagram](assets/architecture.svg)

## Data source

[Palmer Penguins](https://github.com/allisonhorst/palmerpenguins) (Horst, Hill & Gorman), CSV with 344 penguins. `data/penguins_sample.csv` is a fixed 20-row sample of the real data, plus three rows added to exercise the cleaning logic:

| Row | Purpose |
|---|---|
| 2 rows with `NA` in every measurement | rejected (missing body mass) |
| 1 exact copy of an existing row | removed as a duplicate |
| 1 row with `body_mass_g = -100` | rejected (invalid value) |

Data licence: CC0 (see the dataset page). Please credit the original authors if you reuse it.

## Pipeline

1. **Extract** (`extract`): read the CSV with every value kept as text; fail clearly if a required column is missing.
2. **Transform** (`transform`):
   - `remove_duplicates`: drop exact duplicate rows
   - `validate_and_convert`: reject rows with a blank/`NA` species or island, or a body mass that is missing, non-numeric or not positive; convert mass to a number
   - `add_mass_kg`: grams to kilograms
   - `summarize`: penguin count and mean mass (kg, 3 decimals) per species and island
3. **Load** (`load`, `load_to_db`): write `output/summary.csv`; if `DATABASE_URL` is set, also load the summary into a database table (`penguin_summary`).

Each run prints metrics: records read, duplicates removed, records rejected, rows written (file and database), elapsed seconds.

## Requirements

Docker only. No Python dependencies need to be installed on the host.

## Build

```bash
docker build -t penguins-etl .
```

## Run the pipeline on the sample data

Run from the repository root (macOS/Linux/Git Bash):

```bash
docker run --rm -v "$(pwd)/output:/app/output" -v "$(pwd)/data:/app/data:ro" penguins-etl
```

PowerShell: replace `$(pwd)` with `${PWD}`.

Expected console output:

```
records_read: 20
duplicates_removed: 1
records_rejected: 3
summary_rows_written: 5
output_file: output/summary.csv
elapsed_seconds: 0.01
```

## Output

The result is written to **`./output/summary.csv`** on the host, because `./output` is mounted into the container at `/app/output`. Expected content (also stored in `expected/summary.csv`):

```
species,island,penguin_count,avg_body_mass_kg
Adelie,Biscoe,3,3.6
Adelie,Dream,3,3.483
Adelie,Torgersen,4,3.569
Chinstrap,Dream,3,3.683
Gentoo,Biscoe,3,4.883
```

Files created by the container may be owned by root on Linux hosts.

## Run without building (published image)

The image is published to the GitHub Container Registry with a version tag:

```bash
docker run --rm -v "$(pwd)/output:/app/output" ghcr.io/gmbcrow/penguins-etl:v1.0.0
```

The sample data is baked into the image, so no build or data mount is needed. `summary.csv` appears in `./output`. Tags are published automatically by `.github/workflows/publish.yml` when a `v*` tag is pushed.

## Also load into a database (Postgres)

`docker-compose.yml` starts a Postgres container and runs the pipeline against it. Credentials are read from environment variables (never committed):

```bash
cp .env.example .env          # then edit POSTGRES_PASSWORD
docker compose up --build --abort-on-container-exit
```

The run writes `output/summary.csv` as before and also fills the `penguin_summary` table. Check it with:

```bash
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT * FROM penguin_summary;"'
```

Clean up with `docker compose down -v`.

## Run the tests

```bash
docker run --rm penguins-etl pytest -q
```

Pytest prints pass/fail and exits with a non-zero status if any test fails. The 9 tests in `tests/test_etl.py` cover extraction, transformation values, duplicates, invalid/missing data, file loading, database loading (SQLite stands in for Postgres through the same SQLAlchemy URL), a complete pipeline run against `expected/summary.csv`, and a missing-column error.

## Configuration

Optional environment variables (see `.env.example`); command-line flags `--input` and `--output-dir` also work.

| Variable | Default | Meaning |
|---|---|---|
| `INPUT_PATH` | `data/penguins_sample.csv` | CSV to read |
| `OUTPUT_DIR` | `output` | Directory for `summary.csv` |
| `DATABASE_URL` | unset | SQLAlchemy URL; when set, the summary is also loaded into the database (set by `docker-compose.yml`) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | see `.env.example` | Postgres credentials for docker compose |

To run on the full dataset, download `penguins.csv` into `data/` and run:

```bash
docker run --rm -v "$(pwd)/output:/app/output" -v "$(pwd)/data:/app/data:ro" \
  -e INPUT_PATH=data/penguins.csv penguins-etl
```

## Project layout

```
src/etl.py            pipeline code
tests/test_etl.py     automated tests
data/                 sample input
expected/summary.csv  expected output for the sample
assets/               architecture diagram
Dockerfile, docker-compose.yml, requirements.txt, .env.example, LICENSE
.github/workflows/publish.yml   publishes the image to GHCR on version tags
```

## Credits

- Data: Horst AM, Hill AP, Gorman KB (2020). palmerpenguins R package, https://allisonhorst.github.io/palmerpenguins/. Originally from Gorman et al. (2014), PLoS ONE 9(3): e90081.
- Code: written for this course project; MIT licensed.
