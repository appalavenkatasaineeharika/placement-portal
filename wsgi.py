"""Production entry point (used with waitress, see README)."""
from app import create_app

app = create_app("production")
