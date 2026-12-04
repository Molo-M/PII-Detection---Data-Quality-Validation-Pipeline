"""
Email alerts for pipeline failures.

notify_task_failure() is used by the Airflow DAG as an on_failure_callback:
Airflow calls it when a task has failed and used up all its retries, and it
sends an email saying which task failed and why.

Email settings come from .env (see .env.example). With Gmail, use an App
Password, never your normal Google password.

Send a test email to check the settings (from the Airflow container):
    docker exec airflow python /opt/airflow/project/src/alerts.py
"""

import smtplib
import socket
from datetime import datetime, timezone
from email.message import EmailMessage

import config


def alerts_configured():
    """True if all the email settings needed to send alerts are filled in."""
    return bool(config.ALERT_EMAIL_SENDER and config.ALERT_EMAIL_PASSWORD
                and config.ALERT_EMAIL_RECIPIENT)


def send_alert(subject, details):
    """
    Send an alert email. Returns True if it was sent, False otherwise.

    Never raises an error: if the email cannot be sent, it prints why and
    returns False, so a problem with alerting can never hide the original
    failure the alert was about.
    """
    if not alerts_configured():
        print("Alert NOT sent: email settings are missing in .env")
        return False

    message = EmailMessage()
    message["Subject"] = f"[PII Pipeline] {subject}"
    message["From"] = config.ALERT_EMAIL_SENDER
    message["To"] = config.ALERT_EMAIL_RECIPIENT
    message.set_content(
        f"{subject}\n\n"
        f"Time:    {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC\n"
        f"Machine: {socket.gethostname()}\n\n"
        f"{details}\n"
    )

    try:
        # Port 465 uses an encrypted (SSL) connection from the start
        with smtplib.SMTP_SSL(config.SMTP_HOST, config.SMTP_PORT, timeout=15) as server:
            server.login(config.ALERT_EMAIL_SENDER, config.ALERT_EMAIL_PASSWORD)
            server.send_message(message)
    except (smtplib.SMTPException, OSError) as error:
        print(f"Alert NOT sent: {error}")
        return False

    print(f"Alert email sent to {config.ALERT_EMAIL_RECIPIENT}")
    return True


def notify_task_failure(context):
    """
    Airflow on_failure_callback. Airflow passes in a 'context' dictionary
    describing the failed task; this turns it into an alert email.
    """
    task_instance = context["ti"]
    send_alert(
        f"Task '{task_instance.task_id}' failed",
        f"DAG:      {task_instance.dag_id}\n"
        f"Task:     {task_instance.task_id}\n"
        f"Run:      {task_instance.run_id}\n"
        f"Attempts: {task_instance.try_number}\n\n"
        f"Error:\n{context.get('exception')!r}\n\n"
        f"The remaining tasks were not run. Details are in the task's log in the "
        f"Airflow UI (http://localhost:8080).",
    )


if __name__ == "__main__":
    send_alert("Test alert",
               "This is a test email from the PII pipeline.\n"
               "If you are reading this, email alerts are set up correctly.")
