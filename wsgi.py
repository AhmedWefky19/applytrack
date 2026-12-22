"""WSGI entry point for production servers such as gunicorn.

    gunicorn wsgi:app --bind 0.0.0.0:$PORT

The Flask app is built by a factory (``applytrack.app.create_app``), so there is
no module-level ``app`` to import. The database path comes from
``$APPLYTRACK_DB`` and defaults to ``./applytrack.db``.
"""

from applytrack.app import create_app

app = create_app()

if __name__ == "__main__":  # pragma: no cover - handy for a quick local check
    app.run(host="127.0.0.1", port=5000)
