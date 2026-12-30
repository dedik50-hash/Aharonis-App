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


def send_email(to_email: str, assignee_name: str, task_title: str):
    msg = MIMEMultipart()
    msg["From"] = f"אהרוני - מרלנג'ון <{SMTP_EMAIL}>"
    msg["To"] = to_email
    msg["Subject"] = f"תזכורת למשימה: {task_title}"

    body = (
        f"היי {assignee_name},\n\n"
        f"תזכורת למשימה: {task_title}\n"
        f"https://aharoni-s-list.web.app/"
    )
    msg.attach(MIMEText(body, "plain", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(SMTP_EMAIL, SMTP_PASSWORD)
        server.send_message(msg)


def main():
    now_iso = datetime.now(timezone.utc).isoformat()
    tasks_ref = db.collection("families").document("aharoni_family_main").collection("tasks")

    for doc in tasks_ref.where("reminder.sent", "==", False).stream():
        data = doc.to_dict() or {}
        reminder = data.get("reminder") or {}
        remind_at = reminder.get("remindAt")
        to_email = reminder.get("assigneeEmail")

        if remind_at and to_email and remind_at <= now_iso:
            send_email(
                to_email=to_email,
                assignee_name=reminder.get("assigneeName", ""),
                task_title=data.get("title", "משימה"),
            )
            doc.reference.update({"reminder.sent": True})


if __name__ == "__main__":
    main()
