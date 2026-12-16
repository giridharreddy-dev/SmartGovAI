"""WSGI entry point for production servers (e.g., gunicorn or waitress)."""

from app import create_app

app = create_app()
