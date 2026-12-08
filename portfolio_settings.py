"""Profile and skills management; reuses the existing owner login and database."""
import io
import json
import re
from urllib.parse import urlsplit

from flask import abort, flash, redirect, render_template, request, send_file, url_for
from portfolio_admin import admin, database, owner_only, csrf_check, token, safe_image

PROFILE_FIELDS = [('name','Display name',100,True), ('email','Public email address',254,True),
                  ('phone','Public phone number',60,False), ('location','Location',150,False),
                  ('availability','Availability',300,False)]
LEVELS = ['Beginner','Developing','Intermediate','Advanced','Expert']
COLORS = ['amber','red','teal']


def init_settings(profile, socials, skills):
    with database() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS portfolio_settings (id INTEGER PRIMARY KEY CHECK(id=1), profile TEXT NOT NULL, socials TEXT NOT NULL, photo BLOB)')
        db.execute('CREATE TABLE IF NOT EXISTS portfolio_skills (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, level TEXT NOT NULL, tools TEXT NOT NULL, color TEXT NOT NULL)')
        if not db.execute('SELECT 1 FROM portfolio_settings WHERE id=1').fetchone():
            db.execute('INSERT INTO portfolio_settings (id,profile,socials) VALUES (1,?,?)', (json.dumps(profile), json.dumps(socials)))
            for skill in skills:
                level = skill.get('level')
                if level not in LEVELS:
                    level = 'Developing'
                db.execute('INSERT INTO portfolio_skills (name,level,tools,color) VALUES (?,?,?,?)', (skill['name'],level,skill.get('tools',''),skill.get('color') if skill.get('color') in COLORS else 'amber'))


def public_settings():
    with database() as db:
        row = db.execute('SELECT profile,socials,photo IS NOT NULL AS has_photo FROM portfolio_settings WHERE id=1').fetchone()
        skills = [dict(s) for s in db.execute('SELECT * FROM portfolio_skills ORDER BY id')]
    profile = json.loads(row['profile'])
    profile['photo_uploaded'] = bool(row['has_photo'])
    return profile, json.loads(row['socials']), skills


def valid_url(value):
    if not value:
        return True
    try:
        parsed = urlsplit(value)
        return parsed.scheme in ('https','http') and bool(parsed.hostname) and not any(c.isspace() for c in value)
    except ValueError:
        return False


@admin.route('/profile', methods=['GET','POST'])
@owner_only
def profile_settings():
    profile, socials, _ = public_settings()
    if request.method == 'POST':
        csrf_check()
        errors = []
        for key,label,maximum,required in PROFILE_FIELDS:
            value = request.form.get(key,'').strip()
            if (required and not value) or len(value)>maximum or any(c in value for c in '\r\n'):
                errors.append(f'{label}: enter a valid value (maximum {maximum} characters).')
            profile[key] = value
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+',profile['email']):
            errors.append('Enter a valid public email address.')
        if profile['phone'] and not re.fullmatch(r'[+0-9(). \-]+', profile['phone']):
            errors.append('Enter a valid phone number.')
        for i,social in enumerate(socials):
            social['url'] = request.form.get(f'social_{i}','').strip()
            if len(social['url'])>1000 or not valid_url(social['url']):
                errors.append(f"{social['name']}: enter a valid http:// or https:// URL.")
        try:
            photo = safe_image(request.files.get('photo'))
        except ValueError as e:
            errors.append(str(e)); photo = None
        if not errors:
            remove = bool(request.form.get('remove_photo'))
            if photo is not None or remove:
                profile['photo'] = ''
            profile.pop('photo_uploaded',None)
            with database() as db:
                db.execute('UPDATE portfolio_settings SET profile=?,socials=? WHERE id=1',(json.dumps(profile),json.dumps(socials)))
                if photo is not None or remove:
                    db.execute('UPDATE portfolio_settings SET photo=? WHERE id=1',(photo,))
            flash('Profile settings saved.')
            return redirect(url_for('admin.profile_settings'))
        for error in errors:
            flash(error)
    return render_template('admin/profile_settings.html',profile=profile,socials=socials,fields=PROFILE_FIELDS,csrf_token=token())


def profile_photo():
    with database() as db:
        row = db.execute('SELECT photo FROM portfolio_settings WHERE id=1').fetchone()
    if not row or row['photo'] is None:
        abort(404)
    response = send_file(io.BytesIO(row['photo']),mimetype='image/jpeg',max_age=0)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


@admin.get('/skills')
@owner_only
def skills_settings():
    return render_template('admin/skills_settings.html',skills=public_settings()[2],csrf_token=token())


@admin.route('/skills/new', methods=['GET','POST'])
@admin.route('/skills/<int:skill_id>/edit', methods=['GET','POST'])
@owner_only
def skill_edit(skill_id=None):
    skill = {'name':'','tools':'','level':'Developing','color':'amber'}
    if skill_id is not None:
        with database() as db:
            row = db.execute('SELECT * FROM portfolio_skills WHERE id=?',(skill_id,)).fetchone()
        if not row:
            abort(404)
        skill.update(dict(row))
    if request.method == 'POST':
        csrf_check()
        skill.update({k:request.form.get(k,'').strip() for k in ('name','level','tools','color')})
        if not skill['name'] or len(skill['name'])>100 or len(skill['tools'])>300 or skill['level'] not in LEVELS or skill['color'] not in COLORS:
            flash('Enter a skill name (up to 100 characters), valid level and color, and tools (up to 300 characters).')
        else:
            values = [skill[k] for k in ('name','level','tools','color')]
            with database() as db:
                if skill_id is None:
                    db.execute('INSERT INTO portfolio_skills (name,level,tools,color) VALUES (?,?,?,?)',values)
                else:
                    db.execute('UPDATE portfolio_skills SET name=?,level=?,tools=?,color=? WHERE id=?',values+[skill_id])
            flash('Skill saved.')
            return redirect(url_for('admin.skills_settings'))
    return render_template('admin/skill_edit.html',skill=skill,skill_id=skill_id,levels=LEVELS,colors=COLORS,csrf_token=token())


@admin.post('/skills/<int:skill_id>/delete')
@owner_only
def skill_delete(skill_id):
    csrf_check()
    with database() as db:
        db.execute('DELETE FROM portfolio_skills WHERE id=?',(skill_id,))
    flash('Skill deleted.')
    return redirect(url_for('admin.skills_settings'))
