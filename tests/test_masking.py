"""
Tests for PII masking (src/masking.py) and the pipeline's input checks
(src/pipeline.py).

Run from the project root:
    pytest tests/test_masking.py -v
"""

import pandas as pd
import pytest

from masking import (mask_address, mask_customers, mask_date_of_birth, mask_email,
                     mask_name, mask_phone)
from pii_detection import scan_for_contact_details
from pipeline import stage_load


# --- The brief's examples, one per rule -------------------------------------------

def test_mask_name():
    assert mask_name("John") == "J***"


def test_mask_email():
    assert mask_email("john.doe@gmail.com") == "j***@gmail.com"


def test_mask_phone():
    assert mask_phone("555-123-4567") == "***-***-4567"


def test_mask_address():
    assert mask_address("9035 Oak Avenue, Arlington, VA 22201") == "[MASKED ADDRESS]"


def test_mask_date_of_birth():
    assert mask_date_of_birth("1985-03-15") == "1985-**-**"


# --- The whole table ------------------------------------------------------------------

@pytest.fixture
def customers():
    return pd.DataFrame([{
        "customer_id": "1", "first_name": "Linda", "last_name": "Smith",
        "email": "linda.smith1@example.net", "phone": "450-428-3286",
        "date_of_birth": "1992-02-22", "address": "9035 Oak Avenue, Arlington, VA 22201",
        "income": "117447.43", "account_status": "active", "created_date": "2016-04-08",
    }])


def test_masked_table_has_no_detectable_emails_or_phones(customers):
    masked = mask_customers(customers)
    found = scan_for_contact_details(masked)
    assert found["emails_found"].sum() == 0
    assert found["phones_found"].sum() == 0


def test_masking_does_not_change_the_original(customers):
    mask_customers(customers)
    assert customers.at[0, "first_name"] == "Linda"


def test_unmasked_columns_are_kept(customers):
    masked = mask_customers(customers)
    for column in ["customer_id", "income", "account_status", "created_date"]:
        assert masked.at[0, column] == customers.at[0, column]


# --- Pipeline input checks ------------------------------------------------------------

def test_load_fails_for_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        stage_load(tmp_path / "missing.csv")


def test_load_fails_for_missing_column(tmp_path, customers):
    path = tmp_path / "no_email.csv"
    customers.drop(columns="email").to_csv(path, index=False)
    with pytest.raises(ValueError, match="missing columns"):
        stage_load(path)
