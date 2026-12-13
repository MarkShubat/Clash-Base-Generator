# PROGRESS

**Обновлено:** 2026-12-14  
**Целевая версия игры:** 19.32.4 (code 190032005)  
**SHA-256 APK:** `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`

Статусы пунктов — только в `CHECKLIST.md`. Здесь — состояние, решения и следующий шаг.

## Текущий этап

Активный пользовательский трек — редактор и hand-off Clan Capital layouts, ветка `capital-engine-editor`. Native Home Village harness baseline на 19.32.4 проверен, но Capital combat path всё ещё не подтверждён.

Golem Quarry DH5 авторский пример разобран: 214 placements; локальный import/export редактора сохранил все 214 объектов и исходные координаты без изменений. В исходной авторской реконструкции остаются 4 terrain-conflicting объекта / 11 footprint cells (Cannon (15,16), Spear Throwers (6,6), (8,30), (11,30)); это отрицательный fixture, а не исправленная игровая база. Создан архив вариантов в `web/layout-editor/examples/golem_quarry_dh5/{invalid,render,engine}/`.

Окружение 2.1 проверено: эталонный Home Village replay воспроизводится.

## Что подтверждено

- Проект использует согласованный комплект Clash of Clans 19.32.4 / build 190032005; APK и `lib/x86_64/libg.so` соответствуют требованиям upstream harness.
- Форк движка расположен рядом с проектом: `../clash-battle-engine`.
- Android API 34 x86-64 userland экспортирован: `../clash-battle-engine/.tools/game-runtime/android-api34-x86_64.tar`.
- Docker доступен пользователю `mark_shubat` без sudo (пользователь входит в группу `docker`).
- Виртуальное окружение проекта: `.venv`; запускать Python-команды из него.
- Успешный полный цикл на машине пользователя (2026-12-13):
  ```bash
  source .venv/bin/activate
  bash sim/export_userland.sh
  bash sim/verify.sh
  ```
- Фактический результат `sim/verify.sh`:
  `{"reference":{"stars":3,"destruction":100,"finalTick":1316},"repeatRuns":3,"noDeploymentStars":0,"noDeploymentDestruction":0}`
- Повторяемость проверена тремя запусками; no-deployment контроль вернул 0 звёзд и 0% разрушения.

## Что это доказывает — и чего не доказывает

- Подтверждена работоспособность Android/Bionic runtime setup и upstream native replay harness на целевой сборке 19.32.4.
- Подтверждён эталонный бой **Home Village**: 3 звезды, 100%, finalTick 1316.
- Это не доказывает поддержку Clan Capital. Capital battle path, входной контракт Столицы и persistent state между последовательными атаками всё ещё неизвестны.
- Успех эталонного replay — контрольная точка для среды и общего harness, не завершение feasibility spike 2.0.

## Что есть в проекте

- Топология и начальная зона высадки всех 9 районов, подтверждены пользователем; источник — дамп v18.200.9, `docs/topology_source.md`.
- Инструменты APK: `tools/00_check_apk.py`, `01_inventory.py`, `02_classify.py`.
- SVG renderer uses replaceable sprites under `assets/capital/buildings/` and `assets/capital/traps/`; the images are now embedded as data URIs so generated SVGs are self-contained. See `assets/capital/README.md`.
- Added placeholders for Rocket Artillery, Small Hut and the runtime-table name `Mega Tesla` (the clash-data record calls it Hidden Mega Tesla).
- External Clan Capital inventory source audited in `docs/clash_data_audit.md`; it provides per-District-Hall building/trap counts and level gates, but no placement coordinates.
- Аудит upstream: `docs/open_source_engine_audit.md`. В проверенной версии `NathanNT/clash-battle-engine` готовый Capital combat flow не обнаружен и не опровергнут.
- Контракт исследования: `docs/battle_contract.md`; отдельно рассматриваются серверные данные, runtime-структуры и результаты движка.
- Старый APK 19.32.18 — только справочный. Не смешивать его бинарники/таблицы с комплектом 19.32.4.

## Принятые решения

- Не пишем собственный симулятор: используем оригинальный `libg.so` через headless harness.
- Базовый комплект — APK, `libg.so`, assets и таблицы одной сборки 19.32.4.
- Не переносим offsets, signatures, replay JSON и предположения Home Village на Clan Capital без проверки.
- Цель — несколько последовательных атак на один район до полного уничтожения; минимальная проверка механизма — две атаки.
- Сетевой перехват не обязателен. Capital JSON/команды не выдумываем, пока контракт не установлен.
- Баланс берём из APK; таблицы декодируем адресно по мере выяснения боевого контракта.
- Топология хранится в исходных координатах; поворот выполняется только при SVG-рендеринге.
- Зона высадки = прямоугольники `DeployArea*` + `CAPITAL_BUILDING_NO_DEPLOY_MARGIN`, только поверх травы.
- Команды и скрипты должны давать короткий вывод; подробности сохраняются в `data/interim/`.
- С живой игрой взаимодействуем по минимуму, используем только её APK.
- Эталонные данные для проверки движка берём из `NathanNT/clash-battle-engine`.
- Структуру подачи очереди боя для Столицы выясняем сами.
- Обучение и тяжёлые прогоны запускает только пользователь. Облачный чат не видит файлы на его ПК: команды запускает он и присылает вывод.
- Патчи пользователя хранятся в `pathes/` (не попадает в git), применять через `git am pathes/<имя>.patch`.

## Следующий шаг

Текущий активный подэтап в ветке `capital-engine-editor` — ручная проверка ориентации ловушек и подготовка экспортов к native trial:

1. Выполнить `git pull --ff-only origin capital-engine-editor`.
2. Установить зависимости при необходимости: `python -m pip install -r requirements-layout-editor.txt`.
3. Запустить `python -m http.server 8000` из корня репозитория и открыть `http://localhost:8000/web/layout-editor/`.
4. Проверить все девять районов: загрузку топологии, отображение каталога и SVG, поиск, drag/drop и click-to-place, перемещение, поворот, удаление, undo/clear.
5. Проверить запреты размещения: за границами карты, на deployment zone, воде/скалах/руинах, с выходом footprint за допустимую траву и с перекрытием других объектов.
6. Проверить Log Trap: все 4 направления в редакторе визуально повернуты на 90° по часовой относительно исходного; после game/native export и повторного импорта направления должны вернуться без дрейфа. Mine и Mega Mine ground/air не должны меняться.
7. Сохранить game-style export в `web/layout-editor/examples/golem_quarry_dh5/render/`, native export — в `.../engine/`; исходник в `invalid/` не изменять.
8. Проверить import/export: экспортировать JSON, импортировать его обратно, убедиться, что здания/ловушки сохранились, а препятствия/руины/декорации исходного уровня не потерялись. Если загрузка source level не удалась, зафиксировать warning и не считать файл полноценным simulator input.
9. Прислать результаты и ошибки; затем добавить автоматические browser/logic tests и только после этого проверить hand-off экспортированного JSON в симулятор.

Параллельная ветка `capital-engine-experiments` остаётся отдельной: после теста редактора вернуться к пробе `sim/capital_probe.sh` и исследованию Capital battle path. Результат Home Village reference replay не считать доказательством Capital combat.

## Блокеры / неизвестное

- Принимает ли движок район и очередь Столицы — покажет `capital_probe.sh`.
- Что переносится между атаками и как это сериализуется.
- Локальный HEAD форка `clash-battle-engine` не зафиксирован.

## Notes
- `district_topologies/turned_90/` — старые файлы, не используются.


## Web layout editor (experimental branch)

- Isolated branch: `capital-layout-editor`, based on `capital-engine-experiments`.
- Latest asset upload: `7be4ddf` (`Add traced Clan Capital sprite assets`).
- Static browser editor implemented for all nine 50×50 district topologies.
- Catalog: 62 buildings + 5 traps from pinned v18.200.9 logic tables; obstacles are excluded from the palette.
- Placement checks cover map bounds, complete footprints on buildable grass, deployment-zone exclusion and object overlap.
- Editor operations implemented: palette search, drag/drop, click-to-place, move, rotate, delete, undo, clear, import JSON and export JSON.
- Export replaces only `buildings[]` and `traps[]` in the district source level JSON; obstacles, ruins/compounds and decorations are retained when the pinned source JSON is available. If it cannot be loaded, the editor warns that the export is incomplete.
- Asset catalog has an SVG for every one of the 67 catalog objects. 64 are traced game artwork; three unresolved source images remain labeled placeholders: Player House, Large House and Large House2.
- The repository contains 70 SVG files (67 per-object files, two generic fallback placeholders and one unused legacy `hidden-mega-tesla.svg`; the active catalog uses `mega-tesla.svg`). The `assets/capital/` tree is 5,910,133 bytes (~5.64 MiB).
- Generator pins both logic tables and upstream image source commits; it preserves hand-authored SVGs by default.
- Not yet verified: local browser behavior, complete import/export roundtrip, and whether exported layouts are accepted by the battle harness. MVP placement checks do not yet enforce district unlocks or object-count limits.


## Обновление 2026-12-14 — редактор / Golem Quarry DH5

- Ветка: `capital-engine-editor`; последние подтверждённые trap mode controls: Log Trap (4 направления), Mine (ground/air), Mega Mine (ground/air). Air Bombs — обычное здание без режима.
- Fixture архивируется в `web/layout-editor/examples/golem_quarry_dh5/`: `invalid/` (авторский оригинал), `render/` (game-style JSON для SVG renderer), `engine/` (native `kind: capital` board).
- Импорт/экспорт редактора вручную проверен пользователем на авторском файле: 214 объектов; source/export JSON placements идентичны. Автоматический тест fixture проверяет 214 объектов и 11 terrain-conflict cells.
- Новая логика Log Trap mode: source JSON → UI clockwise transform; UI → source inverse transform на обоих экспортах. Mine/Mega Mine modes invariant. Browser verification этого преобразования ещё не выполнена.
- Engine fixture в новом каталоге — копия ранее имевшегося native fixture; экспорт пользователя из `~/Загрузки/golem_quarry_native_layout.json` пока не синхронизирован с репозиторием. После ручной проверки сохранить фактический export в `engine/golem_quarry_native_layout.json`.
- Не считать исходную авторскую базу валидной: 4 terrain conflicts / 11 cells. Любые исправленные placements — отдельный repaired/experimental вариант, не замена original.
