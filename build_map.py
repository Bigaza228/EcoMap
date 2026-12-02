import json
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import folium


ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "points.json"
MAP_FILE = ROOT / "docs" / "index.html"


def html_text(value):
    # Folium embeds the popup HTML inside a JavaScript template literal.
    escaped = escape(str(value), quote=True)
    for character, entity in {"`": "&#96;", "$": "&#36;", "\\": "&#92;"}.items():
        escaped = escaped.replace(character, entity)
    return escaped


def load_data():
    data = json.loads(DATA_FILE.read_text(encoding="utf-8-sig"))
    categories = data["categories_meta"]
    seen = set()
    for point in data["points"]:
        point_id = point["id"]
        if point_id in seen:
            raise ValueError(f"Повторяющийся ID: {point_id}")
        seen.add(point_id)
        if not (-90 <= point["lat"] <= 90 and -180 <= point["lon"] <= 180):
            raise ValueError(f"Некорректные координаты: {point_id}")
        if not point["categories"] or set(point["categories"]) - categories.keys():
            raise ValueError(f"Проверьте категории точки: {point_id}")
    return data


def point_card(point, categories):
    labels = ", ".join(categories[key]["label"] for key in point["categories"])
    note = point.get("note", "")
    description = f"<p>{html_text(note)}</p>" if note else ""
    params = urlencode({"pt": f'{point["lon"]},{point["lat"]},pm2rdm', "z": 17})
    source_url = point.get("source_url", "")
    source = urlsplit(source_url)
    reference = ""
    if source.scheme in {"https", "http"} and source.hostname:
        reference = (
            f'<br><a href="{html_text(source_url)}" target="_blank" '
            'rel="noopener noreferrer">Источник</a>'
        )
    return (
        '<article style="min-width:170px;max-width:250px">'
        f'<strong>{html_text(point["name"])}</strong>'
        f'<div>{html_text(point["address"])}</div>'
        f'<p>{html_text(labels)}</p>{description}'
        f'<a href="https://yandex.ru/maps/?{html_text(params)}" '
        f'target="_blank" rel="noopener noreferrer">Открыть в Яндекс Картах</a>{reference}'
        '</article>'
    )


def build_map(data):
    categories = data["categories_meta"]
    city_map = folium.Map(
        location=data["center"],
        zoom_start=data["zoom"],
        tiles="OpenStreetMap",
    )
    city_map.get_root().header.add_child(
        folium.Element(f'<title>EcoMap — {html_text(data["city"])}</title>')
    )

    bounds = []
    marker_data = []
    for point in data["points"]:
        location = (point["lat"], point["lon"])
        bounds.append(location)
        style = categories[point["categories"][0]]
        marker = folium.Marker(
            location=location,
            tooltip=html_text(point["name"]),
            popup=folium.Popup(point_card(point, categories), max_width=285),
            icon=folium.Icon(color=style["color"], icon=style["icon"], prefix="fa"),
        ).add_to(city_map)
        marker_data.append((marker.get_name(), point["categories"]))

    if len(set(bounds)) > 1:
        city_map.fit_bounds(bounds, padding=(30, 45), max_zoom=data["zoom"])

    filter_items = "".join(
        f'<label style="display:flex;align-items:center;gap:8px;min-height:32px;cursor:pointer">'
        f'<input type="checkbox" value="{html_text(key)}" checked> '
        f'<i class="fa fa-{html_text(style["icon"])}" aria-hidden="true"></i> '
        f'{html_text(style["label"])}</label>'
        for key, style in categories.items()
    )
    city_map.get_root().html.add_child(folium.Element(
        '<aside aria-label="Фильтры карты" style="position:fixed;right:12px;top:12px;'
        'z-index:1000;background:white;padding:10px 12px;border-radius:8px;'
        'box-shadow:0 1px 5px #0004;max-width:calc(100% - 65px);font-size:13px">'
        '<strong>Что показать</strong>'
        f'<div id="category-filters">{filter_items}</div></aside>'
    ))
    markers_js = ",\n".join(
        f'{{marker: {name}, categories: {json.dumps(keys, ensure_ascii=True)}}}'
        for name, keys in marker_data
    )
    city_map.get_root().script.add_child(folium.Element(f"""
        document.addEventListener('DOMContentLoaded', () => {{
            const filterMarkers = [{markers_js}];
            const filters = document.querySelectorAll('#category-filters input');
            function updateMarkers() {{
                const selected = new Set(Array.from(filters).filter(input => input.checked).map(input => input.value));
                filterMarkers.forEach(item => {{
                    const visible = item.categories.some(category => selected.has(category));
                    if (visible && !{city_map.get_name()}.hasLayer(item.marker)) item.marker.addTo({city_map.get_name()});
                    if (!visible && {city_map.get_name()}.hasLayer(item.marker)) {city_map.get_name()}.removeLayer(item.marker);
                }});
            }}
            filters.forEach(input => input.addEventListener('change', updateMarkers));
            updateMarkers();
        }});
    """))
    return city_map


def main():
    try:
        data = load_data()
        city_map = build_map(data)
        MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
        city_map.save(str(MAP_FILE))
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"Не удалось собрать карту: {error}") from error
    print(f'Готово: {MAP_FILE} ({len(data["points"])} меток)')


if __name__ == "__main__":
    main()
