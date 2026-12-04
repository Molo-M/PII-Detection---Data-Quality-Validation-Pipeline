"""
Part 5: mask PII before the data is shared.

Applies the masking rules from the project brief to the CLEANED data:
    first_name / last_name  John            -> J***
    email                   john.doe@x.com  -> j***@x.com
    phone                   555-123-4567    -> ***-***-4567
    address                 (anything)      -> [MASKED ADDRESS]
    date_of_birth           1985-03-15      -> 1985-**-**

The rules slice text by position (first letter, last 4 digits, first 4
characters), so they rely on the input being cleaned and validated: every
phone is XXX-XXX-XXXX and every date YYYY-MM-DD. Do not run this on raw data.

Saves customers_masked.csv and masked_sample.txt (a before/after comparison).
notebooks/04_masking_exploration.ipynb checks how identifiable customers
remain after masking.

Run from the project root:
    python src/masking.py
"""

import pandas as pd

import config
from pii_detection import scan_for_contact_details
from utils import format_table, section, write_report

CLEANED_PATH = config.PROCESSED_DIR / "customers_cleaned.csv"
MASKED_PATH = config.PROCESSED_DIR / "customers_masked.csv"

# How many customers to show in the before/after sample
SAMPLE_SIZE = 5


# ---------------------------------------------------------------------------
# Masking one value
# ---------------------------------------------------------------------------

def mask_name(name):
    """'John' -> 'J***'"""
    return name[0] + "***"


def mask_email(email):
    """'john.doe@gmail.com' -> 'j***@gmail.com'"""
    local_part, domain = email.split("@", 1)
    return f"{local_part[0]}***@{domain}"


def mask_phone(phone):
    """'555-123-4567' -> '***-***-4567'"""
    return "***-***-" + phone[-4:]


def mask_address(address):
    """Any address -> '[MASKED ADDRESS]'"""
    return "[MASKED ADDRESS]"


def mask_date_of_birth(date_of_birth):
    """'1985-03-15' -> '1985-**-**'"""
    return date_of_birth[:4] + "-**-**"


# Which masking function each PII column gets. Other columns are kept as
# they are: customer_id (needed to link back to the source), income,
# account_status and created_date are not masked by the brief's rules.
MASKING_RULES = {
    "first_name": mask_name,
    "last_name": mask_name,
    "email": mask_email,
    "phone": mask_phone,
    "address": mask_address,
    "date_of_birth": mask_date_of_birth,
}


def mask_customers(df):
    """Return a copy of the cleaned table with every PII column masked."""
    masked = df.copy()
    for column, mask in MASKING_RULES.items():
        masked[column] = df[column].map(mask)
    return masked


# ---------------------------------------------------------------------------
# The before/after sample
# ---------------------------------------------------------------------------

def build_sample_lines(original, masked):
    lines = section("1. Masking rules")
    lines += format_table(
        ["Column", "Rule", "Example"],
        [["first_name, last_name", "First letter + ***", "John -> J***"],
         ["email", "First letter + ***@domain", "john.doe@gmail.com -> j***@gmail.com"],
         ["phone", "Last 4 digits only", "555-123-4567 -> ***-***-4567"],
         ["address", "Replaced entirely", "-> [MASKED ADDRESS]"],
         ["date_of_birth", "Year only", "1985-03-15 -> 1985-**-**"],
         ["all other columns", "Not masked",
          "customer_id, income, account_status, created_date"]],
    )

    lines += section("2. Before and after")
    lines.append(f"The first {SAMPLE_SIZE} customers in the cleaned file.")
    lines.append("Note: the 'Before' column shows real PII, so this file must be handled")
    lines.append("like the raw data, not shared like the masked file.")
    for row in original.index[:SAMPLE_SIZE]:
        lines.append("")
        lines.append(f"customer_id {original.at[row, 'customer_id']}")
        lines += ["  " + line for line in format_table(
            ["Column", "Before", "After"],
            [[col, original.at[row, col], masked.at[row, col]] for col in original.columns],
        )]

    # Check the masked file with the Part 2 detection regexes
    found = scan_for_contact_details(masked)
    emails_left = int(found["emails_found"].sum())
    phones_left = int(found["phones_found"].sum())
    lines += section("3. Verification")
    lines.append(f"Rows masked: {len(masked)}")
    lines.append("The Part 2 PII detection regexes were run on every column of the")
    lines.append("masked file:")
    lines.append(f"  Full email addresses found: {emails_left}")
    lines.append(f"  Full phone numbers found:   {phones_left}")
    passed = emails_left == 0 and phones_left == 0
    lines.append(f"  RESULT: {'PASSED' if passed else 'FAILED'}")
    return lines


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def run_masking(input_path=CLEANED_PATH,
                sample_path=config.REPORTS_DIR / "masked_sample.txt"):
    """Mask the cleaned file, save customers_masked.csv and the sample. Returns the masked table."""
    original = pd.read_csv(input_path, dtype=str, keep_default_na=False)
    masked = mask_customers(original)

    masked.to_csv(MASKED_PATH, index=False)
    write_report(sample_path, "MASKED SAMPLE", build_sample_lines(original, masked),
                 source=input_path.relative_to(config.PROJECT_ROOT).as_posix())
    return masked


if __name__ == "__main__":
    masked = run_masking()
    print(f"Masked {len(masked)} rows -> {MASKED_PATH.relative_to(config.PROJECT_ROOT)}")
    print("Before/after sample in reports/masked_sample.txt")
