"""
Part 2: PII detection.

Finds the personally identifiable information (PII) in the customer data:
  - which columns hold PII, and how sensitive each one is
  - how many values each PII column holds
  - emails and phone numbers found by regex, in every column
  - how many customers can be singled out by date of birth + ZIP code

The risk assessment based on these findings is in
reports/pii_detection_report.txt; the exploration behind it is in
notebooks/02_pii_exploration.ipynb.

Run from the project root for a quick summary:
    python src/pii_detection.py
"""

import pandas as pd

import config
from utils import format_table, is_blank, load_csv_as_text

# Every PII column in the dataset: what kind of PII it is and how sensitive.
# customer_id, account_status and created_date are not listed: they are not
# PII on their own, only when linked to the columns below.
PII_COLUMNS = {
    "first_name":    {"category": "Direct identifier (name)",     "sensitivity": "Medium"},
    "last_name":     {"category": "Direct identifier (name)",     "sensitivity": "Medium"},
    "email":         {"category": "Direct identifier (contact)",  "sensitivity": "High"},
    "phone":         {"category": "Direct identifier (contact)",  "sensitivity": "High"},
    "address":       {"category": "Direct identifier (location)", "sensitivity": "High"},
    "date_of_birth": {"category": "Sensitive personal data",      "sensitivity": "High"},
    "income":        {"category": "Sensitive financial data",     "sensitivity": "High"},
}

# Detection patterns. Unlike the validation patterns in config.py, these
# SEARCH inside a value and accept common layouts, because the question here
# is "is there an email/phone in this value?", not "is it formatted correctly?".
EMAIL_REGEX = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
PHONE_REGEX = r"(?:\+1[-.\s]?)?\(?\b\d{3}\)?[-.\s]?\d{3}[-.\s]\d{4}\b"

# ZIP code at the end of an address, e.g. "..., Salem, OR 97301"
ZIP_REGEX = r"(\d{5})$"


def count_pii_values(df):
    """
    Count how many values each PII column holds (blanks excluded).
    Returns a DataFrame: column, category, sensitivity, values_present, percent.
    """
    rows = []
    for column, info in PII_COLUMNS.items():
        present = (~is_blank(df[column])).sum()
        rows.append({
            "column": column,
            "category": info["category"],
            "sensitivity": info["sensitivity"],
            "values_present": present,
            "percent": round(100 * present / len(df), 1),
        })
    return pd.DataFrame(rows)


def scan_for_contact_details(df):
    """
    Search EVERY column for emails and phone numbers, to catch PII stored
    where it should not be (e.g. a phone number typed into the address).
    Returns a DataFrame: column, emails_found, phones_found.
    """
    return pd.DataFrame({
        "column": df.columns,
        "emails_found": [df[c].str.contains(EMAIL_REGEX).sum() for c in df.columns],
        "phones_found": [df[c].str.contains(PHONE_REGEX).sum() for c in df.columns],
    })


def count_complete_profiles(df):
    """Number of customers with every PII column filled in."""
    present = df[list(PII_COLUMNS)].apply(lambda col: ~is_blank(col))
    return present.all(axis=1).sum()


def count_unique_by_birth_date_and_zip(df):
    """
    How many customers can be singled out by quasi-identifiers alone, with
    no name: their exact date of birth + ZIP code, and their birth year +
    ZIP code. Only rows with a YYYY-MM-DD date of birth and a ZIP code are
    counted.

    Returns a dictionary: rows_checked, unique_by_date_and_zip,
    unique_by_year_and_zip.
    """
    data = pd.DataFrame({
        "birth_date": df["date_of_birth"],
        "birth_year": df["date_of_birth"].str[:4],
        "zip": df["address"].str.extract(ZIP_REGEX)[0],
    })
    data = data[data["birth_date"].str.match(config.DATE_PATTERN) & data["zip"].notna()]

    def unique_count(columns):
        group_sizes = data.groupby(columns)["zip"].transform("size")
        return int((group_sizes == 1).sum())

    return {
        "rows_checked": len(data),
        "unique_by_date_and_zip": unique_count(["birth_date", "zip"]),
        "unique_by_year_and_zip": unique_count(["birth_year", "zip"]),
    }


def run_pii_detection(path=config.RAW_DATA_PATH):
    """Run every PII check on a customer file. Returns a dictionary of results."""
    df = load_csv_as_text(path)
    return {
        "total_rows": len(df),
        "pii_counts": count_pii_values(df),
        "contact_details": scan_for_contact_details(df),
        "complete_profiles": count_complete_profiles(df),
        "re_identification": count_unique_by_birth_date_and_zip(df),
    }


def summarize(results):
    """Turn the results of run_pii_detection() into a short list of text lines."""
    lines = format_table(
        ["PII column", "Sensitivity", "Values"],
        [[r.column, r.sensitivity, r.values_present] for r in results["pii_counts"].itertuples()],
    )

    found = results["contact_details"].set_index("column")
    reid = results["re_identification"]
    lines += [
        "",
        f"Emails detected by regex:  {found.loc['email', 'emails_found']} (in email column), "
        f"{found['emails_found'].sum() - found.loc['email', 'emails_found']} elsewhere",
        f"Phones detected by regex:  {found.loc['phone', 'phones_found']} (in phone column), "
        f"{found['phones_found'].sum() - found.loc['phone', 'phones_found']} elsewhere",
        f"Complete PII profiles:     {results['complete_profiles']} of {results['total_rows']} customers",
        f"Unique by birth date + ZIP: {reid['unique_by_date_and_zip']} of {reid['rows_checked']}",
        f"Unique by birth year + ZIP: {reid['unique_by_year_and_zip']} of {reid['rows_checked']}",
    ]
    return lines


if __name__ == "__main__":
    print("\n".join(summarize(run_pii_detection())))
