import json
import os
import smtplib
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import firebase_admin
from firebase_admin import credentials, firestore

cred_raw = os.environ.get("FIREBASE_SERVICE_ACCOUNT", "").strip()
if not cred_raw:
    raise RuntimeError("Missing FIREBASE_SERVICE_ACCOUNT environment variable")

cred_dict = json.loads(cred_raw)
if not firebase_admin._apps:
    firebase_admin.initialize_app(credentials.Certificate(cred_dict))
db = firestore.client()

SMTP_EMAIL = os.environ.get("GMAIL_USER", "").strip()
SMTP_PASSWORD = os.environ.get("GMAIL_APP_PASS", "").strip()

# מלא כאן כתובות מייל של אחראים אם משתמשים ב-assignees מהממשק
ASSIGNEE_EMAILS = {
    # "עודד": "email@example.com",
    # "מיה": "email@example.com",
    # "טליה": "email@example.com",
    # "דוד": "email@example.com",
    # "יאיר": "email@example.com",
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
        raw = value.strip()
        if not raw:
            return None
        normalized = raw.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(normalized)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def send_email(to_email: str, assignee_name: str, task_title: str, due_date: str = ""):
    msg = MIMEMultipart()
    msg["From"] = f"אהרוני - מרלנג'ון <{SMTP_EMAIL}>"
    msg["To"] = to_email
    msg["Subject"] = f"תזכורת למשימה: {task_title}"

    greeting = f"היי {assignee_name}," if assignee_name else "היי,"
    lines = [greeting, "", f"תזכורת למשימה: {task_title}"]
    if due_date:
        lines.append(f"תאריך יעד: {due_date}")
    lines.append("https://aharoni-s-list.web.app/")

    msg.attach(MIMEText("\n".join(lines), "plain", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(SMTP_EMAIL, SMTP_PASSWORD)
        server.send_message(msg)


def main():
    if not SMTP_EMAIL or not SMTP_PASSWORD:
        raise RuntimeError("Missing GMAIL_USER or GMAIL_APP_PASS environment variable")

    now_utc = datetime.now(timezone.utc)
    tasks_ref = (
        db.collection("families")
        .document("aharoni_family_main")
        .collection("tasks")
    )

    for doc in tasks_ref.stream():
        data = doc.to_dict() or {}
        if data.get("completed") is True:
            continue

        title = (data.get("title") or "משימה").strip()
        due_date = (data.get("due_date") or "").strip()
        reminder_obj = data.get("reminder")
        legacy_mode = isinstance(reminder_obj, dict) and "remindAt" in reminder_obj

        if legacy_mode:
            if reminder_obj.get("sent") is True:
                continue
            remind_dt = parse_dt(reminder_obj.get("remindAt"))
            raw_recipients = [
                (
                    (reminder_obj.get("assigneeName") or "").strip(),
                    (reminder_obj.get("assigneeEmail") or "").strip(),
                )
            ]
        else:
            if data.get("reminder_sent") is True:
                continue
            remind_dt = parse_dt(data.get("reminder_at"))
            assignees = data.get("assignees") or []
            if "כולם" in assignees:
                raw_recipients = list(ASSIGNEE_EMAILS.items())
            else:
                raw_recipients = [
                    (name, ASSIGNEE_EMAILS.get(name, "").strip())
                    for name in assignees
                ]

        if not remind_dt or remind_dt > now_utc:
            continue

        recipients = [(name, email) for name, email in raw_recipients if email]
        if not recipients:
            continue

        sent_count = 0
        for name, email in recipients:
            try:
                send_email(email, name, title, due_date)
                sent_count += 1
            except Exception as exc:
                print(f"Failed sending reminder for task {doc.id} to {email}: {exc}")

        if sent_count > 0:
            if legacy_mode:
                doc.reference.update({"reminder.sent": True})
            else:
                doc.reference.update({"reminder_sent": True})


if __name__ == "__main__":
    main()
