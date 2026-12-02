"""Palmer Penguins ETL pipeline.

Extract  : read the raw penguins CSV (all values kept as text).
Transform: drop exact duplicates, validate/convert body mass, convert grams
           to kilograms, and summarise average mass by species and island.
Load     : write the summary to ``<output_dir>/summary.csv`` and, when the
           DATABASE_URL environment variable is set, also to a database table.
"""

import argparse
import os
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine

DB_TABLE = "penguin_summary"
REQUIRED_COLUMNS = ["species", "island", "body_mass_g"]
SUMMARY_FILENAME = "summary.csv"
DEFAULT_INPUT = "data/penguins_sample.csv"
DEFAULT_OUTPUT_DIR = "output"


# --------------------------------------------------------------------------
# Extract
# --------------------------------------------------------------------------
def extract(path):
    """Read a penguins CSV into a DataFrame, keeping every value as text.

    Values are not interpreted here (``"NA"`` stays ``"NA"``) so that
    extraction faithfully mirrors the file; cleaning happens in transform.
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Input is missing required columns: {missing}")
    return df


# --------------------------------------------------------------------------
# Transform
# --------------------------------------------------------------------------
def remove_duplicates(df):
    """Drop rows that are exact copies of an earlier row."""
    return df.drop_duplicates().reset_index(drop=True)


def validate_and_convert(df):
    """Split rows into valid and rejected.

    A row is rejected when species or island is blank/"NA", or when
    body_mass_g is not a positive number. Valid rows get a numeric
    ``body_mass_g`` column.

    Returns:
        (valid_df, rejected_count)
    """
    mass = pd.to_numeric(df["body_mass_g"], errors="coerce")  # "NA"/"abc" -> NaN
    has_label = ~df["species"].str.strip().isin(["", "NA"]) & ~df["island"].str.strip().isin(["", "NA"])
    is_valid = has_label & mass.notna() & (mass > 0)
    valid = df[is_valid].copy()
    valid["body_mass_g"] = mass[is_valid]
    return valid.reset_index(drop=True), int((~is_valid).sum())


def add_mass_kg(df):
    """Add ``body_mass_kg`` (grams / 1000)."""
    out = df.copy()
    out["body_mass_kg"] = out["body_mass_g"] / 1000
    return out


def summarize(df):
    """Count penguins and average body mass (kg) by species and island."""
    summary = (
        df.groupby(["species", "island"], as_index=False)
        .agg(penguin_count=("body_mass_kg", "size"), avg_body_mass_kg=("body_mass_kg", "mean"))
        .sort_values(["species", "island"])
        .reset_index(drop=True)
    )
    summary["avg_body_mass_kg"] = summary["avg_body_mass_kg"].round(3)
    return summary


def transform(df):
    """Run all transformations.

    Returns:
        (summary_df, stats) where stats holds duplicates_removed and rejected.
    """
    deduped = remove_duplicates(df)
    valid, rejected = validate_and_convert(deduped)
    summary = summarize(add_mass_kg(valid))
    stats = {"duplicates_removed": len(df) - len(deduped), "rejected": rejected}
    return summary, stats


# --------------------------------------------------------------------------
# Load
# --------------------------------------------------------------------------
def load(summary, output_dir):
    """Write the summary CSV into ``output_dir`` (created if needed)."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / SUMMARY_FILENAME
    summary.to_csv(out_path, index=False)
    return out_path


def load_to_db(summary, db_url, table=DB_TABLE):
    """Write the summary to a database table (replacing any previous run).

    ``db_url`` is a SQLAlchemy URL, e.g. ``postgresql+psycopg2://user:pw@db:5432/name``.
    Returns the number of rows written.
    """
    engine = create_engine(db_url)
    try:
        summary.to_sql(table, engine, if_exists="replace", index=False)
    finally:
        engine.dispose()
    return len(summary)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------
def run_pipeline(input_path, output_dir, db_url=None):
    """Run extract -> transform -> load and return run metrics.

    The CSV file is always written. If ``db_url`` is given, the summary is
    also loaded into that database.
    """
    start = time.perf_counter()
    raw = extract(input_path)
    summary, stats = transform(raw)
    out_path = load(summary, output_dir)
    metrics = {
        "records_read": len(raw),
        "duplicates_removed": stats["duplicates_removed"],
        "records_rejected": stats["rejected"],
        "summary_rows_written": len(summary),
        "output_file": str(out_path),
    }
    if db_url:
        metrics["db_rows_written"] = load_to_db(summary, db_url)
        metrics["db_table"] = DB_TABLE
    metrics["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    return metrics


def main():
    parser = argparse.ArgumentParser(description="Penguins ETL pipeline")
    parser.add_argument("--input", default=os.getenv("INPUT_PATH", DEFAULT_INPUT))
    parser.add_argument("--output-dir", default=os.getenv("OUTPUT_DIR", DEFAULT_OUTPUT_DIR))
    args = parser.parse_args()

    # Optional database load; credentials come from the environment, never code.
    metrics = run_pipeline(args.input, args.output_dir, db_url=os.getenv("DATABASE_URL"))
    for key, value in metrics.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    main()
