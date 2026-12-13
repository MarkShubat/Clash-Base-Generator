# PROGRESS

**Обновлено:** 2026-12-13   **Целевая версия игры:** 19.32.4 (code 190032005)   **sha256 APK:** `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`

Статусы пунктов — только в `CHECKLIST.md`. Здесь — состояние, решения и следующий шаг.

## Текущий этап/пункт
1.1 для 19.32.4: человек скачивает APK в `data/raw/apk/coc-19.32.4.apk`. Далее 2.0 — эталонный бой обычной деревни на `NathanNT/clash-battle-engine`.

## Что есть
- Топология и начальная зона высадки всех 9 районов, подтверждены пользователем (источник — дамп v18.200.9, `docs/topology_source.md`).
- `tools/00_check_apk.py`, `01_inventory.py`, `02_classify.py`.
- Аудит upstream (`docs/open_source_engine_audit.md`): бои обычной деревни на 19.32.4; поддержка Столицы не найдена и не опровергнута.
- Старый APK 19.32.18 — только справочный (`config/game_version_19.32.18.json`, ELF-анализ в `docs/battle_contract.md`). Его файлы с 19.32.4 не смешивать.

## Принятые решения
- База проекта — APK, `libg.so`, ассеты и таблицы одной сборки 19.32.4, чтобы не портировать bridge.
- Собственный симулятор не пишем: бой считает оригинальный `libg.so` headless.
- Моделируем несколько последовательных атак на один район до полного уничтожения; минимальный тест — две атаки.
- Сетевой перехват не обязателен. Capital-JSON не выдумываем, пока формат не установлен.
- Баланс — из APK, таблицы декодируем только по потребности боевого контракта.
- Топология из открытого дампа; парсер хранит исходные координаты, поворот делает только SVG.
- Зона высадки = `DeployArea*` + `CAPITAL_BUILDING_NO_DEPLOY_MARGIN`.

## Следующий шаг (человек)
1. Скачать APK 19.32.4 (universal) в `data/raw/apk/coc-19.32.4.apk`:
   https://www.apkmirror.com/apk/supercell/clash-of-clans/clash-of-clans-19-32-4-release/clash-of-clans-19-32-4-2-android-apk-download/
2. `python tools/00_check_apk.py`
3. `python tools/01_inventory.py data/raw/apk/coc-19.32.4.apk` (перезапишет `config/game_version.json` с хэшами `libg.so`).
4. Прислать вывод п. 2 и `data/interim/summary.txt`.

Затем: окружение upstream (Docker, Android x86-64 userland API 34) и эталонный реплей.

## Блокеры / вопросы
- Нет окружения Android x86-64/Bionic.
- Capital battle path не подтверждён (Issue #2 в upstream).
- Облачный чат не видит файлы на ПК пользователя и не получает APK из git: команды запускает человек и присылает вывод.

## Notes
- Основная ветка `main`; `data/raw/`, `data/interim/`, `*.apk` в git не попадают.
- `district_topologies/turned_90/` — старые файлы, не используются.
- Тяжёлые прогоны и обучение запускает только человек.
