"""Configure local admin credentials without storing a plaintext password."""
from getpass import getpass
from pathlib import Path
import secrets
from werkzeug.security import generate_password_hash

path = Path(__file__).resolve().parent / '.env'
password = getpass('Choose an admin password (at least 12 characters): ')
if len(password) < 12 or password != getpass('Confirm password: '):
    raise SystemExit('Password is too short or confirmation does not match. Nothing changed.')
lines = path.read_text(encoding='utf-8').splitlines() if path.exists() else []
lines = [line for line in lines if line.split('=',1)[0].strip() not in {'ADMIN_PASSWORD_HASH','SECRET_KEY'}]
lines.extend(['SECRET_KEY='+secrets.token_hex(32), 'ADMIN_PASSWORD_HASH='+generate_password_hash(password)])
path.write_text('\n'.join(lines)+'\n', encoding='utf-8')
print('Admin configured. Restart the Flask app, then open http://127.0.0.1:5000/admin/.')
