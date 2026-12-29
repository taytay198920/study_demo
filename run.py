"""Entrypoint.

    .venv/bin/python run.py                 # dev server (threaded), 127.0.0.1:5001
    TSM_HOST=0.0.0.0 .venv/bin/python run.py  # LAN access

For production use a real WSGI server (waitress/gunicorn) - see README.
"""

from __future__ import annotations

import os

from tsm import create_app

app = create_app(os.environ.get("TSM_CONFIG", "dev"))

if __name__ == "__main__":
    app.run(
        host=os.environ.get("TSM_HOST", "127.0.0.1"),
        port=int(os.environ.get("TSM_PORT", "5001")),
        threaded=True,  # one thread per request; SQLite WAL handles the rest
    )
