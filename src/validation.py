"""
Part 3: data validator.

Defines the validation rules from the project brief as a Pandera schema,
checks a customer file against them, and writes every failure (row, column,
rule and value) to a report.

The same validator runs on the raw data here, and again on the cleaned data
in Part 4 to confirm the fixes.

Run from the project root:
    python src/validation.py
"""

from datetime import date

import pandas as pd
import pandera.pandas as pa

import config
from utils import format_table, is_blank, section, write_report


# ---------------------------------------------------------------------------
# Checks that need more than one line of logic
# ---------------------------------------------------------------------------
# Each takes a column (a Series) and returns True/False for every value.
# Values that are not valid dates or numbers return True here, because a
# separate check already reports them; this avoids reporting one bad value
# under several rules.

def parse_dates(series):
    """YYYY-MM-DD text to dates; anything else (e.g. 2024-02-30) becomes NaT."""
    return pd.to_datetime(series, format=config.DATE_FORMAT, errors="coerce")


def is_valid_date(series):
    return parse_dates(series).notna()


def is_realistic_birth_date(series):
    """Age between 0 and MAX_AGE_YEARS today, so not in the future either."""
    births = parse_dates(series)
    ages = (pd.Timestamp(date.today()) - births).dt.days / 365.25
    return births.isna() | ages.between(0, config.MAX_AGE_YEARS)


def is_not_in_future(series):
    dates = parse_dates(series)
    return dates.isna() | (dates <= pd.Timestamp(date.today()))


def is_number(series):
    return pd.to_numeric(series, errors="coerce").notna()


def is_income_in_range(series):
    numbers = pd.to_numeric(series, errors="coerce")
    return numbers.isna() | numbers.between(config.MIN_INCOME, config.MAX_INCOME)


# ---------------------------------------------------------------------------
# The schema: the rule table from the project brief
# ---------------------------------------------------------------------------
# Every column is checked as text, exactly as it appears in the CSV file, so
# each failure shows the original value. nullable=False means a value must
# be present (blank values are turned into "missing" when the file is loaded).

def name_column():
    """first_name and last_name share the same rules."""
    return pa.Column(str, nullable=False, checks=[
        pa.Check.str_length(config.NAME_MIN_LENGTH, config.NAME_MAX_LENGTH,
                            error=f"must be {config.NAME_MIN_LENGTH}-{config.NAME_MAX_LENGTH} characters"),
        pa.Check.str_matches(config.NAME_PATTERN, error="must contain letters only"),
    ])


CUSTOMER_SCHEMA = pa.DataFrameSchema(
    columns={
        "customer_id": pa.Column(str, nullable=False, unique=True, report_duplicates="all", checks=[
            pa.Check.str_matches(r"^[1-9]\d*$", error="must be a positive whole number"),
        ]),
        "first_name": name_column(),
        "last_name": name_column(),
        "email": pa.Column(str, nullable=False, checks=[
            pa.Check.str_matches(config.EMAIL_PATTERN, error="must be a valid email address"),
        ]),
        "phone": pa.Column(str, nullable=False, checks=[
            pa.Check.str_matches(config.PHONE_PATTERN, error="must be in format XXX-XXX-XXXX"),
        ]),
        "date_of_birth": pa.Column(str, nullable=False, checks=[
            pa.Check(is_valid_date, error="must be a real date in format YYYY-MM-DD"),
            pa.Check(is_realistic_birth_date,
                     error=f"must give an age between 0 and {config.MAX_AGE_YEARS}"),
        ]),
        "address": pa.Column(str, nullable=False, checks=[
            pa.Check.str_length(config.ADDRESS_MIN_LENGTH, config.ADDRESS_MAX_LENGTH,
                                error=f"must be {config.ADDRESS_MIN_LENGTH}-"
                                      f"{config.ADDRESS_MAX_LENGTH} characters"),
        ]),
        "income": pa.Column(str, nullable=False, checks=[
            pa.Check(is_number, error="must be a number"),
            pa.Check(is_income_in_range, error="must be between 0 and 10,000,000"),
        ]),
        "account_status": pa.Column(str, nullable=False, checks=[
            pa.Check.isin(config.VALID_ACCOUNT_STATUSES,
                          error="must be one of: " + ", ".join(config.VALID_ACCOUNT_STATUSES)),
        ]),
        "created_date": pa.Column(str, nullable=False, checks=[
            pa.Check(is_valid_date, error="must be a real date in format YYYY-MM-DD"),
            pa.Check(is_not_in_future, error="must not be in the future"),
        ]),
    },
    strict=True,  # an unexpected extra column is also a failure
)

# Pandera's own names for its built-in checks, translated for the report
PANDERA_CHECK_NAMES = {
    "not_nullable": "must not be empty",
    "field_uniqueness": "must be unique",
}

# The rules as listed in the report (two come from Part 1, not the brief)
RULES = [
    ["customer_id", "Integer", "Unique, positive"],
    ["first_name", "String", "Non-empty, 2-50 characters, letters only"],
    ["last_name", "String", "Non-empty, 2-50 characters, letters only"],
    ["email", "String", "Valid email format"],
    ["phone", "String", "Format XXX-XXX-XXXX"],
    ["date_of_birth", "Date", "Real date, YYYY-MM-DD; age 0-150 *"],
    ["address", "String", "Non-empty, 10-200 characters"],
    ["income", "Numeric", "Number between 0 and 10,000,000"],
    ["account_status", "String", "One of: active, inactive, suspended"],
    ["created_date", "Date", "Real date, YYYY-MM-DD; not in the future *"],
]


# ---------------------------------------------------------------------------
# Running the validator
# ---------------------------------------------------------------------------

def load_for_validation(path):
    """
    Load a customer file as text, with empty or space-only values marked as
    missing, so that Pandera's nullable check can report them.
    Values such as "N/A" are kept as text: they are checked by the rules.
    """
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return df.mask(df.apply(is_blank))


def validate_customers(df):
    """
    Check a DataFrame against CUSTOMER_SCHEMA, collecting every failure
    (lazy=True) instead of stopping at the first one.

    Returns a DataFrame with one row per failure:
    row (the DataFrame index), column, rule, value.
    It is empty when the data passes every rule.
    """
    try:
        CUSTOMER_SCHEMA.validate(df, lazy=True)
    except pa.errors.SchemaErrors as errors:
        cases = errors.failure_cases
        return pd.DataFrame({
            "row": cases["index"],
            "column": cases["column"],
            "rule": cases["check"].replace(PANDERA_CHECK_NAMES),
            "value": cases["failure_case"],
        }).sort_values(["row", "column"]).reset_index(drop=True)

    return pd.DataFrame(columns=["row", "column", "rule", "value"])


def build_report_lines(df, failures):
    """The body of the validation results report, as a list of text lines."""
    failed_rows = failures["row"].nunique()
    passed_rows = len(df) - failed_rows

    lines = section("1. Rules")
    lines += format_table(["Column", "Type", "Rule"], RULES)
    lines.append("")
    lines.append("* The age and future-date rules are additions found during profiling")
    lines.append("  (Part 1); the rest come from the project brief.")

    lines += section("2. Summary")
    lines.append(f"Rows checked:           {len(df)}")
    lines.append(f"Rows passing all rules: {passed_rows} ({100 * passed_rows / len(df):.1f}%)")
    lines.append(f"Rows with failures:     {failed_rows} ({100 * failed_rows / len(df):.1f}%)")
    lines.append(f"Total failures:         {len(failures)}")

    if failures.empty:
        lines.append("")
        lines.append("RESULT: PASSED. Every row meets every rule.")
        return lines

    lines.append("")
    lines.append("RESULT: FAILED.")

    lines += section("3. Failures by column and rule")
    rows = []
    for column in df.columns:  # keep the file's column order
        column_failures = failures[failures["column"] == column]
        for rule, count in column_failures["rule"].value_counts(sort=False).items():
            rows.append([column, rule, count])
    lines += format_table(["Column", "Rule", "Failures"], rows)

    lines += section("4. Failures by row")
    lines.append("Line numbers refer to the CSV file (line 1 is the header).")
    for row, group in failures.groupby("row"):
        lines.append("")
        lines.append(f"Line {row + 2} (customer_id {df.at[row, 'customer_id']}):")
        for failure in group.itertuples():
            value = "(empty)" if pd.isna(failure.value) else repr(failure.value)
            lines.append(f"  - {failure.column}: {failure.rule}. Value: {value}")
    return lines


def run_validation(input_path=config.RAW_DATA_PATH,
                   report_path=config.REPORTS_DIR / "validation_results.txt"):
    """Validate a customer file and write the results report. Returns the failures."""
    df = load_for_validation(input_path)
    failures = validate_customers(df)
    write_report(report_path, "VALIDATION RESULTS", build_report_lines(df, failures),
                 source=input_path.relative_to(config.PROJECT_ROOT).as_posix())
    return failures


if __name__ == "__main__":
    failures = run_validation()
    print(f"{len(failures)} failures in {failures['row'].nunique()} rows. "
          f"Details in reports/validation_results.txt")
