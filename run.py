"""Development/WSGI entrypoint: flask --app run.py run --port 5001"""

import os

from app import create_app

app = create_app(os.environ.get("TMS_CONFIG", "dev"))

if __name__ == "__main__":
    app.run(host=os.environ.get("TMS_HOST", "127.0.0.1"), port=int(os.environ.get("TMS_PORT", "5001")))
