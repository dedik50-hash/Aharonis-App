import json
import os
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

import firebase_admin
from firebase_admin import credentials, firestore

FAMILY_ID = "aharoni_family_main"

# {"עודד": "a@gmail.com", "מיה": "b@gmail.com", ...}
EMAILS = json.loads(os.environ["FAMILY_EMAILS"])

cred = credentials.Certificate(json.loads(os.environ["FIREBASE_SERVICE_ACCOUNT"]))
firebase_admin.initialize_app(cred)
db = firestore.client()


def recipients(task):
    names = task.get("assignees") or ["כולם"]
    if "כולם" in names:
        names = list(EMAILS)
    missing = [n for n in names if n not in EMAILS]
    if missing:
        print("No email configured for:", missing)
    return sorted({EMAILS[n] for n in names if n in EMAILS})


def main():
    now = datetime.now(timezone.utc)
    tasks = db.collection("families").document(FAMILY_ID).collection("tasks")
    due = []
    for doc in tasks.where("reminder_sent", "==", False).stream():
        task = doc.to_dict()
        when = task.get("reminder_at")
        if when and when <= now and not task.get("completed"):
            due.append((doc.reference, task))

    print("Reminders due:", len(due))
    if not due:
        return

    user = os.environ["GMAIL_USER"]
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
        smtp.login(user, os.environ["GMAIL_APP_PASS"])
        for ref, task in due:
            to = recipients(task)
            if not to:
                continue
            msg = EmailMessage()
            msg["Subject"] = "⏰ תזכורת: " + " ".join(task.get("title", "").split())
            msg["From"] = user
            msg["To"] = ", ".join(to)
            body = f"המשימה: {task.get('title', '')}"
            if task.get("due_date"):
                body += f"\nתאריך יעד: {task['due_date']}"
            msg.set_content(body)
            smtp.send_message(msg)
            ref.update({"reminder_sent": True})


if __name__ == "__main__":
    main()
