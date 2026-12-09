"""Application factory for the Smart Placement Cell Portal."""
import logging
import os
from logging.handlers import RotatingFileHandler

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import current_user
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import csrf, db, limiter, login_manager, mail, migrate
from config import CONFIG_MAP


def create_app(config_name=None, overrides=None):
    config_name = config_name or os.environ.get("APP_ENV", "development")
    if config_name not in CONFIG_MAP:
        raise RuntimeError(
            f"Unknown APP_ENV '{config_name}'. Use one of: {', '.join(CONFIG_MAP)}."
        )

    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(CONFIG_MAP[config_name])
    app.config["APP_ENV"] = config_name
    app.config.update(overrides or {})  # used by tests that need a file database

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError(
            "SECRET_KEY is not set. Run 'python manage.py init-env' to create your .env file "
            "with a secure random key."
        )

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    # Importing the models registers every table with SQLAlchemy.
    from app import models  # noqa: F401

    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    mail.init_app(app)
    limiter.init_app(app)

    configure_logging(app)
    register_blueprints(app)
    register_error_handlers(app)
    register_template_context(app)
    register_security_headers(app)
    register_access_hooks(app)
    return app


def register_blueprints(app):
    from app.routes import register_all

    register_all(app)


def register_template_context(app):
    from app.utils.settings import get_all_settings

    from app.models import Role
    from app.utils.permissions import has_permission

    @app.context_processor
    def inject_site_settings():
        is_staff = current_user.is_authenticated and current_user.role in (Role.ADMIN, Role.PLACEMENT_OFFICER)
        return {
            "site": get_all_settings(),
            "can": lambda permission: current_user.is_authenticated and has_permission(current_user, permission),
            # Shared staff pages use the sidebar that matches the signed-in role.
            "staff_layout": "admin/layout.html" if is_staff and current_user.role == Role.ADMIN else "placement/layout.html",
        }


def register_access_hooks(app):
    """Force a password change when an administrator issued a temporary password."""
    allowed = {"auth.change_password", "auth.logout", "static", "main.institution_logo"}

    @app.before_request
    def require_password_change():
        if (current_user.is_authenticated and current_user.must_change_password
                and request.endpoint and request.endpoint not in allowed):
            flash("You are using a temporary password. Please choose a new one to continue.", "warning")
            return redirect(url_for("auth.change_password"))


def register_security_headers(app):
    @app.after_request
    def add_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if app.config["APP_ENV"] == "production":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def register_error_handlers(app):
    def render_error(code, title, message):
        return render_template("errors/error.html", code=code, title=title, message=message), code

    @app.errorhandler(403)
    def forbidden(_):
        return render_error(403, "Access denied", "You do not have permission to view this page.")

    @app.errorhandler(404)
    def not_found(_):
        return render_error(404, "Page not found", "The page you requested does not exist.")

    @app.errorhandler(413)
    def too_large(_):
        limit = app.config["MAX_UPLOAD_MB"]
        return render_error(413, "File too large", f"Uploaded files must be {limit} MB or smaller.")

    @app.errorhandler(429)
    def rate_limited(_):
        return render_error(429, "Too many requests", "Please wait a little while and try again.")

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        db.session.rollback()
        app.logger.exception("Database error: %s", error)
        return render_error(500, "Something went wrong", "A database error occurred. It has been logged.")

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        app.logger.exception("Server error: %s", error)
        return render_error(500, "Something went wrong", "An unexpected error occurred. It has been logged.")


def configure_logging(app):
    if app.config.get("TESTING"):
        return
    log_dir = app.config["LOG_DIR"]
    os.makedirs(log_dir, exist_ok=True)
    handler = RotatingFileHandler(
        os.path.join(log_dir, "portal.log"), maxBytes=1_000_000, backupCount=5, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s")
    )
    handler.setLevel(logging.INFO)
    app.logger.addHandler(handler)
    app.logger.setLevel(logging.INFO)
