# PII Detection & Data Quality Validation Pipeline
### Data Engineering Mini Project

## Project Overview
You've joined a fintech company that just collected customer data from multiple sources. It's messy and contains sensitive information. Your job: build a Python pipeline to profile the data, detect PII, validate quality, and remediate issues.

## Proposed Repo Structure

```
PII-Data-Quality-Pipeline/
├── README.md
├── Project-Description.md
├── reflection.md                    # Part 7
├── requirements.txt
├── docker-compose.yml               # Airflow (standalone, one container)
├── .gitignore
├── data/
│   ├── raw/
│   │   └── customers_raw.csv
│   └── processed/
│       ├── customers_cleaned.csv    # Part 4
│       ├── customers_masked.csv     # Part 5
│       └── customers_rejected.csv   # rows that couldn't be fixed (see question 2)
├── reports/
│   ├── data_quality_report.txt      # Part 1
│   ├── pii_detection_report.txt     # Part 2
│   ├── validation_results.txt       # Part 3
│   ├── cleaning_log.txt             # Part 4
│   ├── masked_sample.txt            # Part 5
│   └── pipeline_execution_report.txt  # Part 6
├── src/
│   ├── config.py                    # file paths and validation rule settings
│   ├── profiling.py                 # Part 1
│   ├── pii_detection.py             # Part 2
│   ├── validation.py                # Part 3
│   ├── cleaning.py                  # Part 4
│   ├── masking.py                   # Part 5
│   └── pipeline.py                  # Part 6: runs every step, with logging
├── dags/
│   └── pii_pipeline_dag.py          # Part 6: the same steps as Airflow tasks
├── tests/                           # unit tests for cleaning, validation, masking
├── logs/                            # pipeline logs (not committed)
└── docs/
    └── images/                      # architecture, data flow, screenshots
```

