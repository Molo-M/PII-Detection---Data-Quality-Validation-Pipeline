"""
Part 4: clean the customer data.

1. Standardise every value that has exactly one correct form:
     names -> Title Case, phones -> XXX-XXX-XXXX, dates -> YYYY-MM-DD,
     account_status -> lower case, extra spaces removed everywhere.
   Values that would need a guess are left as they are.
2. Run the Part 3 validator on the result. Rows that still fail any rule
   (missing values, values that could not be fixed, duplicate IDs) are
   quarantined: moved to customers_rejected.csv with the reasons.
3. Save the remaining rows to customers_cleaned.csv, validate that file
   again to confirm it passes, and write cleaning_log.txt.

The reasoning behind each decision is in notebooks/03_cleaning_exploration.ipynb.

Run from the project root:
    python src/cleaning.py
"""

import re
from datetime import datetime

import pandas as pd

import config
from quality_checks import check_data_types
from utils import format_table, is_blank, load_csv_as_text, section, write_report
from validation import load_for_validation, validate_customers

CLEANED_PATH = config.PROCESSED_DIR / "customers_cleaned.csv"
REJECTED_PATH = config.PROCESSED_DIR / "customers_rejected.csv"

# Date layouts found in the raw data. A date is converted only if exactly
# one of these gives a real date; otherwise it would be a guess.
DATE_FORMATS = ["%Y-%m-%d", "%B %d, %Y", "%m/%d/%Y", "%d/%m/%Y", "%m-%d-%Y", "%d-%m-%Y"]


# ---------------------------------------------------------------------------
# Cleaning one value
# ---------------------------------------------------------------------------
# Each function takes a raw value and returns the cleaned value. When a value
# cannot be fixed safely it is returned unchanged (apart from extra spaces),
# so the validator rejects it with its original value.

def clean_name(value):
    """'  JOSEPH ' -> 'Joseph'."""
    return value.strip().title()


def clean_status(value):
    """' SUSPENDED ' -> 'suspended'."""
    return value.strip().lower()


def clean_phone(value):
    """
    Any layout of a 10-digit number -> XXX-XXX-XXXX, e.g.
    '(796) 800-5240' -> '796-800-5240', '+1-466-378-1509' -> '466-378-1509'.
    Values with letters or the wrong number of digits are left unchanged.
    """
    value = value.strip()
    if any(char.isalpha() for char in value):
        return value
    digits = re.sub(r"\D", "", value)       # keep only the digits
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]                 # drop the US country code
    if len(digits) != 10:
        return value
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:]}"


def clean_date(value):
    """
    A date in any layout in DATE_FORMATS -> YYYY-MM-DD, but only if exactly
    one layout gives a real date. 'March 25, 1972' -> '1972-03-25';
    '03/04/2020' (3 April or 4 March?) and '2024-02-30' are left unchanged.
    """
    value = value.strip()
    readings = set()
    for date_format in DATE_FORMATS:
        try:
            readings.add(datetime.strptime(value, date_format).strftime(config.DATE_FORMAT))
        except ValueError:
            pass  # not a real date in this layout
    if len(readings) == 1:
        return readings.pop()
    return value


# Which cleaning function each column gets. Every other column only has
# extra spaces removed.
COLUMN_CLEANERS = {
    "first_name": clean_name,
    "last_name": clean_name,
    "phone": clean_phone,
    "date_of_birth": clean_date,
    "account_status": clean_status,
    "created_date": clean_date,
}


# ---------------------------------------------------------------------------
# Cleaning the whole table
# ---------------------------------------------------------------------------

def standardize(raw):
    """
    Apply the cleaning functions to every column of a raw table (loaded as
    text). Returns the standardised table and a DataFrame of every value
    that changed: row, column, before, after.
    """
    cleaned = raw.copy()
    for column in raw.columns:
        cleaner = COLUMN_CLEANERS.get(column, str.strip)
        cleaned[column] = raw[column].map(cleaner)

    changes = []
    for column in raw.columns:
        changed_rows = raw.index[raw[column] != cleaned[column]]
        for row in changed_rows:
            changes.append({"row": row, "column": column,
                            "before": raw.at[row, column], "after": cleaned.at[row, column]})
    return cleaned, pd.DataFrame(changes, columns=["row", "column", "before", "after"])


def split_valid_and_rejected(raw, cleaned):
    """
    Validate the standardised table and split it in two.

    Returns:
      valid    - standardised rows that pass every rule
      rejected - the ORIGINAL raw values of every other row, plus its line
                 number in the raw file and the reasons it was rejected
      failures - the validator's failures, one row per failed rule
    """
    failures = validate_customers(cleaned.mask(cleaned.apply(is_blank)))
    rejected_rows = failures["row"].unique()

    reasons = failures.groupby("row").apply(
        lambda group: "; ".join(f"{f.column} {f.rule}" for f in group.itertuples()),
        include_groups=False,
    )
    rejected = raw.loc[rejected_rows].copy()
    rejected.insert(0, "source_line", rejected.index + 2)   # line 1 is the header
    rejected["rejection_reasons"] = reasons

    valid = cleaned.drop(index=rejected_rows)
    return valid, rejected.sort_values("source_line"), failures


def check_cleaned_file(path):
    """
    Confirm the saved cleaned file is fixed: re-run the validator, and check
    that every column now loads with the expected type.
    Returns (number of validation failures, number of wrong types).
    """
    failures = validate_customers(load_for_validation(path))
    date_columns = [c for c, t in config.EXPECTED_TYPES.items() if t == "datetime"]
    typed = pd.read_csv(path, parse_dates=date_columns, date_format=config.DATE_FORMAT)
    types_ = check_data_types(typed, config.EXPECTED_TYPES)
    return len(failures), int((~types_["is_correct"]).sum())


# ---------------------------------------------------------------------------
# The cleaning log
# ---------------------------------------------------------------------------

STRATEGY = [
    "Only values with exactly one correct form were changed:",
    "  - names: extra spaces removed, Title Case",
    "  - phone: any layout of a 10-digit number -> XXX-XXX-XXXX",
    "  - dates: other layouts -> YYYY-MM-DD, only if just one reading is a real date",
    "  - account_status: extra spaces removed, lower case",
    "  - all other columns: extra spaces removed",
    "",
    "Missing values and values that could not be fixed without guessing were",
    "not filled in or invented. Rows containing them were quarantined: moved",
    "to data/processed/customers_rejected.csv, with their original values and",
    "the reasons, so they can be corrected at the source. Both rows of each",
    "duplicate customer_id pair were quarantined, because it is not possible",
    "to tell which of the two has the wrong ID.",
]


def build_log_lines(raw, valid, rejected, changes, post_check):
    kept_changes = changes[changes["row"].isin(valid.index)]
    validation_failures, wrong_types = post_check

    lines = section("1. Strategy")
    lines += STRATEGY

    lines += section("2. Summary")
    lines.append(f"Rows in raw file:       {len(raw)}")
    lines.append(f"Rows in cleaned file:   {len(valid)} ({100 * len(valid) / len(raw):.1f}%)")
    lines.append(f"Rows quarantined:       {len(rejected)} ({100 * len(rejected) / len(raw):.1f}%)")
    lines.append(f"Values changed in kept rows: {len(kept_changes)}")
    lines.append("")
    counts = kept_changes["column"].value_counts()
    lines += format_table(["Column", "Values changed"],
                          [[col, counts.get(col, 0)] for col in raw.columns if counts.get(col, 0)])

    lines += section("3. Post-cleaning validation")
    lines.append(f"Validator re-run on {CLEANED_PATH.relative_to(config.PROJECT_ROOT).as_posix()}:")
    lines.append(f"  Validation failures: {validation_failures}")
    lines.append(f"  Columns with the wrong data type: {wrong_types} of {len(config.EXPECTED_TYPES)}")
    passed = validation_failures == 0 and wrong_types == 0
    lines.append(f"  RESULT: {'PASSED' if passed else 'FAILED'}")

    lines += section("4. Values changed (rows kept in the cleaned file)")
    lines.append("Line numbers refer to the raw file (line 1 is the header).")
    lines.append("")
    lines += format_table(
        ["Line", "customer_id", "Column", "Before", "After"],
        [[c.row + 2, raw.at[c.row, "customer_id"], c.column, repr(c.before), repr(c.after)]
         for c in kept_changes.sort_values(["row", "column"]).itertuples()],
    )

    lines += section("5. Rows quarantined")
    lines.append("Reasons are the validation rules each row still failed after standardising.")
    for row in rejected.itertuples():
        lines.append("")
        lines.append(f"Line {row.source_line} (customer_id {row.customer_id}):")
        for reason in row.rejection_reasons.split("; "):
            lines.append(f"  - {reason}")
    return lines


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_cleaning(input_path=config.RAW_DATA_PATH,
                 log_path=config.REPORTS_DIR / "cleaning_log.txt"):
    """Clean a customer file, save the outputs and the log. Returns (valid, rejected)."""
    raw = load_csv_as_text(input_path)
    cleaned, changes = standardize(raw)
    valid, rejected, _ = split_valid_and_rejected(raw, cleaned)

    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    valid.to_csv(CLEANED_PATH, index=False)
    rejected.to_csv(REJECTED_PATH, index=False)

    post_check = check_cleaned_file(CLEANED_PATH)
    write_report(log_path, "CLEANING LOG",
                 build_log_lines(raw, valid, rejected, changes, post_check),
                 source=input_path.relative_to(config.PROJECT_ROOT).as_posix())
    return valid, rejected


if __name__ == "__main__":
    valid, rejected = run_cleaning()
    print(f"Cleaned: {len(valid)} rows -> {CLEANED_PATH.relative_to(config.PROJECT_ROOT)}")
    print(f"Quarantined: {len(rejected)} rows -> {REJECTED_PATH.relative_to(config.PROJECT_ROOT)}")
    print("Details in reports/cleaning_log.txt")
