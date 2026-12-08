"""Single-owner content management for the public portfolio."""
import io
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
from urllib.parse import urlsplit

from flask import (Blueprint, abort, current_app, flash, redirect, render_template,
                   request, send_file, session, url_for)
from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.security import check_password_hash
from portfolio_postgres import cloud_database

admin = Blueprint('admin', __name__, url_prefix='/admin')
FIELDS = {
    'projects': [('title', 'Project name', 180, True), ('status', 'Status', 80, True),
                 ('text', 'Description', 3000, True), ('link', 'Project link (optional)', 1000, False)],
    'certificates': [('title', 'Certificate name', 180, True), ('issuer', 'Issuing organization', 180, True),
                     ('date', 'Date earned', 80, False), ('link', 'Credential link (optional)', 1000, False)],
}

@contextmanager
def database():
    if os.environ.get("DATABASE_URL"):
        with cloud_database() as db:
            yield db
        return
    path = Path(current_app.config['DATABASE'])
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def init_content(projects):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS portfolio_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
            title TEXT NOT NULL, status TEXT NOT NULL DEFAULT '',
            text TEXT NOT NULL DEFAULT '', issuer TEXT NOT NULL DEFAULT '',
            date TEXT NOT NULL DEFAULT '', link TEXT NOT NULL DEFAULT '',
            image BLOB, legacy_image TEXT NOT NULL DEFAULT '')''')
        db.execute('CREATE TABLE IF NOT EXISTS portfolio_meta (key TEXT PRIMARY KEY)')
        db.execute('CREATE TABLE IF NOT EXISTS admin_attempts (at REAL NOT NULL)')
        if not db.execute("SELECT 1 FROM portfolio_meta WHERE key='seeded'").fetchone():
            for p in projects:
                if not p['title'].startswith('['):
                    db.execute('INSERT INTO portfolio_items (kind,title,status,text,legacy_image) VALUES (?,?,?,?,?)',
                               ('projects',p['title'],p['status'],p['text'],p.get('image','')))
            db.execute("INSERT INTO portfolio_meta VALUES ('seeded')")


def items(kind):
    with database() as db:
        return db.execute('''SELECT id,kind,title,status,text,issuer,date,link,legacy_image,
                             image IS NOT NULL AS has_image FROM portfolio_items
                             WHERE kind=? ORDER BY id DESC''', (kind,)).fetchall()


def token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']


def csrf_check():
    provided = request.form.get('csrf_token','')
    if not provided or not secrets.compare_digest(provided.encode(), token().encode()):
        abort(400, 'Invalid or expired form. Reload and try again.')


def owner_only(fn):
    @wraps(fn)
    def wrapped(*args, **kwargs):
        if not session.get('owner') or not os.environ.get('ADMIN_PASSWORD_HASH'):
            return redirect(url_for('admin.login'))
        return fn(*args, **kwargs)
    return wrapped


@admin.after_request
def private_response(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Robots-Tag'] = 'noindex, nofollow'
    return response


@admin.route('/login', methods=['GET','POST'])
def login():
    configured = bool(os.environ.get('ADMIN_PASSWORD_HASH'))
    if request.method == 'POST':
        csrf_check()
        if not configured:
            flash('Admin password has not been configured.')
        else:
            # Single-owner site: cap all login attempts over a short window.
            with database() as db:
                if os.environ.get('DATABASE_URL'):
                    db.execute('LOCK TABLE admin_attempts IN EXCLUSIVE MODE')
                else:
                    db.execute('BEGIN IMMEDIATE')
                now = time.time()
                db.execute('DELETE FROM admin_attempts WHERE at < ?', (now-300,))
                count = db.execute('SELECT COUNT(*) AS total FROM admin_attempts').fetchone()['total']
                if count < 10:
                    db.execute('INSERT INTO admin_attempts VALUES (?)', (now,))
            if count >= 10:
                flash('Too many login attempts. Try again in five minutes.')
                return render_template('admin/login.html', csrf_token=token(), configured=configured), 429
            password = request.form.get('password','')
            if len(password) <= 1024 and check_password_hash(os.environ['ADMIN_PASSWORD_HASH'], password):
                session.clear()
                session['owner'] = True
                session.permanent = True
                with database() as db:
                    db.execute('DELETE FROM admin_attempts')
                return redirect(url_for('admin.dashboard'))
            flash('Incorrect password.')
    return render_template('admin/login.html', csrf_token=token(), configured=configured)


@admin.post('/logout')
@owner_only
def logout():
    csrf_check()
    session.clear()
    return redirect(url_for('admin.login'))


@admin.get('/')
@owner_only
def dashboard():
    return render_template('admin/dashboard.html', projects=items('projects'),
                           certificates=items('certificates'), csrf_token=token())


def safe_image(upload):
    if not upload or not upload.filename:
        return None
    data = upload.read(5*1024*1024+1)
    if len(data) > 5*1024*1024:
        raise ValueError('Image must be 5 MB or smaller.')
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in {'JPEG','PNG','WEBP'} or im.width*im.height > 16_000_000:
                raise ValueError('Use a JPG, PNG or WebP image up to 16 megapixels.')
            im = ImageOps.exif_transpose(im).convert('RGB')
            im.thumbnail((2400,2400))
            out = io.BytesIO()
            im.save(out, format='JPEG', quality=90)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError('The uploaded file is not a supported image.') from e


@admin.route('/<kind>/new', methods=['GET','POST'])
@admin.route('/<kind>/<int:item_id>/edit', methods=['GET','POST'])
@owner_only
def edit(kind, item_id=None):
    if kind not in FIELDS:
        abort(404)
    item = {}
    if item_id is not None:
        with database() as db:
            row = db.execute('SELECT id,kind,title,status,text,issuer,date,link,legacy_image,image IS NOT NULL AS has_image FROM portfolio_items WHERE id=? AND kind=?', (item_id,kind)).fetchone()
        if row is None:
            abort(404)
        item = dict(row)
    if request.method == 'POST':
        csrf_check()
        values = {key: request.form.get(key,'').strip() for key,_,_,_ in FIELDS[kind]}
        errors = []
        for key,label,maximum,required in FIELDS[kind]:
            if (required and not values[key]) or len(values[key]) > maximum:
                errors.append(f'{label}: enter a valid value (maximum {maximum} characters).')
        link = values.get('link','')
        if link:
            try:
                parsed = urlsplit(link)
                if parsed.scheme not in ('http','https') or not parsed.hostname or any(c.isspace() for c in link):
                    raise ValueError
            except ValueError:
                errors.append('Link must be a valid http:// or https:// URL.')
        try:
            image = safe_image(request.files.get('image'))
        except ValueError as e:
            errors.append(str(e))
            image = None
        if not errors:
            keys = list(values)
            with database() as db:
                if item_id is None:
                    db.execute(f"INSERT INTO portfolio_items (kind,{','.join(keys)},image) VALUES ({','.join('?' for _ in range(len(keys)+2))})", [kind,*values.values(),image])
                else:
                    db.execute(f"UPDATE portfolio_items SET {','.join(k+'=?' for k in keys)} WHERE id=? AND kind=?", [*values.values(),item_id,kind])
                    if image is not None or request.form.get('remove_image'):
                        db.execute("UPDATE portfolio_items SET image=?,legacy_image='' WHERE id=? AND kind=?",(image,item_id,kind))
            flash('Saved successfully. Your public portfolio is updated.')
            return redirect(url_for('admin.dashboard'))
        for error in errors:
            flash(error)
        item.update(values)
    return render_template('admin/edit.html', kind=kind, item=item, item_id=item_id,
                           fields=FIELDS[kind], csrf_token=token())


@admin.post('/<kind>/<int:item_id>/delete')
@owner_only
def delete(kind,item_id):
    csrf_check()
    if kind not in FIELDS:
        abort(404)
    with database() as db:
        db.execute('DELETE FROM portfolio_items WHERE kind=? AND id=?',(kind,item_id))
    flash('Item deleted.')
    return redirect(url_for('admin.dashboard'))


def public_image(item_id):
    with database() as db:
        row = db.execute('SELECT image FROM portfolio_items WHERE id=?',(item_id,)).fetchone()
    if not row or row['image'] is None:
        abort(404)
    response = send_file(io.BytesIO(row['image']), mimetype='image/jpeg', max_age=0)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response
