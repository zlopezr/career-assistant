"""Start the app: python -m app (from the backend folder). Opens the browser automatically."""
from __future__ import annotations

import threading
import webbrowser

import uvicorn

from . import config
from .main import create_app


def main() -> None:
    url = f"http://{config.HOST}:{config.PORT}"
    print(f"AI Career Assistant running at {url}  (close this window to stop)")
    print(f"Data folder: {config.DATA_DIR}")
    threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(), host=config.HOST, port=config.PORT, log_level="warning")


if __name__ == "__main__":
    main()
