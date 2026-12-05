"""Optional email copy of each notification. Does nothing unless SMTP_HOST is set."""
import smtplib
from email.message import EmailMessage
from flask import current_app
from sqlalchemy import event
from .. import db
from ..models import Notification, User


def send(address, text):
    config = current_app.config
    message = EmailMessage()
    message["Subject"], message["From"], message["To"] = "Foliora", config["SMTP_FROM"], address
    message.set_content(text)
    with smtplib.SMTP(config["SMTP_HOST"], config["SMTP_PORT"], timeout=5) as smtp:
        smtp.starttls()
        if config["SMTP_USER"]:
            smtp.login(config["SMTP_USER"], config["SMTP_PASSWORD"])
        smtp.send_message(message)


@event.listens_for(db.session, "after_flush")
def collect(session, context):
    if not current_app.config.get("SMTP_HOST"):
        return
    for item in session.new:
        if isinstance(item, Notification):
            user = session.get(User, item.user_id)
            session.info.setdefault("mail", []).append((user.email, item.message))


@event.listens_for(db.session, "after_commit")
def deliver(session):
    for address, text in session.info.pop("mail", []):
        try:
            send(address, text)
        except (OSError, smtplib.SMTPException) as error:
            current_app.logger.warning("Email not sent: %s", error)


@event.listens_for(db.session, "after_rollback")
def discard(session):
    session.info.pop("mail", None)
