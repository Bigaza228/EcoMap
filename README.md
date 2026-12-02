## Установка и запуск сборки (Windows / Linux / macOS)

Для генерации карты требуется **Python 3.10+** и **Git**. Готовый сайт (`docs/index.html`) работает в любом браузере без установки программ.

### 1. Клонирование репозитория
```bash
git clone <ССЫЛКА_НА_ВАШ_РЕПОЗИТОРИЙ>
cd <НАЗВАНИЕ_ПАПКИ_ПРОЕКТА>
```

### 2. Создание и активация виртуального окружения (рекомендуется)
* **Для Windows (cmd / PowerShell):**
  ```bash
  python -m venv .venv
  .venv\Scripts\activate
  ```
* **Для Linux / macOS:**
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  ```

### 3. Установка библиотек
```bash
pip install -r requirements.txt
```

### 4. Генерация карты
```bash
python build_map.py
```
После выполнения скрипта готовая интерактивная карта появится в файле `docs/index.html`. Откройте его в любом браузере.
