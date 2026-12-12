"""EcoPlanner: каталог материалов, корзина, подбор точек и история сдачи.

Модуль не запускает сервер и не использует БД. Он добавляет интерфейс в Folium-карту,
а корзину и историю хранит в localStorage браузера.
"""

import json
from pathlib import Path

import folium

ROOT = Path(__file__).resolve().parent
PLANNER_DATA_FILE = ROOT / "data" / "materials.json"


def load_planner_data():
    if not PLANNER_DATA_FILE.exists():
        raise FileNotFoundError(f"Не найден файл каталога EcoPlanner: {PLANNER_DATA_FILE}")

    data = json.loads(PLANNER_DATA_FILE.read_text(encoding="utf-8-sig"))
    if not isinstance(data.get("materials"), list):
        raise ValueError("В materials.json должен быть список materials")
    if not isinstance(data.get("point_acceptance"), dict):
        raise ValueError("В materials.json должен быть объект point_acceptance")

    material_ids = {item.get("id") for item in data["materials"]}
    for point_id, accepted in data["point_acceptance"].items():
        unknown = set(accepted) - material_ids
        if unknown:
            raise ValueError(f"Неизвестные материалы у точки {point_id}: {', '.join(sorted(unknown))}")

    return data


def safe_json_for_script(value):
    """Сериализует данные для script-блока, не позволяя закрыть его через </script>."""
    return (
        json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        .replace("</", "<\\/")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def inject_eco_planner(city_map, map_data):
    planner_data = load_planner_data()
    accepted_points = planner_data["point_acceptance"]
    excluded_ids = set(planner_data.get("not_routable_point_ids", []))

    points = []
    for point in map_data.get("points", []):
        point_id = point.get("id")
        accepted_materials = accepted_points.get(point_id, [])
        if not accepted_materials or point_id in excluded_ids or point.get("needs_confirmation"):
            continue
        points.append({
            "id": point_id,
            "name": point.get("name", "Пункт приёма"),
            "address": point.get("address", ""),
            "lat": point.get("lat"),
            "lon": point.get("lon"),
            "checked_at": point.get("checked_at", ""),
            "note": point.get("note", ""),
            "materials": accepted_materials,
        })

    materials_json = safe_json_for_script(planner_data["materials"])
    points_json = safe_json_for_script(points)
    map_var = city_map.get_name()

    html = HTML_TEMPLATE.replace("__MAP_VAR__", map_var)
    html = html.replace("__MATERIALS_JSON__", materials_json)
    html = html.replace("__POINTS_JSON__", points_json)
    city_map.get_root().html.add_child(folium.Element(html))


HTML_TEMPLATE = r'''
<style>
  #eco-planner-open {
    position:fixed; right:12px; top:64px; z-index:1002;
    min-height:44px; padding:0 15px; border:1px solid #145b41; border-radius:11px;
    background:#17634a; color:#fff; font:700 13px/1.2 "Segoe UI",sans-serif;
    box-shadow:0 3px 11px #163d2830; cursor:pointer;
    display:flex; align-items:center; gap:8px;
  }
  #eco-planner-open:hover { background:#124c39; }
  #eco-planner-open:focus-visible { outline:3px solid #42916f; outline-offset:2px; }
  #eco-planner-overlay {
    display:none; position:fixed; inset:0; z-index:4200; padding:16px;
    background:rgba(10,25,18,.62); backdrop-filter:blur(4px);
    align-items:center; justify-content:center; box-sizing:border-box;
    font-family:"Segoe UI",Arial,sans-serif; color:#20352b;
  }
  #eco-planner-overlay.visible { display:flex; }
  .ep-window {
    width:min(920px,100%); max-height:min(92dvh,900px); display:flex; flex-direction:column;
    background:#f7faf7; border:1px solid #cbd9cf; border-radius:20px; overflow:hidden;
    box-shadow:0 24px 70px #06190f55;
  }
  .ep-header {
    display:flex; align-items:flex-start; justify-content:space-between; gap:14px;
    padding:19px 22px; color:white;
    background:linear-gradient(125deg,#14532d 0%,#17634a 62%,#10a36a 100%);
  }
  .ep-kicker { font-size:10px; text-transform:uppercase; letter-spacing:1.3px; opacity:.82; font-weight:800; }
  .ep-header h2 { font-size:22px; line-height:1.15; margin:4px 0 4px; font-weight:800; }
  .ep-header p { margin:0; max-width:620px; font-size:12px; line-height:1.45; opacity:.92; }
  #ep-close {
    flex:0 0 34px; width:34px; height:34px; border:0; border-radius:50%;
    display:grid; place-items:center; padding:0;
    color:white; background:#ffffff26; cursor:pointer;
  }
  .ep-tabs {
    display:flex; flex:0 0 auto; gap:6px; padding:6px 12px 0; background:#fff;
    border-bottom:1px solid #e0e9e2; overflow-x:auto; scrollbar-width:thin;
  }
  .ep-tab {
    flex:0 0 auto; min-height:44px; border:0; border-bottom:3px solid transparent; padding:8px 11px;
    background:transparent; color:#64756b; font:700 13px "Segoe UI",sans-serif; cursor:pointer; white-space:nowrap;
  }
  .ep-tab:focus-visible { outline:2px solid #17634a; outline-offset:-3px; }
  .ep-tab.active { color:#17634a; border-bottom-color:#17634a; }
  .ep-tab-count { display:inline-flex; min-width:19px; height:19px; margin-left:5px; padding:0 5px;
    align-items:center; justify-content:center; border-radius:20px; background:#e9f2eb; color:#17634a; font-size:10px; }
  .ep-body { padding:17px 19px 20px; overflow:auto; flex:1 1 auto; min-height:0; }
  .ep-panel { display:none; }
  .ep-panel.active { display:block; }
  .ep-search-wrap { display:flex; align-items:center; gap:9px; background:#fff; border:1px solid #cedbd1; border-radius:11px; padding:0 12px; }
  .ep-search-wrap:focus-within { border-color:#23835a; box-shadow:0 0 0 3px #17634a17; }
  #ep-search { width:100%; min-width:0; height:46px; border:0; outline:0; background:transparent; color:#20352b; font:14px "Segoe UI",sans-serif; }
  .ep-help { color:#738178; font-size:11px; margin:8px 2px 13px; }
  .ep-group-title { margin:17px 0 8px; color:#708078; font-size:10px; text-transform:uppercase; letter-spacing:1px; font-weight:800; }
  .ep-materials { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:9px; }
  .ep-material {
    display:flex; align-items:center; gap:10px; min-width:0; padding:11px 12px;
    border:1px solid #dce6de; border-radius:12px; background:#fff;
  }
  .ep-material-icon { flex:0 0 38px; width:38px; height:38px; display:flex; align-items:center; justify-content:center;
    border-radius:11px; background:#edf6ef; font-size:20px; }
  .ep-material-info { flex:1; min-width:0; }
  .ep-material-info strong { display:block; font-size:13px; line-height:1.25; }
  .ep-material-info small { display:block; color:#7a877f; margin-top:3px; font-size:10px; }
  .ep-add {
    flex:0 0 auto; border:1px solid #c7dacd; border-radius:8px; background:#f4faf5;
    color:#17634a; padding:7px 9px; font:700 11px "Segoe UI",sans-serif; cursor:pointer;
  }
  .ep-add.in-cart { background:#17634a; border-color:#17634a; color:#fff; }
  .ep-empty { padding:28px 14px; text-align:center; color:#738178; background:#fff; border:1px dashed #cbd9cf; border-radius:13px; font-size:13px; }
  .ep-cart-row { display:flex; align-items:center; gap:10px; padding:12px; margin-bottom:8px; background:white; border:1px solid #dce6de; border-radius:12px; }
  .ep-cart-main { flex:1; min-width:0; }
  .ep-cart-main strong { display:block; font-size:13px; }
  .ep-cart-main small { color:#7a877f; font-size:10px; }
  .ep-quantity { width:76px; height:34px; box-sizing:border-box; border:1px solid #d2ded5; border-radius:8px; padding:4px 6px; color:#20352b; }
  .ep-remove { border:0; background:transparent; color:#a54b43; padding:7px; cursor:pointer; font-size:16px; }
  .ep-done-tag { font-size:10px; font-weight:800; color:#16704a; background:#e7f5eb; padding:5px 8px; border-radius:20px; }
  .ep-route-options { display:flex; gap:7px; flex-wrap:wrap; margin:14px 0 12px; }
  .ep-mode { border:1px solid #cbd9cf; background:#fff; color:#315241; border-radius:10px; padding:9px 13px; font:700 12px "Segoe UI",sans-serif; cursor:pointer; }
  .ep-mode.active { background:#17634a; color:white; border-color:#17634a; }
  .ep-route-actions { display:flex; flex-wrap:wrap; gap:8px; }
  #ep-reset-route:hover { background:#edf5ef; border-color:#17634a; }
  .ep-primary {
    border:0; border-radius:10px; padding:12px 16px; background:#17634a; color:#fff;
    font:800 13px "Segoe UI",sans-serif; cursor:pointer; box-shadow:0 3px 9px #17634a20;
  }
  .ep-primary:hover { background:#124c39; }
  .ep-primary:disabled { opacity:.55; cursor:wait; }
  .ep-secondary { border:1px solid #cbd9cf; border-radius:10px; padding:10px 13px; background:#fff; color:#315241; font:700 12px "Segoe UI",sans-serif; cursor:pointer; }
  .ep-notice { margin:12px 0; padding:11px 13px; border-radius:10px; background:#edf5ef; color:#315241; font-size:12px; line-height:1.45; }
  .ep-notice.warn { background:#fff6e8; color:#845a20; }
  .ep-notice.error { background:#fff0ee; color:#93463e; }
  .ep-route-summary { margin:14px 0 10px; padding:13px; border-radius:12px; background:#e9f4ec; border:1px solid #cfe2d3; }
  .ep-route-summary strong { display:block; font-size:15px; color:#145c42; }
  .ep-route-summary span { display:block; margin-top:4px; color:#52675a; font-size:11px; }
  .ep-stop { margin-top:9px; padding:13px; background:#fff; border:1px solid #dce6de; border-radius:12px; display:grid; grid-template-columns:30px minmax(0,1fr) auto; gap:10px; align-items:start; }
  .ep-stop-number { width:28px; height:28px; border-radius:50%; display:flex; align-items:center; justify-content:center; background:#17634a; color:#fff; font-size:12px; font-weight:800; }
  .ep-stop-info strong { display:block; font-size:13px; }
  .ep-stop-info small { display:block; margin-top:3px; color:#78857d; font-size:10px; line-height:1.35; }
  .ep-stop-materials { display:flex; flex-wrap:wrap; gap:4px; margin-top:7px; }
  .ep-stop-materials span { font-size:10px; padding:3px 7px; border-radius:20px; background:#edf5ef; color:#315b43; }
  .ep-mark-done { border:1px solid #b9d1c0; color:#17634a; background:#f3faf5; border-radius:8px; padding:8px 9px; font:700 10px "Segoe UI",sans-serif; cursor:pointer; white-space:nowrap; }
  .ep-mark-done:disabled { background:#e7f5eb; color:#17634a; cursor:default; }
  .ep-history-stats { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; margin-bottom:13px; }
  .ep-stat { border-radius:11px; padding:12px; background:#fff; border:1px solid #dce6de; }
  .ep-stat strong { display:block; font-size:21px; color:#17634a; }
  .ep-stat small { display:block; color:#78857d; font-size:10px; margin-top:3px; }
  .ep-achievements { display:flex; flex-wrap:wrap; gap:6px; margin:10px 0 14px; }
  .ep-achievement { border:1px solid #cce0d1; color:#17634a; background:#eff8f1; padding:6px 9px; border-radius:30px; font-size:10px; font-weight:700; }
  .ep-history-item { padding:12px; border:1px solid #dce6de; border-radius:11px; background:#fff; margin-top:8px; }
  .ep-history-item strong { font-size:12px; }
  .ep-history-item p { margin:5px 0 0; color:#69776e; font-size:11px; line-height:1.4; }
  #ep-start-pick-banner {
    display:none; position:fixed; left:50%; top:66px; transform:translateX(-50%); z-index:4500;
    max-width:calc(100vw - 24px); padding:10px 14px; border-radius:12px; background:#173d2d; color:#fff;
    font:700 12px "Segoe UI",sans-serif; box-shadow:0 4px 14px #0003;
  }
  #ep-start-pick-banner.visible { display:flex; align-items:center; gap:10px; }
  #ep-start-pick-cancel { border:0; border-radius:7px; padding:5px 8px; background:#ffffff22; color:white; cursor:pointer; }
  @media(max-width:640px) {
    #eco-planner-overlay { padding:7px; }
    .ep-window { max-height:calc(100dvh - 14px); border-radius:15px; }
    .ep-header { padding:15px; }
    .ep-header h2 { font-size:19px; }
    .ep-body { padding:13px; }
    .ep-route-actions button { width:100%; min-height:44px; justify-content:center; }
    .ep-materials { grid-template-columns:1fr; }
    .ep-material { padding:9px; }
    .ep-stop { grid-template-columns:28px minmax(0,1fr); }
    .ep-mark-done { grid-column:2; justify-self:start; }
    .ep-history-stats { grid-template-columns:repeat(3,minmax(0,1fr)); }
    .ep-stat { padding:9px; }
    .ep-stat strong { font-size:17px; }
    .ep-stat small { font-size:9px; }
  }
  @media (max-width:520px) {
    #eco-planner-open {
      top:62px; right:8px; width:44px; height:44px; box-sizing:border-box;
      padding:0; justify-content:center;
    }
    #eco-planner-open .ep-open-label { display:none; }
  }
</style>

<button id="eco-planner-open" type="button" aria-label="EcoPlanner">
  <i class="fa fa-recycle" aria-hidden="true"></i>
  <span class="ep-open-label">EcoPlanner</span>
</button>
<div id="ep-start-pick-banner" role="status">
  Нажмите на карту, чтобы указать начало маршрута.
  <button id="ep-start-pick-cancel" type="button">Отмена</button>
</div>

<section id="eco-planner-overlay" aria-hidden="true">
  <div class="ep-window" role="dialog" aria-modal="true" aria-labelledby="ep-title">
    <header class="ep-header">
      <div>
        <div class="ep-kicker">EcoMap · smart planning</div>
        <h2 id="ep-title">EcoPlanner</h2>
        <p>Подберите материалы, соберите корзину и получите маршрут по пунктам, которые принимают выбранные фракции.</p>
      </div>
      <button id="ep-close" type="button" aria-label="Закрыть"><span class="eco-cross" aria-hidden="true"></span></button>
    </header>
    <nav class="ep-tabs" aria-label="Разделы EcoPlanner">
      <button class="ep-tab active" aria-current="true" data-tab="catalog" type="button">Каталог</button>
      <button class="ep-tab" data-tab="cart" type="button">Корзина <span id="ep-cart-count" class="ep-tab-count">0</span></button>
      <button class="ep-tab" data-tab="history" type="button">История сдачи</button>
    </nav>
    <main class="ep-body">
      <section id="ep-panel-catalog" class="ep-panel active">
        <div class="ep-search-wrap"><span aria-hidden="true">⌕</span><input id="ep-search" type="search" autocomplete="off" placeholder="Например: старая зарядка, макулатура, крышечки…" aria-label="Поиск материала"></div>
        <p class="ep-help">Поиск работает по названиям и синонимам прямо в браузере. Введённый запрос никуда не отправляется.</p>
        <div id="ep-catalog-content"></div>
      </section>
      <section id="ep-panel-cart" class="ep-panel">
        <div id="ep-cart-content"></div>
        <div class="ep-route-options" role="group" aria-label="Способ передвижения">
          <button class="ep-mode active" type="button" data-mode="pedestrian">🚶 Пешком</button>
          <button class="ep-mode" type="button" data-mode="auto">🚗 На автомобиле</button>
        </div>
        <div class="ep-notice">EcoPlanner подберёт комбинацию пунктов и порядок посещения. Для этого потребуется разрешить геолокацию или указать начало маршрута на карте.</div>
        <div class="ep-route-actions">
          <button id="ep-build-route" class="ep-primary" type="button">Построить экономичный маршрут</button>
          <button id="ep-select-start-map" class="ep-secondary" type="button" hidden>Указать начало на карте</button>
          <button id="ep-reset-route" class="ep-secondary" type="button" hidden>Сбросить маршрут</button>
        </div>
        <div id="ep-route-message" aria-live="polite"></div>
        <div id="ep-route-results"></div>
      </section>
      <section id="ep-panel-history" class="ep-panel">
        <div id="ep-history-content"></div>
      </section>
    </main>
  </div>
</section>

<script>
window.addEventListener("load", function () {
  const map = __MAP_VAR__;
  const MATERIALS = __MATERIALS_JSON__;
  let ROUTE_POINTS = __POINTS_JSON__;
  const materialById = Object.fromEntries(MATERIALS.map(item => [item.id, item]));
  const MATERIALS_BY_ID = materialById;
  const routePointsById = new Map(ROUTE_POINTS.map(point => [point.id, point]));
  window.addEventListener("ecomap:discovery-points", event => {
    const discovered = Array.isArray(event.detail?.points) ? event.detail.points : [];
    for (const point of discovered) {
      const accepted = Array.isArray(point.acceptedMaterials)
        ? point.acceptedMaterials.filter(id => Boolean(MATERIALS_BY_ID[id])) : [];
      if (!accepted.length || !point.id) continue;
      routePointsById.set(point.id, {
        id: point.id,
        name: point.name || "Пункт приёма",
        address: point.address || "Адрес не указан",
        lat: Number(point.lat),
        lon: Number(point.lon),
        checked_at: "",
        note: point.note || "Источник OpenStreetMap; условия приёма не проверены EcoMap.",
        materials: accepted,
        isExternal: true
      });
    }
    ROUTE_POINTS = Array.from(routePointsById.values());
  });
  const CART_KEY = "ecomap.ecoplanner.cart.v1";
  const HISTORY_KEY = "ecomap.ecoplanner.history.v1";
  const ROUTING_BASE = "https://routing.openstreetmap.de";
  const MAX_ROUTE_STOPS = 6;
  const routeLayer = L.layerGroup().addTo(map);
  const overlay = document.getElementById("eco-planner-overlay");
  const catalogContent = document.getElementById("ep-catalog-content");
  const cartContent = document.getElementById("ep-cart-content");
  const historyContent = document.getElementById("ep-history-content");
  const searchInput = document.getElementById("ep-search");
  const routeMessage = document.getElementById("ep-route-message");
  const routeResults = document.getElementById("ep-route-results");
  const cartCount = document.getElementById("ep-cart-count");
  const startPickBanner = document.getElementById("ep-start-pick-banner");
  let cart = readStorage(CART_KEY, []);
  let history = readStorage(HISTORY_KEY, []);
  let travelMode = "pedestrian";
  let currentRouteStops = [];
  let currentRouteSummary = {totalKm: NaN, totalMinutes: NaN, optimizationNote: ""};
  let activeRequest = 0;
  const buildButton = document.getElementById("ep-build-route");
  const resetButton = document.getElementById("ep-reset-route");
  const pickButton = document.getElementById("ep-select-start-map");
  const buildLabel = buildButton.textContent;

  function readStorage(key, fallback) {
    try {
      const value = JSON.parse(localStorage.getItem(key) || "null");
      return Array.isArray(value) ? value : fallback;
    } catch (error) {
      return fallback;
    }
  }

  function saveCart() {
    try {
      localStorage.setItem(CART_KEY, JSON.stringify(cart));
    } catch (error) {
      setNotice("Браузер не разрешил сохранить корзину локально. Проверьте настройки хранения данных сайта.", "warn");
    }
    updateCartCount();
  }

  function saveHistory() {
    try {
      localStorage.setItem(HISTORY_KEY, JSON.stringify(history));
    } catch (error) {
      setNotice("Не удалось сохранить историю сдачи в этом браузере.", "warn");
    }
  }

  function escapeHtml(value) {
    return String(value ?? "").replace(/[&<>"']/g, character => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    }[character]));
  }

  function normalizeText(value) {
    return String(value || "").toLowerCase().replace(/ё/g, "е").replace(/[^a-zа-я0-9]+/gi, " ").trim();
  }

  function editDistance(a, b) {
    if (a.length > 32 || b.length > 32) return 99;
    const row = Array.from({length: b.length + 1}, (_, index) => index);
    for (let i = 1; i <= a.length; i++) {
      let previous = row[0];
      row[0] = i;
      for (let j = 1; j <= b.length; j++) {
        const old = row[j];
        row[j] = Math.min(row[j] + 1, row[j - 1] + 1, previous + (a[i - 1] === b[j - 1] ? 0 : 1));
        previous = old;
      }
    }
    return row[b.length];
  }

  function searchScore(material, query) {
    const q = normalizeText(query);
    if (!q) return 1;
    const phrases = [material.name, ...(material.aliases || [])].map(normalizeText);
    if (phrases.includes(q)) return 100;
    if (phrases.some(phrase => phrase.startsWith(q))) return 90;
    if (phrases.some(phrase => phrase.includes(q) || q.includes(phrase))) return 80;

    const queryWords = q.split(" ").filter(word => word.length > 1);
    let best = 0;
    for (const phrase of phrases) {
      const words = phrase.split(" ");
      const matched = queryWords.filter(queryWord => words.some(word =>
        word.includes(queryWord) || queryWord.includes(word) ||
        (Math.min(queryWord.length, word.length) >= 5 && editDistance(queryWord, word) <= 2)
      )).length;
      if (queryWords.length && matched) best = Math.max(best, 50 * matched / queryWords.length);
      if (queryWords.length === 1 && words.some(word => Math.min(word.length, q.length) >= 5 && editDistance(word, q) <= 2)) {
        best = Math.max(best, 65);
      }
    }
    return best;
  }

  function cartEntry(materialId) {
    return cart.find(item => item.id === materialId);
  }

  function updateCartCount() {
    cartCount.textContent = String(cart.length);
  }

  function openPlanner(tabName = "catalog") {
    overlay.classList.add("visible");
    overlay.setAttribute("aria-hidden", "false");
    showTab(tabName);
    if (tabName === "catalog") searchInput.focus();
  }

  function closePlanner() {
    overlay.classList.remove("visible");
    overlay.setAttribute("aria-hidden", "true");
  }

  function showTab(tabName) {
    const body = overlay.querySelector(".ep-body");
    const previous = body.querySelector(".ep-panel.active");
    overlay.querySelectorAll(".ep-tab").forEach(button => {
      const active = button.dataset.tab === tabName;
      button.classList.toggle("active", active);
      if (active) button.setAttribute("aria-current", "true");
      else button.removeAttribute("aria-current");
    });
    body.querySelectorAll(".ep-panel").forEach(panel => panel.classList.toggle("active", panel.id === "ep-panel-" + tabName));
    if (tabName === "catalog") renderCatalog(searchInput.value);
    if (tabName === "cart") renderCart();
    if (tabName === "history") renderHistory();
    if (previous?.id !== "ep-panel-" + tabName) body.scrollTop = 0;
  }

  function addMaterial(materialId) {
    if (cartEntry(materialId)) {
      cart = cart.filter(item => item.id !== materialId);
    } else {
      const material = MATERIALS_BY_ID[materialId];
      if (!material) return;
      cart.push({id: materialId, quantity: 1, unit: material.unit, completed: false});
    }
    saveCart();
    renderCatalog(searchInput.value);
    renderCart();
  }

  function renderCatalog(query = "") {
    const results = MATERIALS.map(material => ({material, score: searchScore(material, query)}))
      .filter(item => item.score > 0)
      .sort((a, b) => b.score - a.score || a.material.name.localeCompare(b.material.name, "ru"));

    if (!results.length) {
      catalogContent.innerHTML = '<div class="ep-empty">Не нашли такой материал. Попробуйте другое название или более короткий запрос.</div>';
      return;
    }

    const groups = new Map();
    for (const result of results) {
      const group = result.material.group || "Материалы";
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(result.material);
    }

    catalogContent.innerHTML = Array.from(groups.entries()).map(([group, items]) => `
      <div class="ep-group-title">${escapeHtml(group)}</div>
      <div class="ep-materials">${items.map(material => {
        const inCart = Boolean(cartEntry(material.id));
        return `<article class="ep-material">
          <div class="ep-material-icon" aria-hidden="true">${escapeHtml(material.icon || "♻")}</div>
          <div class="ep-material-info"><strong>${escapeHtml(material.name)}</strong><small>${escapeHtml(material.unit)} · ${escapeHtml(material.guide)}</small></div>
          <button type="button" class="ep-add ${inCart ? "in-cart" : ""}" data-add-material="${escapeHtml(material.id)}">${inCart ? "В корзине ✓" : "+ Добавить"}</button>
        </article>`;
      }).join("")}</div>`).join("");
  }

  function renderCart() {
    updateCartCount();
    if (!cart.length) {
      cartContent.innerHTML = '<div class="ep-empty">Корзина пока пустая. Откройте каталог и добавьте материалы, которые хотите сдать.</div>';
      return;
    }
    cartContent.innerHTML = cart.map(item => {
      const material = MATERIALS_BY_ID[item.id];
      if (!material) return "";
      return `<article class="ep-cart-row">
        <div class="ep-material-icon" aria-hidden="true">${escapeHtml(material.icon || "♻")}</div>
        <div class="ep-cart-main"><strong>${escapeHtml(material.name)}</strong><small>${escapeHtml(material.unit)} · ${escapeHtml(item.completed ? "Отмечено как сданное" : "В плане сдачи")}</small></div>
        ${item.completed ? '<span class="ep-done-tag">Сдано ✓</span>' : `<input class="ep-quantity" type="number" min="0.1" max="99999" step="0.1" value="${Number(item.quantity) || 1}" data-quantity="${escapeHtml(item.id)}" aria-label="Количество ${escapeHtml(material.name)}">`}
        <button type="button" class="ep-remove" data-remove-material="${escapeHtml(item.id)}" aria-label="Убрать ${escapeHtml(material.name)}">×</button>
      </article>`;
    }).join("");
  }

  function renderHistory() {
    const visits = history.length;
    const uniqueMaterials = new Set(history.flatMap(record => (record.items || []).map(item => item.id))).size;
    const totalKg = history.flatMap(record => record.items || [])
      .filter(item => item.unit === "кг" && Number.isFinite(Number(item.quantity)))
      .reduce((sum, item) => sum + Number(item.quantity), 0);
    const achievements = [];
    if (visits >= 1) achievements.push("Первый вклад");
    if (visits >= 5) achievements.push("5 отмеченных сдач");
    if (uniqueMaterials >= 5) achievements.push("5 видов материалов");

    const statsHtml = `<div class="ep-history-stats">
      <div class="ep-stat"><strong>${visits}</strong><small>отмеченных сдач</small></div>
      <div class="ep-stat"><strong>${uniqueMaterials}</strong><small>видов материалов</small></div>
      <div class="ep-stat"><strong>${totalKg.toLocaleString("ru-RU", {maximumFractionDigits: 1})}</strong><small>кг по вашим записям</small></div>
    </div>`;
    const achievementsHtml = achievements.length ? `<div class="ep-achievements">${achievements.map(item => `<span class="ep-achievement">${escapeHtml(item)}</span>`).join("")}</div>` : "";
    const recordsHtml = history.slice().reverse().map(record => {
      const date = new Date(record.date);
      const dateText = Number.isNaN(date.getTime()) ? "Дата не указана" : date.toLocaleString("ru-RU", {dateStyle: "medium", timeStyle: "short"});
      const itemText = (record.items || []).map(item => `${item.name}: ${item.quantity} ${item.unit}`).join(" · ");
      return `<article class="ep-history-item"><strong>${escapeHtml(record.pointName)} · ${escapeHtml(dateText)}</strong><p>${escapeHtml(itemText)}</p></article>`;
    }).join("");

    historyContent.innerHTML = `${statsHtml}${achievementsHtml}${recordsHtml || '<div class="ep-empty">Пока нет отмеченных сдач. Когда вы посетите пункт, нажмите «Отметить сдачу» в маршруте — запись сохранится в этом браузере.</div>'}
      <p class="ep-help">История хранится только в этом браузере и не отправляется на сервер. Удаление данных сайта или смена устройства может удалить эти записи.</p>`;
  }

  function setNotice(message, type = "info") {
    routeMessage.innerHTML = `<div class="ep-notice ${type === "info" ? "" : type}">${escapeHtml(message)}</div>`;
  }

  function haversineKm(a, b) {
    const rad = value => value * Math.PI / 180;
    const dLat = rad(b.lat - a.lat);
    const dLon = rad(b.lon - a.lon);
    const lat1 = rad(a.lat);
    const lat2 = rad(b.lat);
    const h = Math.sin(dLat / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin(dLon / 2) ** 2;
    return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(1 - h));
  }

  function chooseStops(start) {
    const remaining = new Set(cart.filter(item => !item.completed).map(item => item.id));
    const neededIds = Array.from(remaining);
    if (!neededIds.length) return {error: "В корзине нет материалов, которые ещё нужно сдать."};

    const unavailable = neededIds.filter(id => !ROUTE_POINTS.some(point => point.materials.includes(id)));
    const routableIds = neededIds.filter(id => !unavailable.includes(id));
    if (!routableIds.length) {
      const names = unavailable.map(id => MATERIALS_BY_ID[id]?.name || id).join(", ");
      return {error: `Пока нет точек с подтверждённым приёмом для: ${names}. Эти материалы останутся в корзине, пока данные о пунктах не будут уточнены.`};
    }

    const uncovered = new Set(routableIds);
    const availablePoints = ROUTE_POINTS.filter(point => point.materials.some(id => uncovered.has(id)));
    const selected = [];
    let current = start;

    while (uncovered.size && selected.length < MAX_ROUTE_STOPS) {
      let bestPoint = null;
      let bestScore = -1;
      let bestCovered = [];

      for (const point of availablePoints) {
        if (selected.some(item => item.point.id === point.id)) continue;
        const newlyCovered = point.materials.filter(id => uncovered.has(id));
        if (!newlyCovered.length) continue;
        const distance = haversineKm(current, point);
        // Эвристика: предпочитаем близкие пункты, которые закрывают больше позиций корзины.
        const score = (newlyCovered.length * 1000) / (distance + 0.65);
        if (score > bestScore) {
          bestScore = score;
          bestPoint = point;
          bestCovered = newlyCovered;
        }
      }

      if (!bestPoint) break;
      selected.push({point: bestPoint, materialIds: bestCovered, completed: false});
      bestCovered.forEach(id => uncovered.delete(id));
      current = bestPoint;
    }

    if (uncovered.size) {
      const names = Array.from(uncovered).map(id => MATERIALS_BY_ID[id]?.name || id).join(", ");
      return {error: `Не удалось подобрать точки для всех материалов: ${names}. Попробуйте убрать часть материалов или уточнить данные о пунктах.`};
    }
    return {stops: selected, unavailable};
  }

  function routingProfile() {
    return travelMode === "auto" ? "routed-car" : "routed-foot";
  }

  async function requestOsrm(action, locations) {
    const coordinates = locations.map(point => `${point.lon},${point.lat}`).join(";");
    const profile = routingProfile();
    let url = `${ROUTING_BASE}/${profile}/${action}/v1/driving/${coordinates}`;
    if (action === "trip") {
      url += "?roundtrip=false&source=first&destination=any&steps=false&geometries=geojson&overview=full";
    } else {
      url += "?steps=false&geometries=geojson&overview=full";
    }

    const response = await fetch(url, {headers: {"Accept": "application/json"}});
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) {
      throw new Error(result?.message || `Сервис маршрутизации ответил с ошибкой (${response.status}).`);
    }
    if (result.code !== "Ok") {
      throw new Error(result.message || "Сервис не смог соединить все выбранные точки.");
    }
    return result;
  }

  function getOptimizedStopOrder(result, selected) {
    // OSRM возвращает waypoints в исходном порядке, а waypoint_index показывает
    // фактическую последовательность остановок в оптимизированном маршруте.
    if (!Array.isArray(result.waypoints) || result.waypoints.length !== selected.length + 1) return selected;
    return selected.map((stop, index) => ({
      stop,
      order: result.waypoints[index + 1]?.waypoint_index
    })).sort((a, b) => {
      const aOrder = Number.isFinite(a.order) ? a.order : Number.MAX_SAFE_INTEGER;
      const bOrder = Number.isFinite(b.order) ? b.order : Number.MAX_SAFE_INTEGER;
      return aOrder - bOrder;
    }).map(item => item.stop);
  }

  async function calculateRoute(start, selected, requestId, unavailableIds = []) {
    setNotice("Подбираем точки и рассчитываем путь по дорожной сети OpenStreetMap…");

    const orderedLocations = [{lat: start.lat, lon: start.lon}, ...selected.map(item => ({
      lat: item.point.lat,
      lon: item.point.lon
    }))];
    let routeResult;
    let orderedStops = selected;

    if (selected.length >= 2) {
      // Trip Service оптимизирует порядок остановок, фиксируя начало у пользователя.
      // Конечная остановка выбирается самим сервисом.
      routeResult = await requestOsrm("trip", orderedLocations);
      if (requestId !== activeRequest) return;
      orderedStops = getOptimizedStopOrder(routeResult, selected);
    } else {
      routeResult = await requestOsrm("route", orderedLocations);
      if (requestId !== activeRequest) return;
    }

    const route = selected.length >= 2 ? routeResult.trips?.[0] : routeResult.routes?.[0];
    if (!route || !route.geometry || !Array.isArray(route.geometry.coordinates)) {
      throw new Error("Сервис не вернул геометрию маршрута. Попробуйте ещё раз.");
    }
    const coordinates = route.geometry.coordinates.map(pair => [pair[1], pair[0]]);
    if (coordinates.length < 2) throw new Error("Не удалось прочитать геометрию маршрута.");

    routeLayer.clearLayers();
    const line = L.polyline(coordinates, {color: "#17634a", weight: 6, opacity: .9, lineCap: "round", lineJoin: "round"}).addTo(routeLayer);
    L.circleMarker([start.lat, start.lon], {radius: 8, color: "#fff", weight: 2, fillColor: "#0ea5a4", fillOpacity: 1}).addTo(routeLayer).bindTooltip("Начало маршрута");
    orderedStops.forEach((stop, index) => {
      L.circleMarker([stop.point.lat, stop.point.lon], {radius: 8, color: "#fff", weight: 2, fillColor: "#17634a", fillOpacity: 1})
        .addTo(routeLayer).bindTooltip(`${index + 1}. ${stop.point.name}`);
    });
    const bounds = line.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, {padding: [55, 55], maxZoom: 15});

    const totalKm = Number(route.distance) / 1000;
    const totalMinutes = Math.max(1, Math.round(Number(route.duration || 0) / 60));
    currentRouteStops = orderedStops;
    currentRouteSummary = {totalKm, totalMinutes, optimizationNote: "", unavailableIds};
    renderRouteResults(orderedStops, totalKm, totalMinutes, "", unavailableIds);
    const modeText = travelMode === "auto" ? "на автомобиле" : "пешком";
    const partialText = unavailableIds.length
      ? ` Для ${unavailableIds.map(id => MATERIALS_BY_ID[id]?.name || id).join(", ")} пока нет подтверждённых точек — они останутся в корзине.`
      : " Все материалы из активной корзины распределены по остановкам.";
    setNotice(`Маршрут построен ${modeText}. Порядок остановок рассчитан по дорожной сети.${partialText} Комбинация пунктов подбирается эвристически, поэтому это не гарантия математически глобального минимума.`);
  }

  function renderRouteResults(stops, totalKm, totalMinutes, optimizationNote, unavailableIds = []) {
    const kmText = Number.isFinite(totalKm) ? `${totalKm.toLocaleString("ru-RU", {maximumFractionDigits: 1})} км` : "расстояние не указано";
    const minText = Number.isFinite(totalMinutes) ? `около ${totalMinutes} мин` : "время не указано";
    const summary = `<div class="ep-route-summary"><strong>${kmText} · ${minText}</strong><span>${stops.length} ${stops.length === 1 ? "остановка" : stops.length < 5 ? "остановки" : "остановок"} · ${travelMode === "auto" ? "автомобильный маршрут" : "пешеходный маршрут"}</span></div>`;
    const noteParts = [];
    if (optimizationNote) noteParts.push(optimizationNote);
    if (stops.some(stop => stop.point.isExternal)) {
      noteParts.push("В маршруте есть внешние пункты OpenStreetMap. EcoMap не проверял их актуальность и условия приёма — уточните информацию перед поездкой.");
    }
    if (unavailableIds.length) {
      const unavailableNames = unavailableIds.map(id => MATERIALS_BY_ID[id]?.name || id).join(", ");
      noteParts.push(`Не включены в маршрут (нет подтверждённых точек приёма): ${unavailableNames}. Эти позиции останутся в корзине.`);
    }
    const note = noteParts.length ? `<div class="ep-notice warn">${escapeHtml(noteParts.join(" "))}</div>` : "";
    const stopHtml = stops.map((stop, index) => {
      const point = stop.point;
      const materials = stop.materialIds.map(id => MATERIALS_BY_ID[id]?.name || id);
      return `<article class="ep-stop">
        <div class="ep-stop-number">${index + 1}</div>
        <div class="ep-stop-info"><strong>${escapeHtml(point.name)}</strong><small>${escapeHtml(point.address)}</small>
          <div class="ep-stop-materials">${materials.map(name => `<span>${escapeHtml(name)}</span>`).join("")}</div>
          ${point.note ? `<small style="margin-top:7px;">${escapeHtml(point.note)}</small>` : ""}
          ${point.isExternal ? '<small style="display:block;margin-top:5px;color:#8a5a16;font-weight:700;">Внешний источник · требуется перепроверка</small>' : ""}
        </div>
        <button type="button" class="ep-mark-done" data-mark-stop="${index}" ${stop.completed ? "disabled" : ""}>${stop.completed ? "Сдано ✓" : "Отметить сдачу"}</button>
      </article>`;
    }).join("");
    routeResults.innerHTML = summary + note + stopHtml + '<p class="ep-help">Маршрут рассчитан сервисом <a href="https://routing.openstreetmap.de/" target="_blank" rel="noopener noreferrer" style="color:#17634a;">FOSSGIS Routing</a> по данным <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer" style="color:#17634a;">OpenStreetMap</a>. Комбинация пунктов сначала подбирается по приближённому расстоянию между координатами; порядок остановок затем оптимизируется по дорожной сети. Это практическая эвристика, а не гарантия глобально кратчайшего маршрута. Условия и наличие приёма перед поездкой лучше перепроверить у пункта.</p>';
  }

  function markStopCompleted(index) {
    const stop = currentRouteStops[index];
    if (!stop || stop.completed) return;
    const items = stop.materialIds.map(id => {
      const basketItem = cartEntry(id);
      const material = MATERIALS_BY_ID[id];
      if (basketItem) basketItem.completed = true;
      return {
        id,
        name: material?.name || id,
        quantity: basketItem ? Number(basketItem.quantity) || 1 : 1,
        unit: material?.unit || "шт."
      };
    });
    history.push({
      date: new Date().toISOString(),
      pointId: stop.point.id,
      pointName: stop.point.name,
      items
    });
    stop.completed = true;
    saveCart();
    saveHistory();
    renderCart();
    renderRouteResults(currentRouteStops, currentRouteSummary.totalKm, currentRouteSummary.totalMinutes, currentRouteSummary.optimizationNote, currentRouteSummary.unavailableIds || []);
    renderHistory();
    setNotice("Спасибо! Вы отметили сдачу. Запись сохранена в истории EcoPlanner на этом устройстве.");
  }

  function requestLocation() {
    return new Promise((resolve, reject) => {
      if (!navigator.geolocation) {
        reject({code: -1, message: "Геолокация не поддерживается этим браузером."});
        return;
      }
      navigator.geolocation.getCurrentPosition(
        position => resolve({lat: position.coords.latitude, lon: position.coords.longitude}),
        error => reject(error),
        {enableHighAccuracy: true, timeout: 15000, maximumAge: 30000}
      );
    });
  }

  function resetRoute() {
    // Поздние ответы геолокации и маршрутизатора больше не относятся к этой поездке.
    activeRequest++;
    window.EcoPlannerState.selectingStart = false;
    startPickBanner.classList.remove("visible");
    routeLayer.clearLayers();
    currentRouteStops = [];
    currentRouteSummary = {totalKm: NaN, totalMinutes: NaN, optimizationNote: ""};
    routeResults.replaceChildren();
    routeMessage.replaceChildren();
    pickButton.hidden = true;
    resetButton.hidden = true;
    buildButton.disabled = false;
    buildButton.textContent = buildLabel;
  }

  async function buildRoute(start = null) {
    if (!cart.some(item => !item.completed)) {
      setNotice("Сначала добавьте материалы в корзину.", "warn");
      return;
    }
    resetRoute();
    const requestId = activeRequest;
    resetButton.hidden = false;
    buildButton.disabled = true;
    try {
      if (!start) {
        buildButton.textContent = "Определяем местоположение…";
        if (!window.isSecureContext) {
          throw new Error("Геолокация доступна на HTTPS или localhost. Можно указать начало на карте.");
        }
        start = await requestLocation();
        if (requestId !== activeRequest) return;
      }
      const choice = chooseStops(start);
      if (choice.error) {
        setNotice(choice.error, "error");
        return;
      }
      buildButton.textContent = "Строим маршрут…";
      await calculateRoute(start, choice.stops, requestId, choice.unavailable || []);
    } catch (error) {
      if (requestId !== activeRequest) return;
      if (!start) {
        const message = error?.code === 1
          ? "Доступ к геолокации запрещён. Разрешите его в настройках браузера или выберите начало маршрута на карте."
          : (error?.message || "Не удалось определить местоположение. Можно выбрать начало маршрута на карте.");
        setNotice(message, "warn");
        pickButton.hidden = false;
      } else {
        setNotice(error.message || "Не удалось построить маршрут. Попробуйте ещё раз.", "error");
      }
    } finally {
      if (requestId === activeRequest) {
        buildButton.disabled = false;
        buildButton.textContent = buildLabel;
      }
    }
  }

  function selectStartOnMap() {
    closePlanner();
    startPickBanner.classList.add("visible");
    window.EcoPlannerState.selectingStart = true;
  }

  function cancelStartPick() {
    window.EcoPlannerState.selectingStart = false;
    startPickBanner.classList.remove("visible");
    openPlanner("cart");
  }

  window.EcoPlannerState = {
    selectingStart: false,
    onStartSelected: function (latlng) {
      startPickBanner.classList.remove("visible");
      openPlanner("cart");
      buildRoute({lat: latlng.lat, lon: latlng.lng});
    }
  };

  document.getElementById("eco-planner-open").addEventListener("click", () => openPlanner("catalog"));
  document.getElementById("ep-close").addEventListener("click", closePlanner);
  overlay.addEventListener("click", event => { if (event.target === overlay) closePlanner(); });
  document.addEventListener("keydown", event => { if (event.key === "Escape" && overlay.classList.contains("visible")) closePlanner(); });
  document.querySelectorAll(".ep-tab").forEach(button => button.addEventListener("click", () => showTab(button.dataset.tab)));
  searchInput.addEventListener("input", () => renderCatalog(searchInput.value));

  catalogContent.addEventListener("click", event => {
    const button = event.target.closest("[data-add-material]");
    if (button) addMaterial(button.dataset.addMaterial);
  });
  cartContent.addEventListener("click", event => {
    const button = event.target.closest("[data-remove-material]");
    if (button) {
      cart = cart.filter(item => item.id !== button.dataset.removeMaterial);
      saveCart(); renderCart(); renderCatalog(searchInput.value);
    }
  });
  cartContent.addEventListener("change", event => {
    const input = event.target.closest("[data-quantity]");
    if (!input) return;
    const item = cartEntry(input.dataset.quantity);
    const value = Number(input.value);
    if (item && Number.isFinite(value) && value > 0 && value <= 99999) {
      item.quantity = Math.round(value * 10) / 10;
      saveCart();
    } else {
      input.value = item?.quantity || 1;
    }
  });
  document.querySelectorAll(".ep-mode").forEach(button => button.addEventListener("click", () => {
    travelMode = button.dataset.mode;
    document.querySelectorAll(".ep-mode").forEach(item => item.classList.toggle("active", item === button));
    resetRoute();
  }));
  buildButton.addEventListener("click", () => buildRoute());
  resetButton.addEventListener("click", () => {
    resetRoute();
    buildButton.focus();
  });
  pickButton.addEventListener("click", selectStartOnMap);
  document.getElementById("ep-start-pick-cancel").addEventListener("click", cancelStartPick);
  routeResults.addEventListener("click", event => {
    const button = event.target.closest("[data-mark-stop]");
    if (button) markStopCompleted(Number(button.dataset.markStop));
  });

  updateCartCount();
  renderCatalog();
  renderCart();
  renderHistory();
});
</script>
'''
