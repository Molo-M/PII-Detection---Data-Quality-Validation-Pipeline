"""
Tests for the Pandera validator (src/validation.py).

Each test starts from one valid customer and breaks one value, then checks
the validator reports exactly that column and rule.

Run from the project root:
    pytest tests/test_validation.py -v
"""

import pandas as pd
import pytest

from validation import validate_customers

VALID_CUSTOMER = {
    "customer_id": "1",
    "first_name": "Linda",
    "last_name": "Smith",
    "email": "linda.smith1@example.net",
    "phone": "450-428-3286",
    "date_of_birth": "1992-02-22",
    "address": "9035 Oak Avenue, Arlington, VA 22201",
    "income": "117447.43",
    "account_status": "active",
    "created_date": "2016-04-08",
}


def table(*customers):
    """A DataFrame from one or more customer dictionaries."""
    return pd.DataFrame(list(customers))


def test_valid_customer_passes():
    assert validate_customers(table(VALID_CUSTOMER)).empty


@pytest.mark.parametrize("column, bad_value, expected_rule", [
    ("first_name", "J", "must be 2-50 characters"),
    ("first_name", "M" * 51, "must be 2-50 characters"),
    ("last_name", "Smith$", "must contain letters only"),
    ("email", "not-an-email", "must be a valid email address"),
    ("email", "missing.domain@", "must be a valid email address"),
    ("phone", "(796) 800-5240", "must be in format XXX-XXX-XXXX"),
    ("date_of_birth", "2024-02-30", "must be a real date in format YYYY-MM-DD"),
    ("date_of_birth", "1838-02-28", "must give an age between 0 and 150"),
    ("date_of_birth", "2099-01-01", "must give an age between 0 and 150"),
    ("address", "1 A St", "must be 10-200 characters"),
    ("income", "-15292.13", "must be between 0 and 10,000,000"),
    ("income", "48585388.93", "must be between 0 and 10,000,000"),
    ("account_status", "ACTIVE", "must be one of: active, inactive, suspended"),
    ("created_date", "not-a-date", "must be a real date in format YYYY-MM-DD"),
    ("created_date", "2099-01-01", "must not be in the future"),
])
def test_invalid_value_is_reported(column, bad_value, expected_rule):
    failures = validate_customers(table({**VALID_CUSTOMER, column: bad_value}))

    assert len(failures) == 1                      # reported once, under one rule
    assert failures.iloc[0]["column"] == column
    assert failures.iloc[0]["rule"] == expected_rule


def test_missing_value_is_reported():
    failures = validate_customers(table({**VALID_CUSTOMER, "phone": None}))
    assert list(failures["rule"]) == ["must not be empty"]


def test_duplicate_ids_report_both_rows():
    other = {**VALID_CUSTOMER, "first_name": "Donna", "email": "donna@example.net"}
    failures = validate_customers(table(VALID_CUSTOMER, other))

    assert set(failures["row"]) == {0, 1}
    assert set(failures["rule"]) == {"must be unique"}


def test_boundary_values_pass():
    """Values exactly on a limit are allowed."""
    edge = {**VALID_CUSTOMER, "first_name": "Al", "income": "0", "address": "12 Oak Ave"}
    assert validate_customers(table(edge)).empty
