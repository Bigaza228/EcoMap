import http.server
import socketserver
import sys
import threading
import webbrowser
from pathlib import Path

PORT = 8000
ROOT_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def log_message(self, format, *args):
        pass


def open_browser():
    webbrowser.open(f"http://127.0.0.1:{PORT}/docs/index.html")


if __name__ == "__main__":
    print(f"Сервер запущен: http://127.0.0.1:{PORT}/docs/index.html")
    threading.Timer(1.0, open_browser).start()
    with socketserver.TCPServer(("127.0.0.1", PORT), QuietHandler) as httpd:
        httpd.serve_forever()
