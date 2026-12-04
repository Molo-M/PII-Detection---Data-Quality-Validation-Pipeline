"""
Shared settings for the PII detection and data quality pipeline.

Every file path and every validation rule lives here, so the rest of the
code never hard-codes them. Changing a rule (for example the income limit)
only needs a change in this one file.
"""

import os
from pathlib import Path

# --- File locations ---------------------------------------------------------
# The project root is the folder above src/, wherever the project is placed
PROJECT_ROOT = Path(__file__).resolve().parent.parent

RAW_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "customers_raw.csv"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
REPORTS_DIR = PROJECT_ROOT / "reports"
LOGS_DIR = PROJECT_ROOT / "logs"

# --- Expected schema --------------------------------------------------------
EXPECTED_COLUMNS = [
    "customer_id", "first_name", "last_name", "email", "phone",
    "date_of_birth", "address", "income", "account_status", "created_date",
]

# The type each column should have, as listed in the project brief.
# Allowed names: "integer", "numeric", "string", "datetime"
EXPECTED_TYPES = {
    "customer_id": "integer",
    "first_name": "string",
    "last_name": "string",
    "email": "string",
    "phone": "string",
    "date_of_birth": "datetime",
    "address": "string",
    "income": "numeric",
    "account_status": "string",
    "created_date": "datetime",
}

# --- Validation rules (from the project brief) -----------------------------
NAME_MIN_LENGTH = 2
NAME_MAX_LENGTH = 50
ADDRESS_MIN_LENGTH = 10
ADDRESS_MAX_LENGTH = 200
MIN_INCOME = 0
MAX_INCOME = 10_000_000
MAX_AGE_YEARS = 150
VALID_ACCOUNT_STATUSES = ["active", "inactive", "suspended"]

# --- Standard formats ---------------------------------------------------------
# Regular expressions describing what a correct value looks like
EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
PHONE_PATTERN = r"^\d{3}-\d{3}-\d{4}$"      # XXX-XXX-XXXX
DATE_PATTERN = r"^\d{4}-\d{2}-\d{2}$"       # YYYY-MM-DD
DATE_FORMAT = "%Y-%m-%d"                    # the same format, for reading dates
NAME_PATTERN = r"^[A-Za-z]+$"               # letters only

# --- Email alerts (used by the Airflow DAG) ----------------------------------
# Read from environment variables, which docker-compose.yml loads from .env.
# Leave ALERT_EMAIL_PASSWORD empty to turn alerts off.
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
ALERT_EMAIL_SENDER = os.getenv("ALERT_EMAIL_SENDER", "")
# Gmail shows App Passwords with spaces ("abcd efgh ..."); remove them
ALERT_EMAIL_PASSWORD = os.getenv("ALERT_EMAIL_PASSWORD", "").replace(" ", "")
ALERT_EMAIL_RECIPIENT = os.getenv("ALERT_EMAIL_RECIPIENT", "")
