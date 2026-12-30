import json
import os
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import firebase_admin
from firebase_admin import credentials, firestore

cred_dict = json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"])
firebase_admin.initialize_app(credentials.Certificate(cred_dict))
db = firestore.client()

SMTP_EMAIL = os.environ["GMAIL_USER"]
SMTP_PASSWORD = os.environ["GMAIL_APP_PASS"]

# אופציונלי: מיפוי שמות אחראים לכתובות מייל אם אין reminder.assigneeEmail במסמך
ASSIGNEE_EMAILS = {
    # "עודד": "email@example.com",
    # "מיה": "email@example.com",
}


def parse_dt(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if hasattr(value, "to_datetime"):
        dt = value.to_datetime()
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        normalized = value.strip().replace("Z", "+00:00")
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return None


def send_email(to_email: str, assignee_name: str, task_title: str):
    msg = MIMEMultipart()
    msg["From"] = f"אהרוני - מרלנג'ון <{SMTP_EMAIL}>"
    msg["To"] = to_email
    msg["Subject"] = f"תזכורת למשימה: {task_title}"

    greeting = f"היי {assignee_name}," if assignee_name else "היי,"
    body = (
        f"{greeting}\n\n"
        f"תזכורת למשימה: {task_title}\n"
        f"https://aharoni-s-list.web.app/"
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(SMTP_EMAIL, SMTP_PASSWORD)
        server.send_message(msg)


def main():
    now_utc = datetime.now(timezone.utc)
    tasks_ref = db.collection("families").document("aharoni_family_main").collection("tasks")

    for doc in tasks_ref.stream():
        data = doc.to_dict() or {}
        if data.get("completed") is True:
            continue

        reminder = data.get("reminder") or {}
        legacy_mode = isinstance(data.get("reminder"), dict) and "remindAt" in reminder

        if legacy_mode:
            if reminder.get("sent") is True:
                continue
            remind_dt = parse_dt(reminder.get("remindAt"))
            recipients = [(reminder.get("assigneeName", ""), reminder.get("assigneeEmail", ""))]
        else:
            if data.get("reminder_sent") is True:
                continue
            remind_dt = parse_dt(data.get("reminder_at"))
            assignees = data.get("assignees") or []
            recipients = [
                (name, ASSIGNEE_EMAILS.get(name, ""))
                for name in assignees
                if ASSIGNEE_EMAILS.get(name)
            ]

        if not remind_dt or remind_dt > now_utc:
            continue

        valid_recipients = [(name, email) for name, email in recipients if email]
        if not valid_recipients:
            continue

        sent_any = False
        for name, email in valid_recipients:
            try:
                send_email(
                    to_email=email,
                    assignee_name=name,
                    task_title=data.get("title", "משימה"),
                )
                sent_any = True
            except Exception as exc:
                print(f"Failed sending reminder for task {doc.id} to {email}: {exc}")

        if sent_any:
            if legacy_mode:
                doc.reference.update({"reminder.sent": True})
            else:
                doc.reference.update({"reminder_sent": True})


if __name__ == "__main__":
    main()
