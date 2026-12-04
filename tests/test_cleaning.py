"""
Tests for the cleaning rules (src/cleaning.py).

The key rule: a value is only changed when it has exactly one correct form.
Values that would need a guess must come back unchanged, so the validator
quarantines them.

Run from the project root:
    pytest tests/test_cleaning.py -v
"""

import pytest

import config
from cleaning import (clean_date, clean_name, clean_phone, clean_status,
                      split_valid_and_rejected, standardize)
from utils import load_csv_as_text


# --- Names and account_status -------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("JOSEPH", "Joseph"),
    ("martinez", "Martinez"),
    ("  Mark  ", "Mark"),
    ("Linda", "Linda"),          # already clean: unchanged
])
def test_clean_name(raw, expected):
    assert clean_name(raw) == expected


@pytest.mark.parametrize("raw, expected", [
    ("SUSPENDED", "suspended"),
    (" inactive ", "inactive"),
    ("active", "active"),
    ("closed", "closed"),        # not fixable: left for the validator
])
def test_clean_status(raw, expected):
    assert clean_status(raw) == expected


# --- Phones ---------------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("525.663.5455", "525-663-5455"),
    ("(796) 800-5240", "796-800-5240"),
    ("+1-466-378-1509", "466-378-1509"),   # US country code removed
    ("450-428-3286", "450-428-3286"),      # already standard
])
def test_clean_phone_converts_real_numbers(raw, expected):
    assert clean_phone(raw) == expected


@pytest.mark.parametrize("raw", ["12345", "555-CALL-NOW", "000-000-0000000"])
def test_clean_phone_leaves_invalid_numbers_unchanged(raw):
    assert clean_phone(raw) == raw


# --- Dates ----------------------------------------------------------------------

@pytest.mark.parametrize("raw, expected", [
    ("March 25, 1972", "1972-03-25"),
    ("21-04-1964", "1964-04-21"),     # only day-month-year is possible
    ("12/18/1995", "1995-12-18"),     # only month/day/year is possible
    ("1992-02-22", "1992-02-22"),     # already standard
])
def test_clean_date_converts_unambiguous_dates(raw, expected):
    assert clean_date(raw) == expected


@pytest.mark.parametrize("raw", [
    "2024-02-30",    # not a real date
    "13/40/2026",    # not a real date in any layout
    "not-a-date",
    "03/04/2020",    # ambiguous: 3 April or 4 March, so not guessed
])
def test_clean_date_leaves_impossible_or_ambiguous_dates_unchanged(raw):
    assert clean_date(raw) == raw


# --- The whole table --------------------------------------------------------------

@pytest.fixture(scope="module")
def cleaning_result():
    """Standardise and split the real raw file once, in memory (no files written)."""
    raw = load_csv_as_text(config.RAW_DATA_PATH)
    cleaned, changes = standardize(raw)
    valid, rejected, _ = split_valid_and_rejected(raw, cleaned)
    return raw, valid, rejected


def test_every_row_is_either_kept_or_quarantined(cleaning_result):
    raw, valid, rejected = cleaning_result
    assert len(valid) + len(rejected) == len(raw)
    assert set(valid.index).isdisjoint(rejected.index)


def test_cleaned_rows_have_unique_ids(cleaning_result):
    _, valid, _ = cleaning_result
    assert valid["customer_id"].is_unique


def test_both_rows_of_a_duplicate_id_are_quarantined(cleaning_result):
    _, valid, rejected = cleaning_result
    for customer_id in ["31", "57", "61", "64"]:
        assert customer_id not in valid["customer_id"].values
        assert (rejected["customer_id"] == customer_id).sum() == 2


def test_quarantined_rows_keep_original_values_and_reasons(cleaning_result):
    _, _, rejected = cleaning_result
    row = rejected[rejected["customer_id"] == "139"].iloc[0]
    assert row["phone"] == "12345"                      # original value, not changed
    assert row["source_line"] == 140
    assert "phone must be in format XXX-XXX-XXXX" in row["rejection_reasons"]


def test_fixable_row_is_kept_and_fixed(cleaning_result):
    _, valid, _ = cleaning_result
    row = valid[valid["customer_id"] == "144"].iloc[0]  # was JOSEPH martinez, SUSPENDED
    assert (row["first_name"], row["last_name"], row["account_status"]) == \
        ("Joseph", "Martinez", "suspended")
