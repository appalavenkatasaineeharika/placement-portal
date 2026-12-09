"""Management commands for the Smart Placement Cell Portal.

  python manage.py init-env        create .env with a random SECRET_KEY
  python manage.py init-db         create all tables and load reference data
  python manage.py upgrade-db      back up, then add new tables/columns after updating the code
  python manage.py create-admin    create the first (super) administrator (asks for a password)
  python manage.py create-officer  create a placement officer account
  python manage.py verify-user     mark a user's email as verified (when SMTP is not set up)
  python manage.py set-active      activate or deactivate an account
  python manage.py send-deadline-reminders  deadline reminders and scheduled announcements (run daily)
  python manage.py backup-db       copy the SQLite database into the backups folder
  python manage.py status          show configuration and database status
"""
import argparse
import getpass
import secrets
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def cmd_init_env(args):
    target = BASE_DIR / ".env"
    example = BASE_DIR / ".env.example"
    if target.exists() and not args.force:
        print(".env already exists. Nothing changed (use --force to overwrite it).")
        return 0
    lines = example.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines:
        if line.startswith("SECRET_KEY="):
            line = "SECRET_KEY=" + secrets.token_hex(32)
        out.append(line)
    target.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("Created .env with a new random SECRET_KEY.")
    print("Open it in VS Code to add email and AI keys when you are ready.")
    return 0


def _make_app():
    from app import create_app

    return create_app()


def cmd_init_db(args):
    from app.seed import seed_reference_data
    from app.utils.schema import upgrade_database

    app = _make_app()
    with app.app_context():
        upgrade_database()
        added = seed_reference_data()
    print("Database tables created.")
    print(
        f"Reference data added: {added['departments']} departments, "
        f"{added['academic_years']} academic year, {added['settings']} settings."
    )
    print("Re-running this command is safe; existing data is never overwritten.")
    return 0


def _create_staff(args, role, label, make_super=False):
    from app.extensions import db
    from app.models import User
    from app.utils.validators import is_valid_email, normalize_email, validate_password_strength

    app = _make_app()
    with app.app_context():
        email = normalize_email(args.email or input(f"{label} email: "))
        if not is_valid_email(email):
            print("That email address is not valid.")
            return 1
        if User.query.filter_by(email=email).first():
            print("A user with that email already exists.")
            return 1
        name = (args.name or input("Full name: ")).strip()
        if not name:
            print("Name is required.")
            return 1

        password = getpass.getpass("Password (hidden while typing): ")
        problems = validate_password_strength(password)
        if problems:
            print("Password is too weak:")
            for problem in problems:
                print(f"  - {problem}")
            return 1
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            return 1

        user = User(email=email, full_name=name, role=role, active=True, email_verified=True, is_super_admin=make_super)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        print(f"{label} '{email}' created. Sign in at the Administrator / Placement Officer login page.")
    return 0


def cmd_upgrade_db(args):
    """Apply schema changes from a newer phase to an existing database, keeping all data."""
    from sqlalchemy.engine import make_url

    from app.seed import seed_reference_data
    from app.utils.schema import upgrade_database

    app = _make_app()
    url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
    if url.get_backend_name() == "sqlite" and url.database and Path(url.database).exists():
        print("Backing up the database first...")
        if cmd_backup_db(args) != 0:
            print("Backup failed, so the upgrade was NOT applied.")
            return 1
    with app.app_context():
        added = upgrade_database()
        seed_reference_data()
    if added:
        print(f"Applied {len(added)} change(s):")
        for change in added:
            print(f"  + {change}")
    else:
        print("No schema changes were needed.")
    print("Database is up to date. Existing data was not changed.")
    return 0


def cmd_create_admin(args):
    from app.models import Role

    # The administrator created from the command line is the super administrator.
    return _create_staff(args, Role.ADMIN, "Super administrator", make_super=True)


def cmd_create_officer(args):
    from app.models import Role

    return _create_staff(args, Role.PLACEMENT_OFFICER, "Placement officer")


def cmd_verify_user(args):
    from app.extensions import db
    from app.models import User
    from app.utils.validators import normalize_email

    app = _make_app()
    with app.app_context():
        user = User.query.filter_by(email=normalize_email(args.email)).first()
        if user is None:
            print("No user with that email.")
            return 1
        user.email_verified = True
        db.session.commit()
        print(f"Email of '{user.email}' is now marked as verified.")
    return 0


def cmd_set_active(args):
    from app.extensions import db
    from app.models import User
    from app.utils.validators import normalize_email

    app = _make_app()
    with app.app_context():
        user = User.query.filter_by(email=normalize_email(args.email)).first()
        if user is None:
            print("No user with that email.")
            return 1
        user.active = args.state == "on"
        db.session.commit()
        print(f"Account '{user.email}' is now {'ACTIVE' if user.active else 'DEACTIVATED'}.")
    return 0


def cmd_backup_db(args):
    from app.services import backup_service

    app = _make_app()
    with app.app_context():
        try:
            path = backup_service.create_backup()
        except backup_service.BackupError as exc:
            print(exc)
            return 1
    print(f"Backup saved to {path}")
    return 0


def cmd_send_deadline_reminders(args):
    from app.services import application_service

    app = _make_app()
    with app.app_context():
        count = application_service.send_deadline_reminders(days=args.days, send_email=not args.no_email)
        from app.services import announcement_service

        released = announcement_service.release_due()
    print(f"Created {count} deadline reminder(s) for jobs closing within {args.days} day(s).")
    print(f"Released {released} scheduled announcement(s).")
    return 0


def cmd_status(args):
    from sqlalchemy import inspect

    from app.extensions import db

    app = _make_app()
    with app.app_context():
        cfg = app.config
        print(f"Environment      : {cfg['APP_ENV']}")
        print(f"Database         : {cfg['SQLALCHEMY_DATABASE_URI']}")
        tables = inspect(db.engine).get_table_names()
        print(f"Tables created   : {len(tables)}")
        print(f"SMTP configured  : {bool(cfg['MAIL_USERNAME'] and cfg['MAIL_PASSWORD'] and cfg['MAIL_DEFAULT_SENDER_ADDRESS'])}")
        key = cfg["ANTHROPIC_API_KEY"] if cfg["AI_PROVIDER"] == "anthropic" else cfg["GEMINI_API_KEY"]
        print(f"AI provider      : {cfg['AI_PROVIDER']} (API key present: {bool(key)})")
        model = cfg["ANTHROPIC_MODEL"] if cfg["AI_PROVIDER"] == "anthropic" else cfg["GEMINI_MODEL"]
        print(f"AI model         : {model}  (AI features enabled: {cfg['AI_FEATURES_ENABLED']})")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Smart Placement Cell Portal management")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init-env", help="create .env with a random SECRET_KEY")
    p.add_argument("--force", action="store_true", help="overwrite an existing .env")
    p.set_defaults(func=cmd_init_env)

    sub.add_parser("init-db", help="create tables and reference data").set_defaults(func=cmd_init_db)
    sub.add_parser("upgrade-db", help="back up and upgrade an existing database").set_defaults(func=cmd_upgrade_db)

    p = sub.add_parser("create-admin", help="create the first administrator")
    p.add_argument("--email")
    p.add_argument("--name")
    p.set_defaults(func=cmd_create_admin)

    p = sub.add_parser("create-officer", help="create a placement officer")
    p.add_argument("--email")
    p.add_argument("--name")
    p.set_defaults(func=cmd_create_officer)

    p = sub.add_parser("verify-user", help="mark an email as verified")
    p.add_argument("--email", required=True)
    p.set_defaults(func=cmd_verify_user)

    p = sub.add_parser("set-active", help="activate or deactivate an account")
    p.add_argument("--email", required=True)
    p.add_argument("--state", choices=["on", "off"], required=True)
    p.set_defaults(func=cmd_set_active)

    p = sub.add_parser("send-deadline-reminders", help="remind eligible students about closing jobs")
    p.add_argument("--days", type=int, default=2, help="remind for jobs closing within this many days")
    p.add_argument("--no-email", action="store_true", help="in-app notifications only")
    p.set_defaults(func=cmd_send_deadline_reminders)

    sub.add_parser("backup-db", help="back up the SQLite database").set_defaults(func=cmd_backup_db)
    sub.add_parser("status", help="show configuration status").set_defaults(func=cmd_status)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
