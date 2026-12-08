# Gabriel's Portfolio (Flask, HTML, CSS, JavaScript)

## Run it (Windows)
1. Install Python 3.10 or newer.
2. Unzip the project, then open the folder in VS Code.
3. In the terminal:

       python -m venv venv
       venv\Scripts\python -m pip install -r requirements.txt
       venv\Scripts\python app.py

4. Open http://127.0.0.1:5000

macOS/Linux: use `python3`, and `venv/bin/python` in place of `venv\Scripts\python`.

## Files
- `app.py` — your content, page route, contact form
- `templates/index.html` — page structure and intro text
- `static/css/style.css` — design and animations
- `static/js/main.js` — scroll animations and form sending
- `static/images/` — your photo and project images

## Edit your content
Manage projects and certificates using `/admin/` (see below). For the profile,
skills, experience and education, change the lists at the top of `app.py`.
The welcome text and section descriptions are in `templates/index.html`.

- Photo: add `static/images/photo.jpg`, then set `"photo": "images/photo.jpg"`.
- Project image: upload it through the admin dashboard.
- Skill: set `level` to a number, or edit the template to remove percentages.

Restart the app after editing `app.py`.

## Contact messages
Messages are saved in `instance/messages.db` (open it with DB Browser for SQLite).
To also receive email, copy `.env.example` to `.env`, fill in the SMTP values from
your email provider, and restart. Send yourself a test message. If email fails, the
message stays in the database and the error appears in the terminal.

## Before going online
- Replace every [bracketed] placeholder and check your dates and contact details.
- Keep `FLASK_DEBUG=0` and set a long random `SECRET_KEY`.
- Do not use `python app.py` as the public server. Use your host's production
  server setup (for example Gunicorn on Linux).
- Some hosts erase local files on restart or redeploy. Check that
  `instance/messages.db` is kept, or use a hosted database.
- The form has a hidden spam trap but no rate limit. Add one for a public site.

## Admin dashboard (new)
After installing requirements, run `python setup_admin.py` using the same Python
interpreter as Flask. Choose a password of at least 12 characters. The script
creates/updates the local `.env` (including a fresh session signing key). Restart
the app and open http://127.0.0.1:5000/admin/. Add, edit or delete projects and
certificates; images can be JPG, PNG or WebP, up to 5 MB. Images are resized and
stored in SQLite alongside the content. Existing real projects are imported once;
the sample placeholder project is not imported. Profile, skills, education and
experience still use the original source-code settings.

On an HTTPS host, configure `SECRET_KEY`, `ADMIN_PASSWORD_HASH` (copy the hash
from your local `.env`, never the plaintext password), and `COOKIE_SECURE=1` as
environment variables. Set `DATA_DIR` to a persistent writable directory if the
host supports persistent storage. Use `gunicorn app:app` as the production start
command. Local SQLite databases (including uploaded images and contact messages)
are not suitable for ephemeral or multi-instance hosting without persistent
storage. Back up `messages.db` using SQLite's backup API while running, or copy
it when the server is stopped. Do not commit `.env` or the database to GitHub.
