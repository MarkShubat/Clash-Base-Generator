# PROGRESS

**Обновлено:** 2026-12-13  
**Целевая версия игры:** 19.32.4 (code 190032005)  
**SHA-256 APK:** `99b5441d2a85602801d3eedb14f37240641716f6e295c1c8a8dac5809d210bb0`

Статусы пунктов — только в `CHECKLIST.md`. Здесь — состояние, решения и следующий шаг.

## Текущий этап

Этап 2.0 (спайк Clan Capital): пробный бой `sim/capital_probe.sh` подготовлен, на настоящей `libg.so` ещё не запускался. Эксперименты продолжаются в ветке `capital-engine-experiments`, созданной от `capital-probe-current`; Mountain Golem — первый тестовый юнит, не отдельная ветка. Добавлены визуализатор и боевой пробник с максимальными уровнями всех объектов; уровни районов: Capital Peak 10, остальные 5, кроме Skeleton Park и Goblin Mines (4). Геометрию Golem Quarry уровня 1 пользователь сверил с игрой — совпадение полное. План — `docs/capital_experiment.md`; разбор исходного спайка — `docs/spike_report.md`.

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

1. Подтвердить локально последние изменения: `pytest -q tests/test_capital_layout_render.py tests/test_capital_probe.py`.
2. Перегенерировать `viz/golem_quarry_max_layout.svg`; renderer теперь встраивает изображения из `assets/capital/` непосредственно в SVG. Проверить, что SVG открывается с иконками даже отдельно от репозитория.
3. Запустить обновлённый `bash sim/capital_probe.sh --district golem_quarry`: обязательная запись `Mountain Golem Squad` удалена; проба использует character ID 76000027 как диагностическую гипотезу, которую ещё нужно проверить по результату движка.
4. Сверить полный инвентарь Golem Quarry DH5 (252 объекта по внешним данным) с pinned game tables. Текущий SVG — 83 building entries + 5 traps из стартового JSON; 164 объекта по внешнему инвентарю пока не размещены. Проверить community DH5 screenshot как временную тестовую раскладку: `docs/clash_data_audit.md` содержит ClashBuilder screenshot/share link и ограничения источника.
5. По результату пробника определить, появился ли Mountain Golem и изменились ли HP зданий; последовательные атаки не реализуем, пока не подтверждена одна.
6. Осталось с 2.1: `bash sim/check_env.sh`.

## Блокеры / неизвестное

- Принимает ли движок район и очередь Столицы — покажет `capital_probe.sh`.
- Что переносится между атаками и как это сериализуется.
- Локальный HEAD форка `clash-battle-engine` не зафиксирован.

## Notes
- `district_topologies/turned_90/` — старые файлы, не используются.


## Web layout editor (experimental branch)

- Created isolated branch `capital-layout-editor` from `capital-engine-experiments`.
- Added a static browser-based editor for all nine 50×50 district topologies.
- Catalog generator covers all 62 building records and 5 trap records from pinned v18.200.9 tables; obstacles are excluded.
- Placement validation: map bounds, buildable grass only, deployment-zone exclusion and no footprint overlaps.
- Export preserves source level obstacles/ruins/decorations when the pinned source JSON can be fetched, replacing only buildings/traps.
- SVG placeholder generator preserves existing user artwork and fills missing object assets.
- MVP awaits local browser testing and end-to-end simulation hand-off verification.
