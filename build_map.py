import json
from html import escape
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import folium

from sorting_game import SORTING_GAME_HTML
from folium.plugins import LocateControl
from eco_planner import inject_eco_planner

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "points.json"
MAP_FILE = ROOT / "docs" / "index.html"

MARKER_COLORS = {
    "orange": "#f39c12",
    "blue": "#2980b9",
    "green": "#27ae60",
    "purple": "#8e44ad",
    "cadetblue": "#4c6ef5",
    "red": "#e74c3c",
}


def html_text(value):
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
            raise ValueError(f"Неизвестная категория: {point_id}")
    return data


def point_card(point, categories):
    badges = "".join(
        f'<span style="display:inline-block;background:{MARKER_COLORS.get(categories[key]["color"], "#555")};'
        f'color:#fff;padding:2px 7px;border-radius:10px;font-size:11px;margin:2px 4px 2px 0;">'
        f'{html_text(categories[key]["label"])}</span>'
        for key in point["categories"]
    )
    note = point.get("note", "")
    description = f'<p style="margin:6px 0;font-size:12px;color:#333;">{html_text(note)}</p>' if note else ""
    checked_at = point.get("checked_at", "")
    checked_html = (
        f'<div style="font-size:11px;color:#777;margin-top:4px;">Проверено: {html_text(checked_at)}</div>'
        if checked_at else ""
    )

    params = urlencode({"pt": f'{point["lon"]},{point["lat"]},pm2rdm', "z": 17})
    source_url = point.get("source_url", "")
    source = urlsplit(source_url)
    reference = ""
    if source.scheme in {"https", "http"} and source.hostname:
        reference = (
            f' · <a href="{html_text(source_url)}" target="_blank" '
            'rel="noopener noreferrer" style="color:#555;">Источник</a>'
        )

    actions = (
        '<div class="eco-popup-actions">'
        f'<button type="button" class="eco-popup-btn" data-eco-share '
        f'data-point-id="{html_text(point["id"])}" data-point-lat="{point["lat"]}" '
        f'data-point-lon="{point["lon"]}" data-point-name="{html_text(point["name"])}">'
        '<i class="fa fa-share-alt" aria-hidden="true"></i> Поделиться</button>'
        f'<button type="button" class="eco-popup-btn eco-popup-btn-primary" data-eco-route '
        f'data-point-id="{html_text(point["id"])}" data-point-lat="{point["lat"]}" '
        f'data-point-lon="{point["lon"]}" data-point-name="{html_text(point["name"])}">'
        '<i class="fa fa-location-arrow" aria-hidden="true"></i> Маршрут</button>'
        '</div>'
    )

    return (
        '<article style="min-width:190px;max-width:260px;font-family:sans-serif;line-height:1.35;">'
        f'<strong style="font-size:14px;display:block;margin-bottom:2px;">{html_text(point["name"])}</strong>'
        f'<div style="font-size:12px;color:#555;margin-bottom:6px;">{html_text(point["address"])}</div>'
        f'<div style="margin-bottom:4px;">{badges}</div>'
        f'{description}'
        f'{actions}'
        f'<div style="margin-top:8px;font-size:12px;">'
        f'<a href="https://yandex.ru/maps/?{html_text(params)}" '
        f'target="_blank" rel="noopener noreferrer" style="font-weight:bold;color:#1a73e8;text-decoration:none;">'
        f'Открыть в Яндекс Картах</a>{reference}</div>'
        f'{checked_html}'
        '</article>'
    )


def inject_interactive_ui(city_map, data, marker_vars):
    map_var = city_map.get_name()
    categories = data["categories_meta"]
    categories_json = json.dumps(categories, ensure_ascii=False)
    colors_json = json.dumps(MARKER_COLORS, ensure_ascii=False)

    search_index = [
        {
            "id": p["id"],
            "name": p["name"],
            "address": p["address"],
            "lat": p["lat"],
            "lon": p["lon"],
            "categories": p["categories"],
            "note": p.get("note", ""),
        }
        for p in data["points"]
    ]
    search_index_json = json.dumps(search_index, ensure_ascii=False)

    marker_entries = [f"{json.dumps(pid)}: {mvar}" for pid, mvar in marker_vars.items()]
    marker_refs_js = "{\n      " + ",\n      ".join(marker_entries) + "\n    }"

    short_names = {"batteries": "Батарейки", "electronics": "Телефоны",
                   "recyclables": "Вторсырьё", "swap": "Обмен вещами", "monitoring": "Мониторинг"}
    chips = '<button type="button" data-category="">Все</button>' + "".join(
        f'<button type="button" data-category="{html_text(key)}">'
        f'{html_text(short_names.get(key, style["label"]))}</button>'
        for key, style in categories.items()
    )

    ui_html = f"""
    <style>
      #eco-search-wrap {{
        position: fixed; top: 12px; left: 54px; z-index: 1001;
        width: 368px; max-width: calc(100vw - 225px); box-sizing:border-box;
        background:#fff; color:#25352e; font:14px/1.4 "Segoe UI",sans-serif;
        border:1px solid #bec8c1; border-radius:8px; overflow:auto;
        max-height:calc(100dvh - 40px); scrollbar-width:thin;
      }}
      #eco-search-box {{
        display: flex; align-items: center; background: #fff;
        padding:0 12px; height:44px; border-bottom:1px solid #dde3de;
      }}
      #eco-search-input {{
        border: none; outline: none; flex: 1; font-size: 16px;
        background: transparent; color: #1f2937; min-width: 0;
      }}
      #eco-search-clear {{
        display: none; border: none; background: none; color: #9ca3af;
        font-size: 16px; cursor: pointer; padding: 0 4px; line-height: 1;
      }}
      #eco-chips {{ display:flex; gap:5px; overflow-x:auto; padding:8px 10px 4px; scrollbar-width:thin; }}
      #eco-chips button, #eco-near {{ border-radius:20px; border:1px solid #cbd5cf; background:white;
        color:#173c31; padding:6px 12px; min-height:40px; white-space:nowrap; cursor:pointer; }}
      #eco-chips button[aria-pressed="true"] {{ background:#17634a; color:white; }}
      #eco-near {{ border:0; border-radius:4px; white-space:normal; color:#205540;
        display:flex; align-items:center; gap:8px; padding:6px 10px; margin:0 2px 3px; font-weight:600; }}
      #eco-near:hover, #eco-chips button:not([aria-pressed="true"]):hover {{ background:#edf3ee; }}
      #eco-search-box:focus-within {{ box-shadow:inset 0 -2px #23734f; }}
      #eco-search-wrap button:focus-visible {{ outline:2px solid #23734f; outline-offset:-3px; }}
      #eco-near:disabled {{ color:#59675e; cursor:wait; }}
      #eco-near-list:not(:empty) {{ background:white; padding:8px; border-radius:8px; max-height:32vh; overflow:auto; }}
      #eco-near-list button {{ display:block; width:100%; text-align:left; padding:8px; border:0;
        border-bottom:1px solid #ddd; background:white; cursor:pointer; }}
      #eco-search-results {{
        display: none; margin:0; background:#fff;
        max-height:min(280px,38vh);
        overflow-y:auto; border-top:1px solid #dde3de;
      }}
      .eco-sr-item {{
        padding: 9px 12px; border-bottom: 1px solid #f3f4f6; cursor: pointer;
        transition: background 0.12s;
      }}
      .eco-sr-item:last-child {{ border-bottom: none; }}
      .eco-sr-item:hover {{ background: #f0fdf4; }}
      .eco-sr-title {{ font-size: 13px; font-weight: 700; color: #111827; display: flex; align-items: center; gap: 6px; }}
      .eco-sr-addr {{ font-size: 13px; color: #526059; margin-top: 3px; }}
      .eco-sr-empty {{ padding: 12px; font-size: 12px; color: #6b7280; text-align: center; }}

      .eco-map-action {{
        position:fixed; right:12px; z-index:1001; box-sizing:border-box;
        display:flex; align-items:center; justify-content:center; gap:8px;
        min-height:44px; padding:0 14px; border:1px solid #c1d2c8; border-radius:11px;
        background:#fff; color:#145c42; font:700 13px/1.2 "Segoe UI",sans-serif;
        cursor:pointer; box-shadow:0 3px 10px #163d2826;
      }}
      .eco-map-action:hover {{ background:#eaf5ee; }}
      .eco-map-action:focus-visible {{ outline:3px solid #42916f; outline-offset:2px; }}
      .eco-map-action.primary {{ background:#17634a; color:white; border-color:#17634a; }}
      .eco-map-action.primary:hover {{ background:#124c39; }}
      .eco-popup-actions {{ display:flex; gap:7px; margin-top:9px; }}
      .eco-popup-btn {{ display:inline-flex; align-items:center; justify-content:center; gap:6px;
        min-height:34px; padding:6px 9px; border:1px solid #c1d2c8; border-radius:8px;
        background:#fff; color:#205540; font:600 12px/1.2 "Segoe UI",sans-serif; cursor:pointer; }}
      .eco-popup-btn:hover {{ background:#edf5ef; }}
      .eco-popup-btn-primary {{ background:#17634a; color:#fff; border-color:#17634a; }}
      .eco-popup-btn-primary:hover {{ background:#124c39; }}
      #eco-route-panel {{ position:fixed; top:64px; right:12px; z-index:1400;
        display:none; width:min(320px, calc(100vw - 24px)); box-sizing:border-box;
        padding:12px 14px; border:1px solid #c1d2c8; border-radius:12px;
        background:rgba(255,255,255,.98); color:#173c31; font:13px/1.4 "Segoe UI",sans-serif;
        box-shadow:0 4px 16px #163d2830; }}
      #eco-route-panel.visible {{ display:block; }}
      #eco-route-head {{ display:flex; align-items:flex-start; justify-content:space-between; gap:10px; }}
      #eco-route-title {{ font-size:14px; font-weight:800; }}
      #eco-route-details {{ margin-top:5px; color:#45574d; }}
      #eco-route-credit {{ display:block; margin-top:8px; color:#718078; font-size:10px; }}
      #eco-route-close {{ flex:0 0 28px; width:28px; height:28px; border:0; border-radius:50%;
        background:#edf3ee; color:#205540; font-size:19px; line-height:1; cursor:pointer; }}
      #eco-add-btn {{ top:12px; }}
      #eco-add-btn.active {{ background:#af3737; border-color:#af3737; }}
      #eco-games-btn, #eco-guide-btn {{ min-width:146px; }}
      #eco-games-btn {{ bottom:76px; }}
      #eco-guide-btn {{ bottom:24px; }}
      #eco-chips button {{ font:600 13px/1.2 "Segoe UI",sans-serif; border-color:#c1d2c8; }}
      #category-filters input {{ accent-color:#17634a; }}
      #eco-map-filters {{
        position:fixed; left:12px; bottom:24px; z-index:1000;
        box-sizing:border-box; max-width:calc(100% - 24px);
        background:rgba(255,255,255,.97); padding:8px 12px; border-radius:8px;
        box-shadow:0 2px 6px #0004; font:12px/1.4 "Segoe UI",sans-serif;
      }}
      #eco-map-filters summary {{ font-weight:700; cursor:pointer; }}
      @media (max-width: 520px) {{
        #eco-add-btn span.btn-label {{ position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); }}
        #eco-add-btn {{ top:10px; right:8px; width:44px; padding:0; }}
        #eco-search-wrap {{ top:10px; left:48px; right:60px; width:auto; max-width:none; }}
        #eco-search-box {{ padding:0 8px; }}
        #eco-chips {{ padding-inline:8px; }}
        #eco-near {{ font-size:12px; text-align:left; }}
        #eco-games-btn, #eco-guide-btn {{
          bottom:calc(26px + env(safe-area-inset-bottom, 0px));
          width:calc(50% - 12px); min-width:0; padding:0 7px;
        }}
        #eco-games-btn {{ left:8px; right:auto; }}
        #eco-guide-btn {{ right:8px; }}
        #eco-map-filters {{
          left:8px; bottom:calc(78px + env(safe-area-inset-bottom, 0px));
          max-width:calc(100% - 16px); padding:0 10px;
        }}
        #eco-map-filters summary {{ min-height:44px; line-height:44px; }}
        #category-filters {{ max-height:27dvh; overflow-y:auto; padding-bottom:8px; }}
        #category-filters label {{ min-height:30px; }}
        body #eco-pick-banner {{
          top:auto; bottom:calc(130px + env(safe-area-inset-bottom, 0px)); width:max-content;
        }}
        body #eco-guide-modal {{ padding:8px; }}
        #eco-guide-modal .eg-card {{ max-height:calc(100dvh - 16px); }}
        #eco-route-panel {{ top:62px; right:8px; width:min(310px, calc(100vw - 16px)); }}
        .eco-popup-actions {{ flex-wrap:wrap; }}
        .eco-popup-btn {{ flex:1; }}
      }}

      #eco-pick-banner {{
        display: none; position: fixed; top: 60px; left: 50%; transform: translateX(-50%);
        z-index: 1001; background: #1f2937; color: #fff; padding: 8px 14px;
        border-radius: 20px; font-size: 12px; font-family: sans-serif;
        box-shadow: 0 4px 12px rgba(0,0,0,0.3); text-align: center; max-width: 92vw;
      }}
      #eco-modal {{
        display: none; position: fixed; inset: 0; z-index: 2000;
        background: rgba(0,0,0,0.5); align-items: center; justify-content: center; padding: 12px;
      }}
      .eco-dialog {{
        background: #fff; width: 100%; max-width: 380px; border-radius: 14px;
        padding: 16px; font-family: sans-serif; max-height: 90vh; overflow-y: auto;
        box-shadow: 0 10px 25px rgba(0,0,0,0.3);
      }}
      .eco-dialog h3 {{ margin: 0 0 4px 0; font-size: 16px; }}
      .eco-mode-badge {{
        display: inline-block; font-size: 11px; padding: 2px 8px; border-radius: 8px;
        margin-bottom: 10px; font-weight: 600;
      }}
      .eco-field {{ margin-bottom: 10px; }}
      .eco-field label {{ display: block; font-size: 12px; font-weight: 600; margin-bottom: 4px; color: #374151; }}
      .eco-field input:not([type="checkbox"]), .eco-field textarea {{
        width: 100%; box-sizing: border-box; padding: 8px; border: 1px solid #d1d5db;
        border-radius: 8px; font-size: 13px;
      }}
      .eco-cats {{ display: flex; flex-direction: column; gap: 5px; }}
      .eco-field .eco-cat-opt {{
        display: flex; align-items: center; gap: 8px; font-size: 12px; padding: 6px 8px;
        border: 1px solid #e5e7eb; border-radius: 8px; cursor: pointer;
      }}
      .eco-actions {{ display: flex; gap: 8px; margin-top: 12px; }}
      .eco-btn-save {{
        flex: 1; background: #236449; color: #fff; border: none; padding: 10px;
        border-radius: 8px; font-weight: 700; font-size: 13px; cursor: pointer;
      }}
      .eco-btn-cancel {{
        background: #e5e7eb; color: #374151; border: none; padding: 10px 14px;
        border-radius: 8px; font-weight: 600; font-size: 13px; cursor: pointer;
      }}
      /* Убираем ссылку Leaflet, флаг и разделитель, оставляем только OpenStreetMap */
      .leaflet-control-attribution a[href*="leafletjs.com"],
      .leaflet-control-attribution span[aria-hidden="true"] {{
        display: none !important;
      }}

    </style>

    <div id="eco-search-wrap">
      <div id="eco-search-box">
        <i class="fa fa-search" style="color:#9ca3af;margin-right:8px;font-size:13px;"></i>
        <input id="eco-search-input" aria-label="Поиск пунктов на карте" type="text" placeholder="Поиск: название, улица, батарейки..." autocomplete="off" />
        <button id="eco-search-clear" type="button" title="Очистить" aria-label="Очистить поиск"><span class="eco-cross" aria-hidden="true"></span></button>
      </div>
      <div id="eco-chips" role="group" aria-label="Быстрые фильтры">{chips}</div>
      <button id="eco-near" type="button"><i class="fa fa-location-arrow" aria-hidden="true"></i> Ближайший пункт ко мне</button>
      <div id="eco-near-list" aria-live="polite"></div>
      <div id="eco-search-results"></div>
    </div>

    <button id="eco-add-btn" class="eco-map-action primary" type="button"><i class="fa fa-plus"></i> <span class="btn-label">Добавить точку</span></button>
    <div id="eco-pick-banner">
      Нажмите на нужное место на карте или <button type="button" id="eco-gps-pick" style="background:#10b981;color:#fff;border:none;border-radius:10px;padding:3px 8px;margin-left:4px;cursor:pointer;font-weight:bold;">взять мою геопозицию</button>
    </div>

    <section id="eco-route-panel" aria-live="polite">
      <div id="eco-route-head">
        <div>
          <div id="eco-route-title">Маршрут</div>
          <div id="eco-route-details"></div>
        </div>
        <button type="button" id="eco-route-close" aria-label="Закрыть маршрут">×</button>
      </div>
      <small id="eco-route-credit"></small>
    </section>

    <div id="eco-modal">
      <div class="eco-dialog">
        <h3>Новая точка на карте</h3>
        <div id="eco-mode-info" class="eco-mode-badge"></div>
        <form id="eco-add-form">
          <div style="display:flex;gap:8px;">
            <div class="eco-field" style="flex:1;"><label>Широта</label><input id="eco-lat" readonly required></div>
            <div class="eco-field" style="flex:1;"><label>Долгота</label><input id="eco-lon" readonly required></div>
          </div>
          <div class="eco-field"><label>Название места *</label><input id="eco-name" placeholder="Например: Бокс для батареек в Пятёрочке" required></div>
          <div class="eco-field"><label>Адрес в Уфе *</label><input id="eco-address" placeholder="г. Уфа, ул. Ленина, 10" required></div>
          <div class="eco-field"><label>Что принимают *</label><div id="eco-cats-box" class="eco-cats"></div></div>
          <div class="eco-field"><label>Примечание (где стоит контейнер)</label><input id="eco-note" placeholder="У входа справа"></div>
          <div class="eco-field"><label>Ссылка на источник (необязательно)</label><input id="eco-source" type="url" placeholder="https://..."></div>
          <div class="eco-actions">
            <button type="button" class="eco-btn-cancel" id="eco-cancel-btn">Отмена</button>
            <button type="submit" class="eco-btn-save" id="eco-submit-btn">Сохранить</button>
          </div>
        </form>
      </div>
    </div>

    <script>
      window.addEventListener("load", function() {{
        const map = {map_var};
        const CATEGORIES = {categories_json};
        const COLORS = {colors_json};
        const BASE_POINTS = {search_index_json};
        const FOLIUM_MARKERS = {marker_refs_js};
        const STORAGE_KEY = "ecomap_ufa_local_points_v1";
        const routeLayer = L.layerGroup().addTo(map);
        const routePanel = document.getElementById("eco-route-panel");
        const routeTitle = document.getElementById("eco-route-title");
        const routeDetails = document.getElementById("eco-route-details");
        const routeCredit = document.getElementById("eco-route-credit");
        let activeRouteRequest = 0;

        let isServerMode = false;
        let pickMode = false;
        const dynamicLayer = L.layerGroup().addTo(map);
        const localMarkersMap = {{}};
        const categoryFilters = Array.from(document.querySelectorAll("#category-filters input"));
        let selectedCategories = readSelectedCategories();

        const chips = document.querySelectorAll("#eco-chips button");
        const near = document.getElementById("eco-near");
        const nearby = document.getElementById("eco-near-list");
        let origin = null;
        chips.forEach(chip => chip.addEventListener("click", () => {{
          const key = chip.dataset.category;
          categoryFilters.forEach(input => {{ input.checked = !key || input.value === key; }});
          updateMarkerVisibility();
        }}));

        function showNearest() {{
          if (!origin) return;
          const closest = getAllSearchablePoints().filter(matchesCategory)
            .map(point => ({{point, meters: origin.distanceTo([point.lat, point.lon])}}))
            .sort((a, b) => a.meters - b.meters).slice(0, 3);
          nearby.textContent = closest.length ? "Расстояние по прямой" : "Нет пунктов выбранных категорий";
          for (const {{point, meters}} of closest) {{
            const row = document.createElement("button");
            row.type = "button";
            const distance = meters < 1000 ? Math.round(meters) + " м"
              : (meters / 1000).toLocaleString("ru-RU", {{maximumFractionDigits: 1}}) + " км";
            row.textContent = distance + " · " + point.name + " — " + point.address;
            row.addEventListener("click", () => {{
              map.setView([point.lat, point.lon], 16);
              (point.isLocal ? localMarkersMap : FOLIUM_MARKERS)[point.id].openPopup();
              nearby.textContent = "";
              origin = null;
            }});
            nearby.appendChild(row);
          }}
        }}

        near.addEventListener("click", () => {{
          if (origin) {{ origin = null; nearby.textContent = ""; return; }}
          if (!navigator.geolocation) {{ nearby.textContent = "Геолокация недоступна"; return; }}
          near.disabled = true;
          nearby.textContent = "Определяем местоположение…";
          navigator.geolocation.getCurrentPosition(position => {{
            near.disabled = false;
            origin = L.latLng(position.coords.latitude, position.coords.longitude);
            showNearest();
          }}, error => {{
            near.disabled = false;
            nearby.textContent = error.code === 1 ? "Разрешите геолокацию в настройках сайта."
              : "Не удалось определить местоположение. Попробуйте ещё раз.";
          }}, {{enableHighAccuracy: true, timeout: 12000, maximumAge: 30000}});
        }});

        function readSelectedCategories() {{
          return new Set(categoryFilters.filter(input => input.checked).map(input => input.value));
        }}

        function matchesCategory(point) {{
          return point.categories.some(category => selectedCategories.has(category));
        }}

        function updateMarkerVisibility() {{
          selectedCategories = readSelectedCategories();
          chips.forEach(chip => {{
            const key = chip.dataset.category;
            const active = key ? selectedCategories.size === 1 && selectedCategories.has(key)
                               : selectedCategories.size === categoryFilters.length;
            chip.setAttribute("aria-pressed", String(active));
          }});
          showNearest();
          for (const point of getAllSearchablePoints()) {{
            const marker = point.isLocal ? localMarkersMap[point.id] : FOLIUM_MARKERS[point.id];
            const layer = point.isLocal ? dynamicLayer : map;
            if (matchesCategory(point)) layer.addLayer(marker);
            else layer.removeLayer(marker);
          }}
          if (searchResults.style.display === "block") runSearch(searchInput.value);
        }}

        const searchInput = document.getElementById("eco-search-input");
        const mobileLayout = window.matchMedia("(max-width: 520px)");
        const desktopPlaceholder = searchInput.placeholder;
        function updateMapLayout() {{
          searchInput.placeholder = mobileLayout.matches ? "Поиск пунктов" : desktopPlaceholder;
          document.getElementById("eco-map-filters").open = !mobileLayout.matches;
        }}
        mobileLayout.addEventListener("change", updateMapLayout);
        updateMapLayout();

        const searchClear = document.getElementById("eco-search-clear");
        const searchResults = document.getElementById("eco-search-results");

        function escapeHtml(str) {{
          return String(str || "").replace(/[&<>"']/g, m => ({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}}[m]));
        }}

        function showFeatureMessage(title, details) {{
          activeRouteRequest++;
          routeLayer.clearLayers();
          routeTitle.textContent = title;
          routeDetails.textContent = details;
          routeCredit.textContent = "";
          routePanel.classList.add("visible");
        }}

        function closeRoutePanel() {{
          activeRouteRequest++;
          routeLayer.clearLayers();
          routePanel.classList.remove("visible");
        }}

        document.getElementById("eco-route-close").addEventListener("click", closeRoutePanel);

        function readPointFromAction(button) {{
          const lat = Number(button.dataset.pointLat);
          const lon = Number(button.dataset.pointLon);
          if (!Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return null;
          return {{
            id: button.dataset.pointId || "shared-point",
            name: button.dataset.pointName || "Пункт приёма",
            lat,
            lon
          }};
        }}

        async function sharePoint(point) {{
          const url = new URL(window.location.href);
          url.hash = "";
          url.searchParams.delete("v");
          url.searchParams.set("eco_point", point.id || "shared-point");
          url.searchParams.set("eco_lat", String(point.lat));
          url.searchParams.set("eco_lon", String(point.lon));
          url.searchParams.set("eco_name", point.name || "Пункт приёма");

          try {{
            if (!navigator.clipboard || !navigator.clipboard.writeText) throw new Error("clipboard unavailable");
            await navigator.clipboard.writeText(url.toString());
            showFeatureMessage("Ссылка скопирована", "Отправьте её человеку — EcoMap откроется около этой точки.");
          }} catch (error) {{
            window.prompt("Скопируйте ссылку на точку:", url.toString());
          }}
        }}

        function formatRouteDistance(meters) {{
          return meters < 1000 ? Math.round(meters) + " м"
            : (meters / 1000).toLocaleString("ru-RU", {{maximumFractionDigits: 1}}) + " км";
        }}

        function buildWalkingRoute(point) {{
          if (!navigator.geolocation) {{
            showFeatureMessage("Геолокация недоступна", "Этот браузер не поддерживает определение местоположения.");
            return;
          }}

          const requestId = ++activeRouteRequest;
          routeLayer.clearLayers();
          routeTitle.textContent = "Определяем ваше местоположение…";
          routeDetails.textContent = "Разрешите доступ к геолокации, когда браузер спросит.";
          routeCredit.textContent = "";
          routePanel.classList.add("visible");

          navigator.geolocation.getCurrentPosition(async position => {{
            if (requestId !== activeRouteRequest) return;
            const userLat = position.coords.latitude;
            const userLon = position.coords.longitude;
            routeTitle.textContent = "Строим пешеходный маршрут…";
            routeDetails.textContent = "Ищем путь по дорожной сети OpenStreetMap.";

            const coordinates = `${{userLon}},${{userLat}};${{point.lon}},${{point.lat}}`;
            const routeUrl = "https://routing.openstreetmap.de/routed-foot/route/v1/driving/"
              + coordinates + "?overview=full&geometries=geojson&steps=false";

            try {{
              const response = await fetch(routeUrl, {{headers: {{"Accept": "application/json"}}}});
              if (!response.ok) throw new Error("Сервис маршрутов временно недоступен.");
              const result = await response.json();
              if (requestId !== activeRouteRequest) return;
              if (result.code !== "Ok" || !result.routes || !result.routes.length) {{
                throw new Error("Не удалось найти пешеходный маршрут до этой точки.");
              }}

              const route = result.routes[0];
              const line = L.geoJSON(route.geometry, {{
                style: {{color: "#17634a", weight: 6, opacity: 0.88, lineCap: "round", lineJoin: "round"}}
              }}).addTo(routeLayer);
              L.circleMarker([userLat, userLon], {{
                radius: 7, color: "#ffffff", weight: 2, fillColor: "#0ea5a4", fillOpacity: 1
              }}).addTo(routeLayer).bindTooltip("Вы здесь");

              const bounds = line.getBounds();
              if (bounds.isValid()) map.fitBounds(bounds, {{padding: [55, 55], maxZoom: 16}});

              const minutes = Math.max(1, Math.round(route.duration / 60));
              routeTitle.textContent = "Маршрут до точки построен";
              routeDetails.textContent = `${{formatRouteDistance(route.distance)}} · примерно ${{minutes}} мин пешком · ${{point.name}}`;
              routeCredit.innerHTML = 'Маршрут рассчитан сервисом <a href="https://routing.openstreetmap.de/" target="_blank" rel="noopener noreferrer" style="color:#17634a;">FOSSGIS Routing</a> по данным <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer" style="color:#17634a;">OpenStreetMap</a>.';
            }} catch (error) {{
              if (requestId !== activeRouteRequest) return;
              routeTitle.textContent = "Не удалось построить маршрут";
              routeDetails.textContent = error.message || "Проверьте интернет-соединение и попробуйте ещё раз.";
              routeCredit.textContent = "Можно повторить попытку кнопкой «Маршрут» в карточке точки.";
            }}
          }}, error => {{
            if (requestId !== activeRouteRequest) return;
            routeTitle.textContent = "Не удалось определить местоположение";
            if (error.code === 1) {{
              routeDetails.textContent = "Доступ запрещён. Разрешите геолокацию для EcoMap в настройках браузера и снова нажмите «Маршрут».";
            }} else if (error.code === 3) {{
              routeDetails.textContent = "Браузер не дождался ответа от геолокации. Попробуйте ещё раз.";
            }} else {{
              routeDetails.textContent = "Проверьте настройки геолокации устройства и попробуйте ещё раз.";
            }}
            routeCredit.textContent = "Для геолокации нужен HTTPS или локальный адрес localhost.";
          }}, {{enableHighAccuracy: true, timeout: 15000, maximumAge: 30000}});
        }}

        document.addEventListener("click", event => {{
          const shareButton = event.target.closest("[data-eco-share]");
          const routeButton = event.target.closest("[data-eco-route]");
          if (!shareButton && !routeButton) return;
          event.preventDefault();
          event.stopPropagation();
          const button = shareButton || routeButton;
          const point = readPointFromAction(button);
          if (!point) {{
            showFeatureMessage("Не удалось обработать точку", "Проверьте её координаты и попробуйте ещё раз.");
            return;
          }}
          if (shareButton) sharePoint(point);
          else buildWalkingRoute(point);
        }});

        function openPointPopup(point) {{
          const marker = point.isLocal ? localMarkersMap[point.id] : FOLIUM_MARKERS[point.id];
          if (marker) {{
            map.flyTo([point.lat, point.lon], 17, {{duration: 0.7}});
            window.setTimeout(() => marker.openPopup(), 750);
          }}
        }}

        function openSharedPointFromUrl() {{
          const params = new URLSearchParams(window.location.search);
          const id = params.get("eco_point");
          const lat = Number(params.get("eco_lat"));
          const lon = Number(params.get("eco_lon"));
          if (!id || !Number.isFinite(lat) || !Number.isFinite(lon) || Math.abs(lat) > 90 || Math.abs(lon) > 180) return;

          const basePoint = BASE_POINTS.find(point => point.id === id);
          if (basePoint) {{
            openPointPopup(basePoint);
            return;
          }}

          const localPoint = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]").find(point => point.id === id);
          if (localPoint) {{
            openPointPopup({{...localPoint, isLocal: true}});
            return;
          }}

          const name = params.get("eco_name") || "Точка, которой поделились";
          const popupHtml = `
            <article style="min-width:190px;max-width:260px;font-family:sans-serif;line-height:1.35;">
              <strong style="font-size:14px;display:block;margin-bottom:5px;">${{escapeHtml(name)}}</strong>
              <div style="font-size:12px;color:#647067;margin-bottom:7px;">Метка открыта по ссылке. Запись не добавлена в общую базу EcoMap.</div>
              <div class="eco-popup-actions">
                <button type="button" class="eco-popup-btn" data-eco-share data-point-id="${{escapeHtml(id)}}" data-point-lat="${{lat}}" data-point-lon="${{lon}}" data-point-name="${{escapeHtml(name)}}">Поделиться</button>
                <button type="button" class="eco-popup-btn eco-popup-btn-primary" data-eco-route data-point-id="${{escapeHtml(id)}}" data-point-lat="${{lat}}" data-point-lon="${{lon}}" data-point-name="${{escapeHtml(name)}}">Маршрут</button>
              </div>
            </article>`;
          const sharedMarker = L.marker([lat, lon]).addTo(map).bindPopup(popupHtml, {{maxWidth: 285}});
          map.flyTo([lat, lon], 17, {{duration: 0.7}});
          window.setTimeout(() => sharedMarker.openPopup(), 750);
        }}

        function getAllSearchablePoints() {{
          const localPts = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]").map(p => ({{ ...p, isLocal: true }}));
          return [...BASE_POINTS, ...localPts];
        }}

        function runSearch(query) {{
          const q = query.trim().toLowerCase();
          searchClear.style.display = q ? "block" : "none";
          if (!q) {{
            searchResults.style.display = "none";
            return;
          }}

          const matches = getAllSearchablePoints().filter(pt => {{
            const catLabels = (pt.categories || []).map(c => (CATEGORIES[c]?.label || "").toLowerCase()).join(" ");
            const haystack = `${{pt.name}} ${{pt.address}} ${{pt.note || ""}} ${{catLabels}}`.toLowerCase();
            return matchesCategory(pt) && haystack.includes(q);
          }});

          searchResults.innerHTML = "";
          if (matches.length === 0) {{
            searchResults.innerHTML = '<div class="eco-sr-empty">Ничего не найдено по вашему запросу</div>';
          }} else {{
            matches.slice(0, 15).forEach(pt => {{
              const primary = CATEGORIES[pt.categories[0]] || {{ color: "green", label: "Пункт" }};
              const dotColor = COLORS[primary.color] || "#10b981";
              const div = document.createElement("div");
              div.className = "eco-sr-item";
              div.innerHTML = `
                <div class="eco-sr-title">
                  <span style="width:9px;height:9px;border-radius:50%;background:${{dotColor}};flex-shrink:0;"></span>
                  <span>${{escapeHtml(pt.name)}}</span>
                </div>
                <div class="eco-sr-addr">${{escapeHtml(pt.address)}}</div>
              `;
              div.addEventListener("click", () => {{
                searchResults.style.display = "none";
                map.flyTo([pt.lat, pt.lon], 16, {{ duration: 0.8 }});
                const marker = pt.isLocal ? localMarkersMap[pt.id] : FOLIUM_MARKERS[pt.id];
                if (marker) {{
                  setTimeout(() => marker.openPopup(), 450);
                }}
              }});
              searchResults.appendChild(div);
            }});
          }}
          searchResults.style.display = "block";
        }}

        categoryFilters.forEach(input => input.addEventListener("change", updateMarkerVisibility));
        searchInput.addEventListener("input", e => runSearch(e.target.value));
        searchInput.addEventListener("focus", e => {{ if (e.target.value.trim()) runSearch(e.target.value); }});
        searchClear.addEventListener("click", () => {{
          searchInput.value = "";
          searchClear.style.display = "none";
          searchResults.style.display = "none";
          searchInput.focus();
        }});
        document.addEventListener("click", e => {{
          if (!document.getElementById("eco-search-wrap").contains(e.target)) {{
            searchResults.style.display = "none";
          }}
        }});

        const addBtn = document.getElementById("eco-add-btn");
        const banner = document.getElementById("eco-pick-banner");
        const modal = document.getElementById("eco-modal");
        const modeInfo = document.getElementById("eco-mode-info");
        const catsBox = document.getElementById("eco-cats-box");

        Object.entries(CATEGORIES).forEach(([key, info]) => {{
          const c = COLORS[info.color] || "#555";
          const lbl = document.createElement("label");
          lbl.className = "eco-cat-opt";
          lbl.innerHTML = `<input type="checkbox" name="eco_cat" value="${{key}}">
            <span style="width:10px;height:10px;border-radius:50%;background:${{c}};display:inline-block;"></span>
            <span>${{info.label}}</span>`;
          catsBox.appendChild(lbl);
        }});

        function renderLocalPointOnMap(pt) {{
          const primary = CATEGORIES[pt.categories[0]] || {{ color: "green", icon: "recycle", label: "Пункт" }};
          const bg = COLORS[primary.color] || "#27ae60";
          const divIcon = L.divIcon({{
            className: "eco-custom-pin",
            html: `<div style="width:30px;height:30px;border-radius:50%;background:${{bg}};border:2px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,0.35);display:flex;align-items:center;justify-content:center;color:#fff;font-size:13px;"><i class="fa fa-${{escapeHtml(primary.icon)}}"></i></div>`,
            iconSize: [30, 30],
            iconAnchor: [15, 15],
            popupAnchor: [0, -15]
          }});

          const badges = pt.categories.map(k => {{
            const inf = CATEGORIES[k] || {{ label: k, color: "green" }};
            return `<span style="display:inline-block;background:${{COLORS[inf.color]||'#555'}};color:#fff;padding:2px 7px;border-radius:10px;font-size:11px;margin:2px 4px 2px 0;">${{escapeHtml(inf.label)}}</span>`;
          }}).join("");

          const popupHtml = `
            <article style="min-width:190px;max-width:260px;font-family:sans-serif;line-height:1.35;">
              <div style="font-size:11px;color:#8e44ad;font-weight:bold;margin-bottom:4px;">★ Сохранено локально на устройстве</div>
              <strong style="font-size:14px;display:block;margin-bottom:2px;">${{escapeHtml(pt.name)}}</strong>
              <div style="font-size:12px;color:#555;margin-bottom:6px;">${{escapeHtml(pt.address)}}</div>
              <div style="margin-bottom:4px;">${{badges}}</div>
              ${{pt.note ? `<p style="margin:6px 0;font-size:12px;color:#333;">${{escapeHtml(pt.note)}}</p>` : ""}}
              <div class="eco-popup-actions">
                <button type="button" class="eco-popup-btn" data-eco-share data-point-id="${{escapeHtml(pt.id)}}" data-point-lat="${{pt.lat}}" data-point-lon="${{pt.lon}}" data-point-name="${{escapeHtml(pt.name)}}"><i class="fa fa-share-alt" aria-hidden="true"></i> Поделиться</button>
                <button type="button" class="eco-popup-btn eco-popup-btn-primary" data-eco-route data-point-id="${{escapeHtml(pt.id)}}" data-point-lat="${{pt.lat}}" data-point-lon="${{pt.lon}}" data-point-name="${{escapeHtml(pt.name)}}"><i class="fa fa-location-arrow" aria-hidden="true"></i> Маршрут</button>
              </div>
              <div style="margin-top:8px;font-size:12px;">
                <a href="https://yandex.ru/maps/?pt=${{pt.lon}},${{pt.lat}},pm2rdm&z=17" target="_blank" rel="noopener noreferrer" style="font-weight:bold;color:#1a73e8;text-decoration:none;">Открыть в Яндекс Картах</a>
              </div>
              <div style="margin-top:8px;display:flex;gap:8px;font-size:11px;">
                <a href="#" onclick="window.copyEcoPointJson('${{pt.id}}');return false;" style="color:#4b5563;">Копировать JSON</a> ·
                <a href="#" onclick="window.deleteLocalEcoPoint('${{pt.id}}');return false;" style="color:#dc2626;">Удалить</a>
              </div>
            </article>`;

          const marker = L.marker([pt.lat, pt.lon], {{ icon: divIcon }})
            .bindTooltip(escapeHtml(pt.name))
            .bindPopup(popupHtml, {{ maxWidth: 285 }});
          if (matchesCategory(pt)) marker.addTo(dynamicLayer);
          localMarkersMap[pt.id] = marker;
          return marker;
        }}

        function reloadLocalPoints() {{
          dynamicLayer.clearLayers();
          Object.keys(localMarkersMap).forEach(k => delete localMarkersMap[k]);
          const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
          saved.forEach(p => renderLocalPointOnMap(p));
        }}

        window.deleteLocalEcoPoint = function(id) {{
          const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]").filter(p => p.id !== id);
          localStorage.setItem(STORAGE_KEY, JSON.stringify(saved));
          reloadLocalPoints();
          showNearest();
        }};

        window.copyEcoPointJson = function(id) {{
          const pt = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]").find(p => p.id === id);
          if (pt) {{
            navigator.clipboard.writeText(JSON.stringify(pt, null, 2));
            alert("JSON точки скопирован! Отправьте его команде для добавления в общую карту.");
          }}
        }};

        fetch("/api/health").then(r => {{ if (r.ok) isServerMode = true; }}).catch(() => {{ isServerMode = false; }});
        reloadLocalPoints();
        updateMarkerVisibility();
        openSharedPointFromUrl();

        function togglePickMode(state) {{
          pickMode = state;
          addBtn.classList.toggle("active", pickMode);
          addBtn.innerHTML = pickMode ? '<i class="fa fa-times"></i> <span class="btn-label">Отмена</span>' : '<i class="fa fa-plus"></i> <span class="btn-label">Добавить точку</span>';
          banner.style.display = pickMode ? "block" : "none";
          map.getContainer().style.cursor = pickMode ? "crosshair" : "";
        }}

        function openModalWithCoords(lat, lon) {{
          togglePickMode(false);
          document.getElementById("eco-lat").value = lat.toFixed(6);
          document.getElementById("eco-lon").value = lon.toFixed(6);
          if (isServerMode) {{
            modeInfo.textContent = "Режим ПК (сервер): запишется в data/points.json";
            modeInfo.style.background = "#d1fae5"; modeInfo.style.color = "#065f46";
          }} else {{
            modeInfo.textContent = "Автономный режим: сохранится в память вашего браузера";
            modeInfo.style.background = "#ede9fe"; modeInfo.style.color = "#5b21b6";
          }}
          modal.style.display = "flex";
        }}

        addBtn.addEventListener("click", () => togglePickMode(!pickMode));
        document.getElementById("eco-cancel-btn").addEventListener("click", () => {{ modal.style.display = "none"; }});

        map.on("click", (e) => {{
          if (window.EcoPlannerState && window.EcoPlannerState.selectingStart) {{
            window.EcoPlannerState.selectingStart = false;
            window.EcoPlannerState.onStartSelected(e.latlng);
            return;
          }}
          if (pickMode) openModalWithCoords(e.latlng.lat, e.latlng.lng);
        }});

        document.getElementById("eco-gps-pick").addEventListener("click", () => {{
          if (!navigator.geolocation) return alert("Геолокация не поддерживается браузером");
          navigator.geolocation.getCurrentPosition(
            pos => openModalWithCoords(pos.coords.latitude, pos.coords.longitude),
            () => alert("Не удалось определить геопозицию. Кликните по карте вручную.")
          );
        }});

        document.getElementById("eco-add-form").addEventListener("submit", async (e) => {{
          e.preventDefault();
          const submitBtn = document.getElementById("eco-submit-btn");
          const cats = Array.from(document.querySelectorAll('input[name="eco_cat"]:checked')).map(el => el.value);
          if (!cats.length) return alert("Выберите хотя бы одну категорию!");

          const payload = {{
            name: document.getElementById("eco-name").value.trim(),
            address: document.getElementById("eco-address").value.trim(),
            lat: parseFloat(document.getElementById("eco-lat").value),
            lon: parseFloat(document.getElementById("eco-lon").value),
            categories: cats,
            note: document.getElementById("eco-note").value.trim(),
            source_url: document.getElementById("eco-source").value.trim()
          }};

          if (isServerMode) {{
            submitBtn.disabled = true;
            submitBtn.textContent = "Сохраняю и обновляю карту...";
            try {{
              const resp = await fetch("/api/add_point", {{
                method: "POST",
                headers: {{ "Content-Type": "application/json" }},
                body: JSON.stringify(payload)
              }});
              const resData = await resp.json();
              if (!resp.ok) throw new Error(resData.error || "не удалось сохранить");

              window.location.href = window.location.pathname + "?v=" + Date.now();
            }} catch (err) {{
              alert("Ошибка: " + err.message);
              submitBtn.disabled = false;
              submitBtn.textContent = "Сохранить";
            }}
          }} else {{
            const localPt = {{
              id: "local-" + Date.now(),
              ...payload,
              checked_at: new Date().toISOString().slice(0, 10)
            }};
            const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
            saved.push(localPt);
            localStorage.setItem(STORAGE_KEY, JSON.stringify(saved));
            const m = renderLocalPointOnMap(localPt);
            showNearest();
            if (matchesCategory(localPt)) {{
              map.setView([localPt.lat, localPt.lon], 16);
              m.openPopup();
            }}
            document.getElementById("eco-add-form").reset();
            modal.style.display = "none";
          }}
        }});
      }});
    </script>
    """
    city_map.get_root().html.add_child(folium.Element(ui_html))


def inject_games(city_map):
    city_map.get_root().html.add_child(folium.Element("""
    <style>
      #eco-games button {
        min-height:42px; padding:7px 12px; border:1px solid #bec8c1; border-radius:8px;
        background:#fff; color:#205540; font:600 14px "Segoe UI",sans-serif; cursor:pointer;
      }
      #eco-games {
        width:min(440px, calc(100vw - 32px)); max-height:calc(100dvh - 32px); box-sizing:border-box;
        border:1px solid #bec8c1; border-radius:12px; padding:18px; color:#25352e;
        font:15px/1.45 "Segoe UI",sans-serif;
      }
      #eco-games::backdrop { background:#15251c88; }
      #eco-games header { display:flex; justify-content:space-between; align-items:center; gap:8px; }
      #eco-games h2 { font-size:20px; margin:0; }
      #eco-game-prompt { font-size:18px; margin:8px 0; }
      #eco-game-menu:not([hidden]), #eco-game-options:not([hidden]) { display:grid; gap:8px; margin:12px 0; }
      #eco-game-feedback { min-height:2.9em; }
      #eco-games button:hover:not(:disabled) { background:#edf3ee; }
      #eco-games button.correct { background:#dcefe1; border-color:#23734f; }
      #eco-games button.incorrect { background:#faeeeb; border-color:#a84133; }
      #eco-games button:disabled { cursor:default; }
      #eco-game-next:not([hidden]) { color:#fff; background:#236449; border-color:#236449; }
      #eco-games .entry-close { display:none; }
      #eco-games.entry {
        width:min(540px, calc(100vw - 28px)); padding:0; border:0; border-radius:18px;
        color:#1e293b; box-shadow:0 20px 45px #0004;
      }
      #eco-games:is(.entry,.sorting) header {
        padding:18px 20px; color:white; background:linear-gradient(135deg,#14532d,#17634a 60%,#10b981);
      }
      #eco-games:is(.entry,.sorting) h2 { font-size:19px; font-weight:800; }
      #eco-games:is(.entry,.sorting) header button {
        background:#ffffff30; color:white; border:0; border-radius:50%; padding:0;
        width:36px; min-height:36px; font-size:22px; line-height:1;
      }
      #eco-games:is(.entry,.sorting) .entry-close { display:block; }
      #eco-games:is(.entry,.sorting) .round-close { display:none; }
      #eco-games #eco-game-menu:not([hidden]), #eco-games #sort-difficulty:not([hidden]) {
        display:grid; grid-template-columns:1fr; gap:10px; margin:0; padding:20px;
      }
      #eco-games #eco-game-menu button, #eco-games #sort-difficulty button {
        display:flex; align-items:center; text-align:left; gap:13px; padding:14px;
        background:#f8fafc; color:#0f172a; border:1px solid #dce5ef; border-radius:12px;
      }
      #eco-games :is(#eco-game-menu,#sort-difficulty) button:is(:hover,:focus-visible) {
        background:#edfcf4; border-color:#67bc99;
      }
      #eco-games .entry-icon {
        display:grid; place-items:center; flex:0 0 36px; height:36px; border-radius:50%;
        background:#17634a; color:white; font-size:17px;
      }
      #eco-games .entry-copy { flex:1; font-weight:700; line-height:1.35; }
      #eco-games .entry-copy small { display:block; margin-top:4px; font:400 13px/1.4 "Segoe UI",sans-serif; color:#475569; }
      #eco-games .entry-arrow { color:#17634a; font-size:20px; }
      #eco-games.entry.sorting #eco-sort { margin:0; }
      #eco-games.entry.sorting #eco-game-back {
        margin:0 20px 16px; border-radius:22px; padding:8px 15px;
      }
      #eco-games #sort-difficulty h3 { font-size:16px; font-weight:700; }
      #eco-games.sorting:not(.entry) {
        padding:0; border:0; border-radius:18px; background:#f4f8f6;
        box-shadow:0 20px 45px #0004;
      }
      #eco-games.sorting:not(.entry) #eco-game-round { padding:14px clamp(10px,2.6vw,20px) 16px; }
      #eco-games.sorting:not(.entry) #eco-sort { margin:0; }
      #eco-games.sorting:not(.entry) :is(#sort-replay,#eco-game-back) {
        min-height:42px; border-radius:999px; padding:8px 16px;
      }
      #eco-games.sorting:not(.entry) #eco-game-back { margin-top:10px; }
      #eco-games.sorting:not(.entry) #sort-replay { background:#17634a; border-color:#17634a; color:white; }
      #eco-games.sorting:not(.entry) #sort-replay:hover { background:#104c39; }
      #eco-games.sorting :is(#sort-replay,#eco-game-back):focus-visible { outline:2px solid #228365; outline-offset:2px; }
      #eco-games:is(.entry,.sorting) header button:hover:not(:disabled) { background:#ffffff4d; }
      #eco-games:is(.entry,.sorting) header button:focus-visible { outline:2px solid white; outline-offset:2px; }
      #eco-games.quiz { width:min(540px, calc(100vw - 24px)); padding:0; border:0; border-radius:18px; }
      #eco-games.quiz #eco-game-round { padding:18px 20px 20px; }
      #eco-games.quiz #eco-games-title { font-size:18px; }
      #eco-games.quiz #eco-game-prompt { font-size:19px; line-height:1.32; margin:14px 0; }
      #eco-games.quiz #eco-game-progress { font-size:13px; color:#475569; margin:0; }
      #quiz-meter { width:100%; height:7px; accent-color:#17634a; margin-top:8px; }
      #eco-games.quiz #eco-game-options button {
        display:flex; align-items:center; gap:12px; color:#1e293b; text-align:left;
        font:500 15px/1.4 "Segoe UI",sans-serif; background:#f8fafc; border-color:#dce5ef;
        min-height:52px; padding:10px 14px; border-radius:12px;
      }
      #eco-games.quiz #eco-game-options button:hover:not(:disabled) { background:#eefaf4; border-color:#17634a; }
      #eco-games.quiz #eco-game-options button:disabled { opacity:1; }
      #eco-games.quiz #eco-game-options button.correct { background:#e9faf0; border-color:#278257; }
      #eco-games.quiz #eco-game-options button.incorrect { background:#fff1ef; border-color:#c25746; }
      .quiz-key { flex:none; width:28px; line-height:28px; text-align:center; background:#17634a; color:white; border-radius:50%; font-weight:700; }
      #eco-games.quiz #eco-game-feedback:empty { display:none; }
      #eco-games.quiz #eco-game-feedback { min-height:0; font-size:14px; padding:12px; background:#eff8f3; border-radius:10px; }
      #eco-games.quiz #eco-game-next { margin:0 6px 6px 0; }
      #eco-games.quiz #eco-game-next:hover { color:#fff; background:#114934; }
      #eco-games.quiz #eco-game-options:empty { display:none; }
      #quiz-review { padding-left:20px; font-size:14px; }
      #quiz-review li { margin-bottom:12px; }
      #quiz-review:empty { display:none; }
      #eco-games.quiz button:focus-visible { outline:3px solid #408b74; outline-offset:2px; }
      .eco-cross { display:block; position:relative; flex:none; width:14px; height:14px; }
      .eco-cross::before, .eco-cross::after {
        content:""; position:absolute; inset:0; margin:auto; width:13px; height:2px;
        border-radius:1px; background:currentColor; transform:rotate(45deg);
      }
      .eco-cross::after { transform:rotate(-45deg); }
      #eco-games:is(.entry,.sorting) header button { display:grid; place-items:center; }
    </style>
    <button id="eco-games-btn" class="eco-map-action" type="button"><i class="fa fa-gamepad" aria-hidden="true"></i>Мини-игры</button>
    <dialog id="eco-games" aria-labelledby="eco-games-title">
      <header>
        <h2 id="eco-games-title">Мини-игры EcoMap</h2>
        <form method="dialog"><button aria-label="Закрыть"><span class="entry-close eco-cross" aria-hidden="true"></span><span class="round-close">Закрыть</span></button></form>
      </header>
      <div id="eco-game-menu">
        <button type="button" data-game="sort">
          <i class="entry-icon fa fa-recycle" aria-hidden="true"></i>
          <span class="entry-copy">Рассортируй отходы<small>Разложи предметы по контейнерам. Два уровня сложности.</small></span>
          <i class="entry-arrow fa fa-angle-right" aria-hidden="true"></i>
        </button>
        <button type="button" data-game="quiz">
          <i class="entry-icon fa fa-list-alt" aria-hidden="true"></i>
          <span class="entry-copy">Тест по подготовке к сдаче<small>5, 8 или 12 вопросов. Сложность меняется по ходу теста.</small></span>
          <i class="entry-arrow fa fa-angle-right" aria-hidden="true"></i>
        </button>
      </div>
      <div id="eco-game-round" hidden>
        <p id="eco-game-progress"></p>
        <progress id="quiz-meter" hidden aria-label="Пройдено вопросов"></progress>
        <h3 id="eco-game-prompt" tabindex="-1"></h3>
        """ + SORTING_GAME_HTML + """
        <div id="eco-game-options"></div>
        <p id="eco-game-feedback" role="status"></p>
        <ul id="quiz-review"></ul>
        <button id="eco-game-next" type="button" hidden>Дальше</button>
        <button id="eco-game-back" type="button">К списку игр</button>
      </div>
    </dialog>
    <script>
      (() => {
        // The first answer is correct. Shuffle only when presenting the choices.
        const bank = [
          [
            ["В бутылке остался сок. Что сделать перед сдачей?", "Опорожнить, сполоснуть и высушить", "Просто закрутить крышку", "Завернуть в бумагу", "Остатки напитка могут испачкать другое вторсырьё."],
            ["Как подготовить картонную коробку?", "Сложить плоско", "Намочить", "Заполнить пакетами", "Сухой сложенный картон занимает меньше места."],
            ["Какая вещь подойдёт для обмена?", "Чистая футболка без дыр", "Мокрая куртка", "Свитер с пятнами", "На обмен приносят чистые сухие вещи, пригодные для носки."],
            ["Куда отнести использованные пальчиковые батарейки?", "В специальный бокс для батареек", "В контейнер для металла", "К бумаге", "Батарейки собирают отдельно в предназначенных для них пунктах."],
            ["В кармане куртки остались ключи. Как подготовить её к передаче?", "Проверить все карманы и вынуть вещи", "Заклеить карманы", "Оставить записку", "Перед передачей проверь карманы, включая внутренние."],
            ["Какую бумагу положить в макулатуру?", "Сухие листы из тетради", "Салфетки с остатками еды", "Мокрые газеты", "Для сдачи выбирай чистую и сухую бумагу."],
            ["Что сделать с пустой банкой из-под варенья?", "Смыть остатки и высушить", "Закрыть вместе с остатками", "Наполнить фантиками", "Чистая тара не испачкает соседние предметы."],
            ["Где проверить, какой пластик принимает пункт?", "В его правилах приёма", "По цвету крышки", "По размеру бутылки", "Список принимаемых материалов у каждого пункта свой."],
          ],
          [
            ["Коробка от пиццы испачкана только снизу. Что взять в макулатуру?", "Отделить чистую сухую крышку", "Всю коробку после просушки", "Жирное дно после удаления крошек", "Высыхание не убирает жир. Для макулатуры подходит чистая часть."],
            ["На флаконе стоит 2 HDPE, а пункт собирает только 1 PET. Как поступить?", "Найти приём HDPE", "Сдать вместе с PET", "Снять этикетку и сдать как PET", "Этикетка не меняет материал флакона."],
            ["Что проверить перед передачей старого смартфона?", "Сохранить нужные данные, отвязать аккаунты и сделать сброс", "Только вынуть SIM-карту", "Только удалить фотографии", "После сброса проверь слоты SIM-карты и карты памяти."],
            ["Пункт просит сдавать бутылки без крышек. Как подготовить партию?", "Снять крышки и уточнить, куда их сдать", "Закрутить крышки после сжатия", "Сложить крышки внутрь бутылки", "Крышки могут собирать отдельно из-за другого состава пластика."],
            ["Как сложить в коробку одежду для обмена и ветошь?", "Разделить и уточнить, принимают ли ветошь", "Смешать всё после стирки", "Сложить ветошь в карманы вещей", "У обмена одеждой и переработки текстиля разные требования."],
            ["В пачке газет попались кассовые чеки на термобумаге. Что сделать?", "Отложить чеки и проверить правила приёма", "Порвать чеки на мелкие кусочки", "Вложить чеки между страницами", "У термобумаги специальное покрытие. Обычные пункты макулатуры часто её исключают."],
            ["В коробке с книгами есть пластиковая упаковка. Пункт берёт только бумагу. Что сделать?", "Снять и отделить упаковку", "Сложить упаковку между книгами", "Сдать всё в одном пакете", "Посторонние материалы лучше отделить до поездки."],
            ["Нужен ли отдельный пункт для старой компьютерной мыши?", "Найти приём мелкой электроники", "Сдать как пластиковый корпус", "Положить в бокс для батареек", "Внутри мыши есть плата и другие компоненты."],
          ],
          [
            ["Фандомат просит сохранить форму бутылки и штрихкод. Как подготовить тару?", "Опорожнить и сохранить форму с этикеткой", "Смять и сохранить этикетку", "Оставить форму, снять штрихкод", "Фандомат может распознавать упаковку по форме и штрихкоду."],
            ["Упаковка и крышка имеют разные коды. Пункт принимает только материал корпуса. Что сдать?", "Чистый корпус без крышки", "Закрытую упаковку", "Только крышку", "Каждую отделяемую часть сверяют с правилами пункта."],
            ["На упаковке 1 PET. Пункт принимает только бутылки PET. Подойдёт ли лоток с тем же кодом?", "Нужно найти приём лотков или уточнить отдельно", "Да, кода достаточно", "Да, если разрезать лоток", "Ограничения могут касаться и материала, и формы изделия."],
            ["Пункт принимает стеклянные банки и бутылки. Что делать с керамической кружкой?", "Отложить и уточнить приём керамики", "Сдать вместе с банками", "Снять ручку и сдать как стекло", "Керамика и тарное стекло перерабатываются по-разному."],
            ["Вместе с картоном осталась коробка от сока с внутренним слоем фольги. Куда её отнести?", "В пункт, принимающий многослойную упаковку", "К обычному картону после сушки", "К металлическим банкам", "Многослойную упаковку принимают отдельно по правилам конкретного пункта."],
            ["В описании указано «только бесцветное стекло». Есть прозрачная банка и зелёная бутылка. Что взять?", "Только бесцветную банку", "Обе после мытья", "Обе после снятия этикеток", "Цвет самого стекла остаётся важным даже после очистки."],
            ["Два пункта принимают 5 PP. Один берёт только жёсткую тару, второй — плёнку PP. Куда нести мягкую плёнку с кодом 5?", "Во второй", "В первый", "В любой из двух", "Одинаковый код полимера не гарантирует одинаковый способ приёма."],
            ["В чистой партии макулатуры есть ламинированная обложка. Пункт исключает ламинацию. Что сделать?", "Отделить обложку и сдать разрешённые листы", "Сдать обложку с листами", "Измельчить обложку вместе с бумагой", "Измельчение не отделяет плёнку от бумаги."],
            ["Сборщик принимает только прозрачные ПЭТ-бутылки от напитков. Что из этого подходит?", "Прозрачная бутылка 1 PET от воды", "Белая бутылка 1 PET от молока", "Прозрачный флакон 1 PET от шампуня", "Важны сразу три условия — материал, прозрачность и назначение тары."],
            ["Пункт принимает только текстиль из чистого хлопка. Какие вещи подходят по составу?", "Футболка из 100% хлопка", "Джинсы из 98% хлопка и 2% эластана", "Толстовка без ярлыка, похожая на хлопок", "Если требуется чистый хлопок, ориентируйся на подтверждённый состав ткани."],
            ["В одной пачке есть чистые листы и конверт с пластиковым окошком. Пункт просит бумагу без вставок. Как сдать всё подходящее?", "Отделить окошко и положить бумажную часть к листам", "Сдать конверт целиком", "Нарезать конверт вместе с окошком", "Пластиковое окошко отделяют от бумаги перед сдачей."],
            ["Принимают только чистые банки из-под продуктов. Есть пустая банка с остатками соуса и чистая банка из-под краски. Что выбрать?", "Банку из-под соуса после мытья и сушки", "Чистую банку из-под краски", "Обе банки после мытья", "В этом пункте важны и чистота тары, и то, что в ней хранилось."],
          ],
        ];
        const dialog = document.getElementById("eco-games");
        const menu = document.getElementById("eco-game-menu");
        const round = document.getElementById("eco-game-round");
        const prompt = document.getElementById("eco-game-prompt");
        const progress = document.getElementById("eco-game-progress");
        const options = document.getElementById("eco-game-options");
        const feedback = document.getElementById("eco-game-feedback");
        const next = document.getElementById("eco-game-next");
        const meter = document.getElementById("quiz-meter");
        const review = document.getElementById("quiz-review");
        const title = document.getElementById("eco-games-title");
        const levels = ["Лёгкий", "Средний", "Сложный"];
        const lengths = [5, 8, 12];
        let remaining, current, level, total, completed, score, streak, answered;

        function buttonFor(text, key, action) {
          const button = document.createElement("button");
          button.type = "button";
          const badge = document.createElement("span");
          badge.className = "quiz-key";
          badge.textContent = key;
          button.append(badge, text);
          button.addEventListener("click", action);
          options.append(button);
          return button;
        }

        function chooseQuiz() {
          dialog.classList.remove("sorting");
          dialog.classList.add("quiz");
          title.textContent = "Подготовка к сдаче";
          document.getElementById("eco-sort").hidden = true;
          menu.hidden = true;
          round.hidden = false;
          options.hidden = false;
          options.replaceChildren();
          review.replaceChildren();
          meter.hidden = next.hidden = true;
          prompt.textContent = "Выбери стартовый уровень";
          progress.textContent = "";
          feedback.textContent = "Два верных ответа подряд повышают сложность, ошибка снижает её на один уровень.";
          levels.forEach((name, i) => {
            buttonFor(name + " · " + lengths[i] + " вопросов", i + 1, () => {
              level = i;
              total = lengths[i];
              completed = score = streak = 0;
              remaining = bank.map(group => [...group]);
              meter.max = total;
              meter.value = 0;
              meter.hidden = false;
              review.hidden = true;
              renderQuestion();
            });
          });
          prompt.focus();
        }

        function renderQuestion() {
          options.replaceChildren();
          feedback.textContent = "";
          if (completed === total) {
            progress.textContent = "Тест завершён";
            prompt.textContent = score + " из " + total + " верно";
            feedback.textContent = score === total ? "Все ответы верны!" : "Что стоит повторить";
            review.hidden = false;
            next.textContent = "Выбрать уровень";
            prompt.focus();
            return;
          }
          const available = remaining.map((group, i) => i).filter(i => remaining[i].length);
          level = available.sort((a,b) => Math.abs(a-level) - Math.abs(b-level))[0];
          const pool = remaining[level];
          current = pool.splice(Math.floor(Math.random() * pool.length), 1)[0];
          answered = false;
          next.hidden = true;
          progress.textContent = "Вопрос " + (completed + 1) + " из " + total + " · " + levels[level] + " · Верно " + score;
          prompt.textContent = current[0];
          const choices = current.slice(1, 4);
          for (let i = choices.length - 1; i > 0; i--) {
            const j = Math.floor(Math.random() * (i + 1));
            [choices[i], choices[j]] = [choices[j], choices[i]];
          }
          choices.forEach((choice, i) => {
            const button = buttonFor(choice, "АБВ"[i], () => answer(choice, button));
            if (choice === current[1]) button.dataset.correct = "true";
          });
          prompt.focus();
        }

        function answer(choice, button) {
          if (answered) return;
          answered = true;
          const correct = choice === current[1];
          meter.value = ++completed;
          for (const option of options.children) {
            option.disabled = true;
            if (option.dataset.correct) {
              option.classList.add("correct");
              option.firstElementChild.textContent = "✓";
            }
          }
          if (correct) {
            score++;
            streak++;
            if (streak === 2) {
              level = Math.min(2, level + 1);
              streak = 0;
            }
          } else {
            streak = 0;
            level = Math.max(0, level - 1);
            button.classList.add("incorrect");
            button.firstElementChild.textContent = "×";
            const item = document.createElement("li");
            const question = document.createElement("strong");
            question.textContent = current[0];
            item.append(question, document.createElement("br"), current[1] + ". " + current[4]);
            review.append(item);
          }
          progress.textContent = "Пройдено " + completed + " из " + total + " · Верно " + score;
          feedback.textContent = (correct ? "Верно! " : "Правильный ответ — " + current[1] + ". ") + current[4];
          next.hidden = false;
          next.textContent = completed === total ? "Показать результат" : "Следующий вопрос";
          next.focus();
        }

        function showMenu() {
          dialog.classList.remove("quiz");
          title.textContent = "Мини-игры EcoMap";
          review.replaceChildren();
          meter.hidden = true;
          dialog.classList.add("entry");
          dialog.classList.remove("sorting");
          round.hidden = true;
          menu.hidden = false;
          menu.querySelector("button").focus();
        }

        document.getElementById("eco-games-btn").addEventListener("click", () => {
          dialog.showModal();
          showMenu();
        });
        document.getElementById("eco-game-back").addEventListener("click", showMenu);
        menu.addEventListener("click", event => {
          const game = event.target.closest("button[data-game]")?.dataset.game;
          if (game === "sort") {
            menu.hidden = true;
            round.hidden = false;
            options.hidden = true;
            next.hidden = true;
            feedback.textContent = "";
            progress.textContent = "";
            prompt.textContent = "";
            document.getElementById("eco-sort").dispatchEvent(new Event("sort-start"));
          }
          if (game === "quiz") chooseQuiz();
        });
        const difficulty = document.getElementById("sort-difficulty");
        difficulty.addEventListener("click", event => {
          if (event.target.closest("button")) dialog.classList.remove("entry");
        }, true);
        next.addEventListener("click", () => {
          if (completed === total && !review.hidden) chooseQuiz();
          else renderQuestion();
        });
      })();
    </script>
    """))


def build_map(data):
    categories = data["categories_meta"]
    city_map = folium.Map(location=data["center"], zoom_start=data["zoom"], tiles="OpenStreetMap")
    city_map.get_root().header.add_child(folium.Element(f'<title>EcoMap — {html_text(data["city"])}</title>'))

    LocateControl(auto_start=False, strings={"title": "Моё местоположение"}).add_to(city_map)

    bounds = []
    marker_vars = {}
    for point in data["points"]:
        location = (point["lat"], point["lon"])
        bounds.append(location)
        style = categories[point["categories"][0]]
        marker = folium.Marker(
            location=location,
            tooltip=html_text(point["name"]),
            popup=folium.Popup(point_card(point, categories), max_width=285),
            icon=folium.Icon(color=style["color"], icon=style["icon"], prefix="fa"),
        )
        marker.add_to(city_map)
        marker_vars[point["id"]] = marker.get_name()

    if len(set(bounds)) > 1:
        city_map.fit_bounds(bounds, padding=(30, 45), max_zoom=data["zoom"])

    filter_items = "".join(
        f'<label style="display:flex;align-items:center;margin-top:4px;cursor:pointer;">'
        f'<input type="checkbox" value="{html_text(key)}" checked style="margin-right:6px;">'
        f'<span style="display:inline-flex;align-items:center;justify-content:center;'
        f'width:18px;height:18px;border-radius:50%;background:{MARKER_COLORS.get(style["color"], "#555")};'
        f'color:#fff;font-size:10px;margin-right:6px;flex-shrink:0;">'
        f'<i class="fa fa-{html_text(style["icon"])}" aria-hidden="true"></i></span>'
        f'<span>{html_text(style["label"])}</span></label>'
        for key, style in categories.items()
    )
    city_map.get_root().html.add_child(folium.Element(
        '<details id="eco-map-filters" open>'
        '<summary>Что показать</summary>'
        f'<div id="category-filters" style="margin-top:4px;">{filter_items}</div></details>'
    ))

    inject_interactive_ui(city_map, data, marker_vars)

    eco_guide_html = """
    <style>
      #eco-guide-modal {
        display: none; position: fixed; inset: 0; z-index: 2500;
        background: rgba(15, 23, 42, 0.6); backdrop-filter: blur(4px);
        align-items: center; justify-content: center; padding: 14px;
      }
      .eg-card {
        background: #ffffff; width: 100%; max-width: 540px; max-height: 88dvh;
        border-radius: 18px; overflow: hidden; display: flex; flex-direction: column;
        box-shadow: 0 20px 45px rgba(0, 0, 0, 0.28);
        font-family: "Segoe UI", -apple-system, sans-serif; color: #1e293b;
        animation: egPop 0.2s ease-out;
      }
      @keyframes egPop {
        from { opacity: 0; transform: scale(0.96) translateY(8px); }
        to { opacity: 1; transform: scale(1) translateY(0); }
      }
      .eg-header {
        background: linear-gradient(135deg, #14532d 0%, #17634a 60%, #10b981 100%);
        color: #fff; padding: 18px 20px; display: flex; justify-content: space-between; align-items: flex-start;
      }
      .eg-header h2 { margin: 0; font-size: 18px; font-weight: 800; letter-spacing: -0.2px; }
      .eg-header p { margin: 4px 0 0; font-size: 12px; opacity: 0.9; }
      .eg-close {
        background: rgba(255,255,255,0.18); border: none; color: #fff;
        width: 32px; height: 32px; border-radius: 50%; font-size: 18px;
        cursor: pointer; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
      }
      .eg-close:hover { background: rgba(255,255,255,0.3); }
      .eg-tabs {
        display:flex; flex-shrink:0; gap:6px; padding:12px 16px; background:#f8fafc;
        border-bottom:1px solid #e2e8f0; overflow-x:auto; scroll-padding-inline:16px;
      }
      .eg-tabs, .eg-body { scrollbar-width:thin; scrollbar-color:#bbc4bf #f0f3f1; }
      .eg-tab:focus-visible { outline:2px solid #17634a; outline-offset:2px; }
      .eg-tab {
        border: 1px solid #cbd5e1; background: #fff; color: #334155;
        padding: 7px 12px; border-radius: 20px; font-size: 12px; font-weight: 700;
        cursor: pointer; white-space: nowrap; display: flex; align-items: center; gap: 6px; flex:none;
        transition: all 0.15s;
      }
      .eg-tab.active {
        background: #17634a; color: #fff; border-color: #17634a;
        box-shadow: 0 2px 8px rgba(23, 99, 74, 0.25);
      }
      .eg-body { padding: 16px 20px; overflow-y: auto; flex: 1; }
      .eg-panel { display: none; }
      .eg-panel.active { display: block; }
      .eg-banner {
        background: #f0fdf4; border-left: 4px solid #10b981; padding: 10px 12px;
        border-radius: 8px; font-size: 13px; color: #14532d; margin-bottom: 14px; line-height: 1.45;
      }
      .eg-steps { display: flex; flex-direction: column; gap: 10px; margin-bottom: 14px; }
      .eg-step {
        display: flex; gap: 10px; align-items: flex-start; background: #f8fafc;
        padding: 10px 12px; border-radius: 10px; border: 1px solid #e2e8f0;
      }
      .eg-num {
        width: 22px; height: 22px; border-radius: 50%; background: #17634a; color: #fff;
        font-size: 12px; font-weight: 800; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
      }
      .eg-step-text { font-size: 13px; line-height: 1.4; }
      .eg-step-text strong { display: block; color: #0f172a; margin-bottom: 2px; }
      .eg-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 14px; }
      @media (max-width: 480px) { .eg-grid { grid-template-columns: 1fr; } }
      .eg-box-yes { background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 10px; padding: 10px 12px; }
      .eg-box-no { background: #fef2f2; border: 1px solid #fecaca; border-radius: 10px; padding: 10px 12px; }
      .eg-box-title { font-size: 12px; font-weight: 800; margin-bottom: 6px; display: flex; align-items: center; gap: 5px; }
      .eg-box-yes .eg-box-title { color: #065f46; }
      .eg-box-no .eg-box-title { color: #991b1b; }
      .eg-list { margin: 0; padding-left: 16px; font-size: 12px; line-height: 1.45; color: #334155; }
      .eg-checklist {
        background: #fffbeb; border: 1px solid #fde68a; border-radius: 12px; padding: 12px;
      }
      .eg-checklist-title { font-size: 12px; font-weight: 800; color: #92400e; margin-bottom: 8px; }
      .eg-check-item {
        display: flex; align-items: center; gap: 8px; font-size: 12px; color: #451a03;
        margin-bottom: 6px; cursor: pointer; user-select: none;
      }
      .eg-check-item:last-child { margin-bottom: 0; }
      .eg-check-item input { accent-color: #17634a; width: 15px; height: 15px; }
    </style>

    <button id="eco-guide-btn" class="eco-map-action primary" type="button">
      <i class="fa fa-book" aria-hidden="true"></i>
      <span>Правила сдачи</span>
    </button>

    <div id="eco-guide-modal" role="dialog" aria-modal="true" aria-labelledby="eg-title">
      <div class="eg-card">
        <div class="eg-header">
          <div>
            <h2 id="eg-title">Памятка по подготовке вторсырья</h2>
            <p>Сдайте правильно с первого раза — без отказа на пункте</p>
          </div>
          <button type="button" class="eg-close" id="eg-close-btn" aria-label="Закрыть"><span class="eco-cross" aria-hidden="true"></span></button>
        </div>

        <div class="eg-tabs" role="tablist">
          <button type="button" class="eg-tab active" data-tab="bat"><i class="fa fa-bolt"></i> Батарейки</button>
          <button type="button" class="eg-tab" data-tab="elec"><i class="fa fa-mobile"></i> Техника</button>
          <button type="button" class="eg-tab" data-tab="rec"><i class="fa fa-recycle"></i> Пластик и бумага</button>
          <button type="button" class="eg-tab" data-tab="swap"><i class="fa fa-shopping-bag"></i> Одежда и своп</button>
          <button type="button" class="eg-tab" data-tab="danger"><i class="fa fa-exclamation-triangle"></i> Опасное</button>
        </div>

        <div class="eg-body">
          <!-- Батарейки -->
          <div class="eg-panel active" id="eg-panel-bat">
            <div class="eg-banner">Одна пальчиковая батарейка загрязняет тяжёлыми металлами до <strong>20 м² почвы</strong> или <strong>400 литров воды</strong>.</div>
            <div class="eg-steps">
              <div class="eg-step"><div class="eg-num">1</div><div class="eg-step-text"><strong>Заклейте контакты скотчем</strong>Особое внимание — литиевым батарейкам-таблеткам и «Кронам»: при соприкосновении в боксе они могут нагреться и загореться.</div></div>
              <div class="eg-step"><div class="eg-num">2</div><div class="eg-step-text"><strong>Храните в сухой пластиковой ёмкости</strong>Держите дома в закрытой бутылке или контейнере подальше от батарей отопления и детей.</div></div>
            </div>
            <div class="eg-grid">
              <div class="eg-box-yes"><div class="eg-box-title">✔ Принимают в экобоксах</div><ul class="eg-list"><li>Пальчиковые (AA, AAA)</li><li>Таблетки, «Крона», мизинчиковые</li><li>Аккумуляторы от телефонов</li></ul></div>
              <div class="eg-box-no"><div class="eg-box-title">✖ Не бросать в обычный бокс</div><ul class="eg-list"><li>Автомобильные АКБ (нужен спецпункт)</li><li>Сильно вздутые или текущие элементы (упаковать в герметичный пакет)</li></ul></div>
            </div>
          </div>

          <!-- Техника -->
          <div class="eg-panel" id="eg-panel-elec">
            <div class="eg-banner">Старая электроника содержит золото, медь, литий и токсичный свинец — её перерабатывают на специализированных заводах.</div>
            <div class="eg-steps">
              <div class="eg-step"><div class="eg-num">1</div><div class="eg-step-text"><strong>Удалите личные данные</strong>Сделайте сброс смартфона или ноутбука до заводских настроек и отвяжите аккаунты (Apple ID / Google).</div></div>
              <div class="eg-step"><div class="eg-num">2</div><div class="eg-step-text"><strong>Достаньте SIM-карту и флешку</strong>Проверьте все слоты перед передачей устройства приёмщику или в бокс.</div></div>
              <div class="eg-step"><div class="eg-num">3</div><div class="eg-step-text"><strong>Не разбирайте корпус самостоятельно</strong>Плата и экран безопасны только в собранном виде.</div></div>
            </div>
          </div>

          <!-- Пластик и бумага -->
          <div class="eg-panel" id="eg-panel-rec">
            <div class="eg-banner">Главное правило переработки: вторсырьё должно быть <strong>чистым, сухим и компактным</strong>.</div>
            <div class="eg-steps">
              <div class="eg-step"><div class="eg-num">1</div><div class="eg-step-text"><strong>Сполосните и высушите</strong>Остатки еды и жира портят всю партию пластика или макулатуры при переработке.</div></div>
              <div class="eg-step"><div class="eg-num">2</div><div class="eg-step-text"><strong>Сожмите бутылки и коробки</strong>Смятая ПЭТ-бутылка занимает в 4 раза меньше места в контейнере.</div></div>
              <div class="eg-step"><div class="eg-num">3</div><div class="eg-step-text"><strong>Проверьте маркировку в треугольнике</strong>Ищите цифры <strong>1 (PET)</strong>, <strong>2 (HDPE)</strong>, <strong>4 (LDPE)</strong>, <strong>5 (PP)</strong>.</div></div>
            </div>
            <div class="eg-grid">
              <div class="eg-box-yes"><div class="eg-box-title">✔ Берут почти везде</div><ul class="eg-list"><li>Бутылки от воды и напитков (1 PET)</li><li>Флаконы от шампуней (2 HDPE)</li><li>Картон, офисная бумага, книги</li></ul></div>
              <div class="eg-box-no"><div class="eg-box-title">✖ Не принимают</div><ul class="eg-list"><li>Чеки (это термобумага с бисфенолом)</li><li>Грязные коробки от пиццы</li><li>Пластик с маркировкой 3 (PVC) и 7</li></ul></div>
            </div>
          </div>

          <!-- Одежда и своп -->
          <div class="eg-panel" id="eg-panel-swap">
            <div class="eg-banner">Вещи в хорошем состоянии передаются нуждающимся или на своп-маркеты, а изношенный текстиль идёт на обтирочную ветошь.</div>
            <div class="eg-steps">
              <div class="eg-step"><div class="eg-num">1</div><div class="eg-step-text"><strong>Постирайте и высушите вещи</strong>В контейнеры принимают только чистую сухую одежду без плесени и резких запахов.</div></div>
              <div class="eg-step"><div class="eg-num">2</div><div class="eg-step-text"><strong>Разделите на два пакета</strong>Отдельно — вещи для носки (целые молнии, без пятен), отдельно — ветошь на переработку.</div></div>
              <div class="eg-step"><div class="eg-num">3</div><div class="eg-step-text"><strong>Упакуйте в плотный пакет</strong>Завяжите пакет, чтобы вещи не испачкались при выгрузке из контейнера.</div></div>
            </div>
          </div>

          <!-- Опасное -->
          <div class="eg-panel" id="eg-panel-danger">
            <div class="eg-banner" style="background:#fef2f2;border-left-color:#ef4444;color:#7f1d1d;">Ртутные градусники и энергосберегающие лампы <strong>категорически запрещено</strong> выбрасывать в мусоропровод и обычные урны.</div>
            <div class="eg-steps">
              <div class="eg-step"><div class="eg-num">1</div><div class="eg-step-text"><strong>Используйте родной футляр или коробку</strong>Перевозите градусник и лампы в жёсткой упаковке, чтобы колба не разбилась по дороге.</div></div>
              <div class="eg-step"><div class="eg-num">2</div><div class="eg-step-text"><strong>Сдавайте только в спецпункты</strong>Ищите на карте точки с категорией «Учёт ресурсов и экомониторинг» или обращайтесь в ЕДДС Уфы.</div></div>
            </div>
          </div>

          <!-- Интерактивный чек-лист перед выходом -->
          <div class="eg-checklist">
            <div class="eg-checklist-title">Мини-чек-лист перед выходом из дома:</div>
            <label class="eg-check-item"><input type="checkbox"> Контакты у батареек заклеены, пакеты завязаны</label>
            <label class="eg-check-item"><input type="checkbox"> Вторсырьё чистое, сухое и сжато по объёму</label>
            <label class="eg-check-item"><input type="checkbox"> Проверил адрес и график работы точки на карте</label>
          </div>
        </div>
      </div>
    </div>

    <script>
      window.addEventListener("load", function() {
        const guideBtn = document.getElementById("eco-guide-btn");
        const guideModal = document.getElementById("eco-guide-modal");
        const closeBtn = document.getElementById("eg-close-btn");
        const tabs = document.querySelectorAll(".eg-tab");
        const panels = document.querySelectorAll(".eg-panel");
        guideBtn.addEventListener("click", () => { guideModal.style.display = "flex"; });
        closeBtn.addEventListener("click", () => { guideModal.style.display = "none"; });
        guideModal.addEventListener("click", (e) => {
          if (e.target === guideModal) guideModal.style.display = "none";
        });
        document.addEventListener("keydown", (e) => {
          if (e.key === "Escape" && guideModal.style.display === "flex") {
            guideModal.style.display = "none";
          }
        });

        tabs.forEach(tab => {
          tab.addEventListener("click", () => {
            tabs.forEach(t => t.classList.remove("active"));
            panels.forEach(p => p.classList.remove("active"));
            tab.classList.add("active");
            tab.scrollIntoView({block:"nearest", inline:"nearest"});
            const target = document.getElementById("eg-panel-" + tab.dataset.tab);
            if (target) target.classList.add("active");
          });
        });
      });
    </script>
    """
    city_map.get_root().html.add_child(folium.Element(eco_guide_html))

    inject_games(city_map)
    inject_eco_planner(city_map, data)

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
