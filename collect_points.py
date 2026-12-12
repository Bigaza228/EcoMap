"""Сборщик новых пунктов переработки из OpenStreetMap для EcoMap.

Скрипт добавляет найденные записи только в data/discovery_candidates.json.
Основная база points.json не изменяется.
"""

from __future__ import annotations

import json
import math
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
POINTS_FILE = DATA_DIR / "points.json"
CANDIDATES_FILE = DATA_DIR / "discovery_candidates.json"

# Regional Overpass instances maintained by ovp.dresel.systems.
# CORS is open for the website client. There is no single worldwide database:
# Kazan/Yekaterinburg/Vladivostok are in the Asia extract; Moscow/St Petersburg
# are in Europe. An empty HTTP 200 response may mean the wrong regional extract,
# so query_overpass() tries the fallback region before returning an empty result.
OVERPASS_ENDPOINTS = {
    "europe": ("Overpass Europe", "https://ovp.dresel.systems/api/interpreter"),
    "north_america": ("Overpass North America", "https://ovp.dresel.systems/api-na/interpreter"),
    "central_america": ("Overpass Central America", "https://ovp.dresel.systems/api-ca/interpreter"),
    "south_america": ("Overpass South America", "https://ovp.dresel.systems/api-sa/interpreter"),
    "asia": ("Overpass Asia", "https://ovp.dresel.systems/api-as/interpreter"),
    "africa": ("Overpass Africa", "https://ovp.dresel.systems/api-af/interpreter"),
    "oceania": ("Overpass Oceania", "https://ovp.dresel.systems/api-oc/interpreter"),
}
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = "EcoMap-Discovery/1.0 (https://github.com/Bigaza228/EcoMap)"

START_RADIUS_KM = 30.0
RING_STEP_KM = 20.0
MAX_RADIUS_KM = 250.0
MAX_REQUESTS_PER_RUN = 8
SECONDS_BETWEEN_REQUESTS = 3.0
REQUEST_TIMEOUT = 35

# Принимаем только явно отмеченные в OSM типы материалов.
# Широкие/неоднозначные теги намеренно не превращаются в конкретный материал.
OSM_MATERIAL_TAGS = {
    "recycling:batteries": "batteries",
    "recycling:car_batteries": "auto_akb",
    "recycling:mobile_phones": "phones",
    "recycling:electrical_appliances": "electronics",
    "recycling:small_electrical_appliances": "electronics",
    "recycling:computers": "electronics",
    "recycling:chargers": "chargers",
    "recycling:paper": "paper",
    "recycling:cardboard": "cardboard",
    "recycling:plastic_bottles": "pet_bottles",
    "recycling:plastic_caps": "plastic_caps",
    "recycling:plastic_bags": "plastic_film",
    "recycling:glass": "glass",
    "recycling:glass_bottles": "glass",
    "recycling:scrap_metal": "metal_scrap",
    "recycling:clothes": "clothing",
    "recycling:textiles": "textile",
    "recycling:shoes": "shoes",
    "recycling:books": "books",
    "recycling:household_items": "household_items",
}

MATERIAL_CATEGORIES = {
    "batteries": "batteries",
    "auto_akb": "auto_akb",
    "phones": "electronics",
    "electronics": "electronics",
    "chargers": "electronics",
    "paper": "recyclables",
    "cardboard": "recyclables",
    "pet_bottles": "recyclables",
    "other_plastic": "recyclables",
    "plastic_film": "recyclables",
    "plastic_caps": "recyclables",
    "glass": "recyclables",
    "aluminum_cans": "recyclables",
    "metal_scrap": "metal_scrap",
    "clothing": "swap",
    "textile": "swap",
    "shoes": "swap",
    "books": "swap",
    "household_items": "swap",
}


def load_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_json(path: Path, value) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    value = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * radius * math.atan2(math.sqrt(value), math.sqrt(1 - value))


def geocode_city(city: str) -> dict:
    """Один раз определяет центр введённого города через Nominatim."""
    query = urlencode({"q": city, "format": "jsonv2", "limit": 1})
    request = Request(
        f"{NOMINATIM_URL}?{query}",
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
        results = json.loads(response.read().decode("utf-8"))
    if not results:
        raise ValueError(f"Не удалось найти город «{city}». Попробуйте уточнить название.")
    result = results[0]
    return {
        "city": city,
        "lat": float(result["lat"]),
        "lon": float(result["lon"]),
    }


def ring_bbox(lat: float, lon: float, outer_radius_km: float) -> tuple[float, float, float, float]:
    lat_delta = outer_radius_km / 110.574
    cos_lat = max(0.15, math.cos(math.radians(lat)))
    lon_delta = outer_radius_km / (111.320 * cos_lat)
    south = max(-90.0, lat - lat_delta)
    north = min(90.0, lat + lat_delta)
    west = max(-180.0, lon - lon_delta)
    east = min(180.0, lon + lon_delta)
    return south, west, north, east


def overpass_endpoints_for(lat: float, lon: float) -> list[tuple[str, str]]:
    """Выбирает региональные выгрузки; соседний регион нужен как fallback."""
    def pick(*keys: str) -> list[tuple[str, str]]:
        return [OVERPASS_ENDPOINTS[key] for key in keys if key in OVERPASS_ENDPOINTS]

    # Россия: по данным FAQ сервиса Казань/Екатеринбург/Владивосток находятся
    # в Asia, Москва/Санкт-Петербург — в Europe. На границе проверяем оба.
    if 45 <= lat <= 82 and 27 <= lon <= 180:
        return pick("asia", "europe") if lon >= 43 else pick("europe", "asia")

    if lon < -30:
        if 7 <= lat <= 18 and -118 <= lon <= -60:
            return pick("central_america", "north_america")
        if lat < 15:
            return pick("south_america", "central_america")
        return pick("north_america", "central_america")

    if lat <= 0 and 110 <= lon <= 180:
        return pick("oceania", "asia")

    if -36 <= lat <= 38 and -20 <= lon <= 55:
        if lon > 42 and lat > 10:
            return pick("asia", "africa")
        return pick("africa", "europe")

    if lon >= 43:
        return pick("asia", "europe")
    return pick("europe", "asia")


def query_overpass(origin: dict, outer_radius_km: float) -> tuple[list[dict], str]:
    """Запрашивает подходящий региональный Overpass и пробует соседний при пустом ответе."""
    south, west, north, east = ring_bbox(origin["lat"], origin["lon"], outer_radius_km)
    bbox = f"({south:.6f},{west:.6f},{north:.6f},{east:.6f})"
    query = (
        "[out:json][timeout:30];\n"
        f"nwr[\"amenity\"~\"^(recycling|public_bookcase|give_box|freeshop)$\"]{bbox};\n"
        "out center tags;"
    )
    errors = []
    empty_result = None

    for provider_name, endpoint in overpass_endpoints_for(origin["lat"], origin["lon"]):
        request = Request(
            endpoint,
            data=urlencode({"data": query}).encode("utf-8"),
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                payload = json.loads(response.read().decode("utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("elements"), list):
                raise RuntimeError("неожиданный формат ответа")
            remark = str(payload.get("remark") or "").strip()
            if remark:
                raise RuntimeError(remark[:240])
            elements = payload["elements"]
            if elements:
                return elements, provider_name
            # Региональный сервер может честно вернуть HTTP 200 с пустым []
            # для координат, которые входят в соседнюю выгрузку.
            empty_result = (elements, provider_name)
        except HTTPError as error:
            if error.code == 400:
                try:
                    details = error.read(500).decode("utf-8", "replace").strip()
                except Exception:
                    details = ""
                raise RuntimeError(f"Overpass отклонил запрос (HTTP 400): {details[:180]}") from error
            errors.append(f"{provider_name}: HTTP {error.code}")
        except (URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError, RuntimeError) as error:
            errors.append(f"{provider_name}: {str(error)[:180]}")

    if empty_result is not None and not errors:
        return empty_result

    raise RuntimeError(
        "Региональные источники OpenStreetMap временно недоступны. "
        + "; ".join(errors)
        + ". Прогресс сохранён — повторите запуск позже."
    )


def get_coordinates(element: dict) -> tuple[float, float] | None:
    if "lat" in element and "lon" in element:
        return float(element["lat"]), float(element["lon"])
    center = element.get("center") or {}
    if "lat" in center and "lon" in center:
        return float(center["lat"]), float(center["lon"])
    return None


def accepted_materials(tags: dict) -> list[str]:
    result = set()
    for tag, material_id in OSM_MATERIAL_TAGS.items():
        if str(tags.get(tag, "")).strip().lower() == "yes":
            result.add(material_id)
    return sorted(result)


def categories_for_materials(material_ids: list[str]) -> list[str]:
    categories = {MATERIAL_CATEGORIES[item] for item in material_ids if item in MATERIAL_CATEGORIES}
    # amenity=recycling подтверждает назначение места, но не конкретную фракцию.
    if not categories:
        categories.add("recyclables")
    return sorted(categories)


def format_address(tags: dict) -> str:
    street = tags.get("addr:street") or tags.get("addr:place")
    house = tags.get("addr:housenumber")
    city = tags.get("addr:city")
    parts = []
    if city:
        parts.append(f"г. {city}")
    if street:
        parts.append(f"ул. {street}" if not str(street).lower().startswith(("ул.", "проспект", "шоссе", "переулок")) else str(street))
    if house:
        parts.append(str(house))
    if tags.get("addr:suburb") and not city:
        parts.insert(0, str(tags["addr:suburb"]))
    return ", ".join(parts) if parts else "Адрес не указан — ориентируйтесь по метке карты"


def make_candidate(element: dict) -> dict | None:
    coordinates = get_coordinates(element)
    if not coordinates:
        return None
    lat, lon = coordinates
    tags = element.get("tags") or {}
    amenity = tags.get("amenity")
    if amenity not in {"recycling", "public_bookcase", "give_box", "freeshop"}:
        return None

    material_ids = accepted_materials(tags)
    if amenity == "public_bookcase":
        material_ids = sorted(set(material_ids) | {"books"})
        fallback_name = "Общественная книжная полка"
        category_ids = ["swap"]
        base_note = "Источник: OpenStreetMap. Общественная книжная полка для обмена книгами; условия и доступность ещё не проверены EcoMap."
    elif amenity == "give_box":
        fallback_name = "Место обмена вещами"
        category_ids = ["swap"]
        base_note = "Источник: OpenStreetMap. Место свободного обмена небольшими вещами; перечень принимаемых предметов ещё не проверен EcoMap."
    elif amenity == "freeshop":
        fallback_name = "Место свободного обмена вещами"
        category_ids = ["swap"]
        base_note = "Источник: OpenStreetMap. Место свободного обмена вещами; перечень принимаемых предметов ещё не проверен EcoMap."
    else:
        fallback_name = "Пункт приёма вторсырья"
        category_ids = categories_for_materials(material_ids)
        base_note = "Источник: OpenStreetMap. EcoMap ещё не проверял этот пункт — перед поездкой уточните условия приёма."

    name = tags.get("name") or tags.get("operator") or tags.get("brand") or fallback_name
    note_parts = [base_note]
    if tags.get("recycling_type"):
        note_parts.append(f"Тип: {tags['recycling_type']}.")
    if tags.get("operator"):
        note_parts.append(f"Оператор: {tags['operator']}.")
    if tags.get("opening_hours"):
        note_parts.append(f"Часы работы по OSM: {tags['opening_hours']}.")

    osm_type = element.get("type", "node")
    osm_id = element.get("id")
    if osm_id is None:
        return None

    return {
        "id": f"osm-{osm_type}-{osm_id}",
        "name": str(name),
        "address": format_address(tags),
        "lat": round(lat, 6),
        "lon": round(lon, 6),
        "categories": category_ids,
        "note": " ".join(note_parts),
        "source_url": f"https://www.openstreetmap.org/{osm_type}/{osm_id}",
        "checked_at": "",
        "accepted_materials": material_ids,
    }


def is_duplicate(candidate: dict, existing_points: list[dict], existing_ids: set[str]) -> bool:
    if candidate["id"] in existing_ids or candidate["source_url"] in existing_ids:
        return True
    for point in existing_points:
        try:
            distance = haversine_km(candidate["lat"], candidate["lon"], float(point["lat"]), float(point["lon"]))
        except (KeyError, TypeError, ValueError):
            continue
        if distance <= 0.015:
            return True
    return False


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    points_data = load_json(POINTS_FILE, {})
    if not points_data.get("center") or not points_data.get("points"):
        raise SystemExit("Не удалось прочитать центр города и основную базу data/points.json.")

    default_origin = {
        "city": points_data.get("city", "Уфа"),
        "lat": float(points_data["center"][0]),
        "lon": float(points_data["center"][1]),
    }
    state = load_json(CANDIDATES_FILE, {
        "origin": default_origin,
        "next_radius_km": START_RADIUS_KM,
        "points": [],
    })
    if not isinstance(state, dict) or not isinstance(state.get("points"), list):
        raise SystemExit("Формат data/discovery_candidates.json повреждён. Исправьте его или восстановите пустой шаблон.")

    origin = state.get("origin") or default_origin
    origin = {"city": str(origin.get("city", "Уфа")), "lat": float(origin["lat"]), "lon": float(origin["lon"])}
    try:
        city_input = input(f"Город для поиска (Enter — продолжить {origin['city']}): ").strip()
    except EOFError:
        city_input = ""
    if city_input:
        try:
            print(f"Определяю центр города «{city_input}»...")
            origin = geocode_city(city_input)
        except (ValueError, KeyError, RuntimeError, URLError, TimeoutError) as error:
            raise SystemExit(str(error)) from error
        # Для нового города начинаем с центра: в отличие от Уфы, его основная
        # территория ещё не покрыта нашей базой.
        state["next_radius_km"] = 0.0
        print(f"Центр поиска: {origin['city']} ({origin['lat']:.5f}, {origin['lon']:.5f})")

    try:
        requested = input("Сколько новых кандидатов попытаться найти? [20]: ").strip()
    except EOFError:
        requested = ""
    try:
        target_count = int(requested) if requested else 20
    except ValueError as error:
        raise SystemExit("Введите целое число.") from error
    if not 1 <= target_count <= 500:
        raise SystemExit("Количество должно быть от 1 до 500.")

    candidates = state["points"]
    existing_ids = {item.get("id") for item in candidates if isinstance(item, dict)}
    existing_ids.update(item.get("source_url") for item in candidates if isinstance(item, dict))
    main_points = points_data["points"]
    print(f"\nПоиск вокруг: {origin['city']}")
    print(f"Следующий радиус: {float(state.get('next_radius_km', START_RADIUS_KM)):.0f} км")
    print(f"Уже ожидают проверки: {len(candidates)}")
    print(f"Цель этого запуска: {target_count} новых кандидатов")
    print("Поиск идёт кольцами от города наружу. Основная база не изменяется.")
    if city_input:
        print("Для указанного города поиск начат от центра.\n")
    elif origin["city"].strip().lower() == str(points_data.get("city", "Уфа")).strip().lower():
        print("Продолжается поиск вокруг Уфы; стартовая зона до 30 км пропускается из-за существующей базы.\n")
    else:
        print(f"Продолжается сохранённый поиск вокруг города: {origin['city']}.\n")

    next_radius = float(state.get("next_radius_km", START_RADIUS_KM))
    found_this_run = 0
    requests_done = 0
    last_request_time = 0.0

    while found_this_run < target_count and requests_done < MAX_REQUESTS_PER_RUN and next_radius < MAX_RADIUS_KM:
        inner_radius = next_radius
        outer_radius = min(next_radius + RING_STEP_KM, MAX_RADIUS_KM)
        wait = SECONDS_BETWEEN_REQUESTS - (time.monotonic() - last_request_time)
        if wait > 0 and requests_done:
            time.sleep(wait)

        print(f"Запрос {requests_done + 1}/{MAX_REQUESTS_PER_RUN}: радиус {inner_radius:.0f}–{outer_radius:.0f} км...")
        try:
            elements, provider_name = query_overpass(origin, outer_radius)
            print(f"  Источник данных: {provider_name}")
        except RuntimeError as error:
            save_json(CANDIDATES_FILE, {**state, "origin": origin, "next_radius_km": next_radius, "points": candidates})
            print(f"\n[!] {error}")
            break
        last_request_time = time.monotonic()
        requests_done += 1

        added_in_ring = 0
        ring_completed = True
        for element_index, element in enumerate(elements):
            candidate = make_candidate(element)
            if candidate is None:
                continue
            distance = haversine_km(origin["lat"], origin["lon"], candidate["lat"], candidate["lon"])
            if not (inner_radius < distance <= outer_radius):
                continue
            if is_duplicate(candidate, main_points + candidates, existing_ids):
                continue
            candidates.append(candidate)
            existing_ids.add(candidate["id"])
            existing_ids.add(candidate["source_url"])
            found_this_run += 1
            added_in_ring += 1
            if found_this_run >= target_count:
                # Если в кольце ещё остались элементы, повторим это кольцо
                # в следующий запуск. Уже найденные кандидаты отсеются по ID.
                ring_completed = element_index == len(elements) - 1
                break

        next_radius = outer_radius if ring_completed else inner_radius
        state.update({
            "origin": origin,
            "next_radius_km": round(next_radius, 2),
            "points": candidates,
            "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        })
        save_json(CANDIDATES_FILE, state)
        print(f"  Получено объектов: {len(elements)}; новых кандидатов в кольце: {added_in_ring}; всего в очереди: {len(candidates)}")
        if found_this_run >= target_count:
            if ring_completed:
                print("  Цель достигнута; текущее кольцо обработано.")
            else:
                print("  Цель достигнута; оставшаяся часть кольца будет обработана при следующем запуске.")
            break

    if next_radius >= MAX_RADIUS_KM:
        print("\nДостигнут предел радиуса 250 км. Для следующего региона укажите другой город при следующем запуске.")
    elif found_this_run < target_count and requests_done >= MAX_REQUESTS_PER_RUN:
        print("\nЛимит запросов на один запуск достигнут. Запустите скрипт позже — он продолжит с сохранённого радиуса.")

    state.update({
        "origin": origin,
        "next_radius_km": round(next_radius, 2),
        "points": candidates,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    })
    save_json(CANDIDATES_FILE, state)
    print(f"\nГотово. Новых кандидатов за запуск: {found_this_run}.")
    print(f"Всего в data/discovery_candidates.json: {len(candidates)}.")
    print("Проверьте записи и условия приёма вручную. points.json не изменялся.")


if __name__ == "__main__":
    main()
