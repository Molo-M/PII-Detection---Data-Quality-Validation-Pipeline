"""
Airflow DAG for the PII detection and data quality pipeline.

Runs the same stages as src/pipeline.py, but as separate Airflow tasks:

    load >> clean >> validate >> detect_pii >> mask >> report

Each task calls one stage function from src/pipeline.py, so the data logic
lives in one place and the script and the DAG cannot drift apart. Tasks pass
data to each other through the files each stage saves, and pass their small
dictionaries of numbers through XCom for the final report.

Failed tasks are retried; if a task still fails after its retries, Airflow
calls alerts.notify_task_failure, which sends an email.
"""

import sys
from datetime import datetime, timedelta
from pathlib import Path

from airflow.sdk import Param, dag, get_current_context, task

# This file is in <project>/dags/, so the project root is one level up.
# Adding src/ to the import path lets the tasks import our modules.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from alerts import notify_task_failure  # noqa: E402  (needs the path above)

STAGE_TASKS = ["load", "clean", "validate", "detect_pii", "mask"]


def input_path():
    """
    The raw file for this run, from the DAG's 'input_file' param (a path
    relative to the project root). It can be changed in the UI when
    triggering a run, e.g. to a missing file to test failure handling.
    """
    return PROJECT_ROOT / get_current_context()["params"]["input_file"]


default_args = {
    "owner": "data-engineering",
    "retries": 2,                            # try each task up to 3 times in total
    "retry_delay": timedelta(seconds=30),    # wait between attempts
    "on_failure_callback": notify_task_failure,  # email when retries run out
}


@dag(
    dag_id="pii_data_quality_pipeline",
    description="Clean, validate, detect PII in and mask the customer data",
    schedule="@daily",
    start_date=datetime(2026, 12, 1),
    catchup=False,           # do not run for every missed day since start_date
    default_args=default_args,
    tags=["data-quality", "pii"],
    params={
        "input_file": Param("data/raw/customers_raw.csv", type="string",
                            description="Raw customer CSV, relative to the project folder"),
    },
)
def pii_data_quality_pipeline():
    """
    Clean, validate, detect PII in and mask the raw customer file, then
    write the execution report. Runs daily at 00:00 UTC (02:00 SAST).
    """
    # The modules are imported inside each task, not at the top of the file.
    # Airflow re-reads DAG files every few seconds, so heavy imports (pandas,
    # pandera) at the top would slow that down for no benefit.

    @task
    def load():
        """Check the raw file exists, has rows and has every expected column."""
        import pipeline
        return pipeline.stage_load(input_path())

    @task
    def clean():
        """Standardise values, save the cleaned rows and quarantine the rest."""
        import pipeline
        return pipeline.stage_clean(input_path())

    @task
    def validate():
        """Validate the raw and cleaned data; fail if the cleaned data has any failures."""
        import pipeline
        return pipeline.stage_validate(input_path())

    @task
    def detect_pii():
        """Count the PII in each column and scan for emails and phone numbers."""
        import pipeline
        return pipeline.stage_detect_pii(input_path())

    @task
    def mask():
        """Mask the PII and save the file; fail (and delete it) if anything leaks."""
        import pipeline
        return pipeline.stage_mask(input_path())

    # trigger_rule="all_done": run even if an earlier task failed, so a
    # failed run still gets an execution report saying what happened.
    # No retries and no email: the failed stage has already sent one.
    @task(trigger_rule="all_done", retries=0, on_failure_callback=None)
    def report():
        """
        Collect each stage's numbers from XCom and write the execution report.
        A stage with no XCom value failed or was skipped. Fails at the end if
        any stage did not complete, so the run is marked as failed.
        """
        import pipeline

        context = get_current_context()
        task_instance = context["ti"]
        stage_results = []
        for task_id in STAGE_TASKS:
            metrics = task_instance.xcom_pull(task_ids=task_id)
            if metrics:
                stage_results.append({"name": task_id, "status": "SUCCESS", "metrics": metrics})
            else:
                stage_results.append({"name": task_id, "status": "NOT COMPLETED",
                                      "error": "failed or skipped; see its log in the Airflow UI"})

        # Report times in local time, like the script does
        started = context["dag_run"].start_date.astimezone().replace(tzinfo=None)
        pipeline.write_execution_report(input_path(), started, stage_results)

        if any(r["status"] != "SUCCESS" for r in stage_results):
            raise RuntimeError("Pipeline did not complete; see pipeline_execution_report.txt")

    load() >> clean() >> validate() >> detect_pii() >> mask() >> report()


pii_data_quality_pipeline()