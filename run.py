"""Entry point to run HumanNet.AI locally from terminal or VS Code."""

from humannet import create_app
from humannet.config import get_settings

app = create_app()

if __name__ == "__main__":
    settings = get_settings()
    app.run(host=settings.host, port=settings.port, debug=True)
