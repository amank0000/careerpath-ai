"""Promote an existing account to administrator from a trusted server shell."""
import sys
from sqlalchemy import select
from main import SessionLocal, User

if len(sys.argv) != 2:
    raise SystemExit('Usage: python promote_admin.py user@example.com')
email = sys.argv[1].strip().lower()
with SessionLocal() as db:
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        raise SystemExit('No account found. Register the account first.')
    user.role = 'admin'
    db.commit()
    print(f'Administrator role granted to {user.email}.')
