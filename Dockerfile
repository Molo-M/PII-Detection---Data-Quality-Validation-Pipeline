# Airflow image with this project's Python packages added.
# Built automatically by: docker compose up -d --build
FROM apache/airflow:3.3.2-python3.12

COPY requirements.txt /requirements.txt

# Installing apache-airflow at the same version alongside our packages stops
# pip from upgrading or downgrading Airflow itself while resolving them.
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /requirements.txt
