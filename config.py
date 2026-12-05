import os
import secrets
from dotenv import load_dotenv

load_dotenv()


class Config:
    # A random key is used if .env has none (sessions then reset on restart).
    SECRET_KEY = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    SQLALCHEMY_DATABASE_URI = os.environ.get("DATABASE_URL", "sqlite:///bookloop.db")
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024  # whole request; each image is limited to 2 MB
    ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
    BASE_URL = os.environ.get("BASE_URL", "")  # address printed inside QR codes
    SESSION_COOKIE_SAMESITE = "Lax"
    LOAN_DAYS = 14
    BORROW_LIMIT = 3
    # Optional email notifications
    SMTP_HOST = os.environ.get("SMTP_HOST", "")
    SMTP_PORT = int(os.environ.get("SMTP_PORT") or 587)
    SMTP_USER = os.environ.get("SMTP_USER", "")
    SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
    SMTP_FROM = os.environ.get("SMTP_FROM", "bookloop@localhost")
