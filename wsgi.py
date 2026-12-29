"""WSGI entrypoint for waitress / gunicorn.

    waitress-serve --listen=0.0.0.0:5001 --threads=16 wsgi:app
    gunicorn -w 4 --threads 8 -b 0.0.0.0:5001 wsgi:app

Multiple processes are safe: WAL allows one writer + many readers across
processes, and busy_timeout makes writers wait instead of failing.
"""

from tsm import create_app

app = create_app("prod")
