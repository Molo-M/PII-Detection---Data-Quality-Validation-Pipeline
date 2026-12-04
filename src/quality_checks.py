"""
Part 1: reusable data quality checks.

The six checks from the project brief, written so they can be applied to
any table: each function takes the data plus the column and rule to check,
and returns its findings as data (a DataFrame or Series), never as text.
The rules for *this* dataset live in config.py, and run_quality_checks()
applies them.

The interpretation of what the findings mean for this dataset is in
reports/data_quality_report.txt; the exploration that led to it is in
notebooks/01_data_exploration.ipynb.

Run from the project root for a quick summary:
    python src/quality_checks.py
"""

from datetime import date

import pandas as pd
from pandas.api import types

import config
from utils import format_table, load_csv_as_text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def non_blank(series):
    """The values of a column that are not missing, empty or only spaces."""
    values = series.dropna().astype(str)
    return values[values.str.strip() != ""]


# Functions that test whether a pandas column type matches an expected type
TYPE_TESTS = {
    "integer": types.is_integer_dtype,
    "numeric": types.is_numeric_dtype,
    "datetime": types.is_datetime64_any_dtype,
    "string": lambda dtype: types.is_string_dtype(dtype) or types.is_object_dtype(dtype),
}


# ---------------------------------------------------------------------------
# 1. Completeness
# ---------------------------------------------------------------------------

def check_completeness(df):
    """
    Count missing values in every column. A value is missing when it is
    empty, only spaces, or NaN.

    Returns a DataFrame with one row per column:
    column, missing_count, missing_percent.
    """
    missing = df.isna() | df.apply(lambda col: col.astype(str).str.strip() == "")
    return pd.DataFrame({
        "column": df.columns,
        "missing_count": missing.sum().values,
        "missing_percent": (100 * missing.mean()).round(1).values,
    })


# ---------------------------------------------------------------------------
# 2. Data types
# ---------------------------------------------------------------------------

def check_data_types(df, expected_types):
    """
    Compare the type pandas gave each column with the expected type.

    df should be loaded with pandas' normal type guessing, plus parse_dates
    for the date columns: read_csv never converts dates unless asked to, so
    asking is the only way to find out whether a column holds valid dates.
    expected_types maps column names to "integer", "numeric", "string" or
    "datetime".

    Returns a DataFrame: column, expected, actual, is_correct.
    """
    rows = []
    for column, expected in expected_types.items():
        actual = df[column].dtype
        rows.append({
            "column": column,
            "expected": expected,
            "actual": str(actual),
            "is_correct": TYPE_TESTS[expected](actual),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 3. Format issues
# ---------------------------------------------------------------------------

def find_nonstandard_format(series, pattern):
    """
    Find values that do not match a standard format, given as a regular
    expression (e.g. config.PHONE_PATTERN for XXX-XXX-XXXX).
    Missing values are ignored; check_completeness() reports those.

    Returns the offending values, keeping their original row index.
    """
    values = non_blank(series)
    return values[~values.str.fullmatch(pattern)]


# ---------------------------------------------------------------------------
# 4. Uniqueness
# ---------------------------------------------------------------------------

def find_duplicates(df, column):
    """
    Find every row whose value in `column` also appears in another row.
    All rows involved are returned (not only the second occurrence),
    sorted so that rows sharing a value sit together.
    """
    duplicated = df[column].duplicated(keep=False)
    return df[duplicated].sort_values(column)


# ---------------------------------------------------------------------------
# 5. Invalid values
# ---------------------------------------------------------------------------

def find_invalid_dates(series, date_format=config.DATE_FORMAT):
    """
    Find values that are not real dates in the given format: text such as
    "invalid_date", other formats such as "March 25, 1972", and impossible
    dates such as "2024-02-30". Missing values are ignored.

    Returns the offending values, keeping their original row index.
    """
    values = non_blank(series)
    parsed = pd.to_datetime(values, format=date_format, errors="coerce")
    return values[parsed.isna()]


def find_out_of_range(series, min_value=None, max_value=None):
    """
    Find numbers below min_value or above max_value (either limit can be
    left out). Missing and non-numeric values are ignored.

    Returns the offending values, keeping their original row index.
    """
    numbers = pd.to_numeric(series, errors="coerce")
    outside = pd.Series(False, index=series.index)
    if min_value is not None:
        outside |= numbers < min_value
    if max_value is not None:
        outside |= numbers > max_value
    return series[outside]


def find_unrealistic_ages(series, max_age, reference_date=None,
                          date_format=config.DATE_FORMAT):
    """
    Find dates of birth that give an age above max_age, or that are in the
    future (a negative age). Ages are measured at reference_date, which
    defaults to today. Values that are not valid dates are ignored here;
    find_invalid_dates() reports those.

    Returns a DataFrame: date_of_birth, age (in whole years).
    """
    reference = pd.Timestamp(reference_date or date.today())
    births = pd.to_datetime(series, format=date_format, errors="coerce")
    ages = (reference - births).dt.days / 365.25
    unrealistic = (ages > max_age) | (ages < 0)
    return pd.DataFrame({
        "date_of_birth": series[unrealistic],
        "age": ages[unrealistic].round().astype(int),
    })


# ---------------------------------------------------------------------------
# 6. Categorical validity
# ---------------------------------------------------------------------------

def find_invalid_categories(series, allowed_values):
    """
    Find values that are not exactly one of the allowed values. The match
    is exact, so "ACTIVE" and " active " count as invalid: they would break
    any code that compares against "active".

    Returns the offending values, keeping their original row index.
    """
    return series[~series.isin(allowed_values)]


# ---------------------------------------------------------------------------
# Applying the checks to the customer dataset
# ---------------------------------------------------------------------------

def run_quality_checks(path=config.RAW_DATA_PATH):
    """
    Run all six checks on a customer file, using the rules in config.py.
    Returns a dictionary of results, one entry per check.
    """
    df = load_csv_as_text(path)        # raw values, for most checks

    # pandas' type guesses, for the type check. A date column only becomes a
    # date type if every value in it is a valid YYYY-MM-DD date.
    date_columns = [c for c, t in config.EXPECTED_TYPES.items() if t == "datetime"]
    df_typed = pd.read_csv(path, parse_dates=date_columns, date_format=config.DATE_FORMAT)

    return {
        "completeness": check_completeness(df),
        "data_types": check_data_types(df_typed, config.EXPECTED_TYPES),
        "nonstandard_phones": find_nonstandard_format(df["phone"], config.PHONE_PATTERN),
        "nonstandard_birth_dates": find_nonstandard_format(df["date_of_birth"], config.DATE_PATTERN),
        "nonstandard_created_dates": find_nonstandard_format(df["created_date"], config.DATE_PATTERN),
        "duplicate_ids": find_duplicates(df, "customer_id"),
        "invalid_birth_dates": find_invalid_dates(df["date_of_birth"]),
        "invalid_created_dates": find_invalid_dates(df["created_date"]),
        "negative_incomes": find_out_of_range(df["income"], min_value=config.MIN_INCOME),
        "unrealistic_ages": find_unrealistic_ages(df["date_of_birth"], config.MAX_AGE_YEARS),
        "invalid_statuses": find_invalid_categories(df["account_status"],
                                                    config.VALID_ACCOUNT_STATUSES),
    }


def summarize(results):
    """Turn the results of run_quality_checks() into a short list of text lines."""
    completeness = results["completeness"]
    types_ = results["data_types"]

    rows = [
        ["Columns with missing values",
         (completeness["missing_count"] > 0).sum()],
        ["Columns with the wrong data type",
         (~types_["is_correct"]).sum()],
        ["Non-standard phone numbers", len(results["nonstandard_phones"])],
        ["Non-standard date_of_birth formats", len(results["nonstandard_birth_dates"])],
        ["Non-standard created_date formats", len(results["nonstandard_created_dates"])],
        ["Rows sharing a customer_id", len(results["duplicate_ids"])],
        ["Invalid dates of birth", len(results["invalid_birth_dates"])],
        ["Invalid created dates", len(results["invalid_created_dates"])],
        ["Negative incomes", len(results["negative_incomes"])],
        ["Ages over 150 or in the future", len(results["unrealistic_ages"])],
        ["Invalid account_status values", len(results["invalid_statuses"])],
    ]
    return format_table(["Check", "Issues found"], rows)


if __name__ == "__main__":
    results = run_quality_checks()
    print("\n".join(summarize(results)))