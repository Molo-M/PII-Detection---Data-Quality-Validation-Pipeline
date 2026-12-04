# PII Detection & Data Quality Validation Pipeline

A Python pipeline that takes a messy customer file from a fintech company, finds and fixes its data quality problems, detects the personal information (PII) it contains, and masks that information before the data is shared with analysts. Rows that can't be fixed without guessing are quarantined rather than invented. The pipeline runs daily in **Apache Airflow**, validates its own output with **Pandera**, and sends an **email alert** if a stage still fails after its retries.

```
Raw CSV → Load → Clean → Validate → Detect PII → Mask → Masked CSV
                  │          │                     │
           quarantines   quality gate:        quality gate:
           unfixable     0 failures in        no emails or phones
           rows          cleaned data         left visible
```

**Result:** of 220 raw records, 144 (65.5%) were cleaned, validated and masked, and 76 (34.5%) were quarantined with the reasons, so they can be corrected at the source.

## Project Deliverables

| Part | Deliverable | Link |
|---|---|---|
| 1 | Data quality report | [`reports/data_quality_report.txt`](reports/data_quality_report.txt) |
| 2 | PII detection report | [`reports/pii_detection_report.txt`](reports/pii_detection_report.txt) |
| 3 | Validation results | [`reports/validation_results.txt`](reports/validation_results.txt) |
| 4 | Cleaning log and cleaned data | [`reports/cleaning_log.txt`](reports/cleaning_log.txt) and [`data/processed/customers_cleaned.csv`](data/processed/customers_cleaned.csv) |
| 5 | Masked sample (before and after) and masked data | [`reports/masked_sample.txt`](reports/masked_sample.txt) and [`data/processed/customers_masked.csv`](data/processed/customers_masked.csv) |
| 6 | Pipeline execution report | [`reports/pipeline_execution_report.txt`](reports/pipeline_execution_report.txt) |
| 7 | Reflection and governance | [`reflection.md`](reflection.md) |
| – | Quarantined rows (additional) | [`data/processed/customers_rejected.csv`](data/processed/customers_rejected.csv) |
| – | Airflow DAG (orchestration) | [`dags/pii_pipeline_dag.py`](dags/pii_pipeline_dag.py) |
| – | Exploration notebooks | [`notebooks/`](notebooks/) |
| – | Unit tests | [`tests/`](tests/) |
| – | Architecture and data flow diagrams | [`docs/images/`](docs/images/) |

## Contents

1. [Architecture](#architecture)
2. [Data Flow](#data-flow)
3. [Tech Stack](#tech-stack)
4. [Project Structure](#project-structure)
5. [How the Project Was Built](#how-the-project-was-built)
6. [Setup Guide](#setup-guide)
7. [How It Works](#how-it-works)
8. [Testing](#testing)
9. [Screenshots](#screenshots)
10. [Troubleshooting](#troubleshooting)
11. [Design Decisions](#design-decisions)
12. [Possible Improvements](#possible-improvements)

---

## Architecture

![System architecture](docs/images/architecture-diagram.png)

| Component | Where it runs | Role |
|---|---|---|
| Project folder | Host machine | Code, data and reports. Shared with the Airflow container, so files written by the DAG appear on the host straight away. |
| Jupyter notebooks | Host machine | Exploration of the data, which shaped the code and the hand-written reports |
| Command line | Host machine | Runs the whole pipeline with `python src/pipeline.py`, and the tests with `pytest` |
| Apache Airflow 3.3.2 | Docker | Runs the pipeline daily as a DAG of six tasks, with retries and alerts |
| Gmail SMTP | Internet | Delivers failure alert emails |

Airflow runs in a single container in **standalone mode**: the web UI, scheduler, DAG processor and a small SQLite database all run together. This keeps the setup to one container, which suits a learning project. In production these run as separate services, with PostgreSQL as Airflow's database.

## Data Flow

![Data flow diagram](docs/images/data-flow-diagram.png)

1. **Load:** checks the raw file exists, has rows and contains all 10 expected columns.
2. **Clean:** standardises values that have exactly one correct form (names, phones, dates, account status). Every row is then checked against the validation rules: rows that pass go to `customers_cleaned.csv`, and rows that still fail go to `customers_rejected.csv` with their original values and the reasons.
3. **Validate:** runs the Pandera schema on the raw data (for the report) and on the cleaned data. The cleaned data must have **zero** failures, or the run stops.
4. **Detect PII:** counts the PII in each column and scans for emails and phone numbers with regular expressions.
5. **Mask:** masks the six PII columns and saves `customers_masked.csv`. The masked file is scanned again, and if any full email or phone number is still visible, the file is deleted and the run stops.
6. **Report:** writes `pipeline_execution_report.txt`, whether the run succeeded or failed.

If a stage fails, Airflow retries it twice, 30 seconds apart. If it still fails, an email alert is sent, the later stages are skipped, and the report records which stage failed and why.

## Tech Stack

| Tool | Purpose |
|---|---|
| Python 3.14 (host) / 3.12 (Airflow image) | All pipeline code |
| pandas 3 | Loading, cleaning and masking the data |
| Pandera | Declarative validation schema for the customer table |
| Apache Airflow 3.3.2 | Orchestration: daily schedule, retries, failure alerts |
| Docker Compose | Runs Airflow locally |
| Jupyter | Data exploration notebooks |
| pytest | Unit tests |
| Gmail SMTP | Failure alert emails |

## Project Structure

```
PII-Detection-&-Data-Quality-Validation-Pipeline/
├── Dockerfile                  # Airflow image + this project's Python packages
├── docker-compose.yml          # Runs Airflow (standalone, one container)
├── requirements.txt            # pandas, Pandera, pytest
├── pytest.ini                  # pytest settings
├── .env.example                # Template for the email alert settings
├── .gitignore
├── README.md
├── Project-Description.md      # Original project brief
├── reflection.md               # Part 7
├── data/
│   ├── raw/customers_raw.csv               # Input (synthetic data)
│   └── processed/
│       ├── customers_cleaned.csv           # Part 4: 144 rows
│       ├── customers_rejected.csv          # Quarantined: 76 rows + reasons
│       └── customers_masked.csv            # Part 5: 144 rows
├── notebooks/
│   ├── 01_data_exploration.ipynb           # Part 1 exploration
│   ├── 02_pii_exploration.ipynb            # Part 2 exploration
│   ├── 03_cleaning_exploration.ipynb       # Part 4 exploration
│   └── 04_masking_exploration.ipynb        # Part 5: re-identification risk
├── reports/
│   ├── data_quality_report.txt             # Part 1 (written by hand)
│   ├── pii_detection_report.txt            # Part 2 (written by hand)
│   ├── validation_results.txt              # Part 3 (generated)
│   ├── cleaning_log.txt                    # Part 4 (generated)
│   ├── masked_sample.txt                   # Part 5 (generated)
│   └── pipeline_execution_report.txt       # Part 6 (generated)
├── src/
│   ├── config.py               # File paths, validation rules, email settings
│   ├── utils.py                # Loading CSVs and writing text reports
│   ├── quality_checks.py       # Part 1: the checks behind the quality report
│   ├── pii_detection.py        # Part 2: PII counts and regex scans
│   ├── validation.py           # Part 3: Pandera schema and results report
│   ├── cleaning.py             # Part 4: standardise, quarantine, log
│   ├── masking.py              # Part 5: masking rules and sample
│   ├── pipeline.py             # Part 6: all stages, logging, report
│   └── alerts.py               # Email alerts through Gmail
├── dags/
│   └── pii_pipeline_dag.py     # Part 6: the pipeline as Airflow tasks
├── tests/
│   ├── test_cleaning.py        # 27 tests
│   ├── test_validation.py      # 19 tests
│   └── test_masking.py         # 11 tests
├── logs/                       # pipeline.log (not committed)
└── docs/
    └── images/                 # Diagrams and screenshots
```

## How the Project Was Built

Each part followed the same order: **explore, then code, then report**.

1. **Explore** the data in a notebook, trying things out and noting what was found.
2. **Turn the findings into clean code** in `src/`, written for this dataset and this project's rules.
3. **Write the report.** The Part 1 and Part 2 reports are analysis, so they were written by hand from the observations in the notebooks. The Part 3 to 6 reports are records of what the code did (validator output, cleaning log, masking sample, run report), so the code generates them on every run.

---

## Setup Guide

Commands are for **Windows PowerShell**. Notes for macOS and Linux are included where the commands differ.

### Prerequisites

- **Docker Desktop**, installed and running, with at least 4 GB of memory
- **Python 3.11 or newer** (developed and tested with Python 3.14)
- **Git**
- A **Gmail account** with 2-Step Verification, if you want email alerts (optional)

### 1. Clone the repository

```powershell
git clone https://github.com/Molo-M/PII-Detection-Data-Quality-Validation-Pipeline
cd PII-Detection-Data-Quality-Validation-Pipeline
```

### 2. Create a virtual environment and install dependencies

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

On macOS or Linux, activate with `source venv/bin/activate`.

If PowerShell says running scripts is disabled, run `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned` once, then activate again.

To run the notebooks as well, install Jupyter into the same environment:

```powershell
pip install jupyter
jupyter notebook notebooks
```

(In VS Code, `pip install ipykernel` is enough; then pick the `venv` kernel.)

### 3. Run the pipeline from the command line

```powershell
python src/pipeline.py
```

This runs every stage, prints the progress, and rewrites the files in `data/processed/` and `reports/`. The log is also saved to `logs/pipeline.log`. The script exits with code `0` on success and `1` on failure.

Each part can also be run on its own, for example `python src/validation.py` or `python src/masking.py`.

### 4. Set up email alerts (optional)

```powershell
Copy-Item .env.example .env
```

On macOS or Linux: `cp .env.example .env`. Then open `.env` and fill in:

| Setting | What to set |
|---|---|
| `ALERT_EMAIL_SENDER` / `ALERT_EMAIL_RECIPIENT` | Your Gmail address (can be the same) |
| `ALERT_EMAIL_PASSWORD` | A Gmail **App Password** (see below). Leave it empty to turn alerts off. |

**Gmail App Password:** with 2-Step Verification turned on, go to [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords), create a password named `PII Pipeline`, and paste the 16-character code into `ALERT_EMAIL_PASSWORD`. Never use your normal Google password. Check the setup by sending a test email:

```powershell
python src/alerts.py
```

`.env` is listed in `.gitignore`. Run `git status` before each commit to make sure it never appears.

### 5. Start Airflow

```powershell
docker compose up -d --build
```

The first build downloads the Airflow image and installs the project's packages, which takes a few minutes. Airflow then needs about a minute to start. Check it's running with `docker compose ps`.

### 6. Log in to Airflow

Airflow creates the `admin` password the first time it starts. Print it with:

```powershell
docker exec airflow cat /opt/airflow/simple_auth_manager_passwords.json.generated
```

Open http://localhost:8080 and log in as `admin` with that password.

### 7. Run the DAG

1. Open **Dags** and find `pii_data_quality_pipeline`. New DAGs start **paused**, so switch on its toggle. From then on it runs every day at 00:00 UTC (02:00 in South Africa).
2. To run it now, click **Trigger**, then **Trigger** again in the form.
3. Open the run and switch to the **Graph** view. All six tasks should turn green within a few seconds.

The outputs appear in `data/processed/` and `reports/` on your computer, because the project folder is shared with the container.

### 8. Test the failure handling

Trigger the DAG again, and in the form change `input_file` to a file that doesn't exist, such as `data/raw/missing.csv`. The `load` task fails, is retried twice 30 seconds apart, and then:

- the remaining stages are marked **upstream_failed** and skipped
- the `report` task still runs and writes a **FAILED** execution report
- an email alert arrives, if alerts are set up

The same test works from the command line, without retries or email: `python src/pipeline.py --input data/raw/missing.csv`.

Run the DAG once more with the default file afterwards, so the reports show a successful run again.

### Stopping and starting

| Command | Effect |
|---|---|
| `docker compose stop` / `docker compose start` | Pause and resume Airflow. Keeps the run history. |
| `docker compose down` | Removes the container. Airflow's run history is lost (it lives in the container's SQLite database), but the project files are not affected. |

---

## How It Works

### Part 1: Data quality checks (`src/quality_checks.py`)

The checks found in `notebooks/01_data_exploration.ipynb`, written as functions: completeness per column, whether each column loads as the right type, values in a non-standard layout, duplicate IDs, invalid dates, out-of-range numbers, unrealistic ages and invalid categories. `python src/quality_checks.py` prints the results that `reports/data_quality_report.txt` was written from.

The main findings: 92 of 220 rows (42%) have at least one problem, and every row from line 134 onwards is affected, which points to one faulty import or source system.

### Part 2: PII detection (`src/pii_detection.py`)

Seven of the ten columns contain PII. Email, phone, address, date of birth and income are rated **high** sensitivity; first and last name **medium**, since names are often shared. Regular expressions confirm that emails and phone numbers appear only in their own columns. The report also covers **quasi-identifiers**: date of birth plus ZIP code singles out every customer, even without a name.

### Part 3: Validation (`src/validation.py`)

The rules are written as one Pandera schema, `CUSTOMER_SCHEMA`, so they can be read in one place:

| Column | Rule |
|---|---|
| `customer_id` | Whole number, unique |
| `first_name`, `last_name` | 2–50 letters, letters only |
| `email` | Valid email layout |
| `phone` | `XXX-XXX-XXXX` |
| `date_of_birth` | Real date in `YYYY-MM-DD`, not in the future, age under 150 |
| `address` | 10–200 characters |
| `income` | A number from 0 to 10,000,000 |
| `account_status` | `active`, `inactive` or `suspended` |
| `created_date` | Real date in `YYYY-MM-DD`, not in the future |

All columns are required. The validator runs in **lazy** mode, so it reports every failure instead of stopping at the first. On the raw data it finds 100 failures in 92 rows; on the cleaned data it must find none.

### Part 4: Cleaning (`src/cleaning.py`)

The rule throughout: **fix only what has exactly one correct answer**.

| Problem | Action |
|---|---|
| Names in the wrong case or with extra spaces | Fixed: Title Case, spaces trimmed |
| Phones in other layouts, e.g. `(555) 123-4567` | Fixed: any 10-digit number (or 11 digits starting with 1) → `XXX-XXX-XXXX` |
| Dates in other layouts, e.g. `03/15/1985` | Fixed only if exactly one reading is a real date |
| Account status written differently, e.g. ` ACTIVE ` | Fixed: trimmed, lower case |
| Missing values, impossible dates, out-of-range incomes, invalid statuses, duplicate IDs | **Quarantined**: nothing invented |

Quarantined rows go to `customers_rejected.csv` with their original values, their line number in the raw file, and the reasons they were rejected. Both rows of each duplicate ID pair are quarantined, because there is no way to tell which one has the wrong ID. Filling gaps with placeholders such as an income of 0 was rejected, because a placeholder looks real and quietly misleads later analysis. `notebooks/03_cleaning_exploration.ipynb` compares the options.

### Part 5: Masking (`src/masking.py`)

| Column | Before | After |
|---|---|---|
| Names | `John` | `J***` |
| Email | `john.doe@example.com` | `j***@example.com` |
| Phone | `555-123-4567` | `***-***-4567` |
| Address | `123 Main St, Boston, MA 02101` | `[MASKED ADDRESS]` |
| Date of birth | `1985-03-15` | `1985-**-**` |

Masking runs on the **cleaned** data only, because the rules cut values by position and rely on every phone and date having the same layout.

The masked file is **pseudonymised, not anonymous**: `customer_id` is kept so analysts can link records and act on findings, and the raw file can still reveal who each customer is. `notebooks/04_masking_exploration.ipynb` measures what's left: initials plus birth year still single out 140 of 144 customers. The trade-offs are discussed in [`reflection.md`](reflection.md).

### Part 6: Pipeline and orchestration (`src/pipeline.py`, `dags/pii_pipeline_dag.py`)

`pipeline.py` defines one function per stage. Each stage reads the files the previous stage saved, raises an exception if anything is wrong, and returns a small dictionary of numbers for the report. Two stages are **quality gates**: validation stops the run if the cleaned data has any failures, and masking stops it if any email or phone number is still visible.

The script and the DAG call the **same stage functions**, so the logic lives in one place:

| | `python src/pipeline.py` | Airflow DAG |
|---|---|---|
| Runs | When started by hand | Daily at 00:00 UTC, or when triggered |
| On failure | Logs the error, skips later stages, exits with code 1 | Retries twice, 30 s apart, then emails an alert |
| Report | Always written | Always written (the `report` task uses `trigger_rule="all_done"`) |
| Logs | Console and `logs/pipeline.log` | Each task's log in the Airflow UI |

The execution report lists each stage's status and duration, a data summary, and every output file. If a stage fails, files left over from an earlier run are marked **NOT updated**, so old outputs are never mistaken for new ones.

### Email alerts (`src/alerts.py`)

When a DAG task fails for the last time, Airflow calls `notify_task_failure`, which emails the DAG, task, run, attempt number and error through Gmail (SSL, port 465). Sending an alert never raises an error itself, so a mail problem can't hide the original failure. Alerts are off if `ALERT_EMAIL_PASSWORD` is empty.

---

## Testing

```powershell
pytest
```

57 unit tests cover the parts where a mistake would quietly corrupt data:

| File | Tests | What's covered |
|---|---|---|
| `tests/test_cleaning.py` | 27 | Every phone and date layout, ambiguous dates left alone, quarantine reasons, duplicate IDs |
| `tests/test_validation.py` | 19 | Each Pandera rule catches bad values, and boundary values pass |
| `tests/test_masking.py` | 11 | Each masking rule, that no email or phone survives masking, and the pipeline's load checks |

The pipeline and DAG were tested end to end by running them on the real data (all stages green) and on a missing file (load fails, report still written, alert sent).

## Screenshots

**Airflow DAG run, all tasks successful**

![Airflow Graph view](docs/images/airflow-dag-graph.png)

**Failure alert email**

![Failure alert email](docs/images/failure-email.png)

**Unit tests**

![pytest results](docs/images/pytest-results.png)

## Troubleshooting

| Problem | Fix |
|---|---|
| Port 8080 is already in use | Another program is using it, such as the Kafbat UI from the Kafka heartbeat project. Stop that first (`docker compose stop` in its folder), or change the port mapping to `"8081:8080"` and open http://localhost:8081. |
| Airflow page doesn't load | Airflow takes about a minute to start. Check `docker compose logs -f airflow`. If the container keeps restarting, give Docker Desktop more memory. |
| The DAG doesn't appear | Check for import errors at the top of the **Dags** page, then `docker compose logs airflow`. |
| The DAG never runs on its own | New DAGs are paused; switch on the toggle. |
| Lost the admin password | Print it again with the `docker exec ... .json.generated` command in step 6. |
| Times in the reports differ by 2 hours | Reports written by Airflow show UTC; reports written by `python src/pipeline.py` show your local time. |
| No alert email arrives | Run `python src/alerts.py` to test the settings, and check the spam folder. "Username and Password not accepted" means the App Password or sender address in `.env` is wrong. After changing `.env`, restart Airflow with `docker compose up -d --force-recreate`. |
| `ModuleNotFoundError: pandera` | Activate the virtual environment and run `pip install -r requirements.txt`. |

---

## Design Decisions

- **Explore first, then code.** The checks in `src/` were written after exploring the data in notebooks, for this dataset and its known problems. The analysis reports were written by hand from what was found, rather than generated, because deciding what matters is the analyst's job.
- **Quarantine instead of guessing.** A missing value replaced with a guess looks like real data. Quarantined rows keep their original values and reasons, so the source system can fix them, and nothing is lost.
- **Pandera for validation.** The rules are declared in one schema, which is easier to read and review than a set of `if` statements, and lazy mode reports every failure at once.
- **Quality gates.** Bad data stops the pipeline instead of flowing on: the cleaned data must pass every rule, and the masked file is deleted if anything leaks.
- **One set of stage functions.** The script and the DAG call the same code, so they can't drift apart, and the pipeline can be run and debugged without Airflow.
- **Files between tasks, XCom for numbers.** Each Airflow task reads the files the previous one saved. Only small dictionaries of numbers pass through XCom, which is not meant for whole datasets.
- **Standalone Airflow.** One container instead of five keeps the setup simple and light. The DAG itself would run unchanged on a production Airflow.
- **Dockerfile instead of `_PIP_ADDITIONAL_REQUIREMENTS`.** Airflow's documentation recommends building a custom image, so packages are installed once at build time instead of on every start.
- **Synthetic data in Git.** The data files are committed only because the dataset is synthetic (all emails use `example` domains). Real PII would never go into a repository; `masked_sample.txt` contains real values in its "Before" column and would need the same protection as the raw file.

## Possible Improvements

- **Tokenise `customer_id`** before sharing outside the company, so the masked file can't be linked to internal systems.
- **Generalise further** where the analysis allows it, for example age bands instead of birth years and income bands instead of exact incomes, to reduce re-identification risk.
- **Track quality over time**, for example by storing each run's failure counts and alerting when the quarantine rate rises.
- **Alert on the command-line run** as well, not only in Airflow.
- Run the tests automatically on every push with **GitHub Actions**.
- Use a **production Airflow setup**, with PostgreSQL as its database and separate scheduler and API server containers.