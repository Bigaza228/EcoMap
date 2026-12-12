"""Переносит проверенные командой кандидаты из JSON-очереди в EcoMap."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
POINTS_FILE = DATA_DIR / "points.json"
MATERIALS_FILE = DATA_DIR / "materials.json"
CANDIDATES_FILE = DATA_DIR / "discovery_candidates.json"
DUPLICATE_DISTANCE_KM = 0.025


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def atomic_write(path: Path, value) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    from math import radians, sin, cos, atan2, sqrt

    phi1, phi2 = radians(lat1), radians(lat2)
    d_phi = radians(lat2 - lat1)
    d_lon = radians(lon2 - lon1)
    value = sin(d_phi / 2) ** 2 + cos(phi1) * cos(phi2) * sin(d_lon / 2) ** 2
    return 2 * radius * atan2(sqrt(value), sqrt(1 - value))


def validate_candidate(candidate: dict, categories: set[str], material_ids: set[str]) -> list[str]:
    errors = []
    if not isinstance(candidate, dict):
        return ["запись должна быть JSON-объектом"]

    for field in ("id", "name", "address", "source_url"):
        value = candidate.get(field)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"нет обязательного поля {field}")

    try:
        lat = float(candidate["lat"])
        lon = float(candidate["lon"])
        if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
            errors.append("координаты вне допустимого диапазона")
    except (KeyError, TypeError, ValueError):
        errors.append("некорректные координаты")

    point_categories = candidate.get("categories")
    if not isinstance(point_categories, list) or not point_categories:
        errors.append("не указаны категории")
    elif any(not isinstance(item, str) for item in point_categories):
        errors.append("категории должны быть строками")
    elif set(point_categories) - categories:
        errors.append("неизвестные категории: " + ", ".join(sorted(set(point_categories) - categories)))

    accepted = candidate.get("accepted_materials", [])
    if not isinstance(accepted, list) or any(not isinstance(item, str) for item in accepted):
        errors.append("accepted_materials должен быть списком ID материалов")
    elif set(accepted) - material_ids:
        errors.append("неизвестные материалы: " + ", ".join(sorted(set(accepted) - material_ids)))

    source_url = candidate.get("source_url", "")
    if source_url and not source_url.startswith(("https://", "http://")):
        errors.append("source_url должен начинаться с http:// или https://")

    # Пустая дата означает, что запись ещё не проверена. Заполненная дата
    # должна быть настоящей датой ISO и не может быть в будущем.
    checked_at = candidate.get("checked_at", "")
    if not isinstance(checked_at, str):
        errors.append("checked_at должен быть строкой с датой или пустой строкой")
    elif checked_at:
        try:
            checked_date = date.fromisoformat(checked_at)
            if checked_date.isoformat() != checked_at:
                errors.append("checked_at должен быть в формате ГГГГ-ММ-ДД")
            elif checked_date > date.today():
                errors.append("checked_at не может быть датой из будущего")
        except (TypeError, ValueError):
            errors.append("checked_at должен быть пустым или иметь формат ГГГГ-ММ-ДД")

    return errors


def is_duplicate(candidate: dict, existing_points: list[dict], existing_ids: set[str], existing_sources: set[str]) -> bool:
    if candidate["id"] in existing_ids or candidate.get("source_url") in existing_sources:
        return True
    try:
        lat, lon = float(candidate["lat"]), float(candidate["lon"])
    except (KeyError, TypeError, ValueError):
        return False
    for point in existing_points:
        try:
            distance = distance_km(lat, lon, float(point["lat"]), float(point["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        if distance <= DUPLICATE_DISTANCE_KM:
            return True
    return False


def main() -> None:
    if not CANDIDATES_FILE.exists():
        raise SystemExit("Не найден data/discovery_candidates.json. Сначала запустите collect_points.py.")

    points_data = read_json(POINTS_FILE)
    materials_data = read_json(MATERIALS_FILE)
    candidate_data = read_json(CANDIDATES_FILE)
    if not isinstance(candidate_data, dict) or not isinstance(candidate_data.get("points"), list):
        raise SystemExit("Неверный формат data/discovery_candidates.json: ожидался объект со списком points.")

    candidates = candidate_data["points"]
    if not candidates:
        print("Очередь discovery_candidates.json пуста. Переносить нечего.")
        return

    categories = set(points_data["categories_meta"])
    material_ids = {item["id"] for item in materials_data.get("materials", [])}
    existing_ids = {point.get("id") for point in points_data["points"]}
    existing_sources = {point.get("source_url") for point in points_data["points"] if point.get("source_url")}

    ready = []
    pending = []
    invalid_ready = []

    print(f"Кандидатов в очереди: {len(candidates)}\n")
    for index, candidate in enumerate(candidates, start=1):
        if not isinstance(candidate, dict):
            pending.append(candidate)
            print(f"{index:>3}. Некорректная запись — исправьте или удалите её в JSON")
            continue

        raw_checked_at = candidate.get("checked_at", "")
        checked_at = raw_checked_at.strip() if isinstance(raw_checked_at, str) else ""
        errors = validate_candidate(candidate, categories, material_ids)
        label = candidate.get("name", "Без названия")
        address = candidate.get("address", "")
        status = "ГОТОВА К ПЕРЕНОСУ" if checked_at and not errors else "ОЖИДАЕТ ПРОВЕРКИ"
        print(f"{index:>3}. [{status}] {label} — {address}")
        if errors:
            for error in errors:
                print(f"     Ошибка: {error}")
            if checked_at:
                invalid_ready.append((index, errors))
        if checked_at and not errors:
            ready.append(candidate)
        else:
            pending.append(candidate)

    if invalid_ready:
        print("\nЕсть записи с заполненной датой проверки, но с ошибками. Исправьте их перед переносом.")
        raise SystemExit(1)

    if not ready:
        print(
            "\nПока нет записей, готовых к переносу.\n"
            "Проверьте кандидатов в data/discovery_candidates.json и заполните checked_at "
            "датой проверки (ГГГГ-ММ-ДД) только у тех записей, которые вы действительно проверили."
        )
        return

    print(f"\nГотово к переносу: {len(ready)}. Останется на проверку: {len(pending)}.")
    print("Проверьте, что у отмеченных записей верны название, адрес, координаты и материалы.")
    try:
        confirmation = input("Для добавления проверенных записей в основную базу введите ДОБАВИТЬ: ").strip().upper()
    except EOFError:
        confirmation = ""
    if confirmation != "ДОБАВИТЬ":
        print("Перенос отменён. Файлы не изменены.")
        return

    imported = []
    duplicates = 0
    accepted_by_point = materials_data.setdefault("point_acceptance", {})
    for candidate in ready:
        if is_duplicate(candidate, points_data["points"] + imported, existing_ids, existing_sources):
            duplicates += 1
            continue

        accepted = sorted(set(candidate.get("accepted_materials", [])))
        point = {
            key: value
            for key, value in candidate.items()
            if key not in {"accepted_materials", "needs_confirmation", "review_status"}
        }
        point["checked_at"] = candidate["checked_at"]
        note = str(point.get("note", ""))
        note = note.replace(
            "EcoMap ещё не проверял этот пункт — перед поездкой уточните условия приёма.",
            f"Сведения сверены командой EcoMap по открытым данным {point['checked_at']}. "
            "Перед поездкой уточните актуальные условия у оператора.",
        )
        point["note"] = note
        imported.append(point)
        existing_ids.add(point["id"])
        if point.get("source_url"):
            existing_sources.add(point["source_url"])
        if accepted:
            accepted_by_point[point["id"]] = accepted

    points_data["points"].extend(imported)
    candidate_data["points"] = pending

    original_points = POINTS_FILE.read_bytes()
    original_materials = MATERIALS_FILE.read_bytes()
    original_candidates = CANDIDATES_FILE.read_bytes()
    try:
        atomic_write(POINTS_FILE, points_data)
        atomic_write(MATERIALS_FILE, materials_data)
        atomic_write(CANDIDATES_FILE, candidate_data)
    except Exception:
        POINTS_FILE.write_bytes(original_points)
        MATERIALS_FILE.write_bytes(original_materials)
        CANDIDATES_FILE.write_bytes(original_candidates)
        raise

    print(f"\nДобавлено в data/points.json: {len(imported)}.")
    print(f"Пропущено как дубликаты: {duplicates}.")
    print(f"Осталось в discovery_candidates.json: {len(pending)} непроверенных записей.")
    print("Подтверждённые материалы записаны в data/materials.json → point_acceptance.")
    print("Каталог материалов materials.json → materials не изменялся.")


if __name__ == "__main__":
    main()
