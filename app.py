"""Gabriel's portfolio website (Flask)."""
import os
import re
import secrets
import smtplib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from email.message import EmailMessage
from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for

BASE_DIR = Path(__file__).resolve().parent


def load_env_file(path):
    """Read KEY=value lines from a .env file, if there is one."""
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


load_env_file(BASE_DIR / ".env")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
    DATABASE=str(Path(os.environ.get("DATA_DIR") or BASE_DIR / "instance") / "messages.db"),
    MAX_CONTENT_LENGTH=6 * 1024 * 1024,
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE") == "1",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    SESSION_COOKIE_SAMESITE="Lax",
)

# ---------------------------------------------------------------
# INITIAL CONTENT: projects are imported once; manage them in /admin/
# ---------------------------------------------------------------
PROFILE = {
    "name": "Gabriel",
    "email": "Gabriel@gmail.com",
    "phone": "+63 994 789 646",
    "location": "Philippines",
    "availability": "internships or collaborations",
    "photo": "",  # e.g. "images/photo.jpg" (put the file in static/images)
}

# Paste your full profile links between the quotes
SOCIALS = [
    {"name": "GitHub", "short": "GH",
     "url": "https://github.com/SalamancaGab"},

    {"name": "LinkedIn", "short": "in",
     "url": "https://www.linkedin.com/in/YOUR_USERNAME/"},

    {"name": "Instagram", "short": "IG",
     "url": "https://www.instagram.com/gab.slmnc/"},
]

EXPERIENCE = [
    {"date": "2026 — NOW", "title": "BSIT Student", "place": "Far Eastern University Cavite",
     "text": "Learning the foundations of software development, web technologies, databases, and system design. Exploring how technology can solve real-world problems through practical projects."},
    {"date": "2025 — 2026", "title": "Personal & Academic Projects", "place": "",
     "text": "Developed academic projects using programming languages and web technologies. Practiced building applications, solving technical problems, and improving user experiences through continuous learning."},
]

EDUCATION = [
    {"date": "2025 — NOW", "title": "BS Information Technology", "place": "Far Eastern University Cavite", "text": ""},
    {"date": "NOW", "title": "IBM Full-Stack JavaScript Developer Professional Certificate", "place": "Coursera online course", "text": ""},
]

SKILLS = [
    {"name": "Backend Development",
     "level": "Intermediate",
     "tools": "Node.js · Express.js · Flask",
     "color": "amber"},

    {"name": "Frontend Development",
     "level": "Intermediate",
     "tools": "HTML · CSS · JavaScript",
     "color": "red"},

    {"name": "Database Management",
     "level": "Intermediate",
     "tools": "SQL Server · MySQL · SQLite",
     "color": "teal"},

    {"name": "REST API Development",
     "level": "Intermediate",
     "tools": "REST APIs · CRUD Operations",
     "color": "amber"},

    {"name": "Authentication & Security",
     "level": "Developing",
     "tools": "Password Hashing · Sessions",
     "color": "red"},

    {"name": "Web Deployment",
     "level": "Developing",
     "tools": "GitHub · Render",
     "color": "teal"},
]

PROJECTS = [
    {"title": "Aperiō", "status": "IN PROGRESS", "image": "",
     "placeholder": "[APERIŌ SCREENSHOT OR WIREFRAME]",
     "text": "A personal journaling and self-reflection web app. Planned features include user accounts and private journal entries."},
    {"title": "[PROJECT NAME]", "status": "[STATUS]", "image": "",
     "placeholder": "[PROJECT IMAGE]",
     "text": "[What it does, your role and the tools you used]"},
]
# ---------------------------------------------------------------

from portfolio_admin import admin, init_content, items, public_image, database
from portfolio_postgres import verify_cloud
import psycopg
from portfolio_settings import init_settings, public_settings, profile_photo
app.register_blueprint(admin)
app.add_url_rule("/profile-photo", "profile_photo", profile_photo)
app.add_url_rule('/media/<int:item_id>', 'public_image', public_image)
with app.app_context():
    if os.environ.get("DATABASE_URL"):
        verify_cloud()
        app.logger.warning("Using Supabase PostgreSQL")
    elif os.environ.get("RENDER"):
        raise RuntimeError("DATABASE_URL is required on Render.")
    else:
        init_content(PROJECTS)
        init_settings(PROFILE, SOCIALS, SKILLS)
        app.logger.warning("Using local SQLite")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LIMITS = {"name": 100, "email": 254, "message": 3000}


def email_is_configured():
    return all(os.environ.get(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "MAIL_TO"))


def save_message(data):
    """Keep every message in a local SQLite database."""
    if os.environ.get("DATABASE_URL"):
        with database() as db:
            db.execute("INSERT INTO messages (name, email, message, created_at) VALUES (?, ?, ?, ?)",
                       (data["name"], data["email"], data["message"], datetime.now(timezone.utc).isoformat()))
        return
    db_path = Path(app.config["DATABASE"])
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   name TEXT NOT NULL, email TEXT NOT NULL,
                   message TEXT NOT NULL, created_at TEXT NOT NULL)"""
        )
        db.execute(
            "INSERT INTO messages (name, email, message, created_at) VALUES (?, ?, ?, ?)",
            (data["name"], data["email"], data["message"], datetime.now(timezone.utc).isoformat()),
        )


def send_email(data):
    mail = EmailMessage()
    mail["Subject"] = f"Portfolio message from {data['name']}"
    mail["From"] = os.environ["SMTP_USER"]
    mail["To"] = os.environ["MAIL_TO"]
    mail["Reply-To"] = data["email"]
    mail.set_content(f"Name: {data['name']}\nEmail: {data['email']}\n\n{data['message']}")
    with smtplib.SMTP(os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT", 587)), timeout=10) as smtp:
        smtp.starttls()
        smtp.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(mail)


def validate(data):
    errors = {}
    for field, limit in LIMITS.items():
        if not data[field]:
            errors[field] = f"Please enter your {field}."
        elif len(data[field]) > limit:
            errors[field] = f"Please keep your {field} under {limit} characters."
    if "email" not in errors and not EMAIL_PATTERN.match(data["email"]):
        errors["email"] = "Please enter a valid email address."
    if any(c in data["name"] for c in "\r\n"):
        errors["name"] = "Please enter your name on one line."
    return errors


def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return session["csrf_token"]


@app.route("/")
def home():
    profile, socials, skills = public_settings()
    return render_template(
        "index.html", profile=profile, socials=socials, experience=EXPERIENCE,
        education=EDUCATION, skills=skills, projects=items("projects"), certificates=items("certificates"), csrf_token=csrf_token(),
        email_enabled=email_is_configured(), year=datetime.now().year,
    )


@app.route("/contact", methods=["POST"])
def contact():
    if request.content_length and request.content_length > 32 * 1024:
        abort(413)
    wants_json = request.headers.get("X-Requested-With") == "fetch"

    def reply(ok, text, status=200, errors=None):
        if wants_json:
            return jsonify(ok=ok, message=text, errors=errors or {}), status
        flash(" ".join(errors.values()) if errors else text)
        return redirect(url_for("home", _anchor="contact"))

    sent_token = request.form.get("csrf_token", "")
    if not secrets.compare_digest(sent_token.encode(), session.get("csrf_token", "").encode()) or not sent_token:
        abort(400, "Your session expired. Reload the page and try again.")

    # Hidden "website" field: people leave it empty, many spam bots fill it in
    if request.form.get("website"):
        return reply(True, "Thanks! Your message was received.")

    data = {field: request.form.get(field, "").strip() for field in LIMITS}
    errors = validate(data)
    if errors:
        return reply(False, "Please check the form.", 400, errors)

    try:
        save_message(data)
    except (OSError, sqlite3.Error, psycopg.Error):
        app.logger.exception("Could not save the message")
        return reply(False, "Sorry, your message could not be saved. Please email me instead.", 500)

    if email_is_configured():
        try:
            send_email(data)
        except (OSError, smtplib.SMTPException, ValueError):
            app.logger.exception("Message saved, but the email was not sent")

    return reply(True, "Thanks! Your message was received.")


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
