import datetime
import http.server
import json
import re
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

PORT = 8000
ROOT_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
DATA_FILE = ROOT_DIR / "data" / "points.json"
BUILD_SCRIPT = ROOT_DIR / "build_map.py"


def find_python_executable():
    if not getattr(sys, "frozen", False):
        return sys.executable

    venv_python = ROOT_DIR / ".venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        return str(venv_python)
    for cmd in ("py", "python", "python3"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def rebuild_map():
    py_exe = find_python_executable()
    if not py_exe:
        raise RuntimeError("Python не найден для запуска build_map.py")
    if not BUILD_SCRIPT.exists():
        raise RuntimeError(f"Файл сборки не найден: {BUILD_SCRIPT}")
    subprocess.run([py_exe, str(BUILD_SCRIPT)], cwd=str(ROOT_DIR), check=True)


def replace_points(content):
    with tempfile.TemporaryDirectory(dir=DATA_FILE.parent) as temp:
        staged = Path(temp) / DATA_FILE.name
        staged.write_bytes(content)
        staged.replace(DATA_FILE)


def save_and_rebuild(data, original):
    content = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    replace_points(content.encode("utf-8"))
    try:
        rebuild_map()
    except Exception:
        replace_points(original)
        raise


def generate_next_id(points, primary_category):
    prefix_map = {"batteries": "bat", "electronics": "elec", "recyclables": "rec", "swap": "swap", "monitoring": "mon"}
    short = prefix_map.get(primary_category, "pt")
    pattern = re.compile(rf"^ufa-{re.escape(short)}-(\d+)$")
    max_num = max((int(m.group(1)) for p in points if (m := pattern.match(p.get("id", "")))), default=0)
    existing = {p.get("id") for p in points}
    num = max_num + 1
    while f"ufa-{short}-{num:02d}" in existing:
        num += 1
    return f"ufa-{short}-{num:02d}"


class EcoMapHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT_DIR), **kwargs)

    def log_message(self, format, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            self._send_json(200, {"mode": "server"})
        else:
            super().do_GET()

    def do_POST(self):
        if self.path != "/api/add_point":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("Ожидается объект JSON.")
            original = DATA_FILE.read_bytes()
            data = json.loads(original)
            categories_meta = data.get("categories_meta", {})

            name = str(payload.get("name", "")).strip()
            address = str(payload.get("address", "")).strip()
            note = str(payload.get("note", "")).strip()
            source_url = str(payload.get("source_url", "")).strip()
            categories = payload.get("categories", [])
            lat = round(float(payload["lat"]), 6)
            lon = round(float(payload["lon"]), 6)

            if not name or not address:
                raise ValueError("Укажите название и адрес.")
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError("Некорректные координаты.")
            if not isinstance(categories, list) or not categories or any(c not in categories_meta for c in categories):
                raise ValueError("Выберите корректную категорию.")
            if source_url:
                parsed = urlsplit(source_url)
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    raise ValueError("Ссылка должна начинаться с http:// или https://")

            new_id = generate_next_id(data["points"], categories[0])
            new_point = {
                "id": new_id,
                "name": name,
                "address": address,
                "lat": lat,
                "lon": lon,
                "categories": categories,
                "note": note,
                "source_url": source_url,
                "checked_at": datetime.date.today().isoformat(),
            }

            data["points"].append(new_point)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            self._send_json(400, {"error": str(exc)})
            return
        except OSError as exc:
            self._send_json(500, {"error": str(exc)})
            return

        try:
            save_and_rebuild(data, original)
        except Exception as exc:
            print(f"[!] Ошибка добавления точки: {exc}")
            self._send_json(500, {"error": "Не удалось сохранить точку и обновить карту. Проверьте журнал лаунчера."})
            return
        self._send_json(200, {"status": "rebuilt", "point": new_point})



def open_browser():
    webbrowser.open(f"http://127.0.0.1:{PORT}/docs/index.html")


class ReusableTCPServer(socketserver.TCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    with ReusableTCPServer(("127.0.0.1", PORT), EcoMapHandler) as httpd:
        try:
            rebuild_map()
        except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
            raise SystemExit(f"Не удалось обновить карту: {error}") from error

        print(f"EcoMap запущен: http://127.0.0.1:{PORT}/docs/index.html")
        threading.Timer(0.8, open_browser).start()
        httpd.serve_forever()
