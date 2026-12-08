"""Entry point to run HumanNet.AI locally from terminal or VS Code."""

import os

from humannet import create_app
from humannet.config import get_settings

app = create_app()

if __name__ == "__main__":
    settings = get_settings()
    debug_mode = os.getenv("FLASK_DEBUG", "0").strip().lower() in ("1", "true", "yes")
    app.run(host=settings.host, port=settings.port, debug=debug_mode)
