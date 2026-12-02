"""Automated tests for the penguins ETL pipeline (run with pytest)."""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import etl  # noqa: E402

SAMPLE = ROOT / "data" / "penguins_sample.csv"
EXPECTED = ROOT / "expected" / "summary.csv"


def make_df(rows):
    """Build a small raw (all-text) DataFrame like extract() returns."""
    return pd.DataFrame(rows, columns=["species", "island", "body_mass_g"], dtype=str)


def test_extract_sample_returns_20_records_with_expected_fields():
    df = etl.extract(SAMPLE)
    assert len(df) == 20
    assert list(df.columns) == [
        "species", "island", "bill_length_mm", "bill_depth_mm",
        "flipper_length_mm", "body_mass_g", "sex", "year",
    ]
    assert df.loc[0].tolist() == ["Adelie", "Torgersen", "39.1", "18.7", "181", "3750", "male", "2007"]


def test_transform_converts_grams_to_kg_and_averages_by_group():
    # Adelie/Dream: 3000 g and 4000 g -> mean 3.5 kg; Gentoo/Biscoe: 5000 g -> 5.0 kg
    df = make_df([("Adelie", "Dream", "3000"), ("Adelie", "Dream", "4000"), ("Gentoo", "Biscoe", "5000")])
    summary, stats = etl.transform(df)
    assert summary.to_dict("records") == [
        {"species": "Adelie", "island": "Dream", "penguin_count": 2, "avg_body_mass_kg": 3.5},
        {"species": "Gentoo", "island": "Biscoe", "penguin_count": 1, "avg_body_mass_kg": 5.0},
    ]
    assert stats == {"duplicates_removed": 0, "rejected": 0}


def test_transform_removes_exact_duplicate_rows():
    df = make_df([("Adelie", "Dream", "3000"), ("Adelie", "Dream", "3000")])
    summary, stats = etl.transform(df)
    assert stats["duplicates_removed"] == 1
    assert summary.loc[0, "penguin_count"] == 1


def test_invalid_or_missing_mass_is_rejected_and_counted():
    # "NA" (missing), "abc" (not numeric), "-5" (non-positive) are rejected; "3000" is kept.
    df = make_df([
        ("Adelie", "Dream", "NA"),
        ("Adelie", "Dream", "abc"),
        ("Adelie", "Dream", "-5"),
        ("Adelie", "Dream", "3000"),
    ])
    summary, stats = etl.transform(df)
    assert stats["rejected"] == 3
    assert summary.loc[0, "penguin_count"] == 1
    assert summary.loc[0, "avg_body_mass_kg"] == 3.0


def test_load_writes_summary_csv_with_expected_columns_and_values(tmp_path):
    summary = pd.DataFrame(
        [{"species": "Adelie", "island": "Dream", "penguin_count": 2, "avg_body_mass_kg": 3.5}]
    )
    out_path = etl.load(summary, tmp_path / "nested_out")
    saved = pd.read_csv(out_path)
    assert out_path.name == "summary.csv"
    assert list(saved.columns) == ["species", "island", "penguin_count", "avg_body_mass_kg"]
    assert saved.loc[0].tolist() == ["Adelie", "Dream", 2, 3.5]


def test_load_to_db_stores_summary_rows(tmp_path):
    # SQLite stands in for Postgres: both are reached through the same SQLAlchemy URL.
    db_url = f"sqlite:///{tmp_path / 'test.db'}"
    summary = pd.DataFrame(
        [{"species": "Adelie", "island": "Dream", "penguin_count": 2, "avg_body_mass_kg": 3.5}]
    )
    assert etl.load_to_db(summary, db_url) == 1
    stored = pd.read_sql_table(etl.DB_TABLE, db_url)
    assert stored.loc[0].tolist() == ["Adelie", "Dream", 2, 3.5]


def test_pipeline_with_db_url_writes_csv_and_database(tmp_path):
    db_url = f"sqlite:///{tmp_path / 'run.db'}"
    metrics = etl.run_pipeline(SAMPLE, tmp_path, db_url=db_url)
    assert metrics["db_rows_written"] == 5
    assert (tmp_path / "summary.csv").read_text() == EXPECTED.read_text()
    assert len(pd.read_sql_table(etl.DB_TABLE, db_url)) == 5


def test_complete_pipeline_on_sample_matches_expected_output(tmp_path):
    metrics = etl.run_pipeline(SAMPLE, tmp_path)
    assert metrics["records_read"] == 20
    assert metrics["duplicates_removed"] == 1
    assert metrics["records_rejected"] == 3
    assert metrics["summary_rows_written"] == 5
    assert (tmp_path / "summary.csv").read_text() == EXPECTED.read_text()


def test_extract_missing_required_column_raises_clear_error(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("species,island\nAdelie,Dream\n")
    try:
        etl.extract(bad)
    except ValueError as err:
        assert "body_mass_g" in str(err)
    else:
        raise AssertionError("expected ValueError for missing column")
