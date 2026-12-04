"""
Part 6: the end-to-end pipeline.

Runs every step in order, with logging and error handling:

    Load -> Clean -> Validate -> Detect PII -> Mask -> Report

"Save" happens inside the steps that produce files: Clean saves the cleaned
and quarantined data, Mask saves the masked data. Each step reads its input
from the files the previous step saved, which is also how the Airflow DAG
(dags/pii_pipeline_dag.py) runs the same functions as separate tasks.

If a step fails, the error and its full traceback go to the log, the
remaining steps are skipped, the execution report is still written, and
the script exits with code 1.

Run from the project root:
    python src/pipeline.py
    python src/pipeline.py --input path/to/other_file.csv
"""

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd

import config
from cleaning import CLEANED_PATH, REJECTED_PATH, run_cleaning
from masking import MASKED_PATH, run_masking
from pii_detection import run_pii_detection, scan_for_contact_details
from quality_checks import check_completeness
from utils import format_table, load_csv_as_text, section, write_report
from validation import load_for_validation, run_validation, validate_customers

logger = logging.getLogger("pii_pipeline")

REPORT_PATH = config.REPORTS_DIR / "pipeline_execution_report.txt"
LOG_PATH = config.LOGS_DIR / "pipeline.log"


# ---------------------------------------------------------------------------
# The stages
# ---------------------------------------------------------------------------
# Each stage does one job and returns a small dictionary of numbers for the
# report. A stage raises an exception if something is wrong; it never
# returns quietly with bad data, so later stages cannot run on it.

def stage_load(input_path):
    """Check the raw file exists, is not empty, and has the expected columns."""
    if not input_path.exists():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    df = load_csv_as_text(input_path)
    if df.empty:
        raise ValueError("Input file has no rows")

    missing_columns = [c for c in config.EXPECTED_COLUMNS if c not in df.columns]
    if missing_columns:
        raise ValueError(f"Input file is missing columns: {missing_columns}")

    missing_values = int(check_completeness(df)["missing_count"].sum())
    logger.info("Loaded %d rows, %d columns, %d missing values",
                len(df), len(df.columns), missing_values)
    return {"rows": len(df), "columns": len(df.columns), "missing_values": missing_values}


def stage_clean(input_path):
    """Standardise values, quarantine rows that cannot be fixed, save both files."""
    valid, rejected = run_cleaning(input_path)
    logger.info("Kept %d rows, quarantined %d rows", len(valid), len(rejected))
    return {"rows_cleaned": len(valid), "rows_quarantined": len(rejected)}


def stage_validate(input_path):
    """
    Record the raw data's validation failures (validation_results.txt), then
    check the cleaned file passes every rule. This is a quality gate: if the
    cleaned file fails, the pipeline stops before any data is masked and shared.
    """
    raw_failures = run_validation(input_path)
    cleaned_failures = validate_customers(load_for_validation(CLEANED_PATH))

    logger.info("Raw data: %d failures. Cleaned data: %d failures",
                len(raw_failures), len(cleaned_failures))
    if not cleaned_failures.empty:
        raise ValueError(f"Cleaned data failed validation with {len(cleaned_failures)} "
                         f"failures; pipeline stopped before masking")
    return {"raw_failures": len(raw_failures), "cleaned_failures": 0}


def stage_detect_pii(input_path):
    """Find the PII in the cleaned data, before masking it."""
    results = run_pii_detection(CLEANED_PATH)
    found = results["contact_details"]
    emails = int(found["emails_found"].sum())
    phones = int(found["phones_found"].sum())
    logger.info("PII columns: %d. Emails found: %d. Phones found: %d",
                len(results["pii_counts"]), emails, phones)
    return {"pii_columns": len(results["pii_counts"]),
            "emails_found": emails, "phones_found": phones}


def stage_mask(input_path):
    """
    Mask the cleaned data and save it. Another quality gate: if any full
    email or phone number is still detectable, the masked file is deleted
    and the pipeline fails, so unmasked PII is never left ready to share.
    """
    masked = run_masking()
    found = scan_for_contact_details(masked)
    leaks = int(found["emails_found"].sum() + found["phones_found"].sum())
    if leaks:
        MASKED_PATH.unlink()
        raise ValueError(f"{leaks} emails or phone numbers still visible after masking; "
                         f"masked file deleted")
    logger.info("Masked %d rows; no emails or phone numbers detected", len(masked))
    return {"rows_masked": len(masked)}


# ---------------------------------------------------------------------------
# The execution report
# ---------------------------------------------------------------------------

OUTPUT_FILES = [
    CLEANED_PATH,
    REJECTED_PATH,
    MASKED_PATH,
    config.REPORTS_DIR / "validation_results.txt",
    config.REPORTS_DIR / "cleaning_log.txt",
    config.REPORTS_DIR / "masked_sample.txt",
]


def describe_output(path, started):
    """
    One line describing an output file: its rows if it is a CSV, and whether
    THIS run wrote it. After a failed run, files left over from an earlier
    run are marked, so they are not mistaken for fresh results.
    """
    name = path.relative_to(config.PROJECT_ROOT).as_posix()
    if not path.exists():
        return [name, "not created"]
    if datetime.fromtimestamp(path.stat().st_mtime) < started:
        return [name, "NOT updated (left over from an earlier run)"]
    if path.suffix == ".csv":
        return [name, f"written, {len(pd.read_csv(path))} rows"]
    return [name, "written"]


def build_report_lines(input_path, started, finished, stage_results):
    succeeded = all(r["status"] == "SUCCESS" for r in stage_results)
    metrics = {}
    for result in stage_results:
        metrics.update(result.get("metrics", {}))

    lines = [
        f"Input:     {input_path.relative_to(config.PROJECT_ROOT).as_posix()}",
        f"Started:   {started:%Y-%m-%d %H:%M:%S}",
        f"Finished:  {finished:%Y-%m-%d %H:%M:%S}",
        f"Duration:  {(finished - started).total_seconds():.1f} seconds",
        f"STATUS:    {'SUCCESS' if succeeded else 'FAILED'}",
    ]

    lines += section("1. Stages")
    lines += format_table(
        ["Stage", "Status", "Seconds"],
        [[r["name"], r["status"], r.get("seconds", "-")] for r in stage_results],
    )

    if metrics:
        lines += section("2. Data summary")
        rows = [
            ["Rows in raw file", metrics.get("rows")],
            ["Missing values in raw file", metrics.get("missing_values")],
            ["Rows cleaned", metrics.get("rows_cleaned")],
            ["Rows quarantined", metrics.get("rows_quarantined")],
            ["Validation failures, raw data", metrics.get("raw_failures")],
            ["Validation failures, cleaned data", metrics.get("cleaned_failures")],
            ["PII columns", metrics.get("pii_columns")],
            ["Emails detected before masking", metrics.get("emails_found")],
            ["Phone numbers detected before masking", metrics.get("phones_found")],
            ["Rows masked", metrics.get("rows_masked")],
        ]
        lines += format_table(["Measure", "Value"],
                              [[name, value] for name, value in rows if value is not None])

    lines += section("3. Outputs")
    lines += format_table(["File", "Result"], [describe_output(p, started) for p in OUTPUT_FILES])

    errors = [r for r in stage_results if r["status"] == "FAILED"]
    if errors:
        lines += section("4. Errors")
        for result in errors:
            lines.append(f"Stage '{result['name']}' failed: {result['error']}")
        lines.append(f"Full traceback in {LOG_PATH.relative_to(config.PROJECT_ROOT).as_posix()}")
    return lines


def write_execution_report(input_path, started, stage_results):
    write_report(REPORT_PATH, "PIPELINE EXECUTION REPORT",
                 build_report_lines(input_path, started, datetime.now(), stage_results))


# ---------------------------------------------------------------------------
# Running the pipeline
# ---------------------------------------------------------------------------

def run_pipeline(input_path=config.RAW_DATA_PATH):
    """Run every stage in order. Returns True if all stages succeeded."""
    stages = [
        ("Load", stage_load),
        ("Clean", stage_clean),
        ("Validate", stage_validate),
        ("Detect PII", stage_detect_pii),
        ("Mask", stage_mask),
    ]
    started = datetime.now()
    logger.info("Pipeline started. Input: %s", input_path)

    stage_results = []
    failed = False
    for name, stage in stages:
        if failed:
            stage_results.append({"name": name, "status": "SKIPPED"})
            logger.warning("Skipping stage: %s", name)
            continue

        logger.info("Stage started: %s", name)
        start = time.perf_counter()
        try:
            metrics = stage(input_path)
        except Exception as error:
            failed = True
            # logger.exception also records the full traceback
            logger.exception("Stage failed: %s", name)
            stage_results.append({"name": name, "status": "FAILED", "error": str(error),
                                  "seconds": round(time.perf_counter() - start, 2)})
        else:
            stage_results.append({"name": name, "status": "SUCCESS", "metrics": metrics,
                                  "seconds": round(time.perf_counter() - start, 2)})
            logger.info("Stage finished: %s", name)

    write_execution_report(input_path, started, stage_results)
    logger.info("Pipeline %s. Report: %s", "failed" if failed else "succeeded",
                REPORT_PATH.relative_to(config.PROJECT_ROOT))
    return not failed


def setup_logging():
    """Send log messages to the console and to logs/pipeline.log."""
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(), logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run the PII and data quality pipeline.")
    parser.add_argument("--input", type=Path, default=config.RAW_DATA_PATH,
                        help="raw customer CSV (default: data/raw/customers_raw.csv)")
    args = parser.parse_args()

    setup_logging()
    succeeded = run_pipeline(args.input.resolve())
    sys.exit(0 if succeeded else 1)
